"""Stateless sustained-single-target rules for Shadow Voidweaver.

SPDX-License-Identifier: GPL-3.0-only
Pinned d91a570 priest_shadow.simc; declared product omissions remain explicit.
No history, timestamps, inferred haste, timer midpoints, flight estimates or IO.
"""
from dataclasses import dataclass, field
import math
from decimal import Decimal, DecimalException, localcontext, ROUND_FLOOR, ROUND_CEILING
from types import MappingProxyType
from typing import Mapping, Optional, Tuple, Union
from foundation.demonology_contract import Interval, compare
from readiness_scope import source_gate_terms, validate_policy_version
from rotation_policy import (validate_policy_version as validate_rotation_policy_version,
                             validate_shadow_talents)

SIMC = 'd91a57073f82f023076e6e3737389bb86193a0f9'
REVISION = 'shadow-voidweaver-strict-st-r3-parameters-unwired'
RESOURCE_REVISION = 'shadow-binary64-resource-r1-offline'
SKILLS = frozenset(('power_infusion', 'voidform', 'shadow_word_death',
                   'tentacle_slam', 'vampiric_touch', 'shadow_word_madness',
                   'void_torrent', 'shadow_word_pain', 'void_volley',
                   'void_blast', 'mind_blast', 'mind_flay'))
CD_FIELDS = {'power_infusion': 'power_infusion', 'voidform': 'voidform',
             'shadow_word_death': 'death', 'void_torrent': 'torrent',
             'void_blast': 'blast', 'mind_blast': 'blast'}
TALENTS = frozenset(('invoked_nightmare', 'misery', 'ancient_madness',
                    'improved_voidform', 'devour_matter', 'distorted_reality',
                    'mind_devourer', 'thought_harvester', 'void_apparitions',
                    'maddening_tentacles', 'deathspeaker', 'voidform', 'void_blast',
                    'crushing_void', 'resonant_energy', 'inescapable_torment', 'idol_of_yshaarj'))


def all_of(*values):
    if any(x is False for x in values):
        return False
    return True if all(x is True for x in values) else None


def any_of(*values):
    if any(x is True for x in values):
        return True
    return False if all(x is False for x in values) else None


def negate(value):
    return not value if type(value) is bool else None


def scaled(value, factor):
    if value is None:
        return None
    try:
        with localcontext() as context:
            context.prec = 80
            context.rounding = ROUND_FLOOR
            lower = value.lower * factor
            context.rounding = ROUND_CEILING
            upper = value.upper * factor
        return Interval(lower, upper, value.lower_open, value.upper_open)
    except DecimalException:
        return None


@dataclass(frozen=True)
class Aura:
    present: Optional[bool] = None
    remaining: Optional[Interval] = None

    def __post_init__(self):
        if self.present is not None and type(self.present) is not bool:
            raise ValueError('INVALID_AURA_PRESENCE')
        if self.remaining is not None and (not isinstance(self.remaining, Interval)
                                           or self.remaining.lower < 0):
            raise ValueError('INVALID_AURA_TIME')
        if self.present is False and self.remaining is not None and self.remaining.upper != 0:
            raise ValueError('CONFLICTING_ABSENT_AURA_TIME')

    @property
    def time(self):
        # Confirmed absence entails remains=0; a missing read never does.
        return Interval.point('0') if self.present is False else self.remaining if self.present is True else None


