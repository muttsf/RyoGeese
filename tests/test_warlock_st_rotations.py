"""Warlock 12.1.7, synthetic current frames and public single-target fixtures."""
from dataclasses import replace
from itertools import product
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
from warlock_st.frame import observe, layout
from warlock_st.priority import NAMES, BURST, decide
from warlock_st.profile import parse

# Method single target, 2026-12-10.
# https://www.method.gg/guides/destruction-warlock/talents
# https://www.method.gg/guides/affliction-warlock/talents
DEST_HC = 'CsQAAAAAAAAAAAAAAAAAAAAAAwMmZmpZbMMzMmtZxMzMLGjFzAAgZmxMzsZBGYWMaMDgZL2YAAgxAjNAgZGYmxMDAAAzMzAAwYYA'
AFF_SH = 'CkQAAAAAAAAAAAAAAAAAAAAAAwMzMzoZjhZmZmlBAAYmZZ2mZmFzAAjttBGwAmhlADbDAAAzAAAYmZMjZGDDzYmZGDmZmBAYGYA'
# SimC b89849b9 profiles/MID2
DEST_DIA = 'CsQAAAAAAAAAAAAAAAAAAAAAAwMmZGNLMzmZmZWmFzMzsYMWMDAAmZGzMzCYMjhFyAbDL0YhBAAGDM2AwMDwYGzYDAAwMzMAAMGG'
AFF_HC = 'CkQAAAAAAAAAAAAAAAAAAAAAAwMzMzoZhhZmZmlBAAYmZZWmZmlxAAWgBmFjGzAysBWGAAAmBAAmZAzMjxYGmZMzMGMzMzAAmBG'
AFF_SH_GRASP = 'CkQAAAAAAAAAAAAAAAAAAAAAAwMzMzoZhhZmZmlBAAYmZZ2mZmFzAAjllBGwEMDbBG2GAAAmBAAwMDzMjBzwMzMzMGMzMzAAGwA'


def build(code):
    spec = 'destruction' if code.startswith('CsQ') else 'affliction'
    return parse(f'# WoW 12.1.7.71319, TOC 120107\nwarlock="Test"\nlevel=90\n'
                 f'spec={spec}\ntalents={code}\n', spec)


def frame(**changes):
    return {'target.attackable': True, 'player.input_context': 1, 'player.moving': False,
            'player.casting': False, 'player.channeling': False, 'soul_shard': 3,
            'gcd.max': 1.2, 'gcd.remains': 0., 'dot.corruption.up': True,
            'dot.wither.up': True, 'dot.wither.remains': 15, 'dot.corruption.remains': 12,
            'dot.agony.remains': 15, 'dot.immolate.remains': 13, 'buff.nightfall.stack': 0,
            'buff.shard_instability.stack': 0, 'buff.malevolence.remains': 0,
            'buff.backdraft.stack': 0, 'conflagrate.charges': 1, 'target.health.pct': 85,
            'buff.cascading_calamity.remains': 0, 'buff.fiendish_cruelty.remains': 0, **changes}


def choose(p, ready, hold=False, **changes):
    return decide(p, frame(**changes), {k: k in ready.split() for k in NAMES[p.spec]}, hold)


