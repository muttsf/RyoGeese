"""Tests for both 12.1.7 Warlock layouts. Does not use the game or a live session."""
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))
from warlock_st.frame import layout, observe

AFF, DEST = "affliction", "destruction"


def packet(spec, **fields):
    schema, kinds, _ = layout(spec)
    return {"faults": [], "facts": [
        {"name": key, "scope": schema, "status": "known" if key in fields else "unknown",
         "value": fields.get(key)} for key in kinds]}


class WarlockFrames(unittest.TestCase):
    def test_layout(self):
        for spec in (AFF, DEST):
            _, kinds, skills = layout(spec)
            self.assertEqual((len(kinds), len(skills)), (49, 12))
            path = ROOT / "app/reader" / (spec + "_st.json")
            data = json.loads(path.read_bytes())
            self.assertEqual(data["spec"], 265 if spec == AFF else 267)
            boxes = {cell["key"]: cell["rect"] for cell in data["cells"]}
            self.assertEqual(len(boxes), 52)
            for x, y, w, h in boxes.values():
                self.assertTrue(0 <= x < x + w <= 578 and 0 <= y < y + h <= 306)
            lua = ROOT.parent / "RyoGeese-Dash/MindBlastBox01" / (spec.capitalize() + "Layout.lua")
            if lua.exists():
                matches = re.findall(r'\["([^"]+)"\]=\{([\d,]+)\}', lua.read_text("utf8"))
                self.assertEqual({k: list(map(int, v.split(","))) for k, v in matches}, boxes)

    def test_panel_identity(self):
        with self.assertRaises(ValueError):
            observe(packet(AFF), DEST)
        for change in ("missing", "duplicate", "fault", "scope"):
            frame = packet(AFF)
            if change == "missing":
                frame["facts"].pop()
            elif change == "duplicate":
                frame["facts"].append(frame["facts"][0])
            elif change == "scope":
                frame["facts"][-1]["scope"] = "destruction-visual/1"
            else:
                frame["faults"].append("PANEL")
            with self.assertRaises(ValueError):
                observe(frame)

    def test_shards(self):
        for value, maximum, expected in (("42", "50", 4.2), ("3", "5", 3.0), ("0", "50", 0.0),
                                         ("30", None, None), ("51", "50", None), ("9", "5", None)):
            facts, _ = observe(packet(DEST, **{"soul_shards": value, "soul_shards.max": maximum}))
            self.assertEqual(facts["soul_shard"], expected)

    def test_permanent_dots(self):
        for spell in ("corruption", "wither"):
            up = f"dot.{spell}.up"
            remaining = f"dot.{spell}.remains"
            for timer in (None, "0"):
                facts, _ = observe(packet(AFF, **{up: "1", remaining: timer}))
                self.assertIs(facts[up], True)
            facts, _ = observe(packet(AFF, **{up: "0", remaining: "11"}))
            self.assertIsNone(facts[up])
            self.assertIsNone(facts[remaining])
            facts, _ = observe(packet(AFF))
            self.assertIsNone(facts[up])

    def test_casts(self):
        facts, _ = observe(packet(DEST, **{
            "player.casting": "1", "player.cast_kind": "3", "player.cast.remains": "210",
            "player.channeling": "0", "target.health.pct": "19"}))
        self.assertEqual(facts["player.cast_kind"], "chaos_bolt")
        self.assertEqual(facts["player.cast.remains"], .210)
        self.assertEqual(facts["target.health.pct"], 19)
        facts, _ = observe(packet(AFF, **{
            "player.channeling": "1", "player.channel_kind": "9", "player.channel.remains": "1604"}))
        self.assertEqual(facts["player.channel_kind"], "drain_soul")
        self.assertEqual(facts["player.channel.remains"], 1.604)
        facts, _ = observe(packet(AFF, **{"player.channel_kind": "9"}))
        self.assertIsNone(facts["player.channel_kind"])
        self.assertIsNone(facts["player.channeling"])

    def test_action_flags(self):
        facts, buttons = observe(packet(DEST, **{
            "conflagrate.charges": "1", "conflagrate.available": "1", "conflagrate.cooldown": "4",
            "chaos_bolt.available": "1", "chaos_bolt.cooldown": "OK",
            "ruination.available": "1", "ruination.cooldown": "OK",
            "summon_infernal.available": "1", "summon_infernal.cooldown": "0"}))
        self.assertIs(buttons["conflagrate"], True)
        self.assertIsNone(buttons["chaos_bolt"])
        self.assertIsNone(buttons["ruination"])
        self.assertIs(buttons["summon_infernal"], False)
        self.assertIsNone(facts["cooldown.summon_infernal.remains"])
        self.assertIsNone(buttons["incinerate"])


if __name__ == "__main__":
    unittest.main()