def validate_static_talents(talents, *, spec_id, hero_subtree):
    """Supported static subset only; not gear, stats, race or live admission."""
    if type(spec_id) is not int or spec_id != 258 or type(hero_subtree) is not int or hero_subtree != 18:
        raise ValueError('UNSUPPORTED_SHADOW_SPECIALIZATION_OR_HERO')
    talents = dict(talents)
    if set(talents) != TALENTS:
        raise ValueError('INCOMPLETE_TALENT_FLAGS')
    for key, value in talents.items():
        if key == 'void_apparitions':
            if type(value) is not int or not 0 <= value <= 4:
                raise ValueError('INVALID_VOID_APPARITIONS_RANK')
        elif type(value) is not bool:
            raise ValueError('INVALID_TALENT_FLAG')
    # These branches are not implemented by this Voidweaver-only core.
    # Never allow a synthetic/alternate caller to bypass importer admission.
    if (not talents['voidform'] or not talents['void_blast'] or
            any(talents[key] for key in ('resonant_energy', 'inescapable_torment', 'idol_of_yshaarj'))):
        raise ValueError('UNSUPPORTED_SHADOW_TALENT_BRANCH')
    if talents['invoked_nightmare'] == talents['misery']:
        raise ValueError('DOT_CHOICE_REQUIRED')
    return talents


@dataclass(frozen=True)
class Profile:
    identity: str
    talents: Mapping
    tier_mode: str
    vt_refresh_limit: Optional[Interval]
    pain_refresh_limit: Optional[Interval]
    spec_id: int = field(kw_only=True)
    hero_subtree: int = field(kw_only=True)
    paid_madness_cost: Optional[int] = field(default=None, kw_only=True)

    def __post_init__(self):
        if type(self.identity) is not str or not self.identity or self.tier_mode not in ('none', 'two_piece', 'four_piece'):
            raise ValueError('UNVERIFIED_PROFILE_IDENTITY_OR_TIER')
        talents = validate_static_talents(self.talents, spec_id=self.spec_id, hero_subtree=self.hero_subtree)
        for value in (self.vt_refresh_limit, self.pain_refresh_limit):
            if value is not None and (not isinstance(value, Interval) or value.lower < 0):
                raise ValueError('UNVERIFIED_REFRESH_LIMIT')
        if self.paid_madness_cost is not None and (type(self.paid_madness_cost) is not int or self.paid_madness_cost < 0):
            raise ValueError('UNVERIFIED_PAID_MADNESS_COST')
        object.__setattr__(self, 'talents', MappingProxyType(talents))


