"""Checked offline and fixed desktop-trial profiles for existing session types.

SPDX-License-Identifier: GPL-3.0-only
No native reader, AppData, profile store, action execution or stat fallback.
Offline bundles keep their original disabled reader. The distinct desktop trial
selects fixed source inputs and parameters without asserting game calibration.
"""
from strict_static import SHADOW, DEMONOLOGY, canonical, recheck_record, sha
from readiness_scope import check_scope, make_scope, validate_candidate_scope, validate_policy_version
from reader_profile import (check_source_context, make_source_context,
                            validate_source_context_version, check_source_trial, make_source_trial,
                            SOURCE_TRIAL_PRESET, SOURCE_CONTEXT_VERSION,
                            RULE_SCOPED_CONTEXT_VERSIONS)
import rotation_policy as rotations

SCHEMA = 'strict_offline_startup_profile/1'
FIELD_SCHEMA = 'strict-current-facts/1'
SHADOW_RESOURCE_FIELD_SCHEMA = 'strict-shadow-resource-facts/2'
LAYOUTS = {SHADOW: 'SHADOW-STRICT-FACTS-V1', DEMONOLOGY: 'DEMO-L5-BUFFS'}
PURPOSE = 'OFFLINE_ONLY'
TRIAL_SCHEMA = 'strict_source_trial_profile/1'
TRIAL_PURPOSE = 'DESKTOP_SOURCE_TRIAL'


def input_contract_for_bundle(bundle):
    """Derived only from a checked offline bundle, never from an incoming frame."""
    template, field_schema = bundle['template'], bundle['field_schema']
    if field_schema == FIELD_SCHEMA:
        return dict(snapshotSchema='strict_current_snapshot/1', fieldSchema=FIELD_SCHEMA,
                    inputLayout=LAYOUTS[template], resourceFormat='integer')
    if template != SHADOW or field_schema != SHADOW_RESOURCE_FIELD_SCHEMA:
        raise ValueError('STRICT_FIELD_SCHEMA_REQUIRED')
    from strict_frame import SHADOW_RESOURCE_SCHEMA, SHADOW_RESOURCE_LAYOUT
    from shadow_priest_core import RESOURCE_REVISION
    return dict(snapshotSchema=SHADOW_RESOURCE_SCHEMA, fieldSchema=field_schema,
                inputLayout=SHADOW_RESOURCE_LAYOUT, resourceFormat='binary64',
                resourceRevision=RESOURCE_REVISION)


def _keys(template, values):
    if template == DEMONOLOGY:
        from demonology.bindings import validate
        from demonology.model import SKILLS
    else:
        from keybindings import validate
        from app_support import SKILLS
    # Blank optional bindings are deliberate UI configuration, never facts.
    return validate({skill: '' for skill in SKILLS} if values is None else values)


def _check_family_keys(keys, policy):
    # A single suggested button is valid only when every member is configured
    # to that same button. UI collapse is not an admission authority.
    for members in policy['action_families'].values():
        if len({keys[skill] for skill in members}) != 1:
            raise ValueError('ROTATION_POLICY_ACTION_FAMILY_KEYS_MUST_MATCH')


