"""Run with python -B -m unittest discover -s tests -p test_evoker_rotations.py."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
from augmentation import priority as aug
from augmentation.profile import parse as augmentation, decode_talents
from flameshaper import priority as dev
from flameshaper.profile import parse as devastation

# Method 12.1.7 (https://www.method.gg/guides/augmentation-evoker/talents).
CHRONO = "CEcBAAAAAAAAAAAAAAAAAAAAAMMzMbzMzgZYmZZGzMjZ2AAAAAAAAYmhZGYM1YmZGAAAAMjZMmZWGzMwMMwYGLsADMDDNwCGzMzAAD"
AUG_SC = "CEcBAAAAAAAAAAAAAAAAAAAAAMMzMbjZmxyMYmlZMzMmBAAAAAAAAzMMmBjpGzMzAAAAgZMjxMzyYmBmZzYwCsMGGbDgZQshxAzMAG"
# Pickorban exports may include inactive hero allocations and a nonzero tree hash.
# https://pickorban.com/games/wow/builds/augmentation-evoker
SAVED_BOTH = "CEcBPJc41CfcseY0baneJ1IHrNMzMbzMzMWGYmlZMzMmBAAAAAAAAmhxMYM1YmZGAAAAYmZmxMz2YmBmZzYYWmxyysMMzywMMz0IWwYMzMzAYA"
# SimC b89849b9 profiles/MID1/MID1_Evoker_Devastation{_FS,}.simc.
FLAME = "CsbBAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAgZmZwMDGMgBjZamZmJjxyMzMzwMzMzAmxMzYmZbmZwMwMmB2ALgZYCsFsMMAmZGG"
DEV_SC = "CsbBAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAzMDMDzgBmZGjZaYmpZMWmxMzMz8AzMzAmxMGzMLzMDMwYwCsMGN2GQmBBbYGMzghB"


def export(code, spec='augmentation'):
    return (f'# WoW 12.1.7.71319, TOC 120107\nevoker="测试龙"\nlevel=90\nspec={spec}\n'
            f'talents={code}\nhead=none\nshoulders=none\nchest=none\nhands=none\nlegs=none\n')


def frame(**changes):
    return {"target.attackable": True, "player.input_context": 1, "player.casting": False,
            "player.channeling": False, "player.empowering": False, "gcd.max": 1.25,
            "gcd.remains": 0., "buff.tip_the_scales.up": False, "buff.essence_burst.stack": 0,
            "buff.leaping_flames.up": False, "buff.burnout.up": False,
            "buff.ebon_might_self.remains": 0, "buff.prescience.remains": 0, "charges": 2,
            "buff.dragonrage.remains": 0, "debuff.fire_breath_damage.remains": 0,
            "buff.strafing_run.remains": 0, "combat.seconds": 0, **changes}


def buttons(module, *skills):
    return {key: key in skills for key in module.NAMES}


class Imports(unittest.TestCase):
    def test_simc_selects_the_refresh_policy(self):
        from augmentation.plan import Plan
        # CHRONO with node 94932 changed to Time Convergence.
        other = "CEcBAAAAAAAAAAAAAAAAAAAAAMMzMbzMzgZYmZZGzMjZ2AAAAAAAAYmhZGYM1YmZGAAAAMjZMmZWGzMwMMwYGbsADMDDNwCGzMzAAD"
        for code, double in ((CHRONO, True), (SAVED_BOTH, True), (other, False), (AUG_SC, False)):
            self.assertEqual(Plan.from_profile(augmentation(export(code))).double, double)

    def test_hero_selector_without_core_talents_cannot_start(self):
        for code in (
            "CEcBAAAAAAAAAAAAAAAAAAAAAMMzMbzMzgZYmZZGzMjZ2AAAAAAAAYmhZGYM1YmZGAAAAMjZMmZWGzMwMMwYGYBGYGGagFMmZmBAG",
            "CEcBAAAAAAAAAAAAAAAAAAAAAMMzMbjZmxyMYmlZMzMmBAAAAAAAAzMMmBjpGzMzAAAAgZMjxMzyYmBmZzYwCsMGGbDgZA2wYgZGAD",
        ):
            with self.assertRaisesRegex(ValueError, '关键天赋不完整'):
                augmentation(export(code))

    def test_trees(self):
        for parse, spec, code, hero, marker in (
            (augmentation, 'augmentation', CHRONO, 'chronowarden', 'doubletime'),
            (augmentation, 'augmentation', AUG_SC, 'scalecommander', 'interwoven_threads'),
            (devastation, 'devastation', FLAME, 'flameshaper', 'legacy_of_the_lifebinder'),
            (devastation, 'devastation', DEV_SC, 'scalecommander', 'mass_disintegrate'),
        ):
            p = parse(export(code, spec))
            self.assertEqual((p.hero, p.set_pieces), (hero, 0))
            self.assertIn(marker, p.talents)

    def test_selector_wins(self):
        hero, talents = decode_talents(SAVED_BOTH)
        self.assertEqual(hero, 'chronowarden')
        self.assertIn('doubletime', talents)
        self.assertNotIn('mass_eruption', talents)
        self.assertNotIn('bombardments', talents)

    def test_invalid(self):
        for data in (export(FLAME), export(CHRONO[:-4]), export(CHRONO + 'B'),
                     export(CHRONO).replace('90', '80'), export(CHRONO) + '\npriest=extra',
                     export(CHRONO) + 'head=none', export(CHRONO, 'devastation')):
            with self.assertRaises(ValueError):
                augmentation(data)
        with self.assertRaises(ValueError):
            devastation(export(CHRONO, 'devastation'))

    def test_set(self):
        p = augmentation(export(CHRONO).replace('head=none', 'head=,id=271501')
                         .replace('chest=none', 'chest=,id=271504'))
        self.assertEqual(p.set_pieces, 2)
        self.assertTrue(p.season_set.active(2))
        p = augmentation(export(CHRONO).replace('head=none', 'head=,id=99999999'))
        self.assertIsNone(p.set_pieces)
        self.assertFalse(p.season_set.active(2))


class Augmentation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.chrono = augmentation(export(CHRONO))
        cls.sc = augmentation(export(AUG_SC))

    def test_13_second_combat_policy_and_missing_auras(self):
        from dataclasses import replace
        b=buttons(aug,"ebon_might","upheaval","eruption","living_flame")
        f=frame(**{"buff.ebon_might_self.remains":13})
        alternate=replace(self.chrono,talents=(self.chrono.talents-{"doubletime"})|{"time_convergence"})
        for group in (False,True):
            for p,button in ((self.chrono,"ebon_might"),(self.sc,"upheaval"),(alternate,"upheaval")):
                self.assertEqual(aug.decide(p,f,b,group=group)[0],button)
                self.assertIsNone(aug.decide(p,{**f,"buff.ebon_might_self.remains":None},b,group=group)[0])
        self.assertIsNone(aug.decide(self.chrono,frame(),dict(b,breath_of_eons=None))[0])
        self.assertIsNone(aug.decide(self.chrono,f,dict(b,ebon_might=None,breath_of_eons=True))[0])
        self.assertEqual(aug.decide(self.chrono,frame(),dict(b,breath_of_eons=None),hold=True)[0],"ebon_might")

    def test_volcanism_cost_preview(self):
        from dataclasses import replace
        b=buttons(aug,"eruption","living_flame")
        for discount in (True,False):
            p=replace(self.chrono,talents=(self.chrono.talents | {"volcanism"}) if discount else
                      self.chrono.talents - {"volcanism"})
            for stacks,threshold in ((0,4 if discount else 6),(1,2 if discount else 3),(2,0)):
                for value in range(7):
                    f=frame(**{"player.casting":True,"player.cast_kind":3,"player.cast_left":1.1,
                               "buff.ebon_might_self.remains":9,"buff.essence_burst.stack":stacks,
                               "essence":value})
                    self.assertEqual(aug.decide(p,f,b)[0],"eruption" if value>=threshold else "living_flame")
                    self.assertEqual(f["essence"],value)
                    self.assertEqual(f["buff.essence_burst.stack"],stacks)

    def test_group_ignores_personal_prescience_duration(self):
        for duration in (None,0,1,12,33):
            f=frame(**{"buff.prescience.remains":duration,"charges":1,"combat.seconds":25,
                       "buff.ebon_might_self.remains":12})
            b=buttons(aug,"prescience","living_flame","azure_strike")
            self.assertEqual(aug.decide(self.chrono,f,b,group=True),("prescience","先知给输出队友"))
            self.assertEqual(aug.decide(self.chrono,f,b)[0]=="prescience",duration in (0,1))

    def test_precast_is_distinct_from_first_combat_gcd(self):
        ready = buttons(aug, "living_flame", "prescience", "breath_of_eons", "ebon_might")
        f = frame(**{"player.input_context": 0, "combat.seconds": None})
        self.assertEqual(aug.decide(self.chrono, f, ready), ("living_flame", "战前预读"))
        self.assertEqual(aug.display_names(self.chrono)["living_flame"], "时序烈焰")
        self.assertEqual(aug.display_names(self.sc)["living_flame"], "活化烈焰")
        self.assertEqual(aug.display_names(None)["living_flame"], "活化烈焰")
        f.update({"player.input_context": 1, "combat.seconds": 0})
        self.assertEqual(aug.decide(self.chrono, f, ready)[0], "breath_of_eons")
        f.update({"charges": 1, "buff.prescience.remains": 16, "combat.seconds": 1.5})
        self.assertEqual(aug.decide(self.chrono, f, ready)[0], "breath_of_eons")

    def test_openers(self):
        f = frame()
        b = buttons(aug, "ebon_might", "prescience", "breath_of_eons", "tip_the_scales",
                    "fire_breath", "upheaval", "eruption", "living_flame", "azure_strike")
        self.assertEqual(aug.decide(self.sc, f, b)[0], "ebon_might")
        self.assertEqual(aug.decide(self.chrono, f, b)[0], "breath_of_eons")
        f["buff.prescience.remains"] = 17
        self.assertEqual(aug.decide(self.chrono, f, b)[0], "breath_of_eons")
        self.assertEqual(aug.decide(self.chrono, f, b, hold=True)[0], "ebon_might")
        f["buff.ebon_might_self.remains"] = 5
        b["breath_of_eons"] = False
        f["cooldown.breath_of_eons.up"] = False
        self.assertEqual(aug.decide(self.chrono, f, b)[0], "ebon_might")
        b["ebon_might"] = False
        self.assertEqual(aug.decide(self.chrono, f, b)[0], "tip_the_scales")
        b["tip_the_scales"] = False
        f["buff.tip_the_scales.up"] = True
        self.assertIn("满档", aug.decide(self.chrono, f, b)[1])

    def test_charges_passive_skip(self):
        b = buttons(aug, "prescience", "living_flame", "azure_strike")
        f = frame(**{"combat.seconds": 20, "buff.prescience.remains": 12, "charges": 1})
        self.assertEqual(aug.decide(self.sc, f, b)[0], "azure_strike")
        self.assertEqual(aug.decide(self.sc, f, b, group=True), ("prescience","先知给输出队友"))
        self.assertEqual(aug.decide(self.chrono, f, b)[0], "living_flame")
        f["charges"] = 0
        self.assertEqual(aug.decide(self.sc, f, b)[0], "azure_strike")

    def test_renewal_and_cast_boundary(self):
        f = frame(**{"combat.seconds": 60, "ebon_might.cast_ms": 1.25,
                     "buff.ebon_might_self.remains": 6, "eruption.cast_ms": 1.8})
        b = buttons(aug, "ebon_might", "eruption", "azure_strike")
        self.assertEqual(aug.decide(self.sc, f, b)[0], "eruption")
        f["buff.ebon_might_self.remains"] = 5
        self.assertEqual(aug.decide(self.sc, f, b)[0], "ebon_might")
        b["ebon_might"] = False
        f["buff.ebon_might_self.remains"] = 1
        self.assertEqual(aug.decide(self.sc, f, b)[0], "azure_strike")
        f["eruption.cast_ms"] = 0
        self.assertEqual(aug.decide(self.sc, f, b)[0], "azure_strike")
        f["buff.ebon_might_self.remains"] = 2
        self.assertEqual(aug.decide(self.sc, f, b)[0], "eruption")

    def test_ranks(self):
        f = frame(**{"buff.ebon_might_self.remains": 7})
        b = buttons(aug, "fire_breath", "upheaval", "eruption")
        self.assertIn("1 档", aug.decide(self.sc, f, b)[1])
        b["upheaval"] = False
        f["cooldown.upheaval.up"] = False
        self.assertEqual(aug.decide(self.sc, f, b), ("fire_breath", "蓄力 1 档松开"))
        f["buff.essence_burst.stack"] = 2
        self.assertEqual(aug.decide(self.chrono, f, b)[0], "eruption")
        f["cooldown.upheaval.up"] = None
        self.assertEqual(aug.decide(self.sc, f, b), ("fire_breath", "蓄力 1 档松开"))
        b.update(fire_breath=False, upheaval=True)
        self.assertEqual(aug.decide(self.sc, f, b), ("upheaval", "蓄力 1 档松开"))
        f["buff.tip_the_scales.up"] = True
        self.assertIn("瞬发满档", aug.decide(self.sc, f, b)[1])

    def test_protected_casts_and_empowers(self):
        for flag in ("player.channeling", "player.empowering"):
            self.assertIsNone(aug.decide(self.sc, frame(**{flag: True}), buttons(aug, "ebon_might"))[0])

    def test_precast_preview_and_spent_charge(self):
        b = buttons(aug, "living_flame", "prescience", "breath_of_eons", "ebon_might")
        f = frame(**{"player.input_context": 0, "player.casting": True, "combat.seconds": None,
                     "player.cast_kind": 1, "player.cast_left": .95})
        self.assertEqual(aug.decide(self.chrono, f, b), ("breath_of_eons", "下一招 · 先飞亘古 · 落地开黑檀"))
        self.assertIsNone(f["combat.seconds"])
        f["player.cast_kind"] = None
        self.assertEqual(aug.decide(self.chrono, f, b), ("breath_of_eons", "预计 · 先飞亘古 · 落地开黑檀"))
        f.update({"player.input_context": 1, "player.casting": False, "combat.seconds": 0,
                  "charges": 1, "pull.prescience_spent": True})
        self.assertEqual(aug.decide(self.chrono, f, b)[0], "breath_of_eons")
        b.update(ebon_might=False,breath_of_eons=False,fire_breath=True)
        f["buff.ebon_might_self.remains"] = 12
        self.assertEqual(aug.decide(self.chrono, f, b)[0], "fire_breath")
        f["pull.prescience_spent"] = False
        self.assertEqual(aug.decide(self.chrono, f, b)[0], "prescience")

    def test_ebon_cast_preview_cancel_and_new_target(self):
        b = buttons(aug, "ebon_might", "fire_breath", "upheaval", "tip_the_scales")
        f = frame(**{"player.casting": True, "player.cast_kind": 2, "combat.seconds": 10.4,
                     "cooldown.breath_of_eons.up": False, "cooldown.fire_breath.up": True})
        self.assertEqual(aug.decide(self.chrono, f, b)[0], "tip_the_scales")
        self.assertEqual(aug.decide(self.chrono, f, b, hold=True)[0], "fire_breath")
        self.assertEqual(f["buff.ebon_might_self.remains"], 0)
        self.assertTrue(b["ebon_might"])
        self.assertIsNone(aug.decide(self.chrono, {**f,"target.attackable":False}, b)[0])
        self.assertIsNone(aug.decide(self.chrono, {**f,"player.input_context":4}, b)[0])
        self.assertEqual(aug.decide(self.chrono, {**f,"player.casting":False}, b)[0], "ebon_might")

    def test_eruption_preview_respects_cost(self):
        b = buttons(aug, "eruption", "living_flame")
        f = frame(**{"player.casting": True, "player.cast_kind": 3, "player.cast_left": 1.1,
                     "buff.ebon_might_self.remains": 7, "essence": 3})
        self.assertEqual(aug.decide(self.chrono, f, b)[0], "living_flame")
        f["buff.essence_burst.stack"] = 1
        self.assertEqual(aug.decide(self.chrono, f, b)[0], "eruption")
        self.assertEqual(f["buff.essence_burst.stack"], 1)
        f.update({"buff.ebon_might_self.remains":1})
        self.assertEqual(aug.decide(self.chrono, f, b)[0], "living_flame")


class Devastation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fs = devastation(export(FLAME, 'devastation'))
        cls.sc = devastation(export(DEV_SC, 'devastation'))

    def test_openers(self):
        b = buttons(dev, "deep_breath", "dragonrage", "tip_the_scales", "fire_breath",
                    "eternity_surge", "disintegrate", "living_flame")
        f = frame()
        self.assertEqual(dev.decide(self.fs, f, b)[0], "dragonrage")
        self.assertEqual(dev.decide(self.sc, f, b)[0], "deep_breath")
        self.assertEqual(dev.decide(self.fs, f, b, hold=True)[0], "eternity_surge")
        f.update({"buff.dragonrage.remains": 17, "gcd.remains": 1., "buff.strafing_run.remains": 10})
        for p in (self.fs, self.sc):
            self.assertEqual(dev.decide(p, f, b)[0], "tip_the_scales")
        f["buff.tip_the_scales.up"] = True
        for p in (self.fs, self.sc):
            skill, hint = dev.decide(p, f, b)
            self.assertEqual(skill, "eternity_surge")
            self.assertIn("满档", hint)

    def test_preview_only_for_ordinary_cast(self):
        b = buttons(dev, "dragonrage", "living_flame")
        f = frame(**{"player.input_context": 0, "player.casting": True})
        self.assertEqual(dev.decide(self.fs, f, b)[0], "dragonrage")
        self.assertIsNone(dev.decide(self.fs, {**f, "player.empowering":True}, b)[0])
        self.assertIsNone(dev.decide(self.fs, {**f, "player.channeling":True}, b)[0])

    def test_fire_refresh(self):
        b = buttons(dev, "fire_breath", "disintegrate")
        f = frame(**{"cooldown.dragonrage.remains": 60, "debuff.fire_breath_damage.remains": 9})
        self.assertEqual(dev.decide(self.fs, f, b)[0], "disintegrate")
        f["debuff.fire_breath_damage.remains"] = 8
        self.assertEqual(dev.decide(self.fs, f, b)[0], "fire_breath")
        f["cooldown.dragonrage.remains"] = 6
        self.assertEqual(dev.decide(self.fs, f, b)[0], "disintegrate")
        f["fire_breath.charges"] = 0
        self.assertEqual(dev.decide(self.sc, f, b)[0], "disintegrate")

    def test_override(self):
        b = buttons(dev, "unbound_flame", "azure_sweep", "living_flame")
        f = frame()
        self.assertEqual(dev.decide(self.fs, f, b)[0], "azure_sweep")
        f["debuff.fire_breath_damage.remains"] = 8
        self.assertEqual(dev.decide(self.fs, f, b)[0], "unbound_flame")
        f["buff.essence_burst.stack"] = 2
        self.assertEqual(dev.decide(self.sc, f, b)[0], "azure_sweep")
        f["buff.burnout.up"] = True
        self.assertEqual(dev.decide(self.fs, f, b)[0], "living_flame")

    def test_hold_and_read_faults(self):
        f = frame(**{"player.input_context": 4})
        b = buttons(dev, "deep_breath", "dragonrage", "tip_the_scales", "eternity_surge")
        self.assertIsNone(dev.decide(self.sc, f, b)[0])
        f["player.input_context"] = 1
        self.assertEqual(dev.decide(self.sc, f, b, hold=True)[0], "eternity_surge")
        b["eternity_surge"] = None
        self.assertIsNone(dev.decide(self.sc, f, b, hold=True)[0])

    def test_star_salvo_exception(self):
        from dataclasses import replace
        stars = replace(self.sc, talents=self.sc.talents - {"eternitys_span"} | {"star_salvo"})
        b = buttons(dev, "eternity_surge", "fire_breath")
        self.assertIn("2 档", dev.decide(stars, frame(), b)[1])
        self.assertIn("1 档", dev.decide(self.sc, frame(), b)[1])

    def test_disintegrate_forecast_on_first_frame_and_when_tail_is_missing(self):
        for hero in (self.sc, self.fs):
            for left in (2.1, .427, None, .015):
                f = frame(**{"player.channeling": True, "player.disintegrating": True,
                             "player.channel_remains": left, "essence": 2})
                b = buttons(dev, "disintegrate", "living_flame")
                skill, reason = dev.decide(hero, f, b)
                self.assertEqual(skill, "disintegrate")  # already paid, visible discount
                self.assertEqual(dev.caption(skill, reason, dev.previewing(f)), "下一招")
                b["disintegrate"] = False
                self.assertEqual(dev.decide(hero, f, b)[0], "living_flame")
                for key in ("player.input_context", "target.attackable", "player.disintegrating"):
                    self.assertIsNone(dev.decide(hero, {**f, key:None}, b)[0])

    def test_preview_captions_refer_to_next_spell(self):
        f = frame(**{"player.channeling": True, "player.disintegrating": True})
        b = buttons(dev, "fire_breath", "disintegrate")
        self.assertEqual(dev.caption(*dev.decide(self.sc, f, b), True), "下一招 · 1档")
        f["buff.tip_the_scales.up"] = True
        self.assertEqual(dev.caption(*dev.decide(self.sc, f, b), True), "下一招 · 瞬发满档")
        b["fire_breath"] = False
        self.assertEqual(dev.caption(*dev.decide(self.sc, f, b), False), "")
        self.assertEqual(dev.caption(None, "技能状态未读清", True), "")

    def test_empower_does_not_repeat_or_invent_charges(self):
        before = frame(**{"fire_breath.charges": 2, "essence": 4})
        ready = buttons(dev, "fire_breath", "disintegrate", "eternity_surge")
        tr = dev.PreviewTransitions()
        tr.prepare(0, before, ready)
        f = {**before, "fire_breath.charges": 1, "player.empowering": True}
        self.assertEqual(dev.decide(self.sc, f, ready)[0], "disintegrate")  # unknown empower
        tr.prepare(.5, f, ready)
        self.assertEqual(dev.decide(self.sc, f, ready)[0], "eternity_surge")
        ready["eternity_surge"] = False
        self.assertEqual(dev.decide(self.sc, f, ready)[0], "disintegrate")
        self.assertTrue(ready["fire_breath"])
        self.assertEqual(f["fire_breath.charges"], 1)

    def test_empower_lock_requires_evidence_and_resources(self):
        before = frame(**{"fire_breath.charges": 1, "essence": 2})
        for count, free, expected in ((2,1,"disintegrate"),(3,0,"disintegrate"),(2,0,None),(None,None,None)):
            tr = dev.PreviewTransitions()
            tr.prepare(0, before, buttons(dev, "fire_breath", "disintegrate"))
            f = {**before, "fire_breath.charges":0, "player.empowering":True,
                 "essence":count, "buff.essence_burst.stack":free}
            locked = buttons(dev)
            projected = tr.prepare(.5, f, locked)
            self.assertEqual(dev.decide(self.sc, f, projected)[0], expected)
            self.assertFalse(any(locked.values()))
            self.assertIsNone(dev.decide(self.sc, f, dev.PreviewTransitions().prepare(.5, f, locked))[0])

    def test_flights_both_charges_and_recovery(self):
        for first in (True, False):
            tr = dev.PreviewTransitions()
            base = frame(**{"essence":2, "buff.dragonrage.remains":0 if first else 14})
            tr.prepare(0, base, buttons(dev,"dragonrage","deep_breath","disintegrate"))
            gray = buttons(dev)
            for t in (.5, 1., 1.5, 2.):
                f = {**base, "cooldown.deep_breath.up":first, "cooldown.deep_breath.remains":0 if first else 39,
                     "buff.strafing_run.remains":18 if first else 0, "cooldown.dragonrage.up":first,
                     "cooldown.disintegrate.up":True}
                b = tr.prepare(t, f, gray)
                self.assertTrue(f.get("player.deep_breath_flight"))
                self.assertEqual(dev.decide(self.sc,f,b)[0], "dragonrage" if first else "disintegrate")
                self.assertNotIn(dev.decide(self.sc,f,b,hold=True)[0], dev.BURST)
                self.assertFalse(any(gray.values()))
            land = buttons(dev, "azure_sweep")
            self.assertIs(tr.prepare(2.5,base,land),land)
            self.assertEqual(dev.decide(self.sc,base,land)[0],"azure_sweep")

    def test_no_false_flight_after_target_loss_gap_or_partial_read(self):
        for t,delta in ((.5, {"buff.strafing_run.remains":0}), (.5, {"player.input_context":3}),
                        (.5, {"target.attackable":False}), (1., {}), (.5, {"player.channeling":None})):
            tr = dev.PreviewTransitions()
            tr.prepare(0,frame(),buttons(dev,"deep_breath","dragonrage"))
            f = frame(**{"buff.strafing_run.remains":18, "cooldown.dragonrage.up":True, **delta})
            gray = buttons(dev)
            self.assertIs(tr.prepare(t, f, gray), gray)
            self.assertIsNone(dev.decide(self.sc, f, gray)[0])
        tr = dev.PreviewTransitions()
        tr.prepare(0,frame(),buttons(dev,"deep_breath","dragonrage"))
        gray = buttons(dev)
        gray["azure_strike"] = None
        self.assertIs(tr.prepare(.5,frame(**{"buff.strafing_run.remains":18}),gray),gray)

    def test_prepull_projectile_gap_lasts_one_sample(self):
        tr = dev.PreviewTransitions()
        b = buttons(dev,"living_flame","deep_breath")
        tr.prepare(0,frame(**{"player.input_context":0,"player.casting":True,"gcd.remains":.12}),b)
        for now, expected in ((.5,"deep_breath"),(1.,"living_flame")):
            f = frame(**{"player.input_context":0})
            self.assertEqual(dev.decide(self.sc, f, tr.prepare(now, f, b))[0],expected)

    def test_return_instead_of_an_unsafe_new_beam(self):
        available = buttons(dev, "disintegrate", "deep_breath")
        for run, channel, gcd, expected in (
                (4, 0, 0, "deep_breath"), (5, 0, .9, "deep_breath"),
                (6, 1.5, 1, "deep_breath"), (6, 1, 1, "disintegrate"),
                (5, 0, 0, "disintegrate"), (None, 0, 0, "disintegrate"),
                (1, 1.3, .1, "disintegrate")):
            f = frame(**{"buff.strafing_run.remains":run, "player.channeling":bool(channel),
                         "player.disintegrating":bool(channel), "player.channel_remains":channel,
                         "gcd.remains":gcd})
            self.assertEqual(dev.decide(self.sc, f, available)[0], expected)
            self.assertEqual(dev.decide(self.sc, f, available, hold=True)[0], "disintegrate")
            self.assertEqual(dev.decide(self.fs, f, available)[0], "disintegrate")
            self.assertEqual(dev.decide(self.sc, f, {**available,"deep_breath":None})[0], "disintegrate")
        f = frame(**{"buff.strafing_run.remains":4})
        self.assertEqual(dev.decide(self.sc, f, {**available,"fire_breath":True})[0], "fire_breath")

    def test_return_while_empower_locks_all_buttons(self):
        for prior, current, charge, up, elapsed, expect in (
                (5, 4, 0, True, .5, True), (5, 4, 0, True, .95, True),
                (0, 4, 0, True, .5, False), (5, None, 0, True, .5, False),
                (5, 0, 0, True, .5, False), (5, 4, 1, True, .5, False),
                (5, 4, 0, None, .5, False), (5, 4, 0, False, .5, False),
                (5, 4, 0, True, 1.1, False)):
            tr = dev.PreviewTransitions()
            start = frame(**{"buff.strafing_run.remains":prior, "fire_breath.charges":1,
                             "essence":3, "cooldown.disintegrate.up":True})
            tr.prepare(0, start, buttons(dev,"fire_breath","disintegrate","deep_breath"))
            f = frame(**{"buff.strafing_run.remains":current, "fire_breath.charges":charge,
                         "player.empowering":True, "cooldown.deep_breath.up":up,
                         "cooldown.disintegrate.up":True, "essence":3})
            raw = buttons(dev)
            projected = tr.prepare(elapsed, f, raw)
            self.assertFalse(raw["deep_breath"])
            self.assertEqual(projected["deep_breath"], expect)
            if expect:
                self.assertTrue(projected["disintegrate"])
                self.assertEqual(dev.caption(*dev.decide(self.sc, f, projected), True), "下一招 · 回飞")
                self.assertEqual(dev.decide(self.sc, f, projected, hold=True)[0], "disintegrate")

    def test_return_preview_across_entire_last_beam(self):
        b = buttons(dev, "deep_breath", "living_flame")
        for run, left, gcd in ((4,2.087,1.183),(3,1.482,.578),(3,1.024,.119),(2,.567,0)):
            f = frame(**{"player.channeling":True, "player.disintegrating":True,
                         "player.channel_remains":left, "buff.strafing_run.remains":run,
                         "gcd.max":1.313, "gcd.remains":gcd, "buff.burnout.up":True,
                         "buff.leaping_flames.up":True})
            self.assertEqual(dev.caption(*dev.decide(self.sc, f, b), True), "下一招 · 回飞")
            self.assertEqual(dev.decide(self.sc, f, b, hold=True)[0], "living_flame")
            self.assertEqual(dev.decide(self.fs, f, b)[0], "living_flame")
            self.assertEqual(f["buff.strafing_run.remains"], run)
        self.assertEqual(dev.decide(self.sc, f, {**b, "deep_breath":None})[0], "living_flame")

    def test_return_timing_never_adds_parallel_waits_or_invents_a_window(self):
        b = buttons(dev, "deep_breath", "living_flame")
        for run, left, gcd, expected in (
                (4,1,1,"living_flame"), (4,1.5,1,"deep_breath"), (3,.2,1,"deep_breath"),
                (4,None,.2,"living_flame"), (1,1.2,.2,"living_flame"),
                (None,1.5,.1,"living_flame"), (0,1.5,.1,"deep_breath")):
            f = frame(**{"player.channeling":True, "player.disintegrating":True,
                         "player.channel_remains":left, "buff.strafing_run.remains":run,
                         "gcd.max":1.25, "gcd.remains":gcd})
            self.assertEqual(dev.decide(self.sc, f, b)[0],expected)
            if run == 0:
                self.assertEqual(dev.caption(*dev.decide(self.sc, f, b), True), "下一招")

    def test_flight_surge_cooldown_transition_before_landing(self):
        start = frame(**{"eternity_surge.usable":True, "cooldown.eternity_surge.up":False,
                         "cooldown.eternity_surge.remains":2})
        gray = buttons(dev)
        tr = dev.PreviewTransitions()
        tr.prepare(0, start, buttons(dev,"deep_breath","unbound_flame"))
        for t, up in ((.5,False),(1.,True),(1.5,True),(2.,None)):
            f = frame(**{"buff.strafing_run.remains":18, "cooldown.eternity_surge.up":up,
                         "cooldown.eternity_surge.remains":0, "cooldown.unbound_flame.up":True})
            b = tr.prepare(t, f, gray)
            self.assertEqual(dev.decide(self.sc, f, b)[0], "eternity_surge" if up else "unbound_flame")
            self.assertFalse(any(gray.values()))
        tr.prepare(2.5, frame(), buttons(dev,"living_flame"))
        self.assertIs(tr.prepare(3, frame(**{"cooldown.eternity_surge.up":True}), gray),gray)

    def test_new_flight_charge_requires_a_known_change(self):
        for prior, after, up, expect in ((0,1,True,True),(0,0,True,False),(None,1,True,False),
                                          (0,None,True,False),(0,1,False,False),(0,1,None,False)):
            tr = dev.PreviewTransitions()
            before = frame(**{"fire_breath.charges":prior, "cooldown.eternity_surge.up":False,
                              "eternity_surge.usable":None})
            tr.prepare(0, before, buttons(dev, "deep_breath"))
            f = frame(**{"buff.strafing_run.remains":18, "fire_breath.charges":after,
                         "cooldown.fire_breath.up":up, "cooldown.eternity_surge.up":True})
            b = tr.prepare(.5, f, buttons(dev))
            self.assertEqual(b["fire_breath"], expect)
            self.assertFalse(b["eternity_surge"])

    def test_locked_discount_needs_recent_explicit_button(self):
        before = frame(**{"essence":2, "disintegrate.usable":True, "cooldown.disintegrate.up":True})
        ready = buttons(dev, "disintegrate","eternity_surge","unbound_flame")
        for prior, change in (({},{}), ({"disintegrate.usable":None},{}), ({"cooldown.disintegrate.up":None},{}),
                              ({},{"essence":1}), ({},{"cooldown.disintegrate.up":False}),
                              ({},{"buff.essence_burst.stack":None}), ({"player.input_context":0},{})):
            tr = dev.PreviewTransitions()
            tr.prepare(0,{**before,**prior},ready)
            for t, cd in ((.53,None),(1.05,True),(1.58,None)):
                f = frame(**{"essence":2, "player.empowering":True, "cooldown.disintegrate.up":cd,
                             "cooldown.unbound_flame.up":True, **change})
                projected = tr.prepare(t,f,buttons(dev))
                self.assertEqual(projected["disintegrate"],not prior and not change and t<1.53)
        self.assertEqual(dev.decide(self.sc,before,buttons(dev,"unbound_flame"))[0], "unbound_flame")

    def test_locked_essence_tick_after_spent_charge(self):
        for previous_cd, count, charges, cd, expect in ((1,3,0,None,True),(1,2,0,None,False),
                (1,3,1,None,False), (1,3,0,False,False), (3,3,0,None,False), (None,3,0,None,False)):
            tr = dev.PreviewTransitions()
            prev = frame(**{"essence":2, "fire_breath.charges":1, "cooldown.disintegrate.up":False,
                            "cooldown.disintegrate.remains":previous_cd})
            tr.prepare(0,prev,buttons(dev,"fire_breath","living_flame"))
            f = frame(**{"player.empowering":True, "essence":count, "fire_breath.charges":charges,
                         "cooldown.disintegrate.up":cd})
            self.assertEqual(tr.prepare(.5,f,buttons(dev))["disintegrate"],expect)

    def test_channels_and_movement(self):
        b = buttons(dev, "disintegrate", "living_flame", "azure_strike")
        f = frame(**{"player.moving": True})
        self.assertEqual(dev.decide(self.sc, f, b)[0], "azure_strike")
        f.update({"buff.hover.up": True, "player.channeling": True, "player.channel_remains": .2})
        self.assertIsNone(dev.decide(self.fs, f, b)[0])
        f["player.disintegrating"] = True
        self.assertEqual(dev.decide(self.fs, f, b)[0], "disintegrate")
        f["player.empowering"] = True
        self.assertIsNone(dev.decide(self.fs, f, b)[0])


if __name__ == "__main__":
    unittest.main()
