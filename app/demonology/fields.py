"""Dedicated count/identity mapping, never Shadow's D-column seconds parser.

SPDX-License-Identifier: GPL-3.0-only
This defines the future native-reader wire. It does not start or implement OCR.
Unknowns remain unknown; the current Dash has no verified GCD/full-ready
channel. Core stacks are current observations, not a simulated reaction clock.
"""
import copy
from decimal import Decimal, InvalidOperation
import re
from .model import TEMPLATE, State
from .profile import Profile
from foundation.demonology_contract import Interval, integer_up_cd

# Historical layout retained for explicit replay, never guessed from row counts.
LAYOUT = "DEMO-L3-FIELDS"
LAYOUT_L4 = "DEMO-L4-COOLDOWNS"
LAYOUT_L5 = "DEMO-L5-BUFFS"
CD = {
    "A1.own_cd": "call_dreadstalkers", "A2.own_cd": "summon_demonic_tyrant",
    "A3.own_cd": "grimoire_imp_lord", "A4.own_cd": "grimoire_fel_ravager",
    "A5.own_cd": "summon_doomguard", "A6.own_cd": "power_siphon",
}
PASSIVES = {"A9.selected": "reign", "A10.selected": "hell_back", "A11.selected": "doom"}
FIELDS = frozenset(CD) | frozenset(PASSIVES) | frozenset((
    "A7.form", "A8.form", "C1.hp_percent", "C1.target_context", "C2.current", "C2.maximum",
    "C3.spell_haste_percent", "C4.mana", "C5.mana_max", "C6.haste_percent",
    "D1.presence", "D1.stacks", "D2.presence", "D3.presence", "D3.count",
))
FIELDS_L4 = frozenset(CD) | frozenset((
    "D4.form", "D5.form", "C1.hp_percent", "C1.target_context", "C2.current", "C2.maximum",
    "D1.presence", "D1.stacks", "D2.presence", "D3.presence", "D3.count",
))
CD_L5 = dict(CD, **{"A7.own_cd": "implosion"})
FIELDS_L5 = (FIELDS_L4 - {"D4.form", "D5.form"}) | {"D4.presence", "D5.presence", "A7.own_cd"}
LAYOUT_FIELDS = {LAYOUT: FIELDS, LAYOUT_L4: FIELDS_L4, LAYOUT_L5: FIELDS_L5}



def parse_visible(name, text, confidence):
    """Parse one already located cell; presence needs independent row checks."""
    if name not in FIELDS | FIELDS_L4 | FIELDS_L5:
        raise ValueError("FOREIGN_DEMONOLOGY_FIELD")
    if (type(confidence) not in (int, float) or not 0.85 <= confidence <= 1 or
            type(text) is not str or len(text) > 32):
        return "unknown", None, "OCR_LOW_CONFIDENCE_OR_INVALID_TOKEN"
    if name.endswith(".presence"):
        return "unknown", None, "PRESENCE_REQUIRES_VALIDATED_ICON_AND_ROW"
    if text in ("?", "!", "~", ""):
        return "unknown", None, "VISIBLE_ERROR_OR_EMPTY"
    if name in CD_L5:
        if text in ("OK", "NA", "替换", "—") or (name == "A3.own_cd" and text == "RPL"):
            return "known", text, "VISIBLE_OWN_CD_STATUS"
        if re.fullmatch(r"[1-9][0-9]{0,5}", text):
            return "known", int(text), "VISIBLE_INTEGER_UP_OWN_CD"
    elif name in PASSIVES:
        if text in ("已选", "未选"):
            return "known", text == "已选", "VISIBLE_COMMITTED_TALENT"
        if text == "NA":
            return "unknown", None, "TALENT_NOT_APPLICABLE_TO_CURRENT_SPEC"
    elif name in ("A7.form", "A8.form", "D4.form", "D5.form"):
        forms = {"基础": "base", "强化": "infernal_bolt" if name in ("A7.form", "D4.form") else "ruination"}
        if text in forms:
            return "known", forms[text], "VISIBLE_CURRENT_FORM"
    elif name in ("C3.spell_haste_percent", "C6.haste_percent"):
        if re.fullmatch(r"-?[0-9]{1,5}(\.[0-9]{1,3})?", text):
            return "known", text, "VISIBLE_HASTE_PERCENT_NOT_GCD"
    elif name == "C1.target_context":
        if text == "NT":
            return "known", "no_target", "VISIBLE_NT"
    elif re.fullmatch(r"[0-9]{1,10}", text):
        return "known", int(text), "VISIBLE_INTEGER_COUNT_OR_RESOURCE"
    return "unknown", None, "UNSUPPORTED_TOKEN"


