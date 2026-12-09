"""Stateless, explicitly OFFLINE current-frame bridge for both strict cores.

SPDX-License-Identifier: GPL-3.0-only
No native reader is registered. Fixtures cannot be relabeled as live evidence.
All required facts have explicit known/unknown status; no historical fills.
"""
from decimal import Decimal, InvalidOperation
from foundation.demonology_contract import Interval
from demonology.providers import FrameRef
import shadow_priest_core as shadow
from demonology import model as demo
from demonology.fields import CD_L5

SCHEMA = 'strict_current_snapshot/1'
FIELD_SCHEMA = 'strict-current-facts/1'
CURRENT_SOURCE = 'WGC_SOURCE_TRIAL'
SHADOW = 'priest.shadow.voidweaver.single'
SHADOW_RESOURCE_SCHEMA = 'strict_shadow_resource_snapshot/2'
SHADOW_RESOURCE_LAYOUT = 'SHADOW-STRICT-EXACT-RESOURCE-V2'
LAYOUTS = {SHADOW: 'SHADOW-STRICT-FACTS-V1', demo.TEMPLATE: 'DEMO-L5-BUFFS'}
COMMON = {'resource.current', 'resource.maximum', 'gcd_max'}
SHADOW_FIELDS = (COMMON | {'target.hp_percent', 'tentacle.charges', 'tentacle.recharge',
    'tentacle.in_flight', 'crushing_void.present', 'void_volley.present', 'rift_up',
    'form_up', 'infusion_up', 'target_absorb', 'free_madness', 'blast_form'} |
    {f'{a}.{v}' for a in ('pain', 'touch', 'madness') for v in ('present', 'remaining')} |
    {'own_cd.' + v for v in shadow.CD_FIELDS.values()} |
    {'eligible.' + s for s in shadow.SKILLS})
DEMO_FIELDS = (COMMON | {'core.stacks', 'imps.count', 'argus.present',
    'infernal_bolt.present', 'ruination.present'} |
    {'own_cd.' + s for s in CD_L5.values()} | {'eligible.' + s for s in demo.SKILLS})
FIELDS = {SHADOW: frozenset(SHADOW_FIELDS), demo.TEMPLATE: frozenset(DEMO_FIELDS)}


def _frame(value):
    if isinstance(value, FrameRef):
        return value
    if type(value) is not dict or set(value) != {'session', 'revision', 'generation', 'ordinal'}:
        raise ValueError('STRICT_FRAME_REFERENCE_REQUIRED')
    return FrameRef(**value)


def map_strict_snapshot(observation, candidate, frame_ref, *, readiness_policy=None,
                        source_kind='OFFLINE_FIXTURE'):
    """A verified static record and one exact work reference, never a cache."""
    return _map_snapshot(observation, candidate, frame_ref,
                         shadow_resource_v2=False, readiness_policy=readiness_policy,
                         source_kind=source_kind)


def map_shadow_resource_snapshot(observation, candidate, frame_ref, *, readiness_policy=None):
    """Explicit offline binary64 entry; existing startup/evaluator stays on /1."""
    return _map_snapshot(observation, candidate, frame_ref,
                         shadow_resource_v2=True, readiness_policy=readiness_policy)


