"""Translate one identified visible panel. No last-frame fill or cast prediction."""
import json
import re
from pathlib import Path
from .priority import NAMES

SCHEMA = "havoc-visual/1"
_LAYOUT = Path(__file__).resolve().parents[1] / "reader/havoc_st.json"
KINDS = {row["key"]: row["kind"] for row in json.loads(_LAYOUT.read_bytes())["cells"][3:]}
SHARED = {"eye_beam": ("eye_beam","abyssal_gaze"), "blade_dance": ("blade_dance","death_sweep"),
          "metamorphosis": ("metamorphosis",), "felblade": ("felblade",),
          "vengeful_retreat": ("vengeful_retreat",)}

def seconds(text):
    match = re.fullmatch(r"([0-9]{1,4})([ms分秒]?)", text or "")
    if match:
        return int(match[1]) * (60 if match[2] in ("m","分") else 1)
    return None

def observe(packet):
    if packet.get("faults") != []:
        raise ValueError("浩劫面板身份尚未确认")
    rows = packet.get("facts")
    if not isinstance(rows, list):
        raise ValueError("浩劫面板字段不全")
    visible = {}
    for row in rows:
        key = row["name"]
        if key not in KINDS or key in visible or row.get("scope") != SCHEMA:
            raise ValueError("浩劫面板字段不匹配")
        val = row.get("value")
        visible[key] = val if row.get("status") == "known" and type(val) is str else None
    # Older panels may omit channeling. The racial cells are unused by the rotation.
    optional={"player.input_context","player.channeling","metamorphosis.cooling","arcane_torrent.available","arcane_torrent.cooldown"}
    if KINDS.keys() - visible.keys() - optional:
        raise ValueError("浩劫面板字段不全")
    facts, buttons = {}, {}
    for key, kind in KINDS.items():
        val = visible.get(key)
        if key.endswith((".available", ".cooldown")): continue
        if kind == "bit":
            facts[key] = {"0": False,"1": True}.get(val)
        elif kind == "seconds":
            facts[key] = seconds(val)
        else:
            n = int(val) if val and re.fullmatch(r"[0-9]{1,4}",val) else None
            limit = {"fury": 200, "charges": 2,"gcd.max": 3000,"gcd.remains": 3000}.get(key, 99)
            if n is not None and (n > limit or (key == "gcd.max" and n < 500)):
                n = None
            facts[key] = n/1000 if kind == "ms" and n is not None else n
    # Dash rounds the duration to nearest ms but rounds remaining time up.
    duration, remaining = facts["gcd.max"], facts["gcd.remains"]
    if duration is not None and remaining is not None and round((remaining-duration)*1000) > 1:
        facts["gcd.max"] = facts["gcd.remains"] = None
    # Dash clears the inactive override's timer and shows 0 for usability.
    # Reject contradictory evidence before deriving either button readiness
    # or the independent melee / shared cooldown hints.
    def active_variant(skill):
        cd = visible[skill+".cooldown"]
        return visible[skill+".available"] == "1" or cd == "OK" or seconds(cd) is not None
    for pair in (("eye_beam","abyssal_gaze"),("blade_dance","death_sweep"),
                 ("chaos_strike","annihilation"),("immolation_aura","consuming_fire")):
        if all(active_variant(skill) for skill in pair):
            for skill in pair:
                visible[skill+".available"] = visible[skill+".cooldown"] = None
    for skill in NAMES:
        use = visible[skill+".available"]
        cd = visible[skill+".cooldown"]
        if use == "0" or seconds(cd) is not None:
            buttons[skill] = False
        elif use == "1" and cd == "OK":
            buttons[skill] = True
        else:
            buttons[skill] = None
    # Keep the visible use flag separate from the countdown for next-key previews.
    for skill in NAMES:
        facts[skill+".usable"]={"0":False,"1":True}.get(visible[skill+".available"])
    facts["felblade.countdown"]=seconds(visible["felblade.cooldown"])
    for skill, variants in SHARED.items():
        tokens = {visible[s+".cooldown"] for s in variants} - {None}
        token = next(iter(tokens)) if len(tokens)==1 else None
        remaining = seconds(token)
        facts["cooldown."+skill+".up"] = True if token=="OK" else False if remaining is not None else None
        # The displayed zero on a running spinner is strictly pre-ready.
        facts["cooldown."+skill+".remains"] = 0 if token=="OK" else remaining if remaining else None
    # Independent native duration activity from the same Meta cooldown. A
    # running spinner rules out casting even if its digits failed OCR.
    cooling=facts.get("metamorphosis.cooling")
    if cooling is not None:
        timer_up=facts["cooldown.metamorphosis.up"]
        usable=facts["metamorphosis.usable"]
        if timer_up is cooling:
            # The two current displays disagree. Neither can grant readiness.
            facts["cooldown.metamorphosis.up"]=None
            facts["cooldown.metamorphosis.remains"]=None
            buttons["metamorphosis"]=False if usable is False else None
        else:
            facts["cooldown.metamorphosis.up"]=not cooling
            if not cooling:facts["cooldown.metamorphosis.remains"]=0
            buttons["metamorphosis"]=False if cooling else usable
    return facts, buttons

class FrameOrder:
    def __init__(self):
        self.session = None
        self.revision = 0
        self.seq = -1
        self.stamp = (-1,-1)

    def accept(self, packet):
        session, seq = packet.get("session"), packet.get("seq")
        if not session or (self.session is not None and self.session != session):
            return False
        if packet.get("revision") != self.revision or type(seq) is not int or seq <= self.seq:
            return False
        if packet["kind"] == "facts":
            stamp = (packet.get("generation"),packet.get("sourceOrdinal"))
            if any(type(n) is not int or n<0 for n in stamp) or stamp <= self.stamp:
                return False
            self.stamp = stamp
        self.session, self.seq = session, seq
        return True

    def relocate(self):
        self.revision += 1
        self.stamp = (-1,-1)
        return self.revision