class WarlockRotation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.hc = build(DEST_HC)
        cls.dia = build(DEST_DIA)
        cls.sh = build(AFF_SH)
        cls.ahc = build(AFF_HC)
        cls.sg = build(AFF_SH_GRASP)

    def test_imported_trees(self):
        for p, hero in ((self.hc, 'hellcaller'), (self.dia, 'diabolist'),
                        (self.sh, 'soul_harvester'), (self.ahc, 'hellcaller')):
            self.assertEqual(p.hero, hero)
            self.assertEqual(set(NAMES[p.spec]), set(layout(p.spec)[2]))
        self.assertIn('absolute_corruption', self.sh.talents)
        self.assertIn('drain_soul', self.sh.talents)
        self.assertNotIn('malefic_grasp', self.sh.talents)
        self.assertIn('malefic_grasp', self.sg.talents)

    def test_hero_dot_and_openers(self):
        dest = 'soul_fire immolate wither incinerate'
        self.assertEqual(choose(self.hc, dest, **{'player.input_context': 0}).skill, 'soul_fire')
        self.assertEqual(choose(self.sh, 'haunt agony', **{'player.input_context': 0}).skill, 'haunt')
        for p, dot in ((self.hc, 'wither'), (self.dia, 'immolate')):
            self.assertEqual(choose(p, 'immolate wither incinerate',
                                    **{'dot.' + dot + '.remains': 0}).skill, dot)
        self.assertEqual(choose(self.dia, 'immolate chaos_bolt', **{'dot.immolate.remains': 5}).skill, 'immolate')
        p = replace(self.dia, talents=self.dia.talents | {'internal_combustion'})
        self.assertEqual(choose(p, 'immolate chaos_bolt', **{'dot.immolate.remains': 7}).skill, 'immolate')

    def test_shards_and_procs(self):
        for shards in (4.5, 4.9, 5.0):
            r = choose(self.hc, 'chaos_bolt conflagrate incinerate soul_fire', soul_shard=shards)
            self.assertEqual(r.skill, 'chaos_bolt')
        self.assertEqual(choose(self.hc, 'chaos_bolt conflagrate incinerate', soul_shard=1.9).skill, 'conflagrate')
        self.assertEqual(choose(self.dia, 'chaos_bolt incinerate', **{'buff.demonic_art.up': True}).skill, 'chaos_bolt')
        self.assertEqual(choose(self.dia, 'chaos_bolt incinerate', **{'buff.ritual_of_mother.remains': 2}).skill, 'chaos_bolt')
        self.assertEqual(choose(self.dia, 'ruination', soul_shard=0).skill, 'ruination')
        self.assertEqual(choose(self.dia, 'infernal_bolt chaos_bolt', soul_shard=1).skill, 'infernal_bolt')
        self.assertEqual(choose(self.dia, 'infernal_bolt chaos_bolt', soul_shard=4).skill, 'chaos_bolt')
        self.assertEqual(choose(self.hc, 'shadowburn incinerate', soul_shard=0,
                                **{'buff.fiendish_cruelty.remains': 5}).skill, 'shadowburn')
        self.assertNotEqual(choose(self.hc, 'shadowburn incinerate', **{'target.health.pct': None}).skill, 'shadowburn')

    def test_hold_and_missing_dot(self):
        d = 'summon_infernal malevolence incinerate chaos_bolt'
        self.assertEqual(choose(self.hc, d).skill, 'summon_infernal')
        self.assertEqual(choose(self.hc, d, True, soul_shard=5).skill, 'chaos_bolt')
        self.assertEqual(choose(self.hc, d, **{'dot.wither.remains': None}).skill, 'incinerate')
        a = 'summon_darkglare dark_harvest malevolence unstable_affliction shadow_bolt'
        self.assertEqual(choose(self.ahc, a).skill, 'summon_darkglare')
        self.assertEqual(choose(self.ahc, a, True).skill, 'unstable_affliction')
        self.assertNotIn(choose(self.ahc, a, **{'dot.wither.up': None}).skill, BURST)

    def test_permanent_dots(self):
        for p, dot in ((self.sh, 'corruption'), (self.ahc, 'wither')):
            for flag in (True, False, None):
                r = choose(p, 'corruption wither unstable_affliction',
                           **{'dot.' + dot + '.up': flag, 'dot.' + dot + '.remains': None})
                self.assertEqual(r.skill == dot, flag is False)
        p = replace(self.sh, talents=self.sh.talents - {'absolute_corruption'})
        self.assertEqual(choose(p, 'corruption drain_soul', **{'dot.corruption.remains': 2}).skill, 'corruption')
        self.assertEqual(choose(self.sh, 'agony corruption', **{'dot.agony.remains': 0}).skill, 'agony')

    def test_harvest_and_ua(self):
        ready = 'unstable_affliction dark_harvest drain_soul'
        self.assertEqual(choose(self.sh, ready, soul_shard=0).skill, 'dark_harvest')
        self.assertEqual(choose(self.sh, ready, soul_shard=3).skill, 'unstable_affliction')
        self.assertEqual(choose(self.sh, ready, soul_shard=5).skill, 'unstable_affliction')
        self.assertEqual(choose(self.sh, ready, soul_shard=0,
                                **{'buff.shard_instability.stack': 2}).skill, 'unstable_affliction')
        self.assertEqual(choose(self.sh, ready, soul_shard=None).skill, 'drain_soul')
        self.assertEqual(choose(self.ahc, 'malevolence unstable_affliction shadow_bolt').skill, 'malevolence')
        self.assertEqual(choose(self.ahc, 'unstable_affliction shadow_bolt',
                                **{'buff.cascading_calamity.remains': 4}).skill, 'shadow_bolt')
        self.assertEqual(choose(self.ahc, 'unstable_affliction shadow_bolt',
                                **{'buff.nightfall.stack': 2}).skill, 'shadow_bolt')

    def test_set_gated_seed(self):
        ready = 'unstable_affliction seed_of_corruption'
        suit = replace(self.sg.season_set, confirmed=4, unknown_slots=())
        p = replace(self.sg, talents=self.sg.talents | {'siphon_life'}, season_set=suit)
        for candidate in (self.sg, replace(p, season_set=self.sg.season_set), p):
            r = choose(candidate, ready, **{'buff.shard_instability.stack': 1})
            self.assertEqual(r.skill == 'seed_of_corruption', candidate is p)

    def test_channels(self):
        active = {'player.channeling': True, 'player.channel_kind': 'dark_harvest'}
        self.assertFalse(choose(self.sh, 'agony unstable_affliction', **active).skill)
        active['player.channel_kind'] = 'drain_soul'
        self.assertFalse(choose(self.sh, 'drain_soul', soul_shard=0, **active).skill)
        r = choose(self.sh, 'agony drain_soul', **active, **{'dot.agony.remains': 1})
        self.assertEqual((r.skill, r.hint), ('agony', '跳完再接'))
        self.assertEqual(choose(self.sg, 'malefic_grasp', soul_shard=0).skill, 'malefic_grasp')
        self.assertFalse(choose(self.sh, 'malefic_grasp', soul_shard=0).skill)

    def test_cast_guard(self):
        active = {'player.casting': True, 'player.cast_kind': 'soul_fire', 'dot.wither.remains': 0}
        r = choose(self.hc, 'soul_fire wither conflagrate', **active)
        self.assertEqual((r.skill, r.hint), ('conflagrate', '读完再按'))
        active['player.cast_kind'] = 'chaos_bolt'
        self.assertNotEqual(choose(self.hc, 'chaos_bolt incinerate', soul_shard=5, **active).skill, 'chaos_bolt')
        active['player.cast_kind'] = None
        self.assertFalse(choose(self.sh, 'unstable_affliction drain_soul', **active).skill)
        self.assertFalse(choose(self.hc, 'incinerate', **{'player.moving': True}).skill)
        self.assertEqual(choose(self.sh, 'unstable_affliction', soul_shard=0,
                                **{'player.moving': True, 'buff.shard_instability.stack': 1}).skill, 'unstable_affliction')

    def test_observe_and_decide(self):
        for p, spell in ((self.hc, 'chaos_bolt'), (self.sh, 'unstable_affliction')):
            schema, kinds, skills = layout(p.spec)
            values = {'target.attackable': '1', 'player.input_context': '1', 'player.casting': '0',
                      'player.channeling': '0', 'soul_shards': '50', 'soul_shards.max': '50',
                      spell + '.available': '1', spell + '.cooldown': 'OK'}
            packet = {'faults': [], 'facts': [
                {'name': key, 'scope': schema, 'status': 'known' if key in values else 'unknown',
                 'value': values.get(key)} for key in kinds]}
            self.assertEqual(decide(p, *observe(packet, p.spec)).skill, spell)

    def test_ready_only_and_no_held_cooldowns(self):
        for p, shards, flag, hold, moving, context in product(
                (self.hc, self.dia, self.sh, self.ahc), (0, 0.9, 1, 1.9, 2, 3, 4.5, 5, None),
                (False, True, None), (False, True), (False, True), (0, 1, 3, 4, None)):
            ready = {key: flag for key in NAMES[p.spec]}
            f = frame(soul_shard=shards, **{'player.input_context': context, 'player.moving': moving})
            a = decide(p, f, ready, hold)
            if a.skill:
                self.assertIs(ready[a.skill], True)
                self.assertIn(context, (0, 1))
                if hold:
                    self.assertNotIn(a.skill, BURST)
                if a.skill == 'chaos_bolt':
                    self.assertGreaterEqual(shards, 2)
                if a.skill == 'unstable_affliction':
                    self.assertGreaterEqual(shards, 1)


if __name__ == '__main__':
    unittest.main()
