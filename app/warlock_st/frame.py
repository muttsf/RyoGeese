# SPDX-License-Identifier: GPL-3.0-only
"""Typed facts from a single, identity-checked 12.1.7 Warlock panel."""
from functools import lru_cache
import json
from pathlib import Path
import re

from havoc.frame import FrameOrder, seconds


SCHEMAS = {"destruction": "destruction-visual/1", "affliction": "affliction-visual/1"}
SPECS = {"destruction": 267, "affliction": 265}
_BITS = {"0": False, "1": True}
_LIMITS = {"soul_shards": 50, "soul_shards.max": 50, "target.health.pct": 100,
           "buff.backdraft.stack": 4, "buff.nightfall.stack": 2, "buff.shard_instability.stack": 3}
_EXCLUSIVE = {
    "destruction": (("immolate", "wither"), ("incinerate", "infernal_bolt"), ("chaos_bolt", "ruination")),
    "affliction": (("corruption", "wither"), ("shadow_bolt", "drain_soul", "malefic_grasp")),
}


@lru_cache(maxsize=2)
def layout(spec):
    if spec not in SPECS:
        raise ValueError("请选择痛苦或毁灭专精")
    path = Path(__file__).resolve().parents[1] / "reader" / (spec + "_st.json")
    data = json.loads(path.read_bytes())
    if (data["schema"], data["spec"], data["version"]) != (SCHEMAS[spec], SPECS[spec], 1217):
        raise ValueError("术士布局版本不符")
    kinds = {row["key"]: row["kind"] for row in data["cells"][3:]}
    skills = tuple(key[:-10] for key in kinds if key.endswith(".available"))
    if len(kinds) != 49 or len(skills) != 12:
        raise ValueError("术士布局字段不完整")
    return SCHEMAS[spec], kinds, skills


def _value(key, kind, text):
    if kind == "bit":
        return _BITS.get(text)
    if kind == "seconds":
        return seconds(text)
    if not text or not re.fullmatch(r"[0-9]{1,4}", text):
        return None
    n = int(text)
    if kind == "ms":
        low = 500 if key == "gcd.max" else 0
        high = 3000 if key.startswith("gcd.") else 9999
        return n / 1000 if low <= n <= high else None
    if key == "player.input_context" and n not in (0, 1, 3, 4):
        return None
    return n if n <= _LIMITS.get(key, 2 if kind == "charges" else 99) else None


def observe(packet, spec=None):
    rows = packet.get("facts")
    if packet.get("faults") != [] or not isinstance(rows, list) or not rows:
        raise ValueError("请保持对应术士面板完整可见")
    if spec is None:
        spec = next((s for s, schema in SCHEMAS.items() if rows[0].get("scope") == schema), None)
    schema, kinds, skills = layout(spec)
    raw = {}
    for row in rows:
        key = row.get("name")
        if key not in kinds or key in raw or row.get("scope") != schema:
            raise ValueError("术士面板专精或字段不符")
        val = row.get("value")
        raw[key] = val if row.get("status") == "known" and type(val) is str else None
    if raw.keys() != kinds.keys():
        raise ValueError("术士面板字段缺失")
    facts = {k: _value(k, kind, raw[k]) for k, kind in kinds.items()
             if not k.endswith((".available", ".cooldown"))}
    value, scale = facts["soul_shards"], facts["soul_shards.max"]
    facts["soul_shard"] = (value * 5 / scale if scale in (5, 50) and value is not None
                           and value <= scale else None)
    duration, left = facts["gcd.max"], facts["gcd.remains"]
    if duration is not None and left is not None and round((left - duration) * 1000) > 1:
        facts["gcd.max"] = facts["gcd.remains"] = None
    for key, flag in (("cast", "casting"), ("channel", "channeling")):
        idx = facts["player." + key + "_kind"]
        active = facts["player." + flag]
        # Spell indices are local to the current layout, not a global lookup.
        name = None
        if active is True and idx is not None:
            name = skills[idx - 1] if 1 <= idx <= len(skills) else "other" if idx == 99 else None
        facts["player." + key + "_kind"] = name
        if active is None:
            facts["player." + key + ".remains"] = None

    # A permanent DoT has no countdown. Its own native presence indicator
    # is authoritative; a blank timer or zero must never erase that bit.
    if spec == "affliction":
        for dot in ("dot.wither", "dot.corruption"):
            t = facts[dot + ".remains"]
            if facts[dot + ".up"] is False and t is not None and t > 0:
                facts[dot + ".up"] = facts[dot + ".remains"] = None

    buttons = {}
    for skill in skills:
        use = _BITS.get(raw[skill + ".available"])
        token = raw[skill + ".cooldown"]
        timer = seconds(token)
        up = True if token == "OK" else False if timer is not None else None
        charges = facts.get(skill + ".charges")
        if charges is not None:
            up = charges > 0
        facts[skill + ".usable"] = use
        facts["cooldown." + skill + ".up"] = up
        facts["cooldown." + skill + ".remains"] = 0 if up else timer or None
        buttons[skill] = (False if use is False or up is False else
                          True if use is True and up is True else None)
    for group in _EXCLUSIVE[spec]:
        if sum(buttons[skill] is True for skill in group) > 1:
            for skill in group:
                buttons[skill] = facts[skill + ".usable"] = None
                facts["cooldown." + skill + ".up"] = facts["cooldown." + skill + ".remains"] = None
    return facts, buttons
