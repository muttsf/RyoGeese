# SPDX-License-Identifier: GPL-3.0-only
"""Visible, current-frame Vengeance facts only. Unknowns never grant readiness."""
import json
import re
from pathlib import Path

from havoc.frame import FrameOrder, seconds

SCHEMA = "vengeance-visual/1"
_LAYOUT = Path(__file__).resolve().parents[1] / "reader" / "vengeance_st.json"
_data = json.loads(_LAYOUT.read_bytes())
if (_data["schema"], _data["spec"], _data["version"]) != (SCHEMA, 581, 1217):
    raise ValueError("复仇面板布局版本不符")
KINDS = {row["key"]: row["kind"] for row in _data["cells"][3:]}
SKILLS = tuple(key[:-10] for key in KINDS if key.endswith(".available"))
_BITS = {"0": False, "1": True}
_LIMITS = {
    "fury": 200, "soul_fragments": 6, "soul_fragments.aura": 6,
    "buff.voidfall_building.stack": 3, "buff.voidfall_spending.stack": 3,
    "player.input_context": 4,
}


def _number(key, kind, value):
    if kind == "bit":
        return _BITS.get(value)
    if kind == "seconds":
        return seconds(value)
    if not value or not re.fullmatch(r"[0-9]{1,4}", value):
        return None
    n = int(value)
    if kind == "ms":
        low = 500 if key == "gcd.max" else 0
        return n / 1000 if low <= n <= 3000 else None
    # The 0..4 range includes the separate dead/ghost state in Dash dev28.
    return n if n <= _LIMITS.get(key, 2 if kind == "charges" else 99) else None


def observe(packet):
    if packet.get("faults") != [] or not isinstance(packet.get("facts"), list):
        raise ValueError("请保持复仇面板完整可见")
    raw = {}
    for row in packet["facts"]:
        key = row.get("name")
        if key not in KINDS or key in raw or row.get("scope") != SCHEMA:
            raise ValueError("复仇面板字段不符")
        val = row.get("value")
        raw[key] = val if row.get("status") == "known" and type(val) is str else None
    if raw.keys() != KINDS.keys():
        raise ValueError("复仇面板字段缺失")
    facts = {k: _number(k, kind, raw[k]) for k, kind in KINDS.items()
             if not k.endswith((".available", ".cooldown"))}
    duration, remains = facts["gcd.max"], facts["gcd.remains"]
    if duration is not None and remains is not None and round((remains - duration) * 1000) > 1:
        facts["gcd.max"] = facts["gcd.remains"] = None
    # 228477 is the action-bar count. 203981 can show an independent stack
    # count. A missing aura, by itself, is never evidence of zero fragments.
    primary, aura = facts["soul_fragments"], facts["soul_fragments.aura"]
    facts["soul_fragments.cast_count"] = primary
    if aura is not None and aura > 0:
        facts["soul_fragments"] = aura if primary in (None, aura) else None
    for buff in ("metamorphosis", "untethered_rage"):
        t = facts[f"buff.{buff}.remains"]
        facts[f"buff.{buff}.up"] = t > 0 if t is not None else None

    buttons = {}
    for skill in SKILLS:
        usable = _BITS.get(raw[skill + ".available"])
        token = raw[skill + ".cooldown"]
        timer = seconds(token)
        up = True if token == "OK" else False if timer is not None else None
        # A recharge spinner alone cannot tell whether one charge is still usable.
        charges = facts.get(skill + ".charges")
        if charges is not None:
            up = charges > 0
            if not up:
                timer = facts.get(skill + ".recharge") or timer
        if skill == "metamorphosis":
            cooling = facts["metamorphosis.cooling"]
            if cooling is not None:
                if up is cooling:
                    up = timer = None
                else:
                    up = not cooling
        facts[skill + ".usable"] = usable
        facts["cooldown." + skill + ".up"] = up
        # A zero displayed by a running cooldown is still before readiness.
        facts["cooldown." + skill + ".remains"] = 0 if up else timer or None
        buttons[skill] = (False if usable is False or up is False else
                          True if usable is True and up is True else None)
    # Throw Glaive and its replacement are mutually exclusive.
    active = facts["buff.reavers_glaive.up"]
    if (buttons["reavers_glaive"] and active is False or
            buttons["throw_glaive"] and active is True or
            buttons["throw_glaive"] and buttons["reavers_glaive"]):
        facts["buff.reavers_glaive.up"] = None
        for skill in ("throw_glaive", "reavers_glaive"):
            buttons[skill] = facts[skill + ".usable"] = None
            facts["cooldown." + skill + ".up"] = None
            facts["cooldown." + skill + ".remains"] = None
    return facts, buttons
