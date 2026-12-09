"""Unwired static preparation for strict cores; no stat estimates or live admission.

SPDX-License-Identifier: GPL-3.0-only
Recheck serialized records against source text. Successful preparation is not
talent-path legality, item-stat scaling or current-frame readiness evidence.
"""
import hashlib
from contextvars import ContextVar
from copy import deepcopy
from functools import wraps
from collections.abc import Mapping
from types import MappingProxyType
import json
from decimal import Decimal
from pathlib import Path
import re
from foundation.runtime_access import load_runtime
from foundation.simc_runtime.simc_export_version import export_header
from shadow_priest_core import SIMC, REVISION as SHADOW_REVISION, Profile as ShadowProfile, TALENTS, validate_static_talents

ROOT = Path(__file__).resolve().parent
CATALOG_SHA256 = '1eb68dd0b77593af1dd39f67d1f7b525cdb5e6a2412977a02598cb30ca5e5ff9'
SIMC_1217 = 'b89849b9d6e8607f2e46528d11315661ddec1890'
CATALOG_1217_SHA256 = 'fa5eb172d8455cacc11e4befcc17b6a21bbc2b20d4c1decef168b90f9ce35a10'
SHADOW = 'priest.shadow.voidweaver.single'
DEMONOLOGY = 'warlock.demonology.diabolist.single'
TEMPLATES = {SHADOW: ('priest', 'shadow', 5, 258, 18, 2063),
             DEMONOLOGY: ('warlock', 'demonology', 9, 266, 59, 2066)}
SLOTS = {'head': (1,), 'neck': (2,), 'shoulder': (3,), 'back': (16,),
         'chest': (5, 20), 'wrist': (9,), 'hands': (10,), 'waist': (6,),
         'legs': (7,), 'feet': (8,), 'finger1': (11,), 'finger2': (11,),
         'trinket1': (12,), 'trinket2': (12,), 'main_hand': (13, 17, 21),
         'off_hand': (13, 14, 22, 23)}


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)


