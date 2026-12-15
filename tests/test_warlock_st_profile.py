"""12.1.7 single-character import and set detection for both Warlock specs."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
from warlock_st.profile import parse, decode_talents

# https://www.method.gg/guides/destruction-warlock/talents
# https://www.method.gg/guides/affliction-warlock/talents
DEST = 'CsQAAAAAAAAAAAAAAAAAAAAAAwMmZmpZbMMzMmtZxMzMLGjFzAAgZmxMzsZBGYWMaMDgZL2YAAgxAjNAgZGYmxMDAAAzMzAAwYYA'
AFF = 'CkQAAAAAAAAAAAAAAAAAAAAAAwMzMzoZjhZmZmlBAAYmZZ2mZmFzAAjttBGwAmhlADbDAAAzAAAYmZMjZGDDzYmZGDmZmBAYGYA'
WORN = "head=,id=271546\nshoulders=,id=271544\nhands=,id=271547\nlegs=,id=271545\nchest=empty\n"


def actor(spec, code):
    return f'# WoW 12.1.7.71319, TOC 120107\nwarlock="Test"\nlevel=90\nspec={spec}\ntalents={code}\n'


class WarlockImport(unittest.TestCase):
    def test_season_set_per_spec(self):
        for spec, code, hero in [('affliction', AFF, 'soul_harvester'), ('destruction', DEST, 'hellcaller')]:
            p = parse(actor(spec, code) + WORN, spec)
            self.assertEqual((p.hero, p.set_pieces), (hero, 4))
            self.assertTrue(p.season_set.active(4))
            self.assertEqual(len(p.season_set.effects), 2)
            unknown = parse(actor(spec, code), spec)
            self.assertIsNone(unknown.season_set.active(4))
            self.assertFalse(unknown.season_set.effects)

    def test_incompatible_exports(self):
        text = actor('affliction', AFF)
        for data in (text.replace('12.1.7.71319, TOC 120107', '12.1.5.69000, TOC 120105'),
                     text.replace('level=90', 'level=89'), text.replace(AFF, DEST),
                     text + 'mage="Other"\n', text + WORN + 'shoulder=,id=271544\n',
                     text + 'head=,id=271547\n', text + 'spec=affliction\n', text.replace(AFF, AFF[:-12])):
            with self.assertRaises(ValueError):
                parse(data, 'affliction')
        with self.assertRaises(ValueError):
            parse(text, 'destruction')

    def test_invalid_code(self):
        for broken in (DEST + 'AA', DEST[:-4], AFF, DEST + '?', '', None):
            with self.assertRaises(ValueError):
                decode_talents(broken, 'destruction')
