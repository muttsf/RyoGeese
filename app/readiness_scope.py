"""Fixed product scope for current displays and existing class-model checks.

SPDX-License-Identifier: GPL-3.0-only
This policy removes only the absent general API-readiness gate for nine actions.
It never supplies a raw True or removes any cooldown, resource, talent, form,
APL GCD, rift, in-flight, absorb or other existing class-model condition.
"""
from types import MappingProxyType

POLICY_VERSION = 'display-model-checks-r1'
SOURCE_REQUIRED = 'SOURCE_REQUIRED'
VISIBLE_CLASS_CHECKS = 'VISIBLE_CLASS_CHECKS'
_SCHEMA = 'readiness_scope/1'
_SHADOW = 'priest.shadow.voidweaver.single'
_DEMONOLOGY = 'warlock.demonology.diabolist.single'
_ACTIONS = MappingProxyType({
    _SHADOW: (
        ('power_infusion', SOURCE_REQUIRED),
        ('voidform', SOURCE_REQUIRED),
        ('shadow_word_death', VISIBLE_CLASS_CHECKS),
        ('tentacle_slam', VISIBLE_CLASS_CHECKS),
        ('vampiric_touch', VISIBLE_CLASS_CHECKS),
        ('shadow_word_madness', SOURCE_REQUIRED),
        ('void_torrent', VISIBLE_CLASS_CHECKS),
        ('shadow_word_pain', VISIBLE_CLASS_CHECKS),
        ('void_volley', VISIBLE_CLASS_CHECKS),
        ('void_blast', VISIBLE_CLASS_CHECKS),
        ('mind_blast', VISIBLE_CLASS_CHECKS),
        ('mind_flay', VISIBLE_CLASS_CHECKS),
    ),
    _DEMONOLOGY: (
        ('power_siphon', VISIBLE_CLASS_CHECKS),
        ('hand_of_guldan', SOURCE_REQUIRED),
        ('grimoire_imp_lord', SOURCE_REQUIRED),
        ('grimoire_fel_ravager', VISIBLE_CLASS_CHECKS),
        ('summon_doomguard', VISIBLE_CLASS_CHECKS),
        ('call_dreadstalkers', VISIBLE_CLASS_CHECKS),
        ('summon_demonic_tyrant', SOURCE_REQUIRED),
        ('implosion', VISIBLE_CLASS_CHECKS),
        ('ruination', VISIBLE_CLASS_CHECKS),
        ('infernal_bolt', VISIBLE_CLASS_CHECKS),
        ('demonbolt', VISIBLE_CLASS_CHECKS),
        ('shadow_bolt', VISIBLE_CLASS_CHECKS),
    ),
})
_UNSUPPORTED = (
    'non_source_mana_affordability',
    'non_source_positive_or_unverified_shard_cost_profiles',
    'range_and_line_of_sight',
    'player_control_and_movement',
    'server_cast_acceptance_and_current_gcd_occupancy',
)


def validate_policy_version(value):
    if value is None:
        return None
    if type(value) is not str or value != POLICY_VERSION:
        raise ValueError('READINESS_POLICY_VERSION_REQUIRED')
    return value


def _actions(template):
    if type(template) is not str or template not in _ACTIONS:
        raise ValueError('READINESS_SCOPE_TEMPLATE_REQUIRED')
    return _ACTIONS[template]


def make_scope(template):
    return dict(schema=_SCHEMA, version=POLICY_VERSION, template=template,
                actions=dict(_actions(template)), unsupported=list(_UNSUPPORTED))


def check_scope(value, template):
    expected = make_scope(template)
    if (type(value) is not dict or set(value) != set(expected) or
            any(type(value[name]) is not str for name in ('schema', 'version', 'template')) or
            type(value['actions']) is not dict or
            any(type(key) is not str or type(item) is not str
                for key, item in value['actions'].items()) or
            type(value['unsupported']) is not list or
            any(type(item) is not str for item in value['unsupported']) or
            value != expected):
        raise ValueError('READINESS_SCOPE_RECHECK_FAILED')
    return expected


def source_gate_terms(template, skill, observed, policy_version=None):
    actions = dict(_actions(template))
    if type(skill) is not str or skill not in actions:
        raise ValueError('READINESS_SCOPE_ACTION_REQUIRED')
    if observed is not None and type(observed) is not bool:
        raise ValueError('READINESS_OBSERVATION_BOOLEAN_REQUIRED')
    policy = validate_policy_version(policy_version)
    if policy is not None and actions[skill] == VISIBLE_CLASS_CHECKS and observed is None:
        return ()
    return (observed,)


def validate_candidate_scope(candidate):
    """Require a rechecked Demo profile's learned non-source costs to be zero.

    The caller first rechecks the complete candidate against its source. This
    narrow product admission does not estimate affordability or alter talents.
    Source actions retain their independent current resource-observation gate.
    """
    if type(candidate) is not dict:
        raise ValueError('READINESS_SCOPE_CANDIDATE_REQUIRED')
    actions = _actions(candidate.get('template'))
    if candidate['template'] == _SHADOW:
        return
    projection = candidate.get('talent_projection')
    parameters = candidate.get('mechanism_parameters')
    learned = projection.get('learned') if type(projection) is dict else None
    rows = parameters.get('actions') if type(parameters) is dict else None
    for skill, scope in actions:
        if scope == SOURCE_REQUIRED:
            continue
        selected = learned.get(skill) if type(learned) is dict else None
        if selected is False:
            continue
        row = rows.get(skill) if type(rows) is dict else None
        cost = row.get('static_shard_cost') if type(row) is dict else None
        if selected is not True or type(cost) is not int or cost != 0:
            raise ValueError('READINESS_SCOPE_NON_SOURCE_SHARD_COST_UNSUPPORTED:' + skill)
