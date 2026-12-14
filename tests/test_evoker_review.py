import sys
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"app"))
from augmentation.review import Review, EBON, RAGE, comparison
from augmentation.frame import layout, observe, FrameOrder, PullTransitions

def packet(spec, **overrides):
    schema, kinds, skills = layout(spec)
    defaults = {"target.attackable":"1","player.input_context":"1","gcd.max":"1285","essence":"5"}
    fields = []
    for key in kinds:
        raw = overrides.get(key,defaults.get(key,"OK" if key.endswith(".cooldown") else "0"))
        fields.append(dict(scope=schema,name=key,status="known" if raw is not None else "unknown",value=raw))
    return dict(faults=[],facts=fields)

def feed(test, now, context=1, skill="living_flame", hold=False, **changes):
    facts = {"target.attackable":True,"player.input_context":context,"player.casting":False,
             "player.channeling":False,"player.empowering":False,"gcd.remains":0., EBON:4, RAGE:0}
    facts.update(changes)
    test.prepare(now,facts)
    test.observe(now,facts,skill,hold)
    return facts

class Evidence(unittest.TestCase):
    def test_cast_cells(self):
        f, _ = observe(packet("augmentation", **{"player.cast_kind":"3","player.cast_left":"728"}))
        self.assertEqual(f["player.cast_kind"], 3)
        self.assertEqual(f["player.cast_left"], .728)
        f, _ = observe(packet("augmentation", **{"player.cast_kind":"4","player.cast_left":None}))
        self.assertIsNone(f["player.cast_kind"])
        self.assertIsNone(f["player.cast_left"])

    def test_pull_phase_survives_only_observed_flight(self):
        pull, review = PullTransitions(), Review("augmentation")
        def emit(t, combat, charges, up, gray=False):
            f, b = observe(packet("augmentation", **{"player.input_context":str(combat),
                "charges":str(charges), "breath_of_eons.cooldown":"OK" if up else "108",
                "living_flame.available":"0" if gray else "1",
                "breath_of_eons.available":"0" if gray else "1"}))
            pull.prepare(t, f, b)
            review.prepare(t, f)
            review.observe(t, f, None)
            return f
        emit(0,0,2,True)
        spent = emit(.5,1,1,True)
        self.assertTrue(spent["pull.prescience_spent"])
        self.assertEqual(spent["buff.prescience.remains"],0)
        for time in (1,1.5,2):
            flight = emit(time,0,1,False,True)
            self.assertTrue(flight["player.eons_flight"])
            self.assertEqual(flight["player.input_context_raw"],0)
        self.assertEqual(emit(2.5,1,1,False)["combat.seconds"],2)
        self.assertEqual(review.events["breath_of_eons"],1)
        self.assertFalse(emit(3,0,1,False,True)["pull.prescience_spent"])
        self.assertTrue(review.ended)
        emit(3.5,1,2,True)
        self.assertNotIn("player.eons_flight",emit(7,0,1,False,True))

    def test_cross_panel_and_duplicate_rejected(self):
        p=packet("devastation")
        with self.assertRaises(ValueError): observe(p,"augmentation")
        p["facts"].append(p["facts"][-1])
        with self.assertRaises(ValueError): observe(p,"devastation")

    def test_no_stale_button(self):
        p=packet("augmentation",**{"charges":"1","prescience.available":"1","prescience.cooldown":"4",
                                    "ebon_might.available":"1","ebon_might.cooldown":None,
                                    "ebon_might.cast_ms":"1200"})
        f,b=observe(p)
        self.assertTrue(b["prescience"])
        self.assertIsNone(b["ebon_might"])
        self.assertAlmostEqual(f["ebon_might.cast_ms"],1.2)
        p["faults"]=["wrong"]
        with self.assertRaises(ValueError):observe(p)

    def test_frame_fence(self):
        o=FrameOrder()
        p=dict(session="a",revision=0,seq=1,generation=1,sourceOrdinal=1,kind="facts")
        self.assertTrue(o.accept(p))
        self.assertFalse(o.accept(p))
        o.relocate()
        self.assertFalse(o.accept(dict(p,seq=2)))
        self.assertTrue(o.accept(dict(p,seq=3,revision=1)))

    def test_observed_pull_and_full_window(self):
        r=Review("augmentation")
        feed(r,0,0)
        for i in range(618):
            f=feed(r,(i+1)*.5,**{EBON: int(i<480)})
            if i==0:self.assertEqual(f["combat.seconds"],0)
        self.assertEqual(r.summary()["seconds"],300)
        self.assertFalse(r.partial)
        self.assertAlmostEqual(r.summary()["coverage"],80,delta=.12)
        self.assertEqual(r.summary()["unknownSeconds"],0)
        self.assertIn("比个人模拟",comparison(r.last,dict(ebon_might_self_uptime_pct=86,casts_mean={}),{}))
        feed(r,312,0)
        feed(r,312.5)
        self.assertEqual(r.elapsed,0.)
        self.assertIsNotNone(r.last)

    def test_gap_and_unknown_never_fill(self):
        r=Review("augmentation")
        self.assertIsNone(feed(r,1)["combat.seconds"])
        feed(r,1.5)
        feed(r,2,**{EBON:None})
        feed(r,2.5)
        r.gap()
        feed(r,6)
        self.assertEqual(r.summary()["knownSeconds"],.5)
        self.assertEqual(r.summary()["unknownSeconds"],4.5)
        self.assertTrue(r.partial)

    def test_charges_and_duplicate_cd(self):
        r=Review("devastation")
        for i,(charge,ready,rage) in enumerate([(2,True,0),(1,True,12),(0,False,11),(0,False,10)]):
            feed(r,i,**{"fire_breath.charges":charge,"cooldown.fire_breath.up":ready,
                        RAGE:rage,"cooldown.dragonrage.up":i<2})
        self.assertEqual(r.events["fire_breath"],2)
        self.assertEqual(r.events["dragonrage"],1)

    def test_only_observed_flights_count_and_expiration_does_not(self):
        r = Review("devastation")
        for n, (flight, ready) in enumerate(((False, True), (True, True), (True, True), (False, True),
                                            (True, False), (True, False), (False, False), (False, True),
                                            (True, True), (False, True), (False, False))):
            feed(r,n*.5,**{"player.deep_breath_flight":flight, "cooldown.deep_breath.up":ready})
        self.assertEqual(r.events["deep_breath"],3)

    def test_surge_across_unknown_requires_spend_and_is_counted_once(self):
        for spent in (None,"fire_breath","eternity_surge"):
            r = Review("devastation")
            for n, ready in enumerate((True,None,False,False,False,False)):
                feed(r,n*.5,**{"cooldown.eternity_surge.up":ready,
                                "player.empower_spent":spent if n>=2 else None})
            self.assertEqual(r.events["eternity_surge"],int(spent=="eternity_surge"))

    def test_no_cast_gcd_or_channel_counted_as_gap(self):
        r=Review("devastation")
        feed(r,0,0)
        for i in range(1,10):
            feed(r,i,skill=None,**{"player.empowering":True})
        self.assertEqual(r.longest,0.)
        for i in range(10,14):
            feed(r,i,skill=None)
        self.assertEqual(r.longest,3.)
