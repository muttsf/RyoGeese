"""Whitelist-only reader configuration identity, not visual fact authentication.

SPDX-License-Identifier: GPL-3.0-only
Legacy live admission remains calibrated and asset-pinned. The separate fixed
desktop trial selects only its declared source assets; it makes no CAL claim.
"""
import hashlib
import re
from types import MappingProxyType

SCHEMA = 'reader-profile-binding/1'
SHADOW = 'SHADOW-25-LEGACY'
SHADOW_SUPPLIES = 'SHADOW-L17-BUFFS'
DEMONOLOGY = 'DEMO-L5-BUFFS'
SHADOW_SOURCES = 'SHADOW-L18-SOURCES'
DEMONOLOGY_SOURCES = 'DEMO-L6-SOURCES'
SOURCE_CONTEXT_VERSION = 'numeric-or-nt-r1'
SOURCE_CONTEXT_RULE_SCOPED = 'rule-scoped-target-r1'
SOURCE_CONTEXT_RULE_SCOPED_ZERO = 'rule-scoped-target-r2'
SOURCE_CONTEXT_PLAYER_FACTS = 'rule-scoped-target-r3'
SOURCE_CONTEXT_SHADOW_ZERO = 'rule-scoped-target-r4'
PLAYER_FACTS_VERSIONS = frozenset((SOURCE_CONTEXT_PLAYER_FACTS, SOURCE_CONTEXT_SHADOW_ZERO))
RULE_SCOPED_CONTEXT_VERSIONS = PLAYER_FACTS_VERSIONS | {SOURCE_CONTEXT_RULE_SCOPED, SOURCE_CONTEXT_RULE_SCOPED_ZERO}
SOURCE_TRIAL_VERSION = 'source-desktop-r1'
SOURCE_TRIAL_PRESET = 'r60-source-geometry-r1'
SOURCE_TRIAL_GEOMETRY_R2 = 'r64-source-geometry-r2'
_SOURCE_TRIAL_PRESETS = frozenset((SOURCE_TRIAL_PRESET, SOURCE_TRIAL_GEOMETRY_R2))
# Raw current-action observations. These do not establish visual admission or
# complete eligibility; U/P remains attached to the observed current ID.
SOURCE_FIELDS = tuple('S' + str(row) + '.' + name for row in range(1, 4)
                      for name in ('current_id', 'k_current', 'usable', 'no_power'))
ACTION_BASE_IDS = MappingProxyType({
    SHADOW_SOURCES: (10060, 228260, 335467),
    DEMONOLOGY_SOURCES: (1276452, 105174, 265187),
})
LEGACY_ASSETS_SHA256 = '3ad3be357c462479eea8c215ea05291c7b49a81797885a6ef31dfe1c69f6d5c8'
_KEYS = frozenset(('schema', 'profileId', 'templateId', 'layoutId',
                   'assetsSha256', 'configurationSha256'))
_SHADOW_FIELDS = (
    'A1.display', 'A2.charges', 'A2.recharge_display', 'A3.display', 'A4.display',
    'A5.display', 'A6.display', 'A7.uses', 'A7.ready', 'B1.presence', 'B1.seconds',
    'B2.presence', 'B2.seconds', 'B3.presence', 'B3.seconds', 'C1.hp_percent',
    'C1.target_context', 'C2.current', 'C2.maximum', 'D1.presence', 'D1.seconds',
    'D2.presence', 'D2.seconds', 'D3.presence', 'D3.seconds',
)
_DEMO_FIELDS = tuple('A' + str(i) + '.own_cd' for i in range(1, 8)) + (
    'C1.hp_percent', 'C1.target_context', 'C2.current', 'C2.maximum',
    'D1.presence', 'D1.stacks', 'D2.presence', 'D3.presence', 'D3.count',
    'D4.presence', 'D5.presence',
)
_PROFILES = MappingProxyType({
    SHADOW: ('priest.shadow.voidweaver.single', 'L15', _SHADOW_FIELDS),
    SHADOW_SUPPLIES: ('priest.shadow.voidweaver.single', SHADOW_SUPPLIES,
                      _SHADOW_FIELDS + ('D4.presence', 'D4.seconds', 'D5.presence', 'D5.seconds')),
    DEMONOLOGY: ('warlock.demonology.diabolist.single', 'DEMO-L5-BUFFS', _DEMO_FIELDS),
    SHADOW_SOURCES: ('priest.shadow.voidweaver.single', SHADOW_SOURCES,
                    _SHADOW_FIELDS + ('D4.presence', 'D4.seconds', 'D5.presence', 'D5.seconds') + SOURCE_FIELDS),
    DEMONOLOGY_SOURCES: ('warlock.demonology.diabolist.single', DEMONOLOGY_SOURCES,
                        _DEMO_FIELDS + SOURCE_FIELDS),
})
_SOURCE_CONTEXT_PROFILES = MappingProxyType({
    _PROFILES[SHADOW_SOURCES][0]: SHADOW_SOURCES,
    _PROFILES[DEMONOLOGY_SOURCES][0]: DEMONOLOGY_SOURCES,
})
_SOURCE_TRIAL_ASSETS = MappingProxyType({
    SHADOW_SOURCES: 'f8320778816cd7f91b615285470649f62976ece26029563c5c5a3fbc4d6c57f4',
    DEMONOLOGY_SOURCES: 'f37e8fb1d357afc8ef881dcaf5e3fb85df1d8f67138ab823a22d4970d276ecf0',
})