def sha(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def source_catalog(toc=120105):
    if toc not in (120105, 120107):
        raise ValueError('UNSUPPORTED_STATIC_CATALOG')
    updated = toc == 120107
    raw = (ROOT / ('strict_static_catalog_1217.json' if updated else 'strict_static_catalog.json')).read_bytes()
    if hashlib.sha256(raw).hexdigest() != (CATALOG_1217_SHA256 if updated else CATALOG_SHA256):
        raise ValueError('STRICT_STATIC_CATALOG_CHANGED')
    catalog = json.loads(raw)
    base_raw = (ROOT / 'foundation/simc_runtime/item_set_index.json').read_bytes()
    if (hashlib.sha256(base_raw).hexdigest() != catalog['base_index_sha256'] or
            catalog['commit'] != (SIMC_1217 if updated else SIMC) or catalog['priest_rows_identical'] != 265):
        raise ValueError('STRICT_STATIC_BASE_OR_SOURCE_CHANGED')
    items = json.loads(base_raw)['items']
    for key in catalog['removed_base_ids']:
        del items[key]
    items.update(catalog['item_overrides'])
    if len(items) != catalog['fixed_item_count']:
        raise ValueError('STRICT_STATIC_ITEM_CLOSURE')
    return catalog, items


def assess_sets(equipment, template_id, *, toc=120105):
    return _assess_sets(equipment, template_id, *source_catalog(toc))


def tier_summary(candidate):
    """Describe the automatically rebuilt gear of the current source trial."""
    sets = candidate['sets']
    if sets['mode'] is None:
        return '套装资料不完整'
    if sets['other_active_set_ids']:
        return '含未适配的其他套装'
    pieces = sets['current_known_pieces']
    label = {'none': '无套装效果', 'two_piece': '2件套生效', 'four_piece': '4件套生效'}[sets['mode']]
    text = f'本季 {pieces}/5 · {label}'
    # MID2 has one explicit APL branch, before combat only. The panel
    # cannot infer a fresh pull from a target switch or current HP.
    if candidate['template'] == SHADOW and sets['four_piece']:
        text += ' · 开怪前预读心灵震爆'
    return text


def _assess_sets(equipment, template_id, catalog, items):
    """Source DBC membership only; unknown or omitted equipment stays unknown."""
    if template_id not in TEMPLATES:
        raise ValueError('UNSUPPORTED_STRICT_TEMPLATE')
    _, _, actor, spec, hero, current_set = TEMPLATES[template_id]
    bonuses = [row for row in catalog['set_bonuses'] if row['actor'] in (-1, actor) and
               (row['spec'] == spec or row['hero'] == hero or row['spec'] == row['hero'] == -1)]
    relevant = {row['set_id'] for row in bonuses}
    unknown, missing, counts, seen = [], [], {}, set()
    for slot, item in equipment.items():
        if slot not in SLOTS:
            continue
        item_id = item['id']
        if type(item_id) is not int or item_id <= 0:
            raise ValueError('INVALID_EQUIPPED_ITEM')
        entry = items.get(str(item_id))
        if entry is None:
            unknown.append(slot)
            continue
        if entry['inventory_type'] not in SLOTS[slot]:
            raise ValueError('STRICT_ITEM_SLOT_MISMATCH:' + slot)
        if item_id not in seen and entry['set_id'] in relevant:
            key = str(entry['set_id'])
            counts[key] = counts.get(key, 0) + 1
        # Fixed set_bonus.cpp counts each item ID once, even across slots.
        seen.add(item_id)
    missing = [slot for slot in SLOTS if slot != 'off_hand' and slot not in equipment]
    main = items.get(str(equipment.get('main_hand', {}).get('id')))
    if 'off_hand' not in equipment and (main is None or main['inventory_type'] != 17):
        missing.append('off_hand')
    complete = not unknown and not missing
    pieces = counts.get(str(current_set), 0)
    active = [row for row in bonuses if
              (counts.get(str(row['set_id']), 0) >= row['threshold'] if row['threshold'] else
               counts.get(str(row['set_id']), 0) > 0)]
    others = sorted({row['set_id'] for row in active if row['set_id'] != current_set})
    mode = ('four_piece' if pieces >= 4 else 'two_piece' if pieces >= 2 else 'none') if complete else None
    source = ('FIXED_1217_DBC_MEMBERSHIP_NOT_STAT_SCALING' if catalog['commit'] == SIMC_1217
              else 'FIXED_D91_DBC_MEMBERSHIP_NOT_STAT_SCALING')
    return dict(source=source, current_set_id=current_set,
                current_known_pieces=pieces, counted_item_ids=sorted(seen), counts=counts,
                complete_equipment=complete, unknown_slots=sorted(unknown), missing_slots=sorted(missing),
                mode=mode, two_piece=True if pieces >= 2 else False if complete else None,
                four_piece=True if pieces >= 4 else False if complete else None,
                other_active_set_ids=others,
                active_effects=[{key: row[key] for key in ('set_id', 'threshold', 'spell_id', 'season', 'hero')}
                                for row in active],
                mechanism_status='PENDING', live_ready=False)


def _header_and_fields(text, module):
    if type(text) is not str or not 0 < len(text.encode('utf-8')) <= 262144 or len(text.splitlines()) > 4096:
        raise ValueError('COMPLETE_BOUNDED_SIMC_REQUIRED')
    build, toc = export_header(text)
    fields, actors = {}, []
    for line in text.lstrip('\ufeff').splitlines():
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        if '=' not in line:
            raise ValueError('MALFORMED_SIMC_LINE')
        key, value = (part.strip() for part in line.split('=', 1))
        if key in module.ACTORS:
            actors.append(key)
        if key in module.ACTORS or key in ('spec', 'level', 'race', 'talents'):
            if key in fields:
                raise ValueError('DUPLICATE_STRICT_IDENTITY_FIELD')
            fields[key] = value
    candidates = [key for key, (actor, spec, *_) in TEMPLATES.items()
                  if actors == [actor] and fields.get('spec') == spec]
    if len(candidates) != 1 or fields.get('level') != '90' or not re.fullmatch(r'[a-z_]{1,40}', fields.get('race', '')):
        raise ValueError('STRICT_CHARACTER_IDENTITY_REQUIRED')
    return candidates[0], fields, build, toc


_action_profiles = ContextVar('action_profiles', default=None)


def profile_action(func):
    """Share parsing only inside one synchronous setup action, never between clicks."""
    @wraps(func)
    def run(*args, **kwargs):
        if _action_profiles.get() is not None:
            return func(*args, **kwargs)
        token = _action_profiles.set({})
        try:
            return func(*args, **kwargs)
        finally:
            _action_profiles.reset(token)
    return run


def inspect_profile(text):
    cache = _action_profiles.get()
    if cache is None or type(text) is not str:
        return _inspect_profile(text)
    if text not in cache:
        cache[text] = _inspect_profile(text)
    # Callers compare the entire rebuilt record, including on disk readback.
    return deepcopy(cache[text])


def _inspect_profile(text):
    legacy, _ = load_runtime()  # Unchanged protected decoder and item sources.
    template, fields, build, toc = _header_and_fields(text, legacy)
    catalog, items = source_catalog(toc)
    if template == SHADOW:
        from strict_talents import decode
        importer = legacy.Importer()
        preview = importer.parse(text)  # No manual set override or old adapter construction.
        header, picked, _ = decode(fields['talents'], importer.nodes, expected_hash=importer.support['tree_hash'])
        nodes = [dict(node=p['node'], entry=p['entry'], rank=p['rank'], spell=p['spell'],
                      tree=p['tree'], hero=p['sub'], allocations=p['allocations'])
                 for p in picked if p['effective_in_profile'] and p['tree'] != 4]
        # The protected decoder can expose more names than this core accepts.
        # Full node/allocation identity remains below; mechanism-only choices
        # such as Mind's Eye belong to sourced parameters, not extra flags.
        talents = {key: value for key, value in preview['talentProfile']['talents'].items() if key in TALENTS}
        selected = {p['name'] for p in picked if p['effective_in_profile'] and p['tree'] != 4}
        extra = dict(voidform='Voidform', void_blast='Void Blast', crushing_void='Crushing Void',
                     resonant_energy='Resonant Energy', inescapable_torment='Inescapable Torment',
                     idol_of_yshaarj="Idol of Y'Shaarj")
        talents.update({key: name in selected for key, name in extra.items()})
        revision = SHADOW_REVISION
        selector = header['hero_subtree']
        talents = validate_static_talents(talents, spec_id=header['spec'], hero_subtree=selector)
    else:
        from demonology.profile import Importer, decode_supported, _catalog
        from demonology.model import REVISION
        importer = Importer(); preview = importer.parse(text)
        _, picked = decode_supported(fields['talents'])
        nodes = []
        for entry, rank in picked:
            remaining, allocations = rank, []
            for tier in _catalog()['nodes'][str(entry['node'])] if entry['type'] == 1 else [entry]:
                allocated = min(remaining, tier['ranks']); remaining -= allocated
                if allocated:
                    allocations.append(dict(entry=tier['entry'], spell=tier['spell'], rank=allocated))
            if remaining:
                raise ValueError('STRICT_TIER_ALLOCATION_OVERFLOW')
            nodes.append(dict(node=entry['node'], entry=entry['entry'], rank=rank,
                              spell=entry['spell'], tree=entry['tree'], hero=entry['sub'], allocations=allocations))
        talents = preview['profile']; revision = REVISION; selector = 59
    equipment = {slot: dict(id=item['id'], parameters=dict(item['parameters']))
                 for slot, item in preview['equipment'].items() if slot in SLOTS}
    sets = _assess_sets(equipment, template, catalog, items)
    # Only equipped, current-season effects from the pinned item catalogue.
    effects = tuple(sorted(row['spell_id'] for row in sets['active_effects']
                           if row['season'] == 'MID2' and row['set_id'] == sets['current_set_id']))
    parameters = dict(schema='unavailable-mechanism-parameters/1', source_commit=SIMC,
                      status='UNAVAILABLE', reason='DEMONOLOGY_MECHANISM_PARAMETERS_PENDING', runtime_ready=False)
    if template == SHADOW:
        if sets['mode'] is None or sets['other_active_set_ids']:
            parameters['reason'] = 'SHADOW_STATIC_SET_ADMISSION_PENDING'
        else:
            from shadow_parameters import derive_shadow_parameters
            try:
                parameters = derive_shadow_parameters(effective_nodes=nodes, set_mode=sets['mode'],
                                                      fixed_source=SIMC, set_effects=effects)
            except ValueError as error:
                parameters['reason'] = str(error)
    else:
        if sets['mode'] is None or sets['other_active_set_ids']:
            parameters['reason'] = 'DEMONOLOGY_STATIC_SET_ADMISSION_PENDING'
        else:
            from demonology.parameters import derive_demonology_parameters
            parameters = derive_demonology_parameters(profile=talents, set_mode=sets['mode'],
                                                       fixed_source=SIMC, set_effects=effects)
    blockers = ['STATIC_STAT_CALCULATOR',
                'CURRENT_FRAME_ELIGIBILITY', 'CURRENT_GCD_SOURCE', 'SESSION_WIRING']
    if template == SHADOW and parameters['status'] != 'SOURCE_VERIFIED_CANDIDATE':
        blockers.append('MODIFIER_AND_REFRESH_PARAMETERS')
    if template == DEMONOLOGY:
        if parameters['status'] != 'SOURCE_VERIFIED_STATIC_SUBSET_CANDIDATE':
            blockers.append('DEMONOLOGY_STATIC_ACTION_PARAMETERS')
        blockers.append('CURRENT_DYNAMIC_COSTS_AND_MODIFIERS')
    if not sets['complete_equipment']:
        blockers.append('INCOMPLETE_EQUIPMENT_SET_IDENTITY')
    if sets['other_active_set_ids']:
        blockers.append('UNSUPPORTED_ACTIVE_SET')
    body = dict(schema='strict_profile_candidate/2', template=template, rotation_revision=revision,
                source_text=text, source_sha256=sha(text), build=build, toc=toc,
                race=fields['race'], level=90, hero_subtree=selector,
                effective_nodes=sorted(nodes, key=lambda p: (p['node'], p['entry'])), talent_projection=talents,
                equipment=equipment, equipment_identity=sha(canonical(equipment)), sets=sets,
                mechanism_parameters=parameters,
                source_refs=dict(rotation_commit=SIMC, static_catalog_sha256=CATALOG_SHA256,
                                 legacy_decoder_commit=legacy.COMMIT, priest_rows_crosschecked=catalog['priest_rows_identical'],
                                 item_identities_crosschecked=catalog['fixed_item_count']),
                base_stats=dict(status='UNKNOWN', ratings=None, haste_multipliers=None),
                ignored_directives=preview['ignoredDirectives'], full_talent_path_legality_verified=False,
                remaining_gates=blockers, runtime_ready=False)
    if toc == 120107:
        # Same two APLs and parameter rows, new item index. Keep the original
        # derivation pinned inside mechanism_parameters for reproducibility.
        apl = 'priest_shadow' if template == SHADOW else 'warlock_demonology'
        body['source_refs'].update(rotation_commit=catalog['commit'], reference_build=catalog['build'],
                                   static_catalog_sha256=CATALOG_1217_SHA256,
                                   apl_sha256=catalog['source_files'][f'ActionPriorityLists/default/{apl}.simc']['sha256'])
    return dict(identity=sha(canonical(body)), **body)


class _SessionCandidate(Mapping):
    """One fully rechecked static import, private to a current-source session.

    Serialize each field once so a frame never parses the whole character export
    to look up a template or identity. Every access yields an isolated value;
    callers cannot edit this session's talents/equipment through a nested dict.
    Frames, source gates and clock/identity checks are never stored here.
    Static disk changes require a new session; they are not rehashed per frame.
    """
    __slots__ = ('_serialized',)

    def __init__(self, record):
        if hasattr(self, '_serialized'):
            raise TypeError('SESSION_STATIC_RECORD_IMMUTABLE')
        if type(record) is not dict:
            raise ValueError('SESSION_STATIC_RECORD_REQUIRED')
        checked = recheck_record(record)
        object.__setattr__(self, '_serialized', MappingProxyType(
            {key: canonical(checked[key]) for key in sorted(checked)}))

    def __getitem__(self, key):
        return json.loads(self._serialized[key])

    def __iter__(self):
        return iter(self._serialized)

    def __len__(self):
        return len(self._serialized)

    def __setattr__(self, name, value):
        raise TypeError('SESSION_STATIC_RECORD_IMMUTABLE')

    def __delattr__(self, name):
        raise TypeError('SESSION_STATIC_RECORD_IMMUTABLE')

    def __deepcopy__(self, memo):
        return self


def recheck_record(record):
    if type(record) is _SessionCandidate:
        return record
    if type(record) is not dict or type(record.get('source_text')) is not str:
        raise ValueError('STRICT_PROFILE_RECORD_REQUIRED')
    rebuilt = inspect_profile(record['source_text'])
    if canonical(record) != canonical(rebuilt):
        raise ValueError('STRICT_PROFILE_RECHECK_FAILED')
    return rebuilt


def prepare_shadow_core_profile(record):
    checked = recheck_record(record)
    if (checked['template'] != SHADOW or checked['sets']['mode'] is None or
            checked['sets']['other_active_set_ids']):
        raise ValueError('SHADOW_STATIC_SET_ADMISSION_PENDING')
    parameters = checked['mechanism_parameters']
    if (parameters.get('schema') != 'shadow-parameters/1' or
            parameters.get('status') != 'SOURCE_VERIFIED_CANDIDATE' or parameters.get('source_commit') != SIMC):
        raise ValueError('SHADOW_MECHANISM_PARAMETERS_PENDING')
    from foundation.demonology_contract import Interval
    from foundation.verified_timing import source_seconds
    # Rebuilt source integers, then the pinned binary64 total_seconds operation.
    # These are parameter thresholds, not a guessed live GCD or action readiness.
    touch = Interval.point(Decimal.from_float(source_seconds(parameters['touch_refresh_limit_ms'])))
    pain = Interval.point(Decimal.from_float(source_seconds(parameters['pain_refresh_limit_ms'])))
    return ShadowProfile(checked['identity'], checked['talent_projection'], checked['sets']['mode'], touch, pain,
                         spec_id=258, hero_subtree=checked['hero_subtree'],
                         paid_madness_cost=parameters['paid_madness_cost'])
