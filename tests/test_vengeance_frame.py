"""Vengeance 12.1.7 visible-frame contract; synthetic data, no game access."""
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))
from vengeance.frame import KINDS, SKILLS, SCHEMA, observe


def packet(**values):
    return {"faults": [], "facts": [
        {"name": k, "scope": SCHEMA, "status": "known" if k in values else "unknown",
         "value": values.get(k)} for k in KINDS]}


class Frames(unittest.TestCase):
    def test_living_and_dead_are_distinct(self):
        for token, expected in (("0",0), ("1",1), ("2",2), ("3",3), ("4",4), ("5",None), ("?",None)):
            values, _ = observe(packet(**{"player.input_context": token}))
            self.assertEqual(values["player.input_context"], expected)

    def test_layout(self):
        layout = json.loads((ROOT / "app/reader/vengeance_st.json").read_bytes())
        self.assertEqual((layout["spec"], layout["version"], len(KINDS), len(SKILLS)),
                         (581, 1217, 49, 12))
        forbidden = {"fel_devastation", "demon_spikes", "taunt"}
        self.assertTrue(forbidden.isdisjoint(SKILLS))
        boxes = {cell["key"]: cell["rect"] for cell in layout["cells"]}
        for x, y, w, h in boxes.values():
            self.assertTrue(0 <= x < x + w <= 578 and 0 <= y < y + h <= 306)
        lua = ROOT.parent / "RyoGeese-Dash/MindBlastBox01/VengeanceLayout.lua"
        if lua.exists():
            matches = re.findall(r'\["([^"]+)"\]=\{([\d,]+)\}', lua.read_text("utf8"))
            self.assertEqual({k: list(map(int, v.split(","))) for k, v in matches}, boxes)

    def test_cells(self):
        for change in ("duplicate", "missing", "wrong_spec", "fault"):
            with self.subTest(change=change):
                frame = packet(fury="70")
                if change == "duplicate":
                    frame["facts"].append(frame["facts"][0])
                if change == "missing":
                    frame["facts"].pop()
                if change == "wrong_spec":
                    frame["facts"][0]["scope"] = "havoc-visual/1"
                if change == "fault":
                    frame["faults"].append("PANEL")
                with self.assertRaises(ValueError):
                    observe(frame)

    def test_souls(self):
        for raw, aura, expected in [("6", "6", 6), ("0", None, 0), (None, "0", None),
                                    (None, "5", 5), ("5", "6", None), ("8", "0", None)]:
            facts, _ = observe(packet(**{"soul_fragments": raw, "soul_fragments.aura": aura}))
            self.assertEqual(facts["soul_fragments"], expected)

    def test_charges(self):
        for count, cd, use, ready in [("0", "OK", "1", False), ("1", "5", "1", True),
                                      ("2", "OK", None, None), ("1", "OK", "0", False)]:
            facts, buttons = observe(packet(**{"fracture.charges": count, "fracture.recharge": "5",
                                               "fracture.available": use, "fracture.cooldown": cd}))
            self.assertIs(buttons["fracture"], ready)
            self.assertEqual(facts["cooldown.fracture.remains"], 5 if count == "0" else 0)

    def test_cooldowns(self):
        for use, cd, ready in [("1", "OK", True), ("0", "OK", False), ("1", "0", False),
                               ("1", "5秒", False), ("1", None, None)]:
            facts, buttons = observe(packet(**{"spirit_bomb.available": use, "spirit_bomb.cooldown": cd}))
            self.assertIs(buttons["spirit_bomb"], ready)
            if cd == "0":
                self.assertIsNone(facts["cooldown.spirit_bomb.remains"])

    def test_buffs(self):
        facts, buttons = observe(packet(**{
            "buff.metamorphosis.remains": "15", "buff.untethered_rage.remains": "0",
            "metamorphosis.available": "1", "metamorphosis.cooling": "1", "metamorphosis.cooldown": "OK",
            "dot.fiery_brand.remains": "9", "buff.fiery_brand.remains": "0",
            "gcd.max": "1091", "gcd.remains": "100", "buff.voidfall_spending.stack": "3"}))
        self.assertIs(facts["buff.metamorphosis.up"], True)
        self.assertIs(facts["buff.untethered_rage.up"], False)
        self.assertIsNone(buttons["metamorphosis"])
        self.assertEqual(facts["dot.fiery_brand.remains"], 9)
        self.assertEqual(facts["buff.fiery_brand.remains"], 0)
        self.assertEqual(facts["gcd.max"], 1.091)
        self.assertEqual(facts["gcd.remains"], .1)
        self.assertEqual(facts["buff.voidfall_spending.stack"], 3)
        facts, _ = observe(packet())
        self.assertIsNone(facts["buff.metamorphosis.up"])
        self.assertIsNone(facts["buff.untethered_rage.up"])

    def test_glaive_conflict(self):
        facts, buttons = observe(packet(**{"throw_glaive.available": "1", "throw_glaive.cooldown": "OK",
                                           "reavers_glaive.available": "1", "reavers_glaive.cooldown": "OK"}))
        self.assertIsNone(facts["buff.reavers_glaive.up"])
        self.assertIsNone(buttons["reavers_glaive"])
        self.assertIsNone(buttons["throw_glaive"])


if __name__ == "__main__":
    unittest.main()
