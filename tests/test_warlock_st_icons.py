# SPDX-License-Identifier: GPL-3.0-only
"""Check spell keys against both public panel layouts, without player data."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

APP = Path(__file__).resolve().parents[1] / "app"
sys.path.insert(0, str(APP))
from icon_store import IconStore


class WarlockIcons(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.destruction = IconStore("warlock.destruction.single", temp.name)
        self.affliction = IconStore("warlock.affliction.single", temp.name)
        self.demonology = IconStore("warlock.demonology.diabolist.single", temp.name)

    def test_all_panel_skills_have_icons(self):
        for spec, store in (("destruction", self.destruction), ("affliction", self.affliction)):
            with self.subTest(spec=spec):
                panel = json.loads((APP / "reader" / f"{spec}_st.json").read_bytes())
                keys = {row["key"].removesuffix(".available") for row in panel["cells"]
                        if row["key"].endswith(".available")}
                self.assertEqual(set(store.entries), keys)
                self.assertEqual(len({store.filename(k) for k in keys}), len(keys))

    def test_use_cast_spell_ids_for_replacements(self):
        for key, number in (("wither", 445468), ("malevolence", 442726)):
            self.assertEqual(self.destruction.filename(key), f"{number}.png")
            self.assertEqual(self.destruction.filename(key), self.affliction.filename(key))
        for key, base in (("ruination", "chaos_bolt"), ("infernal_bolt", "incinerate")):
            self.assertEqual(self.destruction.filename(key), self.demonology.filename(key))
            self.assertNotEqual(self.destruction.filename(key), self.destruction.filename(base))
        self.assertEqual(self.affliction.filename("malefic_grasp"), "1261153.png")
        self.assertEqual(self.affliction.filename("drain_soul"), "198590.png")
        self.assertEqual(self.affliction.filename("shadow_bolt"), self.demonology.filename("shadow_bolt"))


if __name__ == "__main__":
    unittest.main()
