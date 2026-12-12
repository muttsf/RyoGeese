"""Isolated candidate records, never existing current.json, keys or AppData.

SPDX-License-Identifier: GPL-3.0-only
Callers provide a private directory explicitly. Saves across all store instances
are serialized within this process. A single UI process owner is still required;
this is not a cross-process locking claim or permission to wire real profiles.
No operation activates a reader or recommendation session.
"""
import json
import os
from pathlib import Path
import tempfile
import uuid
from threading import RLock
from strict_static import SHADOW, DEMONOLOGY, canonical, inspect_profile, recheck_record

FILES = {SHADOW: 'shadow.strict-candidate.json', DEMONOLOGY: 'demonology.strict-candidate.json'}
LIMIT = 1048576
_SAVE_LOCK = RLock()


def unique_object(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            raise ValueError('DUPLICATE_SAVED_CANDIDATE_KEY')
        value[key] = item
    return value


class CandidateStore:
    def __init__(self, directory, template_id):
        if template_id not in FILES:
            raise ValueError('UNSUPPORTED_CANDIDATE_STORE_TEMPLATE')
        self.directory = Path(directory).resolve()
        self.template_id = template_id
        self.path = self.directory / FILES[template_id]

    def _load_entry(self):
        if self.path.is_symlink():
            raise ValueError('CANDIDATE_STORE_LINK_REJECTED')
        if not self.path.exists():
            return None
        if self.path.stat().st_size > LIMIT:
            raise ValueError('CANDIDATE_STORE_TOO_LARGE')
        data = json.loads(self.path.read_text('utf-8'), object_pairs_hook=unique_object)
        if type(data) is not dict or data.get('template') != self.template_id:
            raise ValueError('CANDIDATE_STORE_SCHEMA_OR_TEMPLATE')
        if data.get('schema') == 'strict_candidate_store/1':
            expected = {'schema', 'template', 'candidate'}
        elif data.get('schema') == 'strict_candidate_store/2':
            expected = {'schema', 'template', 'candidate', 'setup'}
        else:
            raise ValueError('CANDIDATE_STORE_SCHEMA_OR_TEMPLATE')
        if set(data) != expected:
            raise ValueError('CANDIDATE_STORE_SCHEMA_OR_TEMPLATE')
        candidate = recheck_record(data['candidate'])
        if candidate['template'] != self.template_id:
            raise ValueError('CANDIDATE_STORE_PROFILE_TEMPLATE')
        setup = None
        if 'setup' in data:
            from strict_runtime_profile import load_saved_bundle
            setup = load_saved_bundle(data['setup'])
            if canonical(setup['candidate']) != canonical(candidate):
                raise ValueError('CANDIDATE_STORE_SETUP_IDENTITY')
        return candidate, setup

    def load_pair(self):
        return self._load_entry() or (None, None)

    def load(self):
        return self.load_pair()[0]

    def load_bundle(self):
        return self.load_pair()[1]

    def load_for_import(self, confirm_backup=None):
        """Only an explicit import may set aside an unreadable local record."""
        with _SAVE_LOCK:
            try:
                return self.load_pair()
            except (ValueError, KeyError, TypeError, RecursionError) as error:
                path = self.path
                if (path.is_symlink() or not path.is_file() or path.stat().st_size > LIMIT
                        or getattr(path.lstat(), 'st_file_attributes', 0) & 0x400):
                    raise
                original = path.read_bytes()
                backup = path.with_name(path.name + '.' + uuid.uuid4().hex + '.bak')
                if not confirm_backup or not confirm_backup(backup):
                    raise ValueError('旧配置无法核对，已保留原文件。重新导入时可选择备份后恢复。') from error
                # A modal prompt can outlive a concurrent edit. Never move a
                # repaired record or a replacement link, even after confirmation.
                try:
                    self.load_pair()
                except (ValueError, KeyError, TypeError, RecursionError):
                    if (path.resolve().parent == self.directory and not path.is_symlink()
                            and not getattr(path.lstat(), 'st_file_attributes', 0) & 0x400
                            and not backup.exists() and not backup.is_symlink()
                            and path.read_bytes() == original):
                        path.rename(backup)
                        return None, None
                raise ValueError('旧配置已变化，请重新核对。')

    def _write(self, checked, setup):
        data = dict(schema='strict_candidate_store/1', template=self.template_id, candidate=checked)
        if setup is not None:
            data.update(schema='strict_candidate_store/2', setup=setup)
        raw = canonical(data).encode('utf-8')
        if len(raw) > LIMIT:
            raise ValueError('CANDIDATE_STORE_TOO_LARGE')
        self.directory.mkdir(parents=True, exist_ok=True)
        fd, name = tempfile.mkstemp(prefix=self.path.stem + '.', suffix='.tmp', dir=self.directory)
        temporary = Path(name)
        original_error = None
        try:
            with os.fdopen(fd, 'wb') as stream:
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, self.path)
        except BaseException as error:
            original_error = error
            raise
        finally:
            try:
                temporary.unlink(missing_ok=True)
            except OSError as cleanup_error:
                if original_error is None:
                    raise
                original_error.candidate_cleanup_error = cleanup_error

    def save(self, candidate, expected_current_identity):
        with _SAVE_LOCK:
            checked = recheck_record(candidate)
            if checked['template'] != self.template_id:
                raise ValueError('CANDIDATE_STORE_PROFILE_TEMPLATE')
            current, previous = self.load_pair()
            current_identity = current['identity'] if current else None
            if current_identity != expected_current_identity:
                raise ValueError('SAVED_CANDIDATE_CHANGED_RECHECK_REQUIRED')
            if previous is not None:
                from strict_runtime_profile import build_offline_bundle, build_source_trial_bundle, TRIAL_SCHEMA
                rotation_version = (previous['rotation_policy']['version']
                                    if 'rotation_policy' in previous else None)
                if previous['schema'] == TRIAL_SCHEMA:
                    previous = build_source_trial_bundle(checked, previous['keys'], previous['mode'],
                                                         rotation_policy_version=rotation_version,
                                                         source_trial_preset=previous['source_reader']['preset'],
                                                         source_context_policy=previous['source_context']['version'])
                else:
                    previous = build_offline_bundle(checked, previous['keys'], previous['mode'],
                                                field_schema=previous['field_schema'],
                                                readiness_policy=(previous['readiness_scope']['version']
                                                    if 'readiness_scope' in previous else None),
                                                source_context_policy=(previous['source_context']['version']
                                                    if 'source_context' in previous else None),
                                                rotation_policy_version=rotation_version)
            self._write(checked, previous)
            return checked

    def save_bundle(self, bundle, expected_current_identity, expected_bundle_identity=None):
        """Same lock/file/atomic replacement, including optional keys and mode.

        A bundle identity CAS also catches key-only changes to the same actor.
        Old candidate-only saves preserve the latest independently saved keys.
        """
        from strict_runtime_profile import recheck_bundle
        with _SAVE_LOCK:
            checked = recheck_bundle(bundle)
            if checked['template'] != self.template_id:
                raise ValueError('CANDIDATE_STORE_PROFILE_TEMPLATE')
            current, previous = self.load_pair()
            if (current['identity'] if current else None) != expected_current_identity:
                raise ValueError('SAVED_CANDIDATE_CHANGED_RECHECK_REQUIRED')
            if (previous['identity'] if previous else None) != expected_bundle_identity:
                raise ValueError('SAVED_SETUP_CHANGED_RECHECK_REQUIRED')
            self._write(checked['candidate'], checked)
            return checked


class CandidateDraft:
    def __init__(self, store):
        if not isinstance(store, CandidateStore):
            raise ValueError('CANDIDATE_STORE_REQUIRED')
        self.store = store
        previous = store.load()
        self.expected_current_identity = previous['identity'] if previous else None
        self.text = ''
        self.checked = None

    def edit(self, text):
        self.checked = None
        if type(text) is not str:
            raise ValueError('SIMC_TEXT_REQUIRED')
        self.text = text

    def check(self):
        self.checked = None
        candidate = inspect_profile(self.text)
        if candidate['template'] != self.store.template_id:
            raise ValueError('DRAFT_TEMPLATE_MISMATCH')
        self.checked = candidate
        return json.loads(canonical(candidate))

    def cancel(self):
        self.text = ''
        self.checked = None

    def save(self):
        checked = self.checked
        self.checked = None
        if checked is None or checked['source_text'] != self.text:
            raise ValueError('DRAFT_RECHECK_REQUIRED')
        saved = self.store.save(checked, self.expected_current_identity)
        self.expected_current_identity = saved['identity']
        return saved