@dataclass(frozen=True)
class State:
    profile_identity: str
    eligible: Mapping = field(default_factory=dict)
    own_cd: Mapping = field(default_factory=dict)
    pain: Aura = field(default_factory=Aura)
    touch: Aura = field(default_factory=Aura)
    madness: Aura = field(default_factory=Aura)
    resource: Optional[Union[int, float]] = None
    resource_max: Optional[Union[int, float]] = None
    resource_format: str = field(default='integer', kw_only=True)
    hp_percent: Optional[Interval] = None
    tentacle_charges: Optional[int] = None
    tentacle_recharge: Optional[Interval] = None
    tentacle_in_flight: Optional[bool] = None
    # Current OR of crushing_void/void_volley buffs, including set-proc supply.
    # Not a cast-count/override proxy, inferred talent flag or future charge.
    volley_supply: Optional[bool] = None
    rift_up: Optional[bool] = None
    form_up: Optional[bool] = None
    infusion_up: Optional[bool] = None
    target_absorb: Optional[bool] = None
    free_madness: Optional[bool] = None
    blast_form: Optional[str] = None
    gcd_max: Optional[Interval] = None
    issues: Tuple[str, ...] = ()
    readiness_policy: Optional[str] = field(default=None, kw_only=True)

    def __post_init__(self):
        validate_policy_version(self.readiness_policy)
        if type(self.profile_identity) is not str or not self.profile_identity:
            raise ValueError('INVALID_PROFILE_REFERENCE')
        eligible, cds = dict(self.eligible), dict(self.own_cd)
        if not set(eligible).issubset(SKILLS) or any(x is not None and type(x) is not bool for x in eligible.values()):
            raise ValueError('INVALID_ELIGIBILITY')
        if not set(cds).issubset(CD_FIELDS.values()):
            raise ValueError('INVALID_COOLDOWN_KEY')
        for value in (*cds.values(), self.tentacle_recharge, self.gcd_max, self.hp_percent):
            if value is not None and (not isinstance(value, Interval) or value.lower < 0):
                raise ValueError('INVALID_TIME_OR_HEALTH_INTERVAL')
        if self.gcd_max is not None and self.gcd_max.lower <= 0:
            raise ValueError('INVALID_GCD')
        if self.hp_percent is not None and self.hp_percent.upper > 100:
            raise ValueError('INVALID_HEALTH')
        if self.resource_format not in ('integer', 'binary64'):
            raise ValueError('INVALID_RESOURCE_FORMAT')
        for name in ('resource', 'resource_max'):
            value = getattr(self, name)
            if value is None:
                continue
            if self.resource_format == 'integer':
                if type(value) is not int or value < 0:
                    raise ValueError('INVALID_COUNT')
            else:
                # Only observed finite binary64 values, never a rounded UI proxy.
                # Integer inputs must be exactly representable on conversion.
                if (type(value) not in (int, float) or value < 0 or
                        (type(value) is int and value > 2 ** 53) or not math.isfinite(value)):
                    raise ValueError('INVALID_BINARY64_RESOURCE')
                object.__setattr__(self, name, float(value))
        for name in ('tentacle_charges',):
            value = getattr(self, name)
            if value is not None and (type(value) is not int or value < 0):
                raise ValueError('INVALID_COUNT')
        if self.tentacle_charges is not None and self.tentacle_charges > 2:
            raise ValueError('INVALID_CHARGE_COUNT')
        if self.resource is not None and self.resource_max is not None and self.resource > self.resource_max:
            raise ValueError('RESOURCE_CONFLICT')
        if self.resource_max == 0:
            raise ValueError('INVALID_RESOURCE_MAXIMUM')
        for name in ('tentacle_in_flight', 'volley_supply', 'rift_up', 'form_up', 'infusion_up', 'target_absorb', 'free_madness'):
            value = getattr(self, name)
            if value is not None and type(value) is not bool:
                raise ValueError('INVALID_CURRENT_TRUTH')
        if self.blast_form not in (None, 'mind_blast', 'void_blast'):
            raise ValueError('INVALID_CURRENT_BLAST_FORM')
        if (any(not isinstance(x, Aura) for x in (self.pain, self.touch, self.madness))
                or type(self.issues) is not tuple or any(type(x) is not str for x in self.issues)):
            raise ValueError('INVALID_IMMUTABLE_INPUT')
        object.__setattr__(self, 'eligible', MappingProxyType(eligible))
        object.__setattr__(self, 'own_cd', MappingProxyType(cds))


@dataclass(frozen=True)
class Step:
    rule: str
    skill: str
    condition: Optional[bool]
    eligible: Optional[bool]
    result: Optional[bool]


@dataclass(frozen=True)
class Decision:
    status: str
    skill: Optional[str]
    reason: str
    trace: Tuple[Step, ...]

    @property
    def update_recommendation(self):
        return self.status == 'RECOMMEND'


