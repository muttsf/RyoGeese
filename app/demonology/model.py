"""Pure, stateless Diabolist priority list. No IO, clock, forecasts or casts.

SPDX-License-Identifier: GPL-3.0-only
Unknown is a third truth value. A higher unknown action stops the list; a
definitely false gate still skips it, even if another gate is unknown.
"""
from dataclasses import dataclass, field
from decimal import Decimal
from types import MappingProxyType
from typing import Mapping, Optional, Tuple
from foundation.demonology_contract import (
    Interval, compare, dogs_window, hand_condition, implosion_condition,
)
from readiness_scope import source_gate_terms, validate_policy_version
from rotation_policy import validate_policy_version as validate_rotation_policy_version

TEMPLATE = "warlock.demonology.diabolist.single"
REVISION = "demo-diabolist-st-r3-buffs"
CORE_REACTION_POLICY = "OBSERVED_CURRENT_CORE_NO_DELAY_V1"
SIMC = "d91a57073f82f023076e6e3737389bb86193a0f9"
SKILLS = {
    "power_siphon": "能量虹吸", "hand_of_guldan": "古尔丹之手",
    "grimoire_imp_lord": "魔典：小鬼领主", "grimoire_fel_ravager": "魔典：邪能蹂躏者",
    "summon_doomguard": "召唤末日守卫", "call_dreadstalkers": "召唤恐惧猎犬",
    "summon_demonic_tyrant": "召唤恶魔暴君", "implosion": "内爆",
    "ruination": "陨灭", "infernal_bolt": "狱火箭",
    "demonbolt": "恶魔之箭", "shadow_bolt": "暗影箭",
}
BURST = frozenset(("grimoire_imp_lord", "grimoire_fel_ravager",
                   "summon_doomguard", "summon_demonic_tyrant"))


def conjunction(*values):
    if any(v is False for v in values):
        return False
    return True if all(v is True for v in values) else None


def at_most(value, maximum):
    return value <= maximum if type(value) is int and value >= 0 else None


@dataclass(frozen=True)
class State:
    """Only confirmed observations and explicitly verified readiness inputs.

    ready preserves observed source eligibility; a visible OK is own_cd only.
    The explicit readiness policy may use existing display/model checks for
    fixed non-source actions, without filling raw ready values or true gaps.
    The source reader supplies current readiness and an optional GCD interval.
    core is the confirmed current stack count, with no simulated reaction delay.
    """
    learned: Mapping
    own_cd: Mapping = field(default_factory=dict)
    ready: Mapping = field(default_factory=dict)
    shards: Optional[int] = None
    shard_max: Optional[int] = None
    core: Optional[int] = None
    imps: Optional[int] = None
    argus: Optional[bool] = None
    reign: Optional[bool] = None
    hell_back: Optional[bool] = None
    shadow_form: Optional[str] = None
    hand_form: Optional[str] = None
    gcd_max: Optional[Interval] = None
    issues: Tuple[str, ...] = ()
    supply_source: str = "current_form"
    infernal_bolt_buff: Optional[bool] = None
    ruination_buff: Optional[bool] = None
    readiness_policy: Optional[str] = field(default=None, kw_only=True)

    def __post_init__(self):
        validate_policy_version(self.readiness_policy)
        for name in ("learned", "own_cd", "ready"):
            value = dict(getattr(self, name))
            if not set(value).issubset(SKILLS):
                raise ValueError("FOREIGN_SKILL:" + name)
            if name != "own_cd" and any(v is not None and type(v) is not bool for v in value.values()):
                raise ValueError("INVALID_TRUTH:" + name)
            if name == "own_cd" and any(v is not None and (not isinstance(v, Interval) or v.lower < 0) for v in value.values()):
                raise ValueError("INVALID_OWN_COOLDOWN")
            object.__setattr__(self, name, MappingProxyType(value))
        for name in ("argus", "reign", "hell_back", "infernal_bolt_buff", "ruination_buff"):
            v = getattr(self, name)
            if v is not None and type(v) is not bool:
                raise ValueError("INVALID_TRUTH:" + name)
        for name, high in (("core", 4), ("imps", None), ("shards", None), ("shard_max", None)):
            v = getattr(self, name)
            if v is not None and (type(v) is not int or v < 0 or (high is not None and v > high)):
                raise ValueError("INVALID_COUNT:" + name)
        if self.shadow_form not in (None, "base", "infernal_bolt") or self.hand_form not in (None, "base", "ruination"):
            raise ValueError("INVALID_FORM")
        if self.supply_source not in ("current_form", "native_buffs_l5"):
            raise ValueError("INVALID_SUPPLY_SOURCE")
        if (self.supply_source == "native_buffs_l5" and (self.shadow_form is not None or self.hand_form is not None) or
                self.supply_source == "current_form" and (self.infernal_bolt_buff is not None or self.ruination_buff is not None)):
            raise ValueError("CONFLICTING_SUPPLY_SOURCES")
        if self.gcd_max is not None and (not isinstance(self.gcd_max, Interval) or self.gcd_max.lower <= 0):
            raise ValueError("INVALID_GCD_INTERVAL")
        if type(self.issues) is not tuple or any(type(x) is not str for x in self.issues):
            raise ValueError("IMMUTABLE_ISSUES_REQUIRED")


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
        # WAIT and UNKNOWN describe this calculation, not a request to erase UI.
        return self.status == "RECOMMEND"


