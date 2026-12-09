"""Conservative bounds over verified binary64 haste multipliers, offline only.

SPDX-License-Identifier: GPL-3.0-only
This does not convert a game percentage, rating, OCR token or GCD cooldown
into SimC's action.gcd.max. Those source mappings remain separate gates.
"""
from decimal import Decimal
import math
from .verified_timing import gcd_milliseconds, source_seconds
from .demonology_contract import Interval


def gcd_millisecond_bounds(base_ms, attack_bounds, spell_bounds, action_min_ms):
    """Closed bounds, using the existing native point authority at endpoints.

    Base/minimum must be verified integral native milliseconds. Each multiplier
    pair must enclose all allowed *binary64* values, not decimal estimates.
    For positive inputs min, multiplication, truncation and max are monotone;
    endpoint results therefore enclose every supported native point. Closing
    endpoints is conservative, including for uncertain open-bound sources.
    Missing or invalid evidence yields None, never a guessed interval.
    """
    for bounds in (attack_bounds, spell_bounds):
        if (type(bounds) is not tuple or len(bounds) != 2 or
                any(type(v) is not float or not math.isfinite(v) or v <= 0 for v in bounds) or
                bounds[0] > bounds[1]):
            return None
    lower = gcd_milliseconds(base_ms, attack_bounds[0], spell_bounds[0], action_min_ms)
    upper = gcd_milliseconds(base_ms, attack_bounds[1], spell_bounds[1], action_min_ms)
    return None if lower is None or upper is None else (lower, upper)


def gcd_second_bounds(base_ms, attack_bounds, spell_bounds, action_min_ms):
    """Preserve exact binary64 total_seconds endpoints for core comparisons."""
    bounds = gcd_millisecond_bounds(base_ms, attack_bounds, spell_bounds, action_min_ms)
    if bounds is None:
        return None
    lower, upper = (Decimal.from_float(source_seconds(v)) for v in bounds)
    return Interval(lower, upper)