def recommend(profile, state, infusion_mode='auto', form_mode='auto', *,
              rotation_policy_version=None, skip_execute_without_hp=False):
    if not isinstance(profile, Profile) or not isinstance(state, State) or infusion_mode not in ('auto', 'hold') or form_mode not in ('auto', 'hold'):
        raise ValueError('INVALID_SHADOW_CALL')
    rotation_policy_version = validate_rotation_policy_version(rotation_policy_version)
    validate_shadow_talents(profile.talents, rotation_policy_version)
    common = rotation_policy_version is not None
    if profile.identity != state.profile_identity or state.issues:
        return Decision('UNKNOWN', None, 'PROFILE_OR_CURRENT_INPUT_UNCONFIRMED', ())
    talent = profile.talents
    cd = lambda name: state.own_cd.get(name)
    dots = all_of(state.pain.present, state.touch.present)
    refresh_v = any_of(negate(state.touch.present), compare(state.touch.time, '<=', profile.vt_refresh_limit))
    refresh_p = any_of(negate(state.pain.present), compare(state.pain.time, '<=', profile.pain_refresh_limit))
    # Common policy only: the Down display skips straight from [5,6) to
    # [4,5). For the 4.8s window accept that whole displayed second (at most
    # 0.2s early). Never round a point observation or change the input facts.
    if (common and refresh_p is None and state.pain.present is True
            and state.pain.time == Interval(Decimal(4), Decimal(5), upper_open=True)
            and profile.pain_refresh_limit in (Interval.point('4.8'),
                                               Interval.point(Decimal.from_float(4.8)))):
        refresh_p = True
    # At one charge, time to full is the observed next recharge; at two it is
    # zero. At zero, current eligibility is definitely false, so calculating
    # another full period is unnecessary for a current first recommendation.
    # No tier-based period or future charge is fabricated in this core.
    full = (Interval.point('0') if state.tentacle_charges == 2 else
            state.tentacle_recharge if state.tentacle_charges == 1 else None)
    twice_gcd = scaled(state.gcd_max, Decimal(2))
    # The supported player's gcd.max is positive; zero remaining is therefore
    # within this window even when the precise positive GCD is unavailable.
    cap_window = True if full is not None and full.upper == 0 else compare(full, '<=', twice_gcd)
    free = state.free_madness if talent['mind_devourer'] else False
    cost = profile.paid_madness_cost
    paid = None if state.resource is None or cost is None else state.resource >= cost
    affordable = any_of(paid, free)
    deficit = None if state.resource is None or state.resource_max is None else state.resource_max - state.resource
    capped = all_of(None if deficit is None else deficit <= 35,
                    any_of(compare(cd('voidform'), '>', Interval.point('25')), None if deficit is None else deficit <= 5))
    madness_condition = any_of(negate(state.madness.present), compare(state.madness.time, '<=', state.gcd_max),
                              capped, free, state.form_up,
                              all_of(state.rift_up, any_of(compare(cd('voidform'), '>=', Interval.point('75')), not talent['ancient_madness'])))
    # At one charge Dash shows the time to the next (last) charge. Promote
    # only when the entire visible interval fits within two current GCDs.
    # An unread or straddling optional timer does not block other spells.
    tentacle_condition = (any_of(refresh_v, None if state.tentacle_charges is None else cap_window is True)
                          if common else any_of(all_of(refresh_v, negate(state.tentacle_in_flight)), cap_window))
    pain_condition = all_of(talent['invoked_nightmare'], refresh_p, state.touch.present if common else
                            any_of(state.touch.present, state.tentacle_in_flight))

    def eligibility(skill):
        if common and skill == 'mind_blast':
            # Both adjacent rules choose the same configured button in this
            # fixed policy. Preserve each member's observed gate before OR;
            # neither a False member nor an unknown strict gate becomes True.
            gates = [any_of(*(all_of(*source_gate_terms(
                'priest.shadow.voidweaver.single', member, state.eligible.get(member),
                state.readiness_policy)) for member in ('mind_blast', 'void_blast')))]
        else:
            gates = list(source_gate_terms(
                'priest.shadow.voidweaver.single', skill, state.eligible.get(skill),
                state.readiness_policy))
        if skill in CD_FIELDS:
            value = cd(CD_FIELDS[skill])
            gates.append(None if value is None else True if value.upper == 0 else
                         False if value.lower > 0 or value.lower_open else None)
        if skill == 'tentacle_slam':
            gates.append(None if state.tentacle_charges is None else state.tentacle_charges > 0)
        if skill in ('mind_blast', 'void_blast') and not common:
            gates.append(None if state.blast_form is None else state.blast_form == skill)
        if skill == 'voidform':
            # sc_priest_shadow.cpp voidform_t::ready(), separate from APL order.
            gates.extend((negate(state.form_up), negate(state.volley_supply)))
        if skill == 'void_volley':
            gates.append(state.volley_supply)
        if skill == 'shadow_word_madness':
            gates.append(affordable)
        return all_of(*gates)

    # CDS entry L59 uses the declared sustained boss/no-lifetime/no-future-adds
    # product reduction: require both dots. Never reintroduce target prediction.
    rules = (
        ('cds_infusion', 'power_infusion', all_of(dots, infusion_mode == 'auto', state.form_up, negate(state.infusion_up))),
        ('cds_form', 'voidform', all_of(dots, form_mode == 'auto')),
        ('shield_death', 'shadow_word_death', all_of(talent['devour_matter'], state.target_absorb)),
        ('missing_touch_tentacle', 'tentacle_slam', negate(state.touch.present)),
        ('missing_touch_manual', 'vampiric_touch', negate(state.touch.present)),
        ('madness', 'shadow_word_madness', madness_condition),
        ('refresh_or_cap_tentacle', 'tentacle_slam', tentacle_condition),
        ('torrent_dots', 'void_torrent', dots),
        ('refresh_pain', 'shadow_word_pain', pain_condition),
        ('high_volley', 'void_volley', compare(cd('voidform'), '<=', Interval.point('0'))),
        ('void_blast', 'void_blast', True),
        ('mind_blast', 'mind_blast', all_of(negate(free), any_of(not talent['thought_harvester'], compare(cd('torrent'), '>=', twice_gcd), negate(dots)))),
        ('talented_tentacle_filler', 'tentacle_slam', talent['void_apparitions'] > 0 or talent['maddening_tentacles']),
        ('late_touch', 'vampiric_touch', refresh_v),
        ('execute_death', 'shadow_word_death', compare(Interval.point(str(20 + 15 * talent['deathspeaker'])), '>', state.hp_percent)),
        ('low_volley', 'void_volley', True),
        ('mind_flay', 'mind_flay', True),
    )
    if common:
        # The ordinary execute rule stays. Static admission excludes free-proc
        # and Harvester talents, so the adjacent blasts both have True APL
        # conditions and may select their verified shared button. This does
        # not determine the currently active spell or fill blast_form.
        rules = tuple(('blast_button_family', 'mind_blast', True) if row[0] == 'void_blast' else row
                      for row in rules if row[0] not in ('shield_death', 'mind_blast'))
    trace = []
    for rule, skill, condition in rules:
        ready = eligibility(skill)
        # In an active form, a supplied Volley can still compete in its
        # ordinary slot. A missing form CD cannot justify promoting it ahead
        # of Blast. Do not infer a CD, or bypass any unknown readiness gate.
        if (common and rule == 'high_volley' and cd('voidform') is None
                and state.form_up is True and ready is True):
            continue
        result = all_of(ready, condition)
        trace.append(Step(rule, skill, condition, ready, result))
        # Touch displays whole seconds rounded down. [6,7) straddles the
        # 6.3 s refresh point. Defer this optional refresh to a confirmed
        # window, without blanking the rotation or suppressing a cap dump.
        if (common and rule in ('refresh_or_cap_tentacle', 'late_touch')
                and ready is True and condition is None and state.touch.present is True
                and state.touch.time == Interval(Decimal(6), Decimal(7), upper_open=True)
                and profile.vt_refresh_limit in (Interval.point('6.3'),
                                                  Interval.point(Decimal.from_float(6.3)))):
            continue
        # Keep HP unknown in the trace. A confirmed filler can still be
        # recommended when only the execute threshold could not be read.
        # A missing optional timing read should not stall an otherwise visible
        # rotation. Advance only when all ordinary Madness triggers are false.
        if (common and rule == 'madness' and condition is None and
                any_of(negate(state.madness.present), capped, free, state.form_up) is False):
            continue
        if result is None and common and skip_execute_without_hp and rule == 'execute_death' and state.hp_percent is None:
            continue
        if result is None:
            return Decision('UNKNOWN', None, 'UNCONFIRMED:' + rule, tuple(trace))
        if result:
            return Decision('RECOMMEND', skill, rule, tuple(trace))
    return Decision('WAIT', None, 'NO_CONFIRMED_ELIGIBLE_ACTION', tuple(trace))
