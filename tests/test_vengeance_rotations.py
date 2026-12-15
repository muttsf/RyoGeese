"""Offline retail import, reservation and hold tests. No local profile required."""
from dataclasses import replace
from itertools import product
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
from vengeance.profile import parse, decode_talents
from vengeance.priority import NAMES, decide

# 12.1.7 https://www.method.gg/guides/vengeance-demon-hunter/talents
ANNI_RAID = 'CUkAAAAAAAAAAAAAAAAAAAAAAAAMjZmZMzMjMzMYWMzMjBjZGzYGzMDzMzM2MzsNGAAAAAAAIgZmxGAAAAGMmZmZ2abmZGAYAAAAMA'
AR_RAID = 'CUkAAAAAAAAAAAAAAAAAAAAAAAAMjZmZMzMjMzMYWMzMjBjZGzYGzMDzMzM2MzsNGAAAAwsNDGGLLMhhZmxCAAAAGMAEgZGgBAAAwA'
ANNI_KEYS = 'CUkAAAAAAAAAAAAAAAAAAAAAAAAMjZmZMMzkZmB2MjZwMjZGzMzMzYwMzM2YmtxwAAAAAAAIgZmZ2AAAAwAzMzMzWbzMzAADAAAgB'
AR_KEYS = 'CUkAAAAAAAAAAAAAAAAAAAAAAAAMjZmZMMzkZmB2MjZwMjZGzMzMzYwMzM2YmtxwAAAAwsNDGGLLMhhZmZWAAAAwADgAMzAMAAAAG'
# SimC b89849b9 MID2_Demon_Hunter_Vengeance, and one defensive swap.
MID2 = 'CUkAAAAAAAAAAAAAAAAAAAAAAAAYMzMjZmZkZmZY2MzMjBjZGzYmZGDzYmx2YmtxAAAAAAAABMzM2AAAAwgxMzMzSbzMzAgBAAAgB'
RECOMMENDED = 'CUkAAAAAAAAAAAAAAAAAAAAAAAAYMzMjZmZkZmBzmZmZMYMzYGzMzYYmZmx2YmtxAAAAAAAABMzM2AAAAwgxMzMzSbzMzAgBAAAgB'


def export(code, gear=''):
    return (f'# WoW 12.1.7.71319, TOC 120107\ndemonhunter="DHT"\nlevel=90\n'
            f'spec=vengeance\ntalents={code}\n{gear}')


def frame(**changes):
    return {'player.input_context': 1, 'target.attackable': True, 'player.channeling': False,
            'fury': 75, 'soul_fragments': 3, 'fracture.charges': 1,
            'cooldown.spirit_bomb.remains': 15, 'gcd.max': 1.25, 'gcd.remains': 0,
            'buff.voidfall_building.stack': 0, 'buff.voidfall_spending.stack': 0,
            'buff.metamorphosis.up': False, 'buff.untethered_rage.remains': 0,
            'buff.untethered_rage.up': False, 'dot.fiery_brand.remains': 0,
            'buff.fiery_brand.remains': 0, 'fiery_brand.charges': 2,
            'buff.reavers_glaive.up': False, 'buff.rending_strike.up': False,
            'buff.glaive_flurry.up': False, **changes}


def buttons(*ready):
    return {key: key in ready for key in NAMES}


class ImportTests(unittest.TestCase):
    def test_both_trees_and_variants(self):
        for code in (ANNI_RAID, AR_RAID, ANNI_KEYS, AR_KEYS, RECOMMENDED):
            with self.subTest(code=code):
                p = parse(export(code))
                self.assertEqual(p.hero, 'aldrachi_reaver' if code in (AR_RAID, AR_KEYS) else 'annihilator')
                self.assertEqual(p.max_souls, 6)
                self.assertEqual(p.max_cleave, 3)
                self.assertTrue({'feed_the_demon', 'down_in_flames', 'spirit_bomb'}.issubset(p.talents))
                self.assertEqual('soul_carver' in p.talents, code in (ANNI_RAID, AR_RAID))
                self.assertEqual('art_of_the_glaive' in p.talents, p.hero == 'aldrachi_reaver')
                self.assertEqual('voidfall' in p.talents, p.hero == 'annihilator')
                self.assertEqual('last_resort' in p.talents, code in (ANNI_KEYS, AR_KEYS, RECOMMENDED))
        original = decode_talents(MID2)[1]
        target = decode_talents(RECOMMENDED)[1]
        self.assertEqual(original - target, {'retaliation'})
        self.assertEqual(target - original, {'feed_the_demon'})

    def test_gear_uses_vengeance_bonuses(self):
        gear = ('head=,id=271537\nhands=,id=271538\nchest=,id=271540\n'
                'legs=,id=271536\nshoulders=,id=271535\n')
        p = parse(export(RECOMMENDED, gear))
        self.assertEqual(p.set_pieces, 5)
        self.assertEqual(p.season_set.effects, (1296613, 1296614))
        self.assertIsNone(parse(export(RECOMMENDED)).set_pieces)

    def test_invalid_exports(self):
        ok = export(RECOMMENDED)
        for bad in (ok[:-10], ok + 'copy=Second', ok + 'spec=havoc', ok.replace('vengeance', 'havoc'),
                    ok.replace('12.1.7.', '12.1.5.').replace('120107', '120105'),
                    ok.replace(RECOMMENDED, 'A' * 100), ok + 'talents=' + MID2):
            with self.assertRaises(ValueError):
                parse(bad)


class RotationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p = parse(export(RECOMMENDED))
        cls.ar = parse(export(AR_RAID))

    def test_approach_uses_aura_without_spending_major_cooldowns(self):
        f = frame(**{'player.input_context': 0, 'fury': 0, 'soul_fragments': 0})
        for p, hold in product((self.p, self.ar), (True, False)):
            for enabled, expected in [
                (('immolation_aura', 'fracture', 'sigil_of_flame'), 'immolation_aura'),
                (('fracture', 'sigil_of_flame'), 'sigil_of_flame'),
                (('fracture',), 'fracture'), ((), '')]:
                ready = buttons('fiery_brand', 'metamorphosis', 'spirit_bomb', *enabled)
                self.assertEqual(decide(p, f, ready, hold=hold).skill, expected)

    def test_approach_does_not_bypass_pause_conditions(self):
        f = frame(**{'player.input_context': 0})
        for change in ({'player.input_context': n} for n in [None, False, 2, 3, 4, 5]):
            self.assertFalse(decide(self.p, {**f, **change}, buttons(*NAMES)).skill)
        for key in ('target.attackable', 'player.channeling'):
            for val in (None, key == 'player.channeling'):
                self.assertFalse(decide(self.p, {**f, key: val}, buttons(*NAMES)).skill)

    def test_first_bomb_and_immediate_manual_reset(self):
        ready = buttons('fracture', 'soul_cleave', 'spirit_bomb', 'metamorphosis')
        self.assertEqual(decide(self.p, frame(soul_fragments=6), ready).skill, 'spirit_bomb')
        post = frame(soul_fragments=0)
        ready['spirit_bomb'] = False
        self.assertEqual(decide(self.p, post, ready).skill, 'metamorphosis')
        reset = frame(soul_fragments=3, **{'buff.metamorphosis.up': True, 'cooldown.spirit_bomb.remains': 0})
        self.assertEqual(decide(self.p, reset, ready).skill, 'fracture')
        reset.update(soul_fragments=6)
        ready['spirit_bomb'] = True
        self.assertEqual(decide(self.p, reset, ready).skill, 'spirit_bomb')

    def test_reservation_with_charges(self):
        ready = buttons('fracture', 'soul_cleave', 'immolation_aura', 'felblade')
        for souls, cd, charges, skill in ((4, 1, 1, 'fracture'), (6, 1, 1, 'immolation_aura'),
                                          (2, 2, 2, 'fracture'), (6, 10, 1, 'soul_cleave'),
                                          (6, 4, 2, 'soul_cleave'), (6, 4, 1, 'soul_cleave'),
                                          (5, 4, 1, 'immolation_aura')):
            f = frame(soul_fragments=souls, **{'cooldown.spirit_bomb.remains': cd,
                                              'fracture.charges': charges, 'gcd.max': 1})
            with self.subTest(souls=souls, cd=cd, charges=charges):
                self.assertEqual(decide(self.p, f, ready).skill, skill)
        f = frame(soul_fragments=6, fury=39, **{'cooldown.spirit_bomb.remains': 0, 'gcd.max': None})
        self.assertEqual(decide(self.p, f, ready).skill, 'felblade')

    def test_felblade_does_not_shorten_the_next_cleave_and_fracture(self):
        ready = buttons('soul_cleave', 'fracture', 'fiery_brand', 'throw_glaive')
        f = frame(fury=96, soul_fragments=5, **{'cooldown.spirit_bomb.remains': 2,
                  'fiery_brand.charges': 1, 'gcd.max': .5, 'gcd.remains': .038})
        self.assertEqual(decide(self.p, f, ready).wait_status, '留魂等炸弹')
        # Keep the real remainder for the current action. Do not count a
        # short GCD as the duration of two future ordinary actions.
        for duration in (.5, 1.2, 1.292, 1.35, None):
            self.assertNotEqual(decide(self.p, {**f, 'gcd.max': duration}, ready).skill, 'soul_cleave')
        ready['spirit_bomb'] = True
        self.assertEqual(decide(self.p, {**f, 'cooldown.spirit_bomb.remains': 0}, ready).skill,
                         'spirit_bomb')
        # Normal hasted window in which a cleave followed by a fracture did fit.
        normal = frame(fury=112, soul_fragments=4, **{'buff.metamorphosis.up': True,
                       'cooldown.spirit_bomb.remains': 4, 'gcd.max': 1.325, 'gcd.remains': .637})
        self.assertEqual(decide(self.p, normal, buttons('fracture', 'soul_cleave', 'felblade')).skill,
                         'soul_cleave')

    def test_bank_souls_with_brand_before_bomb(self):
        ready = buttons('soul_cleave', 'fiery_brand', 'throw_glaive')
        f = frame(fury=109, soul_fragments=4, **{'cooldown.spirit_bomb.remains': 2,
                  'fiery_brand.charges': 1, 'fracture.charges': 0, 'gcd.max': None})
        self.assertEqual(decide(self.p, f, ready).skill, 'fiery_brand')
        self.assertFalse(decide(self.p, f, ready, hold=True).skill)
        for delta in ({'dot.fiery_brand.remains': 5}, {'buff.fiery_brand.remains': 2},
                      {'fiery_brand.charges': 0}, {'fiery_brand.charges': None},
                      {'cooldown.spirit_bomb.remains': 1}, {'cooldown.spirit_bomb.remains': None},
                      {'gcd.remains': .65}, {'gcd.remains': None}, {'gcd.max': .5}):
            with self.subTest(delta=delta):
                self.assertNotEqual(decide(self.p, {**f, **delta}, ready).skill, 'fiery_brand')
        ready['fracture'] = True
        f.update({'fracture.charges': 1, 'fury': 120, 'gcd.max': 1.292, 'gcd.remains': .004})
        self.assertEqual(decide(self.p, f, ready).skill, 'fiery_brand')
        self.assertEqual(decide(self.p, f, ready, hold=True).skill, 'fracture')
        self.assertNotEqual(decide(self.ar, f, ready).skill, 'fiery_brand')
        self.assertNotEqual(decide(self.p, {**f, 'soul_fragments': 5}, ready, hold=True).skill,
                            'fracture')

    def test_sigils_fill_early_and_final_second_stays_clear(self):
        ready = buttons('sigil_of_flame', 'felblade', 'soul_cleave')
        f = frame(fury=62, soul_fragments=4, **{'cooldown.spirit_bomb.remains': 2,
                  'fracture.charges': 0, 'gcd.max': 1.292, 'gcd.remains': .496})
        self.assertEqual(decide(self.p, f, ready).skill, 'sigil_of_flame')
        f.update({'cooldown.spirit_bomb.remains': 1, 'soul_fragments': 6,
                  'gcd.max': None, 'gcd.remains': 0, 'fury': 81})
        ready['felblade'] = False
        self.assertFalse(decide(self.p, f, ready).skill)

    def test_full_souls_after_a_manual_channel(self):
        f = frame(fury=32, soul_fragments=6, **{'cooldown.spirit_bomb.remains': 6,
                  'buff.metamorphosis.up': True, 'gcd.max': None})
        ready = buttons('felblade', 'fracture')
        self.assertFalse(decide(self.p, {**f, 'player.channeling': True}, ready).skill)
        self.assertEqual(decide(self.p, f, ready).skill, 'felblade')
        self.assertEqual(decide(self.p, f, {**ready, 'felblade': False}).skill, 'fracture')
        # A recently pressed button can still look usable during the short GCD.
        f.update({'soul_fragments': 0, 'fury': 54, 'gcd.max': .5, 'gcd.remains': .272})
        self.assertFalse(decide(self.p, f, buttons('felblade')).skill)

    def test_unknown_and_one_second_are_not_zero(self):
        f = frame(soul_fragments=6, **{'cooldown.spirit_bomb.remains': None})
        ready = buttons('soul_cleave', 'immolation_aura', 'metamorphosis')
        self.assertEqual(decide(self.p, f, ready).skill, 'immolation_aura')
        f['cooldown.spirit_bomb.remains'] = 1
        ready = buttons('soul_cleave', 'metamorphosis')
        self.assertEqual(decide(self.p, f, ready).wait_status, '留魂等炸弹')
        f['soul_fragments'] = None
        self.assertFalse(decide(self.p, f, ready).skill)

    def test_five_does_not_wait_for_maximum(self):
        ready = buttons('soul_cleave', 'spirit_bomb', 'immolation_aura')
        f = frame(soul_fragments=5, **{'fracture.recharge': 1})
        for recharge in (None, 1, 4):
            f['fracture.recharge'] = recharge
            for available in (False, True):
                ready['fracture'] = available
                self.assertEqual(decide(self.p, f, ready).rule, 'flex_bomb')
        less = replace(self.p, talents=self.p.talents - {'untethered_rage_2'})
        self.assertEqual(less.max_souls, 5)
        self.assertEqual(decide(less, f, ready).rule, 'full_bomb')

    def test_four_on_an_affordable_fracture_or_spend_now(self):
        f = frame(soul_fragments=4, fury=94, **{'cooldown.spirit_bomb.remains': 0})
        ready = buttons('spirit_bomb', 'fracture', 'immolation_aura', 'sigil_of_flame', 'throw_glaive')
        for code in (RECOMMENDED, ANNI_RAID, ANNI_KEYS):
            p = parse(export(code))
            self.assertEqual(decide(p, f, ready).skill, 'fracture')
            for changes in ({'fury': 95}, {'fury': 118}, {'buff.metamorphosis.up': True},
                            {'dot.fiery_brand.remains': 2}, {'dot.fiery_brand.remains': 3, 'gcd.remains': .6}):
                with self.subTest(code=code, changes=changes):
                    self.assertEqual(decide(p, {**f, **changes}, ready).skill, 'spirit_bomb')
            for available in (False, None):
                self.assertEqual(decide(p, f, {**ready, 'fracture': available}).skill, 'spirit_bomb')
            self.assertEqual(decide(p, {**f, 'dot.fiery_brand.remains': 8}, ready).skill, 'fracture')
        for code in (AR_RAID, AR_KEYS):
            self.assertEqual(decide(parse(export(code)), {**f, 'fury': 118}, ready).skill, 'fracture')

    def test_meteor_combo_requires_confirmed_spending_stacks_and_both_costs(self):
        ready = buttons('spirit_bomb', 'soul_cleave', 'fracture', 'throw_glaive', 'felblade')
        f = frame(soul_fragments=3, fury=75, **{'buff.voidfall_spending.stack': 3,
                  'cooldown.spirit_bomb.remains': 0})
        self.assertEqual(decide(self.p, f, ready).rule, 'meteor_bomb')
        for change in ({'fury': 74}, {'soul_fragments': 2}, {'buff.voidfall_spending.stack': None},
                       {'buff.voidfall_spending.stack': 2},
                       {'buff.voidfall_spending.stack': 0, 'buff.voidfall_building.stack': 3}):
            self.assertNotEqual(decide(self.p, {**f, **change}, ready).skill, 'spirit_bomb')
        for p in (self.ar, replace(self.p, talents=self.p.talents - {'meteoric_fall'})):
            self.assertNotEqual(decide(p, f, ready).skill, 'spirit_bomb')
        after = {**f, 'cooldown.spirit_bomb.remains': 21, 'soul_fragments': 0}
        ready['spirit_bomb'] = False
        for fury in (30, 34, 35, 40):
            self.assertEqual(decide(self.p, {**after, 'fury': fury}, ready).skill == 'soul_cleave', fury >= 35)
        for landed in (1, 2):
            self.assertEqual(decide(self.p, {**after, 'fury': 35, 'soul_fragments': landed},
                                    {**ready, 'fiery_brand': True}).skill, 'soul_cleave')
        self.assertNotEqual(decide(self.p, {**after, 'fury': 35}, {**ready, 'soul_cleave': None}).skill,
                            'soul_cleave')

    def test_replacements_for_throw_glaive(self):
        f = frame(fury=86, **{'cooldown.spirit_bomb.remains': 0, 'fracture.charges': 0})
        ready = buttons('spirit_bomb', 'sigil_of_flame', 'sigil_of_spite', 'felblade', 'throw_glaive')
        self.assertEqual(decide(self.p, f, ready).skill, 'sigil_of_flame')
        self.assertEqual(decide(self.p, f, {**ready, 'sigil_of_flame': False}).skill, 'sigil_of_spite')
        ready['sigil_of_spite'] = False
        ready['sigil_of_flame'] = ready['spirit_bomb'] = False
        f.update({'cooldown.spirit_bomb.remains': 2, 'fury': 108})
        self.assertEqual(decide(self.p, f, ready).skill, 'felblade')
        ready['felblade'] = False
        self.assertFalse(decide(self.p, f, ready).skill)
        ready['soul_cleave'] = True
        f.update({'cooldown.spirit_bomb.remains': 4, 'soul_fragments': 1})
        self.assertEqual(decide(self.p, f, ready).skill, 'soul_cleave')
        f['cooldown.spirit_bomb.remains'] = 1
        self.assertFalse(decide(self.p, f, ready).skill)

    def test_pause_and_free_meta(self):
        ready = buttons('metamorphosis', 'fiery_brand', 'fracture')
        f = frame(**{'buff.untethered_rage.up': True, 'buff.untethered_rage.remains': 6})
        self.assertEqual(decide(self.p, f, ready, hold=True).rule, 'free_meta')
        for remain in (0, 1, 2, None):
            f['buff.untethered_rage.remains'] = remain
            self.assertEqual(decide(self.p, f, ready, hold=True).skill, 'fracture')
        f.update({'buff.voidfall_building.stack': None, 'buff.voidfall_spending.stack': None,
                  'buff.untethered_rage.up': None, 'buff.metamorphosis.up': None})
        ready['fiery_brand'] = False
        self.assertEqual(decide(self.p, f, ready).rule, 'regular_meta')
        f['player.channeling'] = True
        self.assertFalse(decide(self.p, f, ready).skill)

    def test_last_brand_and_voidfall(self):
        f = frame(**{'fiery_brand.charges': 1, 'buff.voidfall_spending.stack': 3})
        ready = buttons('metamorphosis', 'fiery_brand', 'soul_cleave')
        self.assertEqual(decide(self.p, f, ready).skill, 'fiery_brand')
        f['dot.fiery_brand.remains'] = 7
        self.assertEqual(decide(self.p, f, ready).rule, 'spend_voidfall')
        f['dot.fiery_brand.remains'] = 0
        self.assertEqual(decide(self.p, f, ready, hold=True).skill, 'soul_cleave')

    def test_aldrachi_combo_and_optional_generators(self):
        ready = buttons('reavers_glaive', 'fracture', 'soul_cleave')
        f = frame(**{'buff.reavers_glaive.up': True})
        self.assertEqual(decide(self.ar, f, ready).skill, 'reavers_glaive')
        f.update({'buff.reavers_glaive.up': False, 'buff.rending_strike.up': True,
                  'buff.glaive_flurry.up': True})
        self.assertEqual(decide(self.ar, f, ready).skill, 'fracture')
        f['buff.rending_strike.up'] = False
        self.assertEqual(decide(self.ar, f, ready).skill, 'soul_cleave')
        f = frame(soul_fragments=0)
        ready = buttons('soul_carver', 'fracture')
        self.assertEqual(decide(self.ar, f, ready).skill, 'soul_carver')
        self.assertEqual(decide(self.p, f, ready).skill, 'fracture')

    def test_no_manual_casts_or_unconfirmed_buttons(self):
        self.assertFalse({'demon_spikes', 'fel_devastation'} & set(NAMES))
        for p, souls, fury, cd, meta, hold in product((self.ar, self.p), range(7),
                (0, 29, 30, 39, 40, 75, 100), (None, 0, 1, 3, 10), (False, True), (False, True)):
            f = frame(soul_fragments=souls, fury=fury,
                      **{'cooldown.spirit_bomb.remains': cd, 'buff.metamorphosis.up': meta})
            ready = buttons(*NAMES)
            ready['spirit_bomb'] = cd == 0 and souls > 0 and fury >= 40
            ready['fiery_brand'] = None
            ready['metamorphosis'] = not meta
            ready['fel_devastation'] = ready['demon_spikes'] = True
            skill = decide(p, f, ready, hold=hold).skill
            if skill:
                self.assertIs(ready[skill], True)
                self.assertIn(skill, NAMES)
            if hold:
                self.assertNotEqual(skill, 'metamorphosis')
            if cd in (0, 1, None):
                self.assertNotEqual(skill, 'soul_cleave')
            if cd == 0 and souls == 6 and fury >= 40:
                self.assertEqual(skill, 'spirit_bomb')


if __name__ == '__main__':
    unittest.main()
