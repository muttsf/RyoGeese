"""Contracts and arithmetic for future verified inputs, not live providers.

SPDX-License-Identifier: GPL-3.0-only
No API calls, timers, old-frame fills or registration side effects. The current
24-field mapper does not call these helpers or gain ready/GCD inputs.
"""
from dataclasses import dataclass
import math
from decimal import Decimal, DecimalException
from typing import Optional
from foundation.demonology_contract import Interval
from .model import SKILLS, conjunction

LIVE_PROVIDERS = ()


@dataclass(frozen=True)
class FrameRef:
    session: str
    revision: int
    generation: int
    ordinal: int

    def __post_init__(self):
        if (type(self.session) is not str or not 1 <= len(self.session) <= 128 or
                any(type(v) is not int for v in (self.revision, self.generation, self.ordinal)) or
                self.revision < 0 or self.generation < 0 or self.ordinal < 0):
            raise ValueError("INVALID_PROVIDER_FRAME_REFERENCE")

    @classmethod
    def from_stamp(cls, stamp):
        """Per-work context; nonnegative counters match frame_times admission.

        Zero is an identifier, never an assertion that a live frame is valid.
        A future provider still needs verified evidence for this exact work.
        """
        from pipeline_types import Stamp
        if not isinstance(stamp, Stamp):
            raise ValueError("PROVIDER_STAMP_REQUIRED")
        return cls(stamp.session, stamp.revision, stamp.generation, stamp.ordinal)


def _truth(value):
    if value is not None and type(value) is not bool:
        raise ValueError("PROVIDER_TRUTH_REQUIRED")


@dataclass(frozen=True)
class EligibilityEvidence:
    frame: FrameRef
    skill: str
    identity_matches: Optional[bool] = None
    usable: Optional[bool] = None
    affordable: Optional[bool] = None

    def __post_init__(self):
        if not isinstance(self.frame, FrameRef) or self.skill not in SKILLS:
            raise ValueError("INVALID_ELIGIBILITY_IDENTITY")
        for value in (self.identity_matches, self.usable, self.affordable):
            _truth(value)


def eligibility(evidence, expected_frame, expected_skill):
    """Only a verified same-frame identity+usability+cost combination may pass.

    Own CD and button form remain separate model gates. `usable` by itself,
    IsSpellUsable being callable, or a visible OK is insufficient. The future
    provider must establish actual current costs, including free/override cases;
    it may use one atomic API only after its complete cost semantics are proven.
    Range, cast/GCD observation and automated actions remain outside this product.
    """
    if expected_skill not in SKILLS or not isinstance(expected_frame, FrameRef):
        raise ValueError("INVALID_EXPECTED_ELIGIBILITY_CONTEXT")
    if evidence is None:
        return None
    if not isinstance(evidence, EligibilityEvidence):
        raise ValueError("ELIGIBILITY_EVIDENCE_REQUIRED")
    if evidence.frame != expected_frame or evidence.skill != expected_skill:
        return None
    return conjunction(evidence.identity_matches, evidence.usable, evidence.affordable)


@dataclass(frozen=True)
class GcdInputs:
    frame: FrameRef
    base_gcd: Optional[Interval] = None
    attack_haste_multiplier: Optional[Interval] = None
    spell_haste_multiplier: Optional[Interval] = None
    action_min_gcd: Optional[Interval] = None

    def __post_init__(self):
        if not isinstance(self.frame, FrameRef):
            raise ValueError("INVALID_GCD_FRAME")
        for value in (self.base_gcd, self.attack_haste_multiplier, self.spell_haste_multiplier, self.action_min_gcd):
            if value is not None and not isinstance(value, Interval):
                raise ValueError("GCD_INTERVAL_REQUIRED")


def gcd_max(inputs, expected_frame):
    """Compatibility wrapper around the sole verified integer-ms authority.

    Only exact points with integral base/minimum milliseconds are supported.
    Multiplier Decimal points must exactly encode an already verified binary64
    value; decimal-to-float rounding is not source verification. Intervals stay
    unknown here; verified closed binary64 bounds use foundation.timing_bounds.
    No live provider is registered by this compatibility helper.
    """
    from foundation.verified_timing import gcd_milliseconds, source_seconds
    if not isinstance(expected_frame, FrameRef):
        raise ValueError("INVALID_EXPECTED_GCD_CONTEXT")
    if inputs is None:
        return None
    if not isinstance(inputs, GcdInputs):
        raise ValueError("GCD_INPUTS_REQUIRED")
    if inputs.frame != expected_frame:
        return None
    values = (inputs.base_gcd, inputs.attack_haste_multiplier,
              inputs.spell_haste_multiplier, inputs.action_min_gcd)
    if any(v is None or v.lower != v.upper for v in values):
        return None
    base, attack, spell, minimum = (v.lower for v in values)
    try:
        # Exact ratios avoid ambient Decimal context rounding a nonintegral ms.
        bn, bd = base.as_integer_ratio(); mn, md = minimum.as_integer_ratio()
        if bn * 1000 % bd or mn * 1000 % md:
            return None
        attack64, spell64 = float(attack), float(spell)
        if any(not math.isfinite(binary) or binary <= 0 or Decimal.from_float(binary) != exact
               for binary, exact in ((attack64, attack), (spell64, spell))):
            return None
        result = gcd_milliseconds(bn * 1000 // bd, attack64, spell64, mn * 1000 // md)
        return None if result is None else Interval.point(str(Decimal.from_float(source_seconds(result))))
    except (DecimalException, OverflowError, ValueError):
        return None