def _rows(packet):
    if type(packet) is not dict or packet.get("template") != TEMPLATE or type(packet.get("layout")) is not str or packet["layout"] not in LAYOUT_FIELDS:
        raise ValueError("DEMONOLOGY_TEMPLATE_OR_LAYOUT_MISMATCH")
    expected = LAYOUT_FIELDS[packet["layout"]]
    rows = packet.get("facts")
    if type(rows) is not list or len(rows) != len(expected) or any(type(x) is not dict for x in rows):
        raise ValueError("INCOMPLETE_DEMONOLOGY_FIELDS")
    by = {}
    for row in rows:
        name = row.get("name")
        if type(name) is not str or name not in expected or name in by:
            raise ValueError("DUPLICATE_OR_FOREIGN_DEMONOLOGY_FIELD")
        status, value, reason = row.get("status"), row.get("value"), row.get("reason")
        if status not in ("known", "unknown") or (status == "unknown" and value is not None) or type(reason) is not str or len(reason) > 240:
            raise ValueError("INVALID_DEMONOLOGY_FIELD_STATUS")
        if type(value) not in (str, int, bool, type(None)) or (type(value) is str and len(value) > 64):
            raise ValueError("INVALID_DEMONOLOGY_FIELD_VALUE")
        if status == "known" and value is None:
            raise ValueError("KNOWN_NULL_DEMONOLOGY_FIELD")
        by[name] = row
    return by


def wire_packet(packet):
    _rows(packet)
    # Clocks are handled by the existing pipeline. Unknown caller-supplied
    # fields such as react/full_ready never enter the domain observation.
    return {"schema": "demonology_visible_snapshot/1", "packet": copy.deepcopy({
        "template": packet["template"], "layout": packet["layout"], "facts": packet["facts"],
    })}