def validate_source_context_version(value):
    if value is None:
        return None
    if type(value) is not str or value not in (SOURCE_CONTEXT_VERSION, *RULE_SCOPED_CONTEXT_VERSIONS):
        raise ValueError('SOURCE_CONTEXT_VERSION_REQUIRED')
    return value


def make_source_context(template, *, version=SOURCE_CONTEXT_VERSION):
    if type(template) is not str or template not in _SOURCE_CONTEXT_PROFILES:
        raise ValueError('SOURCE_CONTEXT_TEMPLATE_REQUIRED')
    if validate_source_context_version(version) is None:
        raise ValueError('SOURCE_CONTEXT_VERSION_REQUIRED')
    value = dict(schema='reader-source-context/1', version=version,
                template=template, profileId=_SOURCE_CONTEXT_PROFILES[template],
                field='C1.target_context', minimumConfidence=0.85,
                positive='CANONICAL_NUMERIC_UNKNOWN_CONTEXT_ONLY',
                no_target='EXACT_NATIVE_NT_NEGATIVE_ONLY')
    if version in RULE_SCOPED_CONTEXT_VERSIONS:
        value['unconfirmed'] = 'CURRENT_PLAYER_FACTS_WITH_TARGET_UNCONFIRMED'
    if version == SOURCE_CONTEXT_RULE_SCOPED_ZERO:
        value['zero_hp'] = 'DEMONOLOGY_OBSERVED_ZERO_WITH_TARGET_UNCONFIRMED'
    if version == SOURCE_CONTEXT_SHADOW_ZERO and value['profileId'] == SHADOW_SOURCES:
        value['zero_hp'] = 'SHADOW_VISIBLE_ZERO_WITH_TARGET_UNCONFIRMED'
    if version in PLAYER_FACTS_VERSIONS and value['profileId'] == DEMONOLOGY_SOURCES:
        value['positive'] = 'NOT_REQUIRED_FOR_DEMONOLOGY_PLAYER_FACTS'
        value['hp_dependency'] = 'DIAGNOSTIC_ONLY'
    return value


def check_source_context(value, template):
    expected = make_source_context(template, version=value.get('version') if type(value) is dict else None)
    if (type(value) is not dict or set(value) != set(expected) or
            any(type(key) is not str for key in value) or
            any(type(value[key]) is not type(item) for key, item in expected.items()) or
            value != expected):
        raise ValueError('SOURCE_CONTEXT_RECHECK_FAILED')
    return expected


def source_context_policy_from_metadata(metadata):
    if type(metadata) is not dict:
        raise ValueError('SOURCE_TRIAL_PACKAGE_METADATA_REQUIRED')
    version = metadata.get('sourceContextPolicy', SOURCE_CONTEXT_VERSION)
    if validate_source_context_version(version) is None:
        raise ValueError('SOURCE_CONTEXT_VERSION_REQUIRED')
    if ('sourceContextPolicy' in metadata and
            metadata.get('sourceTrialVersion') != SOURCE_TRIAL_VERSION):
        raise ValueError('SOURCE_CONTEXT_POLICY_REQUIRES_SOURCE_TRIAL')
    return version


def validate_source_trial_preset(value):
    if type(value) is not str or value not in _SOURCE_TRIAL_PRESETS:
        raise ValueError('SOURCE_TRIAL_PRESET_REQUIRED')
    return value


