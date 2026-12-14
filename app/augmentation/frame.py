"""Only typed facts observed in the current Evoker panel."""
import json
from pathlib import Path
from functools import lru_cache
import re

from havoc.frame import FrameOrder, seconds

@lru_cache(maxsize=2)
def layout(spec):
    name, ident = {"augmentation": ("augmentation", 1473), "devastation": ("flameshaper", 1467)}[spec]
    data = json.loads((Path(__file__).resolve().parents[1] / "reader" / (name + "_st.json")).read_bytes())
    schema = name + "-visual/1"
    if (data["schema"], data["spec"], data["version"]) != (schema, ident, 1217):
        raise ValueError("唤魔师布局版本不符")
    kinds = {row["key"]: row["kind"] for row in data["cells"][3:]}
    skills = tuple(key[:-10] for key in kinds if key.endswith(".available"))
    return schema, kinds, skills


def number(key, kind, value):
    if kind == "bit":
        return {"0": False, "1": True}.get(value)
    if kind == "seconds":
        return seconds(value)
    if not value or not re.fullmatch(r"[0-9]{1,4}", value):
        return None
    n = int(value)
    if key == "player.cast_kind":
        return n if n in (0, 1, 2, 3, 9) else None
    if kind == "ms":
        low = 200 if key == "gcd.max" else 0
        return n / 1000 if low <= n <= (9999 if key.startswith("player.channel") else 4000) else None
    limit = {"essence": 6, "charges": 2, "fire_breath.charges": 2, "player.input_context": 4,
             "buff.essence_burst.stack": 2}.get(key, 99)
    return n if n <= limit else None


def observe(packet, spec="augmentation"):
    schema, kinds, skills = layout(spec)
    if packet.get("faults") != [] or not isinstance(packet.get("facts"), list):
        raise ValueError("请保持对应专精的面板完整可见")
    raw = {}
    for row in packet["facts"]:
        key = row["name"]
        if key not in kinds or key in raw or row.get("scope") != schema:
            raise ValueError("唤魔师面板字段不符")
        val = row.get("value")
        raw[key] = val if row.get("status") == "known" and type(val) is str else None
    if raw.keys() != kinds.keys():
        raise ValueError("唤魔师面板字段缺失")
    facts = {k: number(k, kind, raw[k]) for k, kind in kinds.items()
             if not k.endswith((".available", ".cooldown"))}
    if facts["gcd.max"] is not None and facts["gcd.remains"] is not None:
        if facts["gcd.remains"] > facts["gcd.max"] + .001:
            facts["gcd.max"] = facts["gcd.remains"] = None
    buttons = {}
    for skill in skills:
        usable = {"0": False, "1": True}.get(raw[skill+".available"])
        token = raw[skill+".cooldown"]
        timer = seconds(token)
        up = True if token == "OK" else False if timer is not None else None
        # Counted charges take precedence over a recharge spinner. Never
        # promote unusable or unread buttons just because a charge exists.
        charges = facts.get("charges" if skill == "prescience" else skill+".charges")
        if charges is not None:
            up = charges > 0
        # A running timer displaying a rounded zero is still not ready.
        facts[skill+".usable"] = usable
        facts["cooldown."+skill+".up"] = up
        facts["cooldown."+skill+".remains"] = 0 if up else timer or None
        buttons[skill] = (False if usable is False or up is False else
                          True if usable is True and up is True else None)
    for a, b in (("dragonrage","unbound_flame"), ("azure_strike","azure_sweep"),
                 ("breath_of_eons","deep_breath")):
        if buttons.get(a) and buttons.get(b):
            # Conflicting active replacements cannot both be used.
            buttons[a] = buttons[b] = None
            for name in (a, b):
                facts["cooldown."+name+".up"] = facts["cooldown."+name+".remains"] = None
    return facts, buttons


class PullTransitions:
    """Recognise observed transitions only. Never carry a recommendation across samples."""
    def __init__(self):
        self.previous = None
        self.flight_started = None
        self.spent = False

    def prepare(self, now, facts, buttons):
        context = facts.get("player.input_context")
        old = self.previous
        if old is None or not 0 < now - old[0] <= 1.20:
            self.__init__()
            old = None
        eons = facts.get("cooldown.breath_of_eons.up")
        charges = facts.get("charges")
        # Flying across the dummy can briefly clear UnitAffectingCombat. Require a
        # fresh cooldown edge, a still valid target and the actual all-disabled panel.
        if (old and old[1] == 1 and context in (0, 1) and eons is False
                and facts.get("target.attackable") is True
                and (facts.get("cooldown.breath_of_eons.remains") or 0) > 0
                and buttons and all(value is False for value in buttons.values())
                and all(facts.get("player." + k) is False for k in ("casting","empowering","channeling"))):
            if old[3] is True:
                self.flight_started = now
            if self.flight_started is not None and now - self.flight_started < 2.5:
                facts["player.eons_flight"] = True
                facts["player.input_context_raw"] = context
                facts["player.input_context"] = context = 1
        else:
            self.flight_started = None
        if context == 0:
            self.spent = False
        elif (context == 1 and old and old[1] in (0, 1) and old[2] is not None
              and charges is not None and old[2] > charges):
            # A charge spent is enough to advance the opener. It does NOT prove
            # the recipient or fabricate a remaining buff duration.
            self.spent = True
        facts["pull.prescience_spent"] = self.spent
        self.previous = now, context, charges, eons
