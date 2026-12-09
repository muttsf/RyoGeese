"""Fixed-profile static action metadata, never current readiness or timing.

Only the existing admitted 73-node Diabolist profile and verified MID2
gear modes are supported. Raw DBC data, passive talent adjustments and dynamic
observations are kept separate. No power row in this sealed complete source
means source-defined zero; an empty/nil client query never means zero here.
"""
import hashlib
import json
from pathlib import Path

from .model import SIMC, SKILLS, TEMPLATE
from .profile import Profile


CATALOG_SHA256 = '3cd7067d09e9f5d8fd7201d9b3b1ca9efab4eca780d961def62bef2a39287d14'
STATUS = 'SOURCE_VERIFIED_STATIC_SUBSET_CANDIDATE'


def _catalog():
    raw = Path(__file__).with_name('parameter_sources.json').read_bytes()
    if hashlib.sha256(raw).hexdigest() != CATALOG_SHA256:
        raise ValueError('DEMONOLOGY_PARAMETER_SOURCE_HASH_MISMATCH')
    data = json.loads(raw)
    if (data['schema'] != 'demonology-parameter-source-catalog/1'
            or data['source_commit'] != SIMC
            or set(data['base_actions']) != set(SKILLS)):
        raise ValueError('DEMONOLOGY_PARAMETER_SOURCE_SCOPE_MISMATCH')
    return data


def derive_demonology_parameters(*, profile, set_mode, fixed_source, set_effects=()):
    """Return the bounded static table; do not compute ready or live values.

    ``profile`` is the existing validated Profile or its serialized dictionary.
    It is reconstructed to reject mismatched ranks, learned flags and variants.
    No default set mode is accepted. Mana quantities, dynamic cast/GCD values,
    cooldowns and normal/enhanced form are deliberately not inferred.
    """
    if type(fixed_source) is not str or fixed_source != SIMC:
        raise ValueError('UNVERIFIED_DEMONOLOGY_PARAMETER_SOURCE')
    # MID2 passive damage/procs do not change the Diabolist APL or its
    # static shard costs. Never turn a simulated proc into a player action.
    modes = {'none': (), 'two_piece': (1296573,), 'four_piece': (1296573, 1296574)}
    if type(set_mode) is not str or set_mode not in modes or set_effects != modes[set_mode]:
        raise ValueError('UNSUPPORTED_DEMONOLOGY_PARAMETER_SET_MODE')
    if isinstance(profile, Profile):
        profile = profile.as_dict()
    if type(profile) is not dict:
        raise ValueError('VERIFIED_DEMONOLOGY_PARAMETER_PROFILE_REQUIRED')
    checked = Profile.from_dict(profile)
    data = _catalog()
    selections = [list(part) for part in checked.selections]
    signature = hashlib.sha256(json.dumps(selections, separators=(',', ':')).encode()).hexdigest()
    if (len(selections) != data['profile_node_count']
            or signature != data['profile_selections_sha256']):
        raise ValueError('DEMONOLOGY_PARAMETER_PROFILE_SOURCE_CONFLICT')
    actions = {}
    for skill, source in data['base_actions'].items():
        powers = source['power_rows']
        shard_rows = [row for row in powers if row['resource'] == 7]
        mana_rows = [row for row in powers if row['resource'] == 0]
        # These are sealed complete fixed DBC rows. Dynamic client cost
        # responses cannot enter this projection or be interpreted as zero.
        if (len(shard_rows) > 1 or any(row['aura'] or row['raw_max_cost'] or row['raw_tick_cost']
                                      or row['base_percent'] != '0.000' for row in shard_rows)):
            raise ValueError('UNSUPPORTED_DEMONOLOGY_PARAMETER_POWER_ROW')
        base_shards = 0 if not shard_rows else shard_rows[0]['raw_cost'] // data['soul_shard_divisor']
        if shard_rows and shard_rows[0]['raw_cost'] % data['soul_shard_divisor']:
            raise ValueError('NONINTEGRAL_DEMONOLOGY_PARAMETER_SHARD_COST')
        resource = 'soul_shard' if shard_rows else 'mana' if mana_rows else 'none'
        override = None
        if skill == 'summon_demonic_tyrant':
            # sc_warlock_actions.cpp:3572 explicitly changes current_resource;
            # action_t::cost uses that resource's array. The raw mana row is
            # preserved below, but is not this SimC action's selected resource.
            resource = 'soul_shard'
            override = 'SOURCE_EXPLICIT_SOUL_SHARD_RESOURCE_OVERRIDE'
        learned = checked.learned[skill]
        actions[skill] = dict(spell_id=source['spell_id'], learned=learned,
            base_gcd_ms=source['base_gcd_ms'], base_cast_ms=source['base_cast_ms'],
            base_shard_cost=base_shards,
            static_shard_cost=base_shards if learned else None,
            static_cast_ms=source['base_cast_ms'] if learned else None,
            effective_resource=resource if learned else None,
            resource_override=override, raw_power_rows=powers,
            parameter_status='FIXED_PROFILE_STATIC_ONLY' if learned else 'NOT_LEARNED_IN_SUPPORTED_PROFILE',
            mana_quantity=None, current_affordability=None, current_cast_ms=None,
            current_gcd_ms=None, modifiers=[])
    for modifier in data['static_modifiers']:
        if [modifier['node'], modifier['entry'], modifier['rank']] not in selections:
            raise ValueError('DEMONOLOGY_PARAMETER_MODIFIER_RANK_CONFLICT')
        for change in modifier['changes']:
            action = actions[change['action']]
            field = 'static_shard_cost' if change['field'] == 'shard_cost' else change['field']
            if not action['learned'] or action[field] != change['before']:
                raise ValueError('DEMONOLOGY_PARAMETER_MODIFIER_SOURCE_CONFLICT')
            action[field] = change['after']
            action['modifiers'].append(dict(name=modifier['name'], spell_id=modifier['spell_id'],
                rank=modifier['rank'], effects=change['effects'], field=field,
                before=change['before'], after=change['after'], evidence_lines=modifier['evidence_lines']))
    return dict(schema='demonology-static-parameters/1', status=STATUS,
        source_commit=SIMC, template=TEMPLATE, set_mode=set_mode,
        profile_selections_sha256=signature, source_catalog_sha256=CATALOG_SHA256,
        actions=actions, dynamic_timing=data['dynamic_timing'],
        source_hashes=data['source_hashes'], native_modifier_log_sha256=data['native_modifier_log_sha256'],
        base_timing_meaning='DBC base plus listed permanent talents; no dynamic buffs or haste applied',
        cost_meaning='Source-defined static shard component; never a complete native action eligibility result',
        effective_resource_meaning='FIXED_SIMC_ACTION_CURRENT_RESOURCE_NOT_CLIENT_COST_API',
        excluded_current_modifiers=['temporary buffs', 'current item effects', 'current mana and haste'],
        remaining_inputs=['verified current usability/affordability semantics', 'current own cooldown',
                          'current supply buffs', 'current haste and action GCD context'],
        full_talent_path_legality_verified=False, native_readiness_verified=False, runtime_ready=False)
