"""Fail-closed Demonology input gates; not connected to the live evaluator yet.

SPDX-License-Identifier: GPL-3.0-only
None means undecidable, never a failed condition. Do not turn it into false or
fall through to a lower priority. No capture, timers, old-frame fill or UI writes.
"""
from dataclasses import dataclass
from decimal import Decimal
from typing import Iterable, Optional, Tuple

Truth = Optional[bool]


@dataclass(frozen=True)
class Interval:
    lower: Decimal
    upper: Decimal
    lower_open: bool = False
    upper_open: bool = False

    def __post_init__(self):
        if (not isinstance(self.lower, Decimal) or not isinstance(self.upper, Decimal)
                or not self.lower.is_finite() or not self.upper.is_finite()
                or self.lower > self.upper or
                (self.lower == self.upper and (self.lower_open or self.upper_open))):
            raise ValueError("INVALID_INTERVAL")

    @classmethod
    def point(cls, text: str):
        value = Decimal(text)
        return cls(value, value)


def integer_up_cd(text: str) -> Optional[Interval]:
    """A healthy positive native integer-up value n means (n-1,n], not n."""
    if not isinstance(text, str) or not text.isascii() or not text.isdigit():
        return None
    if text.startswith("0") or len(text) > 6:
        return None
    n = Decimal(text)
    return Interval(n - 1, n, lower_open=True)


def compare(left: Optional[Interval], op: str, right: Optional[Interval]) -> Truth:
    if left is None or right is None:
        return None
    if op == ">=":
        return compare(right, "<=", left)
    if op == "<=":
        if left.upper <= right.lower:
            return True
        if left.lower > right.upper or (left.lower == right.upper and
                                        (left.lower_open or right.upper_open)):
            return False
        return None
    if op == ">":
        if left.lower > right.upper or (left.lower == right.upper and
                                        (left.lower_open or right.upper_open)):
            return True
        if left.upper <= right.lower:
            return False
        return None
    raise ValueError("UNSUPPORTED_COMPARISON")


def _shift(value: Interval, offset: Decimal) -> Interval:
    return Interval(value.lower + offset, value.upper + offset,
                    value.lower_open, value.upper_open)


def _subtract_from(constant: Decimal, value: Interval) -> Interval:
    return Interval(constant - value.upper, constant - value.lower,
                    value.upper_open, value.lower_open)


def dogs_window(reign_of_tyranny: Truth, tyrant_cd: Optional[Interval],
                verified_gcd_max: Optional[Interval]) -> Truth:
    """Only the APL window condition; skill readiness is a separate requirement."""
    if reign_of_tyranny is False:
        return True
    if reign_of_tyranny is not True or verified_gcd_max is None:
        return None
    if verified_gcd_max.lower <= 0:
        return None
    early = compare(tyrant_cd, ">=", _shift(verified_gcd_max, Decimal(20)))
    late = compare(tyrant_cd, "<=", _subtract_from(Decimal(12), verified_gcd_max))
    if early is True or late is True:
        return True
    if early is False and late is False:
        return False
    return None


def _shards(current, observed_maximum):
    # Preserve literal =5, never reinterpret it as current==maximum.
    if type(current) is not int or type(observed_maximum) is not int:
        return None
    if observed_maximum != 5 or not 0 <= current <= 5:
        return None
    return current


def hand_condition(current_shards, observed_maximum,
                   tyrant_cd: Optional[Interval]) -> Truth:
    current = _shards(current_shards, observed_maximum)
    if current is None:
        return None
    if current == 5:
        return True
    if current < 3:
        return False
    return compare(tyrant_cd, ">", Interval.point("5"))


def implosion_condition(wild_imps, to_hell_and_back: Truth) -> Truth:
    if to_hell_and_back is False:
        return False
    if type(wild_imps) is not int or wild_imps < 0:
        return None
    if wild_imps < 6:
        return False
    return True if to_hell_and_back is True else None


def core_react(observed_stacks, verified_react: Truth = None) -> Truth:
    """Positive stack count alone cannot prove SimC stack_react()."""
    if type(observed_stacks) is not int or not 0 <= observed_stacks <= 4:
        return None
    if observed_stacks == 0:
        return None if verified_react is True else False
    return verified_react if type(verified_react) is bool else None


def demonbolt_condition(current_shards, observed_maximum, core_stacks,
                       verified_react: Truth = None) -> Truth:
    current = _shards(current_shards, observed_maximum)
    if current is None:
        return None
    if current >= 4:
        return False
    return core_react(core_stacks, verified_react)


def first_determined(conditions: Iterable[Tuple[str, Truth]]):
    """Stop on an unknown higher priority. Does not clear or update the display."""
    for skill, value in conditions:
        if type(value) is not bool:
            return "UNKNOWN", None
        if value:
            return "RECOMMEND", skill
    return "WAIT", None