def _eligibility(state, skill, mode):
    learned = state.learned.get(skill)
    if skill in BURST and mode == "hold":
        return False
    gates = [learned, *source_gate_terms(
        TEMPLATE, skill, state.ready.get(skill), state.readiness_policy)]
    if skill in ("power_siphon", "grimoire_imp_lord", "grimoire_fel_ravager",
                 "summon_doomguard", "call_dreadstalkers", "summon_demonic_tyrant") or (skill == "implosion" and state.supply_source == "native_buffs_l5"):
        cd = state.own_cd.get(skill)
        # An interval wholly above zero can skip even with missing cost data.
        if cd is None:
            gates.append(None)
        elif cd.upper == 0:
            gates.append(True)
        elif cd.lower > 0 or (cd.lower == 0 and cd.lower_open):
            gates.append(False)
        else:
            gates.append(None)
    if skill in ("shadow_bolt", "infernal_bolt"):
        if state.supply_source == "native_buffs_l5":
            buff = state.infernal_bolt_buff
            gates.append(None if buff is None else buff == (skill == "infernal_bolt"))
        else:
            gates.append(None if state.shadow_form is None else
                         state.shadow_form == ("base" if skill == "shadow_bolt" else "infernal_bolt"))
    if skill in ("hand_of_guldan", "ruination"):
        if state.supply_source == "native_buffs_l5":
            buff = state.ruination_buff
            gates.append(None if buff is None else buff == (skill == "ruination"))
        else:
            gates.append(None if state.hand_form is None else
                         state.hand_form == ("base" if skill == "hand_of_guldan" else "ruination"))
    if skill == "power_siphon":
        # Pinned combat ready(): >=1 real Wild Imp; precombat is out of scope.
        gates.append(None if state.imps is None else state.imps >= 1)
    return conjunction(*gates)


def recommend(state, mode="auto", *, rotation_policy_version=None):
    if not isinstance(state, State) or mode not in ("auto", "hold"):
        raise ValueError("INVALID_DEMONOLOGY_CALL")
    rotation_policy_version = validate_rotation_policy_version(rotation_policy_version)
    if state.issues:
        return Decision("UNKNOWN", None, state.issues[0], ())
    if state.shard_max != 5 or state.shards is None or not 0 <= state.shards <= 5:
        return Decision("UNKNOWN", None, "SHARD_INPUT_OR_SUPPORTED_MAXIMUM_UNCONFIRMED", ())
    trace = []
    tyrant_cd = state.own_cd.get("summon_demonic_tyrant")
    dogs_gcd = state.gcd_max
    if rotation_policy_version is not None and dogs_gcd is None:
        # Test the entire supported Dash haste domain, never a point estimate.
        # reader_source._apply_timing accepts rates down to -50.00%, hence
        # 750..3000 ms after display rounding and SimC's millisecond floor.
        # Far from either boundary the result is independent of current haste.
        dogs_gcd = Interval(Decimal('0.750'), Decimal('3.000'))
    # Literal battle-list order from the pinned APL, with no target-lifetime
    # branches, potions, external buffs, racials or item recommendations.
    # Both Demonbolt target_if/ordinary clauses choose the same strict-ST skill.
    # User-approved product policy: current confirmed core stacks replace SimC
    # reaction timing for this predicate only. No delay or fabricated react input.
    rules = (
        ("core_le_one", "power_siphon", lambda: at_most(state.core, 1)),
        ("argus_hand", "hand_of_guldan", lambda: state.argus),
        ("imp_lord", "grimoire_imp_lord", lambda: True),
        ("fel_ravager", "grimoire_fel_ravager", lambda: True),
        ("doomguard", "summon_doomguard", lambda: True),
        ("dogs_reign_window", "call_dreadstalkers", lambda: dogs_window(state.reign, tyrant_cd, dogs_gcd)),
        ("tyrant_five_shards", "summon_demonic_tyrant", lambda: state.shards == 5),
        ("single_target_implosion", "implosion", lambda: implosion_condition(state.imps, state.hell_back)),
        ("ruination", "ruination", lambda: True),
        ("ordinary_hand", "hand_of_guldan", lambda: hand_condition(state.shards, state.shard_max, tyrant_cd)),
        ("low_shard_infernal", "infernal_bolt", lambda: state.shards < 3),
        ("observed_core_demonbolt", "demonbolt", lambda: conjunction(
            state.shards < 4, None if state.core is None else state.core > 0)),
        ("shadow_filler", "shadow_bolt", lambda: True),
        ("infernal_fallback", "infernal_bolt", lambda: True),
    )
    for rule, skill, condition in rules:
        eligible = _eligibility(state, skill, mode)
        value = condition()
        answer = conjunction(eligible, value)
        trace.append(Step(rule, skill, value, eligible, answer))
        if (rule == "dogs_reign_window" and rotation_policy_version is not None
                and state.reign is True and value is None and tyrant_cd is not None):
            # At a rounded or unreadable timing boundary, keep the confirmed
            # filler until the timing window actually opens.
            continue
        if answer is None:
            return Decision("UNKNOWN", None, "UNCONFIRMED:" + rule, tuple(trace))
        if answer:
            return Decision("RECOMMEND", skill, rule, tuple(trace))
    return Decision("WAIT", None, "NO_CONFIRMED_ELIGIBLE_ACTION", tuple(trace))
