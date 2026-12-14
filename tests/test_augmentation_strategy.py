import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
from augmentation.monitor import snapshot, MINT, GOLD, RED, MUTED, CARDS, edge_path
from augmentation.frame import observe, layout
from augmentation.plan import Plan

# Synthetic talent combinations are for tests only. The app requires a parsed profile.
_BASE = frozenset({"prescience", "breath_of_eons", "upheaval", "tip_the_scales",
                   "essence_attunement", "time_skip", "anachronism"})
_CW = _BASE | {"afterimage", "chronoboon"}
PRESETS = (
    Plan("chronowarden", _CW | {"doubletime", "interwoven_threads"}),
    Plan("chronowarden", _CW | {"doubletime"}),
    Plan("scalecommander", _BASE | {"interwoven_threads"}),
    Plan("chronowarden", _CW | {"time_convergence", "interwoven_threads"}),
)


def sample(seconds=8, tip="0", fire="OK", earth="OK", refresh="15", solo=True,
           plan=PRESETS[0],hold=False,age_ms=0, **changes):
    schema, fields, skills = layout("augmentation")
    vals={"buff.ebon_might_self.remains":str(seconds),"buff.tip_the_scales.up":tip,
          "player.input_context":"1","charges":"1","ebon_might.cooldown":refresh,
          "fire_breath.cooldown":fire,"upheaval.cooldown":earth,"target.attackable":"1",
          "eruption.cooldown":"OK",**changes}
    rows=[]
    for k in fields:
        val=vals.get(k,"1" if k.endswith(".available") else "0")
        rows.append(dict(name=k,scope=schema,status="known" if val is not None else "unknown",value=val))
    return snapshot(*observe(dict(faults=[],facts=rows)), solo=solo, plan=plan, hold=hold,age_ms=age_ms)


