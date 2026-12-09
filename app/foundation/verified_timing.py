"""Fixed SimC point arithmetic, not a source of live haste or action metadata.

SPDX-License-Identifier: GPL-3.0-only
Source: d91a570 action.cpp gcd_expr_t and util/timespan.hpp. Inputs must
already be verified: integral native milliseconds and binary64 multipliers.
No rating conversion, intervals, inferred defaults, clock or IO here.
"""
import math


def gcd_milliseconds(base_ms, attack_multiplier, spell_multiplier, action_min_ms):
    """Return native integer milliseconds, or None for missing/invalid inputs.

    A confirmed zero minimum is the source-defined 750ms fallback. Missing
    is different. Limit arithmetic to exactly representable integral inputs
    and the supported int64 range; never overflow C++'s time representation.
    """
    if (type(base_ms) is not int or type(action_min_ms) is not int
            or not 0 < base_ms <= 2**53 or not 0 <= action_min_ms <= 2**53):
        return None
    if any(type(x) is not float or not math.isfinite(x) or x <= 0
           for x in (attack_multiplier, spell_multiplier)):
        return None
    product = base_ms * min(attack_multiplier, spell_multiplier)
    if not math.isfinite(product) or product >= 2**63:
        return None
    minimum = 750 if action_min_ms == 0 else action_min_ms
    return max(math.trunc(product), minimum)


def source_seconds(milliseconds):
    """SimC total_seconds(): binary64 ms * (1.0 / 1000), not decimal division."""
    if type(milliseconds) is not int or not 0 <= milliseconds < 2**63:
        return None
    return milliseconds * (1.0 / 1000)