def build_offline_bundle(candidate, keys=None, mode='auto', *, field_schema=FIELD_SCHEMA,
                         readiness_policy=None, source_context_policy=None,
                         rotation_policy_version=None):
    candidate = recheck_record(candidate)
    readiness_policy = validate_policy_version(readiness_policy)
    source_context_policy = validate_source_context_version(source_context_policy)
    if source_context_policy in RULE_SCOPED_CONTEXT_VERSIONS:
        raise ValueError('RULE_SCOPED_CONTEXT_REQUIRES_CURRENT_SOURCE_TRIAL')
    rotation_policy_version = rotations.validate_policy_version(rotation_policy_version)
    if type(field_schema) is not str:
        raise ValueError('STRICT_FIELD_SCHEMA_REQUIRED')
    contract = input_contract_for_bundle(dict(template=candidate['template'], field_schema=field_schema))
    if mode not in ('auto', 'hold'):
        raise ValueError('INVALID_STRICT_MODE')
    body = dict(schema=SCHEMA, purpose=PURPOSE, liveEnabled=False,
                template=candidate['template'], candidate=candidate,
                candidate_identity=candidate['identity'], keys=_keys(candidate['template'], keys),
                mode=mode, mode_source='EXPLICIT_OFFLINE_CONFIGURATION',
                field_schema=field_schema, layout=contract['inputLayout'],
                rotation_revision=candidate['rotation_revision'])
    # Preserve the complete /1 body and identity. /2 must be explicitly chosen.
    if field_schema == SHADOW_RESOURCE_FIELD_SCHEMA:
        body['input_contract'] = contract
    if readiness_policy is not None:
        validate_candidate_scope(candidate)
        body['readiness_scope'] = make_scope(candidate['template'])
    if source_context_policy is not None:
        body['source_context'] = make_source_context(candidate['template'], version=source_context_policy)
    if rotation_policy_version is not None:
        if readiness_policy is None:
            raise ValueError('COMMON_ROTATION_REQUIRES_DISPLAY_MODEL_SCOPE')
        policy = rotations.make_policy(candidate, rotation_policy_version)
        _check_family_keys(body['keys'], policy)
        body.update(rotation_policy=policy, rotation_revision=policy['rotation_revision'])
    return dict(identity=sha(canonical(body)), **body)


def build_source_trial_bundle(candidate, keys=None, mode='auto', *, rotation_policy_version=None,
                              source_trial_preset=SOURCE_TRIAL_PRESET,
                              source_context_policy=SOURCE_CONTEXT_VERSION):
    """Explicit fixed desktop candidate, never an offline bundle relabel.

    liveEnabled permits this declared capture trial only. It does not claim
    game calibration, validated recommendations or a completed game session.
    """
    candidate = recheck_record(candidate)
    validate_candidate_scope(candidate)
    rotation_policy_version = rotations.validate_policy_version(rotation_policy_version)
    if validate_source_context_version(source_context_policy) is None:
        raise ValueError('SOURCE_CONTEXT_VERSION_REQUIRED')
    if mode not in ('auto', 'hold'):
        raise ValueError('INVALID_STRICT_MODE')
    body = dict(schema=TRIAL_SCHEMA, purpose=TRIAL_PURPOSE, liveEnabled=True,
                template=candidate['template'], candidate=candidate,
                candidate_identity=candidate['identity'], keys=_keys(candidate['template'], keys),
                mode=mode, mode_source='CURRENT_SOURCE_TRIAL_CONFIGURATION',
                field_schema=FIELD_SCHEMA, layout=LAYOUTS[candidate['template']],
                rotation_revision=candidate['rotation_revision'],
                readiness_scope=make_scope(candidate['template']),
                source_context=make_source_context(candidate['template'], version=source_context_policy),
                source_reader=make_source_trial(candidate['template'], preset=source_trial_preset))
    if rotation_policy_version is not None:
        policy = rotations.make_policy(candidate, rotation_policy_version)
        _check_family_keys(body['keys'], policy)
        body.update(rotation_policy=policy, rotation_revision=policy['rotation_revision'])
    return dict(identity=sha(canonical(body)), **body)


def load_saved_bundle(bundle):
    policy = bundle.get('rotation_policy') if type(bundle) is dict else None
    version = policy.get('version') if type(policy) is dict else None
    if version not in ('common-st-buttons-r1', 'common-st-buttons-r2'):
        return recheck_bundle(bundle)
    # Validate the complete r1/r2 record, including its original identity,
    # before carrying imported character, mode and bindings into the new APL.
    current = _rebuild_bundle(bundle, rotations.POLICY_VERSION)
    legacy = dict(current)
    del legacy['identity']
    old = dict(current['rotation_policy'], version=version)
    old['rotation_revision'] = old['rotation_revision'].removesuffix('r3') + version.rsplit('-', 1)[1]
    if bundle['template'] == SHADOW:
        omissions = list(old['omissions'])
        omissions.insert(1, 'tentacle_two_gcd_cap_window')
        if version == 'common-st-buttons-r1':
            omissions[1:1] = ['madness_gcd_refresh_window', 'madness_entropic_rift_timing_branch']
        old['omissions'] = omissions
    elif version == 'common-st-buttons-r1':
        old['omissions'] = ['dogs_reign_window_gcd_offsets']
    legacy.update(rotation_policy=old, rotation_revision=old['rotation_revision'])
    if canonical(bundle) != canonical(dict(identity=sha(canonical(legacy)), **legacy)):
        raise ValueError('STRICT_SOURCE_TRIAL_BUNDLE_RECHECK_FAILED')
    return current