def source_trial_preset_from_metadata(metadata):
    """Select a fixed package preset; no incoming frame can choose geometry."""
    if type(metadata) is not dict:
        raise ValueError('SOURCE_TRIAL_PACKAGE_METADATA_REQUIRED')
    if 'sourceTrialPreset' not in metadata:
        return SOURCE_TRIAL_PRESET
    if metadata.get('sourceTrialVersion') != SOURCE_TRIAL_VERSION:
        raise ValueError('SOURCE_TRIAL_PRESET_REQUIRES_SOURCE_TRIAL')
    return validate_source_trial_preset(metadata['sourceTrialPreset'])


def make_source_trial(template, *, preset=SOURCE_TRIAL_PRESET):
    if type(template) is not str or template not in _SOURCE_CONTEXT_PROFILES:
        raise ValueError('SOURCE_TRIAL_TEMPLATE_REQUIRED')
    preset = validate_source_trial_preset(preset)
    profile = _SOURCE_CONTEXT_PROFILES[template]
    return dict(schema='source-reader-trial/1', version=SOURCE_TRIAL_VERSION,
                binding=make_binding(profile, _SOURCE_TRIAL_ASSETS[profile]),
                preset=preset, calibrated=False)


def check_source_trial(value, template):
    preset = value.get('preset') if type(value) is dict else None
    expected = make_source_trial(template, preset=preset)
    if (type(value) is not dict or set(value) != set(expected) or
            any(type(key) is not str for key in value) or
            any(type(value[key]) is not type(item) for key, item in expected.items()) or
            any(type(key) is not str for key in value['binding']) or
            check_binding(value['binding']) != expected['binding'] or value != expected):
        raise ValueError('SOURCE_TRIAL_RECHECK_FAILED')
    return expected


def _spec(profile_id):
    if type(profile_id) is not str or profile_id not in _PROFILES:
        raise ValueError('UNKNOWN_READER_PROFILE')
    return _PROFILES[profile_id]


def field_names(profile_id):
    """Fixed names and order; never infer a profile from a row count."""
    return _spec(profile_id)[2]


def _digest(value):
    if type(value) is not str or re.fullmatch(r'[0-9a-f]{64}', value) is None:
        raise ValueError('LOWERCASE_READER_SHA256_REQUIRED')
    return value


def make_binding(profile_id, assets_sha256):
    template, layout, names = _spec(profile_id)
    assets_sha256 = _digest(assets_sha256)
    payload = '\n'.join((SCHEMA, profile_id, template, layout, assets_sha256,
                         *sorted(names)))
    return dict(schema=SCHEMA, profileId=profile_id, templateId=template, layoutId=layout,
                assetsSha256=assets_sha256,
                configurationSha256=hashlib.sha256(payload.encode('utf-8')).hexdigest())


def check_binding(binding):
    if (type(binding) is not dict or set(binding) != _KEYS or
            any(type(value) is not str for value in binding.values())):
        raise ValueError('EXACT_READER_PROFILE_BINDING_REQUIRED')
    _digest(binding['configurationSha256'])
    expected = make_binding(binding['profileId'], binding['assetsSha256'])
    if binding != expected:
        raise ValueError('READER_PROFILE_BINDING_MISMATCH')
    return expected


def require_live_profile(binding):
    checked = check_binding(binding)
    if checked['profileId'] != SHADOW:
        raise ValueError('READER_PROFILE_NOT_CALIBRATED:' + checked['profileId'])
    if checked['assetsSha256'] != LEGACY_ASSETS_SHA256:
        raise ValueError('READER_PROFILE_ASSETS_NOT_CALIBRATED:' + checked['profileId'])
    return checked


def require_runtime_profile(binding, source_reader_trial=None):
    if source_reader_trial is None:
        return require_live_profile(binding)
    checked = check_binding(binding)
    trial = check_source_trial(source_reader_trial, checked['templateId'])
    if checked != trial['binding']:
        raise ValueError('SOURCE_TRIAL_BINDING_MISMATCH')
    return checked


def check_packet_binding(packet, expected_binding):
    """Compare configuration metadata only; no claim about pixels or ready."""
    if type(packet) is not dict:
        raise ValueError('READER_PACKET_OBJECT_REQUIRED')
    value = packet.get('readerProfile')
    if expected_binding is None:
        if value is not None:
            raise ValueError('UNBOUND_READER_PROFILE_METADATA')
        return None
    expected = check_binding(expected_binding)
    checked = check_binding(value)
    if checked != expected:
        raise ValueError('READER_PACKET_PROFILE_MISMATCH')
    return checked