def map_packet(packet, profile, *, ignore_hp_validation=False):
    # The explicit current-player lane may exclude diagnostic HP semantics.
    # Wire structure and every skill/resource observation are still validated.
    if not isinstance(profile, Profile):
        raise ValueError("VALIDATED_DEMONOLOGY_PROFILE_REQUIRED")
    by = _rows(packet)
    buffs = packet["layout"] == LAYOUT_L5
    if type(ignore_hp_validation) is not bool or (ignore_hp_validation and not buffs):
        raise ValueError("EXPLICIT_L5_PLAYER_FACTS_FLAG_REQUIRED")
    compact = packet["layout"] in (LAYOUT_L4, LAYOUT_L5)
    issues = []

    def known(name):
        row = by[name]
        if row["status"] != "known":
            if row["reason"] == "TALENT_NOT_APPLICABLE_TO_CURRENT_SPEC":
                issues.append("CURRENT_SPEC_PROFILE_MISMATCH")
            return None
        return row["value"]

    def number(name):
        value = known(name)
        if value is not None and (type(value) is not int or value < 0):
            issues.append("INVALID_INTEGER:" + name)
            return None
        return value

    def boolean(name):
        value = known(name)
        if value is not None and type(value) is not bool:
            issues.append("INVALID_BOOLEAN:" + name)
            return None
        return value

    def count(presence, counter):
        present = boolean(presence)
        value = number(counter)
        if present is True:
            if value == 0:
                issues.append("PRESENT_ZERO_COUNT_CONFLICT:" + counter)
                return None
            return value
        if present is False:
            empty = by[counter]
            if empty["status"] == "unknown" or (type(value) is int and value == 0):
                # Known absence establishes zero count; an unread counter's
                # diagnostic reason does not undo the game's presence fact.
                return 0
            issues.append("ABSENCE_COUNT_CONFLICT:" + counter)
        return None

    cds, negative_ready = {}, {}
    for field, skill in (CD_L5 if buffs else CD).items():
        value = known(field)
        if value == "NA":
            if profile.learned[skill]:
                issues.append("STATIC_LIVE_SKILL_CONFLICT:" + field)
            cds[skill] = None
        elif value == "OK":
            cds[skill] = Interval.point("0")
        elif type(value) is int and value > 0:
            cds[skill] = integer_up_cd(str(value))
        elif value is None or value in ("替换", "—") or (field == "A3.own_cd" and value == "RPL"):
            cds[skill] = None
        else:
            issues.append("INVALID_OWN_CD:" + field)
            cds[skill] = None
        if field == "A3.own_cd" and value in ("RPL", "替换"):
            # A visible replacement excludes the base action; it is not a timer.
            negative_ready[skill] = False
    # The L4 screen has no permanent talent rows. Static flags come only
    # from the validated imported Profile; no invented live observations.
    talents = {key: getattr(profile, key) for key in PASSIVES.values()} if compact else {}
    if not compact:
        for field, key in PASSIVES.items():
            talents[key] = boolean(field)
            if talents[key] is not None and talents[key] != getattr(profile, key):
                issues.append("STATIC_LIVE_TALENT_CONFLICT:" + field)
    context = by["C1.target_context"]
    target = (context["value"] if context["status"] == "known" else None) if ignore_hp_validation else known("C1.target_context")
    if target == "no_target":
        issues.append("EXPLICIT_NO_TARGET")
    for name in ("C3.spell_haste_percent", "C6.haste_percent"):
        value = known(name) if not compact else None
        if value is not None:
            try:
                if type(value) is not str or not Decimal(value).is_finite():
                    issues.append("INVALID_HASTE:" + name)
            except InvalidOperation:
                issues.append("INVALID_HASTE:" + name)
    # L4 contains no mana/haste fields. Legacy diagnostics are replay-only;
    # neither health nor mana demonstrates full action eligibility.
    for name in (("C1.hp_percent",) if compact else ("C1.hp_percent", "C4.mana", "C5.mana_max")):
        if not (ignore_hp_validation and name == "C1.hp_percent"):
            number(name)
    core = count("D1.presence", "D1.stacks")
    if core is not None and core > 4:
        issues.append("CORE_STACK_RANGE")
        core = None
    forms = {}
    shadow_field, hand_field = ("D4.form", "D5.form") if compact else ("A7.form", "A8.form")
    for name, allowed in ((shadow_field, ("base", "infernal_bolt")), (hand_field, ("base", "ruination"))):
        value = None if buffs else known(name)
        if value is not None and value not in allowed:
            issues.append("INVALID_FORM:" + name)
            value = None
        forms[name] = value
    infernal = boolean("D4.presence") if buffs else None
    ruination = boolean("D5.presence") if buffs else None
    return State(learned=profile.learned, own_cd=cds, ready=negative_ready,
                 shards=number("C2.current"), shard_max=number("C2.maximum"),
                 core=core, imps=count("D3.presence", "D3.count"), argus=boolean("D2.presence"),
                 reign=talents["reign"], hell_back=talents["hell_back"],
                 shadow_form=forms[shadow_field], hand_form=forms[hand_field],
                 issues=tuple(issues), supply_source="native_buffs_l5" if buffs else "current_form",
                 infernal_bolt_buff=infernal,
                 ruination_buff=ruination)