def recheck_bundle(bundle):
    rotation_policy_version = None
    if type(bundle) is dict and 'rotation_policy' in bundle:
        rotation_policy_version = rotations.check_policy(
            bundle['rotation_policy'], recheck_record(bundle.get('candidate')))['version']
    rebuilt = _rebuild_bundle(bundle, rotation_policy_version)
    if canonical(bundle) != canonical(rebuilt):
        if rebuilt['schema'] == TRIAL_SCHEMA:
            raise ValueError('STRICT_SOURCE_TRIAL_BUNDLE_RECHECK_FAILED')
        raise ValueError('STRICT_OFFLINE_BUNDLE_RECHECK_FAILED')
    return rebuilt


def _rebuild_bundle(bundle, rotation_policy_version):
    if type(bundle) is dict and bundle.get('schema') == TRIAL_SCHEMA:
        template = bundle.get('template')
        check_scope(bundle.get('readiness_scope'), template)
        context = check_source_context(bundle.get('source_context'), template)
        source_trial = check_source_trial(bundle.get('source_reader'), template)
        return build_source_trial_bundle(bundle.get('candidate'), bundle.get('keys'), bundle.get('mode'),
                                         rotation_policy_version=rotation_policy_version,
                                         source_trial_preset=source_trial['preset'],
                                         source_context_policy=context['version'])
    if type(bundle) is not dict or bundle.get('schema') != SCHEMA:
        raise ValueError('STRICT_OFFLINE_BUNDLE_REQUIRED')
    readiness_policy = None
    if 'readiness_scope' in bundle:
        readiness_policy = check_scope(bundle['readiness_scope'], bundle.get('template'))['version']
    source_context_policy = None
    if 'source_context' in bundle:
        source_context_policy = check_source_context(bundle['source_context'], bundle.get('template'))['version']
    return build_offline_bundle(bundle.get('candidate'), bundle.get('keys'), bundle.get('mode'),
                                field_schema=bundle.get('field_schema'),
                                readiness_policy=readiness_policy,
                                source_context_policy=source_context_policy,
                                rotation_policy_version=rotation_policy_version)


def apply_offline_profile(bundle, revision):
    checked = recheck_bundle(bundle)
    if checked['schema'] != SCHEMA:
        raise ValueError('STRICT_OFFLINE_PROFILE_REQUIRED')
    if type(revision) is not int or revision < 1:
        raise ValueError('STRICT_PROFILE_REVISION_REQUIRED')
    # Use the existing immutable profile object; do not create another profile
    # identity family or a second place that owns session configuration.
    from foundation.profile_session import AppliedProfile
    return AppliedProfile(checked['identity'], revision, canonical(checked), PURPOSE)


def apply_source_trial_profile(bundle, revision):
    checked = recheck_bundle(bundle)
    if checked['schema'] != TRIAL_SCHEMA:
        raise ValueError('STRICT_SOURCE_TRIAL_PROFILE_REQUIRED')
    if type(revision) is not int or revision < 1:
        raise ValueError('STRICT_PROFILE_REVISION_REQUIRED')
    from foundation.profile_session import AppliedProfile
    return AppliedProfile(checked['identity'], revision, canonical(checked), TRIAL_PURPOSE)


def core_profile_from_bundle(bundle):
    checked = recheck_bundle(bundle)
    candidate = checked['candidate']
    if candidate['template'] == SHADOW:
        from strict_static import prepare_shadow_core_profile
        return prepare_shadow_core_profile(candidate)
    from demonology.profile import Profile
    return Profile.from_dict(candidate['talent_projection'])