class Strategy(unittest.TestCase):
    def test_1228_next_ebon_does_not_light_early(self):
        # Frames 752/753 and 968/969 went from a 2 s timer straight to OK.
        for solo in (False, True):
            for n, cd, busy, message in [(3,"2","1","下一手黑檀"),(1,"2","0","黑檀将好"),
                                          (0,"2","0","黑檀将好"),(10,"1","0","下一手黑檀")]:
                s=sample(n,fire="1",earth="4",refresh=cd,charges="2",solo=solo,
                         **{"breath_of_eons.cooldown":"57","player.casting":busy,
                            "player.cast_kind":busy,"player.cast_left":"590" if busy=="1" else "0"})
                self.assertEqual((s.message,s.refresh),(message,cd+" 秒"))
                self.assertFalse(s.prescience_alert or s.highlight or s.ebon_call)
            ready=sample(10,refresh="OK",solo=solo)
            self.assertEqual((ready.message,ready.highlight),("现在开黑檀","ebon_might"))

    def test_1228_preview_guard_and_talent(self):
        def view(n=13,**overrides):
            fields={"refresh":"2","fire":"10","earth":"7","ebon_might.cast_ms":"1250",
                    "breath_of_eons.cooldown":"30","deep_breath.available":"0"}
            return sample(n,**{**fields,**overrides})
        for p in PRESETS:
            self.assertEqual(view(plan=p).message=="黑檀将好",p.double)
            self.assertEqual(view(5,plan=p).message,"黑檀将好")
            self.assertEqual(view(5,plan=p,**{"ebon_might.cast_ms":"850"}).message=="黑檀将好",p.double)
        for key,values in {"player.input_context":["3","4","0",None],"player.empowering":["1",None],
                           "player.channeling":["1"],"refresh":["0","3",None],"age_ms":[None,500,1000],
                           "tip":["1",None],"breath_of_eons.cooldown":["OK"]}.items():
            for val in values:
                self.assertNotIn(view(**{key:val}).message,("下一手黑檀","黑檀将好"))
        self.assertEqual(view(4,fire="OK").highlight,"fire_breath")
        for cd in ("OK",None,"0","1","2"):
            self.assertNotIn(view(0,**{"breath_of_eons.cooldown":cd}).message,("下一手黑檀","黑檀将好"))
            self.assertEqual(view(0,hold=True,**{"breath_of_eons.cooldown":cd}).message,"黑檀将好")

    def test_1228_eruption_feedback(self):
        fields={"refresh":"9","fire":"8","earth":"11","charges":"2","player.casting":"1",
                "player.cast_kind":"3","buff.essence_burst.stack":"1","eruption.cast_ms":"964"}
        for left in ("830",None):
            s=sample(4,**fields,**{"player.cast_left":left})
            self.assertEqual(s.message,"正在读喷发")
            self.assertFalse(s.highlight or s.prescience_alert)
        for key,value,expected in [("refresh","2","下一手黑檀"),("refresh","OK","现在开黑檀"),
                                   ("player.cast_kind","1","喷发可续时"),("player.casting","0","喷发可续时")]:
            self.assertEqual(sample(4,**{**fields,key:value}).message,expected)

    def test_1228_last_chance_is_soft_only(self):
        def view(n=2,**overrides):
            return sample(n,age_ms=155,**{"refresh":"8","earth":"12","gcd.remains":"0",**overrides})
        for fire,earth,expected in [("OK","12","火焰抢1档"),("11","OK","地壳抢1档"),
                                    ("1","9","火焰将好 · 时间很紧"),("12","1","地壳将好 · 时间很紧")]:
            s=view(fire=fire,earth=earth)
            self.assertEqual(s.message,expected)
            self.assertFalse(s.highlight or s.prescience_alert)
        self.assertEqual(view(1).message,"蓄力时间紧")
        self.assertEqual(view(1,fire="1").message,"火焰将好 · 时间很紧")
        self.assertEqual(view(1,fire="1",refresh="2",**{"breath_of_eons.cooldown":"50"}).message,"黑檀将好")
        self.assertEqual(view(tip="1").highlight,"fire_breath")
        self.assertEqual(view(refresh="OK").highlight,"ebon_might")
        self.assertIn("亘古已好",view(**{"breath_of_eons.cooldown":"OK","deep_breath.available":"0"}).message)
        p=Plan("chronowarden",PRESETS[0].talents,True)
        for cd in ("OK","1"):
            self.assertNotIn("地壳",view(plan=p,fire="10",earth=cd,**{"buff.magnified_fate.remains":"3"}).message)
        for extra in [{"gcd.remains":"950"},{"gcd.remains":None},{"player.empowering":"1"},
                      {"player.channeling":None},{"player.channeling":"1"},{"target.attackable":"0"},
                      {"player.casting":"1","player.cast_kind":"1","player.cast_left":"1020"},
                      {"player.casting":"1","player.cast_kind":"1","player.cast_left":None}]:
            self.assertNotIn("抢",view(**extra).message)

    def test_border_turns_follow_one_card_including_wrap(self):
        for left,right in CARDS.values():
            for step in range(120):
                points=edge_path(left,38,right,110,step/120,99)
                xy=list(zip(points[::2],points[1::2]))
                self.assertTrue(all(left<=x<=right and 38<=y<=110 for x,y in xy))
                self.assertTrue(all(x==u or y==v for (x,y),(u,v) in zip(xy,xy[1:])))
                self.assertAlmostEqual(sum(abs(x-u)+abs(y-v) for (x,y),(u,v) in zip(xy,xy[1:])),99)
            self.assertEqual(edge_path(left,38,right,110,0,99),edge_path(left,38,right,110,1,99))

    def test_other_hero_and_alternate_node(self):
        cfg = {"breath_of_eons.cooldown":"OK","deep_breath.available":"0","ebon_might.cast_ms":"1250"}
        for p in PRESETS[2:]:
            for solo in (False, True):
                for left in (0, 4, 5, 6, 13):
                    x = sample(left, refresh="OK", plan=p, solo=solo, **cfg)
                    self.assertEqual(x.ebon_call, "现在开黑檀" if left<=5 else "黑檀先不开")
                    self.assertNotIn("先飞", x.message)
                self.assertEqual(sample(5, refresh="OK",plan=p,solo=solo,
                    **{"ebon_might.cast_ms":"850"}).ebon_call,"黑檀先不开")

    def test_hold_eons_never_holds_ebon(self):
        cfg={"breath_of_eons.cooldown":"OK","deep_breath.available":"0"}
        for n in (0, 6, 13):
            self.assertEqual(sample(n,refresh="OK",hold=True,**cfg).message,"现在开黑檀")
            self.assertNotIn("亘古",sample(n,refresh="3",hold=True,**cfg).message)
        self.assertIn("亘古已好",sample(13,refresh="3",**cfg).message)
        self.assertFalse(sample(0,refresh="OK",**cfg,**{"target.attackable":None}).ebon_call)
        for target in (None,"0"):
            self.assertIn("目标",sample(0,refresh="OK",**cfg,**{"target.attackable":target}).message)
            self.assertEqual(sample(0,refresh="OK",hold=True,**cfg,**{"target.attackable":target}).message,"现在开黑檀")
        self.assertFalse(sample(0,refresh="OK",**{"deep_breath.cooldown":"OK","breath_of_eons.cooldown":"OK"}).ebon_call)
        self.assertNotIn("再飞",sample(13,refresh="OK",**cfg,**{"target.attackable":"0"}).message)

    def test_deep_breath_does_not_grant_eons_opener(self):
        p=Plan("chronowarden",PRESETS[0].talents - {"breath_of_eons","upheaval","prescience","tip_the_scales"})
        s=sample(0,refresh="OK",plan=p,**{"deep_breath.cooldown":"OK","breath_of_eons.available":"0"})
        self.assertEqual(s.message,"现在开黑檀 · 再飞深呼吸")
        self.assertEqual((s.earth, s.eons, s.tipped, s.charges),("未选","未选",False,None))

    def test_active_time_skip_only_after_empowers(self):
        args = {"time_skip.cooldown":"OK","tip_the_scales.cooldown":"36"}
        for p in PRESETS:
            x=sample(11,fire="12",earth="19",plan=p,**args)
            self.assertEqual("时间跳跃" in x.message,p.skip)
            self.assertNotIn("时间跳跃",sample(11,fire="12",earth="OK",plan=p,**args).message)
            self.assertNotIn("时间跳跃",sample(11,fire="12",earth="19",plan=p,hold=True,**args).message)

    def test_afterimage_limit_and_four_piece(self):
        p=Plan("chronowarden",PRESETS[0].talents-{"essence_attunement"},True)
        flags={"buff.essence_burst.stack":"1"}
        for available in ("0","1",None):
            s=sample(plan=p,**flags,**{"eruption.available":available})
            self.assertEqual((s.burst,s.burst_limit,s.message),(1,1,""))
        self.assertIsNone(sample(plan=p,**{"buff.essence_burst.stack":"2"}).burst)
        self.assertEqual(sample(plan=PRESETS[2],**{"buff.essence_burst.stack":"2"}).burst_limit,2)
        for duration in ("4",None,"0"):
            s=sample(plan=p,fire="20",**{"buff.magnified_fate.remains":duration})
            self.assertEqual(s.empower_rank=="1 档",duration=="0")
            self.assertEqual(bool(s.earth_hold),duration!="0")

    def test_prescience_is_not_a_recharge_timer(self):
        for seconds in (0, 1, 3, 4, 15, 23):
            s = sample(fire="7",earth="9",**{"buff.prescience.remains": str(seconds), "prescience.cooldown": "OK"})
            self.assertEqual(s.prescience_self, seconds)
            self.assertEqual(s.charges, 1)
            self.assertEqual(s.prescience_alert, "补先知" if seconds <= 3 else "")
        self.assertEqual(sample(fire="7",earth="9",charges="2", **{"buff.prescience.remains":"15"}).prescience_alert, "先知满")

    def test_no_self_pressure_in_groups(self):
        for left in ("0", "2", "16", None):
            self.assertFalse(sample(fire="7",earth="9",solo=False, **{"buff.prescience.remains":left}).prescience_alert)
            self.assertEqual(sample(fire="7",earth="9",solo=False, charges="2", **{"buff.prescience.remains":left}).prescience_alert,
                             "先知满")

    def test_unconfirmed_or_unusable(self):
        for key, value in (("charges",None), ("charges","0"), ("charges","3"),
                           ("buff.prescience.remains", None), ("buff.prescience.remains","100"),
                           ("prescience.available", None), ("prescience.available","0"),
                           ("ebon_might.cooldown",None), ("buff.essence_burst.stack","2")):
            self.assertFalse(sample(fire="7",earth="9",**{key:value}).prescience_alert, (key, value))
        self.assertIsNone(sample(**{"buff.prescience.remains":None}).prescience_self)
        for c in ("0","3","4",None):
            self.assertFalse(sample(fire="7",earth="9",charges="2", **{"player.input_context":c}).prescience_alert)
        for tip in ("1",None):
            self.assertFalse(sample(fire="7",earth="9",charges="2", tip=tip).prescience_alert)

    def test_training_and_team_use_the_same_talents(self):
        for n in (18, 13, 9, 7, 6, 5, 4, 3, 2, 1, 0):
            s = sample(n,refresh="OK",charges="2")
            self.assertEqual(s.message, "现在开黑檀")
            self.assertEqual(s.message,sample(n,refresh="OK",solo=False).message)
            self.assertFalse(s.prescience_alert)
            self.assertNotIn("等黑檀", s.message)
        self.assertIn("留蓄力", sample(0,refresh="0").message)
        self.assertEqual(sample(13,refresh="OK",solo=False).message, "现在开黑檀")

    def test_16_33_recording_1m57s(self):
        fields = {"breath_of_eons.cooldown":"99","buff.prescience.remains":"21","charges":"0"}
        s = sample(13, refresh="OK", fire="17", earth="OK", **fields)
        self.assertEqual(s.message, "现在开黑檀")
        earth=sample(16,refresh="2",fire="19",earth="OK",**fields)
        self.assertEqual((earth.earth,earth.empower_rank,earth.message),("就绪","1 档",""))
        self.assertEqual(sample(6,refresh="OK",fire="17",earth="OK",**fields).message,
                         "现在开黑檀")

    def test_ebon_decision_not_masked(self):
        for tip in ("1","0",None):
            for stacks in ("0","1","2",None):
                for fire,earth in (("OK","OK"),("17","OK"),("OK","3"),("3","6"),(None,None)):
                    for n,expected in ((6,"现在开黑檀"),(7,"现在开黑檀"),(13,"现在开黑檀")):
                        s=sample(n,tip,fire,earth,refresh="OK",**{"buff.essence_burst.stack":stacks})
                        self.assertEqual(s.ebon_call, expected)
                        self.assertTrue(s.message.startswith(expected))
                        if tip != "0" or n == 6:
                            self.assertNotIn("1 档", s.message)
        self.assertEqual(sample(13,refresh="OK",fire="20",earth="9").message, "现在开黑檀")
        s=sample(13,refresh="OK",earth="7",plan=PRESETS[2])
        self.assertEqual((s.message,s.fire,s.empower_rank),("黑檀先不开","就绪","1 档"))

    def test_no_unconfirmed_ebon_instruction(self):
        for n in (0,2,6,13):
            for cd in ("0","1",None):
                self.assertFalse(sample(n,refresh=cd).ebon_call)
            for val in ("0",None):
                self.assertFalse(sample(n,refresh="OK",**{"ebon_might.available":val}).ebon_call)
            for context in ("0","3","4",None):
                self.assertFalse(sample(n,refresh="OK",**{"player.input_context":context}).ebon_call)
        self.assertFalse(sample(None,refresh="OK").ebon_call)
        self.assertFalse(sample(0,refresh="OK",**{"breath_of_eons.cooldown":None}).ebon_call)
        self.assertEqual(sample(13,refresh="OK",**{"breath_of_eons.cooldown":None}).message,"现在开黑檀")
        self.assertEqual(sample(6,refresh="OK",**{"breath_of_eons.cooldown":None}).message,"现在开黑檀")

    def test_14_08_56s(self):
        s = sample(2,refresh="OK", **{"buff.prescience.remains":"15","breath_of_eons.cooldown":"59"})
        self.assertFalse(s.prescience_alert)
        self.assertEqual(s.message,"现在开黑檀")
        self.assertEqual(s.color,RED)
        self.assertEqual(sample(6,refresh="OK").color,GOLD)
        self.assertEqual(sample(0,refresh="OK", **{"breath_of_eons.cooldown":"57"}).message,"现在开黑檀")

    def test_eons_and_ebon_both_available(self):
        cfg = {"breath_of_eons.cooldown":"OK","deep_breath.available":"0"}
        self.assertIn("先飞亘古",sample(0,refresh="OK",**cfg).message)
        self.assertEqual(sample(13,refresh="OK",**cfg).message,"现在开黑檀 · 再飞亘古")
        self.assertFalse(sample(9,refresh="OK",charges="2",**cfg).prescience_alert)

    def test_no_cast_or_channel_dependency(self):
        for v in ("1", "0", None):
            self.assertEqual(sample(), sample(**{k:v for k in ("player.casting","player.empowering",
                        "player.channeling","player.cast_kind","player.cast_left","gcd.remains","essence")}))
    def test_timers(self):
        for n,color in [(11,MINT),(4,GOLD),(3,GOLD),(2,RED),(0,RED),(None,MUTED)]:
            s=sample(n)
            self.assertEqual(s.color,color)
            self.assertEqual(s.refresh,"15 秒")
        self.assertIn("空窗",sample(0).message)
        self.assertIn("未读清",sample(None).message)
        self.assertIn("现在开黑檀",sample(refresh="OK").message)
    def test_ranks(self):
        for n in (2,4,9):
            for fire,earth in (("OK","OK"),("OK","13"),("11","OK")):
                self.assertEqual("1 档",sample(n,"0",fire,earth).empower_rank)
                self.assertIn("瞬发满档",sample(n,"1",fire,earth).message)
                self.assertNotIn("满档",sample(n,None,fire,earth).message)
    def test_conflicts(self):
        self.assertEqual(sample(fire=None).fire,"?")
        self.assertEqual(sample(fire="0").fire,"冷却中")
        self.assertEqual(sample(**{"fire_breath.available":"0"}).fire,"不可用")
        self.assertIsNone(sample(charges="9").charges)
        self.assertFalse(sample(fire="8",earth="3").message)
        s=sample(**{"buff.essence_burst.stack":"2"})
        self.assertEqual((s.burst,s.burst_limit,s.message,s.empower_rank),(2,2,"","1 档"))
    def test_flight_is_not_proof_of_leaving_combat(self):
        self.assertEqual(sample(0,**{"player.input_context":"0"}).message,"仅显示计时")
        self.assertNotIn("1 档",sample(tip=None).message)

    def test_cooling_is_not_an_eruption_prompt(self):
        for can_cast in ("0","1",None):
            self.assertFalse(sample(fire="21",earth="36",**{"eruption.available":can_cast}).message)

    def test_1853_ebon_ready_through_extension_and_drop(self):
        for n in (3,4,3,2,1,0):
            for stacks in ("0","1","2",None):
                s=sample(n,fire="16",earth="16",refresh="OK",
                         **{"buff.essence_burst.stack":stacks,"essence":"0","eruption.cast_ms":"780"})
                self.assertEqual((s.ebon,s.message,s.empower_rank),(n,"现在开黑檀",""))

    def test_1853_one_free_eruption_uses_real_duration(self):
        # Video 1:00.77 / 1:01.25, 3:21.28 / 3:22.37. Dash rounds aura up.
        for n,cd,fire,earth,stacks,cast,gcd,ok in ((3,5,5,4,1,1051,1263,False),(3,4,4,4,1,1051,811,True),
                                                  (3,7,14,21,1,784,807,True),(2,6,13,20,2,790,0,False)):
            for solo in (True,False):
                s=sample(n,fire=str(fire),earth=str(earth),refresh=str(cd),solo=solo,age_ms=190,
                         **{"buff.essence_burst.stack":str(stacks),"eruption.cast_ms":str(cast),
                            "gcd.remains":str(gcd),"charges":"2"})
                self.assertEqual(s.message=="喷发可续时",ok,s)
                self.assertEqual(s.burst,stacks)
                if ok:self.assertFalse(s.prescience_alert)

    def test_free_eruption_guards(self):
        def proc(n=3,**extra):
            args={"buff.essence_burst.stack":"1","eruption.cast_ms":"1051","gcd.remains":"0",
                  "fire":"9","earth":"4","refresh":"6","breath_of_eons.cooldown":"15"}
            return sample(n,**{**args,**extra})
        for n in (0,1,2,3,4,5,6,15):
            self.assertEqual(proc(n).message=="喷发可续时",3<=n<=5)
        for key,values in {
            "target.attackable":[None,"0"], "eruption.available":[None,"0"], "eruption.cooldown":[None,"1"],
            "player.input_context":[None,"0","3","4"], "buff.essence_burst.stack":["0",None,"3"],
            "fire":["OK",None], "earth":["OK",None], "tip":["1",None], "refresh":["OK",None],
            "eruption.cast_ms":[None,"0","1500","4001"], "gcd.remains":[None,"950"],
            "age_ms":[None,449,1000], "breath_of_eons.cooldown":["OK"]
        }.items():
            for v in values:
                self.assertNotEqual(proc(**{key:v}).message,"喷发可续时",(key,v))
        for key in ("fire_breath","upheaval"):
            self.assertNotEqual(proc(**{key+".cooldown":"OK",key+".available":"0"}).message,"喷发可续时")
        for key in ("player.cast_left","player.casting","player.empowering","player.cast_kind"):
            self.assertEqual(proc(),proc(**{key:"1"}))
        self.assertEqual(proc(**{"buff.essence_burst.stack":"2"}).message,"喷发可续时")
        self.assertEqual(proc(**{"breath_of_eons.cooldown":"OK","hold":True}).message,"喷发可续时")

    def test_inactive(self):
        for v in ("0","3","4",None):
            self.assertNotIn("续黑檀",sample(fire="8",earth="3",**{"player.input_context":v}).message)

    def test_only_one_lit_card_and_no_competing_prescience(self):
        for solo in (True,False):
            for fire, earth, pick in (("OK","OK","fire_breath"),("OK","8","fire_breath"),
                                      ("17","OK","upheaval"),("17","8","")):
                for n in (3,4,8,13):
                    for tip in ("0","1"):
                        s=sample(n,tip,fire,earth,solo=solo,charges="2")
                        self.assertEqual(s.highlight,pick)
                        if pick:
                            self.assertEqual(s.empower_rank,"满档" if tip=="1" else "1 档")
                            self.assertFalse(s.prescience_alert)
                        self.assertEqual(sample(n,tip,fire,earth,"OK",solo=solo).highlight,"ebon_might")

    def test_highlight_exceptions_and_unknowns(self):
        eons={"breath_of_eons.cooldown":"OK","deep_breath.available":"0"}
        self.assertFalse(sample(0,refresh="OK",**eons).highlight)
        self.assertEqual(sample(0,refresh="OK",hold=True,**eons).highlight,"ebon_might")
        self.assertFalse(sample(9,**eons).highlight)
        self.assertEqual(sample(13,refresh="OK",plan=PRESETS[2]).highlight,"fire_breath")
        self.assertEqual(sample(9,hold=True,**eons).highlight,"fire_breath")
        self.assertEqual(sample(2,tip="1").highlight,"fire_breath")
        for n in (0,1,2,None):
            self.assertFalse(sample(n).highlight)
        for k,v in (("player.input_context","4"),("player.input_context","0"),("target.attackable",None),
                    ("target.attackable","0"),("tip",None),("age_ms",1000),("refresh",None)):
            self.assertFalse(sample(**{k:v}).highlight)
        self.assertFalse(sample(refresh="OK",age_ms=1100).highlight)
        p=Plan("chronowarden",PRESETS[0].talents,True)
        for val in ("4",None):
            self.assertFalse(sample(7,fire="7",plan=p,**{"buff.magnified_fate.remains":val}).highlight)
        self.assertFalse(sample(8,fire="7",plan=Plan("chronowarden",p.talents-{"upheaval"})).highlight)
        self.assertEqual(sample(7,**{"fire_breath.available":"0"}).highlight,"upheaval")

    def test_capped_afterimage_and_ebon_precedence(self):
        for n,tip,refresh,expected in [(8,"0","5",""),(8,"0","OK","ebon_might"),(8,"1","5","fire_breath"),
                                       (4,"0","6","fire_breath")]:
            self.assertEqual(sample(n,tip,refresh=refresh,**{"buff.essence_burst.stack":"2"}).highlight,expected)
        self.assertEqual(sample(10,**{"eruption.available":"0","buff.essence_burst.stack":"2"}).highlight,"fire_breath")

    def test_2235_ordinary_eruption_and_tight_windows(self):
        p=Plan("chronowarden",PRESETS[0].talents|{"volcanism","ignition_rush"})
        def proc(n,b,cast,gcd,**changes):
            fields={"fire":"4","earth":"6","refresh":"16","essence":"2","charges":"2",
                    "buff.essence_burst.stack":str(b),"eruption.cast_ms":str(cast),"gcd.remains":str(gcd)}
            return sample(n,plan=p,age_ms=150,**{**fields,**changes})
        for n,b,cast,gcd,expected in [(4,1,1051,0,"喷发可续时"),(3,2,1051,1208,"喷发时间紧"),
                                     (3,2,1051,752,"喷发可续时"),(2,1,964,0,"喷发时间紧"),
                                     (4,0,1607,1104,"喷发可续时"),(4,0,1752,479,"喷发可续时")]:
            s=proc(n,b,cast,gcd)
            self.assertEqual(s.message,expected)
            self.assertFalse(s.highlight or s.prescience_alert)
        for n,b,cast,gcd in ((1,1,964,0),(0,2,964,0),(2,0,1607,0),(2,2,1051,1150),(7,0,1607,0)):
            self.assertNotIn("喷发",proc(n,b,cast,gcd).message)
        for key,v in [("essence","0"),("essence",None),("eruption.available","0"),("eruption.available",None),
                      ("buff.essence_burst.stack",None),("tip","1"),("refresh","OK"),("fire","OK"),("earth",None)]:
            self.assertNotIn("喷发",proc(4,0,1607,1104,**{key:v}).message)

if __name__=="__main__":
    unittest.main()
