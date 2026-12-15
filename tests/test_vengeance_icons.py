# SPDX-License-Identifier: GPL-3.0-only
"""Synthetic PNG and isolated icon folder, no game assets or player settings."""
import base64
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from icon_pack import IconPack
from icon_store import IconStore, png_dimensions
from vengeance.frame import SKILLS


class VengeanceIcons(unittest.TestCase):
    def test_template_matches_panel(self):
        with tempfile.TemporaryDirectory() as td:
            store = IconStore("demonhunter.vengeance.single", td)
            self.assertEqual(set(SKILLS), set(store.entries))
            self.assertEqual(store.filename("fracture"), "263642.png")
            self.assertEqual(store.filename("spirit_bomb"), "247454.png")
            self.assertEqual(store.filename("soul_cleave"), "228477.png")
            self.assertEqual(store.filename("fiery_brand"), "204021.png")
            self.assertEqual(store.filename("metamorphosis"), "187827.png")
            self.assertEqual(store.filename("reavers_glaive"), "1283344.png")

    def test_combined_pack_preserves_specialization_ids(self):
        png = base64.b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk"
            "+A8AAQUBAScY42YAAAAASUVORK5CYII="
        )
        with tempfile.TemporaryDirectory() as td:
            havoc = IconStore("demonhunter.havoc.single", td)
            vengeance = IconStore("demonhunter.vengeance.single", td)
            ids = {v["spellId"] for v in vengeance.entries.values()}
            others = {v["spellId"] for v in havoc.entries.values()}
            self.assertEqual(ids & others, {232893, 258920})
            path = Path(td) / "both.zip"
            with zipfile.ZipFile(path, "w") as archive:
                for number in ids | others:
                    archive.writestr(f"icons/{number}.png", png)
            pack = IconPack(td)
            self.assertEqual(pack.install(path, png_dimensions), len(ids | others))
            self.assertEqual(pack.load_many(ids), dict.fromkeys(ids, png))
            self.assertEqual(pack.load_many(others), dict.fromkeys(others, png))


if __name__ == "__main__":
    unittest.main()
