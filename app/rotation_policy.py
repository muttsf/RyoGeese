"""Fixed, explicit regular single-target reductions of the pinned strict APL.

SPDX-License-Identifier: GPL-3.0-only
Only a checked static bundle may choose this version. It changes named rules;
it never supplies missing observations, readiness, a GCD or an action identity.
The caller rechecks a complete candidate before make_policy/check_policy.
"""
from collections.abc import Mapping
from types import MappingProxyType

POLICY_VERSION = 'common-st-buttons-r1'
SHADOW_REVISION = 'shadow-voidweaver-common-st-buttons-r1'
DEMONOLOGY_REVISION = 'demo-diabolist-common-st-buttons-r1'
_SCHEMA = 'rotation-policy/2'
_SHADOW = 'priest.shadow.voidweaver.single'
_DEMONOLOGY = 'warlock.demonology.diabolist.single'
# These are fixed product declarations, not runtime-extensible rule lists.
_POLICIES = MappingProxyType({
    _SHADOW: (
        SHADOW_REVISION,
        ('shield_death_bonus_branch', 'madness_gcd_refresh_window',
         'madness_entropic_rift_timing_branch', 'tentacle_two_gcd_cap_window',
         'tentacle_in_flight_refresh_guard', 'pain_in_flight_refresh_compensation',
         'separate_blast_spell_recommendation_identity'),
        ('mind_devourer', 'thought_harvester'),
    ),
    _DEMONOLOGY: (
        DEMONOLOGY_REVISION,
        ('dogs_reign_window_gcd_offsets',),
        (),
    ),
})


def validate_policy_version(value):
    if value is None:
        return None
    if type(value) is not str or value != POLICY_VERSION:
        raise ValueError('ROTATION_POLICY_VERSION_REQUIRED')
    return value


def validate_shadow_talents(talents, version):
    """Do not silently treat an undisplayed free proc/GCD talent as inactive."""
    version = validate_policy_version(version)
    if version is None:
        return
    if not isinstance(talents, Mapping):
        raise ValueError('ROTATION_POLICY_TALENT_FLAGS_REQUIRED')
    for name in _POLICIES[_SHADOW][2]:
        selected = talents.get(name)
        if type(selected) is not bool:
            raise ValueError('ROTATION_POLICY_TALENT_FLAGS_REQUIRED:' + name)
        if selected:
            raise ValueError('ROTATION_POLICY_TALENT_UNSUPPORTED:' + name)


def make_policy(candidate, version=POLICY_VERSION):
    if validate_policy_version(version) is None:
        raise ValueError('ROTATION_POLICY_VERSION_REQUIRED')
    if type(candidate) is not dict:
        raise ValueError('ROTATION_POLICY_CANDIDATE_REQUIRED')
    template = candidate.get('template')
    if type(template) is not str or template not in _POLICIES:
        raise ValueError('ROTATION_POLICY_TEMPLATE_REQUIRED')
    if template == _SHADOW:
        validate_shadow_talents(candidate.get('talent_projection'), version)
    revision, omissions, unsupported = _POLICIES[template]
    return dict(schema=_SCHEMA, version=version, template=template,
                rotation_revision=revision, omissions=list(omissions),
                unsupported=list(unsupported),
                action_families={'mind_blast': ['mind_blast', 'void_blast']} if template == _SHADOW else {})


def check_policy(value, candidate):
    expected = make_policy(candidate)
    if (type(value) is not dict or set(value) != set(expected) or
            any(type(value[name]) is not str
                for name in ('schema', 'version', 'template', 'rotation_revision')) or
            any(type(value[name]) is not list or
                any(type(item) is not str for item in value[name])
                for name in ('omissions', 'unsupported')) or
            type(value['action_families']) is not dict or
            any(type(key) is not str or type(members) is not list or
                any(type(member) is not str for member in members)
                for key, members in value['action_families'].items()) or value != expected):
        raise ValueError('ROTATION_POLICY_RECHECK_FAILED')
    return expected