def _map_snapshot(observation, candidate, frame_ref, *, shadow_resource_v2, readiness_policy=None,
                  source_kind='OFFLINE_FIXTURE'):
    from strict_static import recheck_record
    checked = recheck_record(candidate)
    if type(source_kind) is not str or source_kind not in ('OFFLINE_FIXTURE', CURRENT_SOURCE):
        raise ValueError('STRICT_INPUT_SOURCE_CONTRACT_REQUIRED')
    if shadow_resource_v2 and source_kind != 'OFFLINE_FIXTURE':
        raise ValueError('CURRENT_SOURCE_INTEGER_CONTRACT_REQUIRED')
    template = checked['template']
    if shadow_resource_v2 and template != SHADOW:
        raise ValueError('SHADOW_RESOURCE_V2_TEMPLATE_REQUIRED')
    expected_schema = SHADOW_RESOURCE_SCHEMA if shadow_resource_v2 else SCHEMA
    expected_layout = SHADOW_RESOURCE_LAYOUT if shadow_resource_v2 else LAYOUTS[template]
    if (type(observation) is not dict or set(observation) !=
            {'schema', 'source', 'template', 'layout', 'profile_identity', 'frame', 'facts'} or
            observation['schema'] != expected_schema or observation['source'] != source_kind or
            observation['template'] != template or observation['layout'] != expected_layout or
            observation['profile_identity'] != checked['identity']):
        raise ValueError('STRICT_SNAPSHOT_IDENTITY_OR_SCOPE_MISMATCH')
    if _frame(observation['frame']) != _frame(frame_ref):
        raise ValueError('STRICT_SNAPSHOT_FRAME_MISMATCH')
    facts = observation['facts']
    if type(facts) is not dict or set(facts) != FIELDS[template]:
        raise ValueError('INCOMPLETE_OR_FOREIGN_STRICT_FACTS')
    for row in facts.values():
        if (type(row) is not dict or set(row) != {'status', 'value', 'reason'} or
                row['status'] not in ('known', 'unknown') or
                type(row['reason']) is not str or not 1 <= len(row['reason']) <= 240 or
                (row['value'] is None) != (row['status'] == 'unknown')):
            raise ValueError('INVALID_STRICT_FACT_STATUS')

    def value(name):
        return facts[name]['value']

    def boolean(name):
        v = value(name)
        if v is not None and type(v) is not bool:
            raise ValueError('INVALID_STRICT_BOOLEAN:' + name)
        return v

    def integer(name):
        v = value(name)
        if v is not None and (type(v) is not int or v < 0):
            raise ValueError('INVALID_STRICT_INTEGER:' + name)
        return v

    def interval(name):
        v = value(name)
        if v is None:
            return None
        if (type(v) is not dict or set(v) != {'lower', 'upper', 'lower_open', 'upper_open'} or
                any(type(v[k]) is not str or len(v[k]) > 80 for k in ('lower', 'upper')) or
                any(type(v[k]) is not bool for k in ('lower_open', 'upper_open'))):
            raise ValueError('INVALID_STRICT_INTERVAL:' + name)
        try:
            lower, upper = Decimal(v['lower']), Decimal(v['upper'])
            if not lower.is_finite() or not upper.is_finite() or lower < 0:
                raise ValueError('INVALID_STRICT_INTERVAL_RANGE:' + name)
            return Interval(lower, upper, v['lower_open'], v['upper_open'])
        except InvalidOperation as error:
            raise ValueError('INVALID_STRICT_DECIMAL:' + name) from error

    eligible = {s: boolean('eligible.' + s) for s in
                (shadow.SKILLS if template == SHADOW else demo.SKILLS)}
    if template == SHADOW:
        return shadow.State(
            profile_identity=checked['identity'], eligible=eligible,
            readiness_policy=readiness_policy,
            own_cd={k: interval('own_cd.' + k) for k in set(shadow.CD_FIELDS.values())},
            **{a: shadow.Aura(boolean(a + '.present'), interval(a + '.remaining'))
               for a in ('pain', 'touch', 'madness')},
            resource=(value('resource.current') if shadow_resource_v2 else integer('resource.current')),
            resource_max=(value('resource.maximum') if shadow_resource_v2 else integer('resource.maximum')),
            resource_format='binary64' if shadow_resource_v2 else 'integer',
            hp_percent=interval('target.hp_percent'), tentacle_charges=integer('tentacle.charges'),
            tentacle_recharge=interval('tentacle.recharge'),
            tentacle_in_flight=boolean('tentacle.in_flight'),
            volley_supply=shadow.any_of(boolean('crushing_void.present'), boolean('void_volley.present')),
            **{k: boolean(k) for k in ('rift_up', 'form_up', 'infusion_up', 'target_absorb', 'free_madness')},
            blast_form=value('blast_form'), gcd_max=interval('gcd_max'))
    from demonology.profile import Profile
    profile = Profile.from_dict(checked['talent_projection'])
    return demo.State(learned=profile.learned, ready=eligible,
        readiness_policy=readiness_policy,
        own_cd={s: interval('own_cd.' + s) for s in CD_L5.values()},
        shards=integer('resource.current'), shard_max=integer('resource.maximum'),
        core=integer('core.stacks'), imps=integer('imps.count'), argus=boolean('argus.present'),
        reign=profile.reign, hell_back=profile.hell_back, gcd_max=interval('gcd_max'),
        supply_source='native_buffs_l5', infernal_bolt_buff=boolean('infernal_bolt.present'),
        ruination_buff=boolean('ruination.present'))
