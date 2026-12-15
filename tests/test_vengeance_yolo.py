# SPDX-License-Identifier: GPL-3.0-only
"""Vengeance-only decisions, synthetic frames and a fake clock/input device."""
from types import SimpleNamespace
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from vengeance.frame import KINDS, SCHEMA, observe
from vengeance.priority import decide
from vengeance.yolo import Sample, Yolo, prepare_bindings


class FakeKeyboard:
    def __init__(self):
        self.time = 10.0
        self.focus = (101, 202)
        self.presses = 0
        self.hotkey_error = 1409
        self.pending = False
        self.held = set()
        self.taps = []

    def now(self):
        return self.time

    def down(self, vk):
        return vk in self.held

    def plus_presses(self, focused, now):
        count, self.presses = self.presses, 0
        return count if focused else 0

    def plus_pending(self):
        return self.pending

    def release_plus(self):
        pass

    def foreground(self, hwnd, pid):
        return (hwnd, pid) == self.focus

    def tap(self, hwnd, pid, vk):
        if not self.foreground(hwnd, pid):
            raise AssertionError("input attempted on a background window")
        self.taps.append(vk)
        return True


class VengeanceInput(unittest.TestCase):
    def setUp(self):
        self.kb = FakeKeyboard()
        self.seq = 0
        self.bound = prepare_bindings({"fracture": "1", "spirit_bomb": "2", "fiery_brand": "3",
                                       "immolation_aura": "5", "sigil_of_flame": "6",
                                       "metamorphosis": "4", "throw_glaive": "R", "fel_devastation": "F"})
        self.worker = Yolo(self.bound, keyboard=self.kb)
        self.addCleanup(self.worker.close)
        self.worker.select_target(*self.kb.focus)

    def toggle(self):
        self.kb.time += .01
        self.kb.presses = 1
        self.worker.step()

    def frame(self, skill="spirit_bomb", ready=True, *, age=.02, hwnd=101, pid=202, **extra):
        self.seq += 1
        self.kb.time += .5
        facts = {"player.input_context": 1, "player.channeling": False, "target.attackable": True,
                 "gcd.remains": 0., "gcd.max": 1.2, "fury": 80, "soul_fragments": 6,
                 "buff.metamorphosis.up": False, "buff.untethered_rage.remains": 0.,
                 "dot.fiery_brand.remains": 0., "fiery_brand.charges": 2,
                 "buff.reavers_glaive.up": skill == "reavers_glaive", **extra}
        return Sample(self.seq, hwnd, pid, self.kb.time - age, skill, facts, {skill: ready}, skill)

    def submit(self, *args, **kwargs):
        self.worker.offer(self.frame(*args, **kwargs))
        self.worker.step()

    def test_hold_dispatches_the_actual_recommendation(self):
        profile = SimpleNamespace(hero="annihilator", talents={"spirit_bomb", "fiery_brand", "untethered_rage"},
                                  max_souls=6, max_cleave=3)
        values = {"fury": "80", "soul_fragments": "6", "gcd.max": "1200", "player.input_context": "1",
                  "target.attackable": "1", "fiery_brand.available": "1", "fiery_brand.charges": "2",
                  "metamorphosis.available": "1", "spirit_bomb.available": "1"}
        self.toggle()
        for hold, expected in ((False, "fiery_brand"), (True, "spirit_bomb"), (True, "metamorphosis")):
            if expected == "metamorphosis":
                values.update({"spirit_bomb.cooldown": "12", "buff.untethered_rage.remains": "8"})
            facts, ready = observe({"faults": [], "facts": [
                {"name": key, "scope": SCHEMA, "status": "known",
                 "value": values.get(key, "OK" if key.endswith(".cooldown") else "0")}
                for key in KINDS]})
            answer = decide(profile, facts, ready, hold=hold)
            self.assertEqual(answer.skill, expected)
            self.kb.time += .5
            self.seq += 1
            self.worker.offer(Sample(self.seq, 101, 202, self.kb.time - .02, answer.skill, facts, ready, answer.skill))
            self.worker.step()
        self.assertEqual(self.kb.taps, list(map(ord, "324")))

    def test_bindings(self):
        self.assertEqual(self.bound["throw_glaive"], ord("R"))
        self.assertEqual(self.bound["reavers_glaive"], ord("R"))
        for keys in ({"fracture": "q", "fiery_brand": "Q"}, {"fracture": "UNKNOWN"},
                     {"fracture": "1", "fel_devastation": "1"}, {"eye_beam": "1"}):
            with self.subTest(keys=keys), self.assertRaises(ValueError):
                prepare_bindings(keys)

    def test_rearm_requires_fresh_frame(self):
        self.submit()
        self.toggle()
        self.worker.step()
        self.assertEqual(self.kb.taps, [])
        self.submit()
        self.toggle()
        self.submit("fracture")
        self.toggle()
        self.worker.step()
        self.assertEqual(self.kb.taps, [ord("2")])
        self.submit("fracture")
        self.assertEqual(self.kb.taps, [ord("2"), ord("1")])

    def test_pull_requires_manual_toggle_and_fresh_frame_at_zero_resources(self):
        pull = {"player.input_context": 0, "fury": 0, "soul_fragments": 0}
        self.submit("immolation_aura", **pull)
        self.toggle()
        self.worker.step()
        self.assertEqual(self.kb.taps, [])
        self.submit("immolation_aura", **pull)
        self.assertEqual(self.kb.taps, [ord("5")])

    def test_pull_priority_and_fallbacks(self):
        profile = SimpleNamespace(hero="annihilator", talents={"fiery_brand", "spirit_bomb"})
        ready = dict.fromkeys(self.bound, True)
        self.toggle()
        for skill in ("immolation_aura", "sigil_of_flame", "fracture"):
            frame = self.frame(skill, **{"player.input_context": 0, "fury": 0, "soul_fragments": 0})
            answer = decide(profile, frame.facts, ready)
            self.assertEqual((answer.rule, answer.skill), ("pull", skill))
            self.worker.offer(Sample(frame.seq, frame.hwnd, frame.pid, frame.captured,
                                     answer.skill, frame.facts, dict(ready), answer.skill))
            self.worker.step()
            ready[skill] = False
        self.assertFalse(decide(profile, frame.facts, ready).skill)
        self.assertEqual(self.kb.taps, list(map(ord, "561")))

    def test_pull_blocks_non_openers_even_if_ready(self):
        self.toggle()
        for skill in ("metamorphosis", "fiery_brand", "spirit_bomb", "throw_glaive", "reavers_glaive"):
            self.submit(skill, **{"player.input_context": 0})
        self.assertEqual(self.kb.taps, [])
        self.submit("fiery_brand")
        self.assertEqual(self.kb.taps, [ord("3")])

    def test_pull_requires_valid_target_and_safe_input(self):
        self.toggle()
        for fields in ({"target.attackable": False}, {"target.attackable": None},
                       {"player.channeling": True}, {"player.channeling": None},
                       {"player.input_context": 3}, {"player.input_context": 4}):
            self.submit("immolation_aura", **{"player.input_context": 0, **fields})
        self.submit("immolation_aura", False, **{"player.input_context": 0})
        self.assertEqual(self.kb.taps, [])

    def test_pending_pull_cancelled_by_clear_or_focus_loss(self):
        for reason in ("clear", "focus"):
            self.toggle()
            self.submit("immolation_aura", **{"player.input_context": 0, "gcd.remains": .45})
            if reason == "clear":
                self.worker.invalidate("clear")
            else:
                self.kb.focus = (303, 404)
                self.worker.step()
                self.kb.focus = (101, 202)
            self.kb.time += .25
            self.worker.step()
            self.submit("immolation_aura", **{"player.input_context": 0})
            self.assertEqual(self.kb.taps, [])

    def test_vengeance_cooldowns_are_actionable_and_glaives_share_one_key(self):
        self.toggle()
        for skill in ("metamorphosis", "fiery_brand", "throw_glaive", "reavers_glaive"):
            self.submit(skill)
        self.assertEqual(self.kb.taps, list(map(ord, "43RR")))

    def test_manual_fel_devastation_and_channel(self):
        self.toggle()
        self.submit("fel_devastation")
        self.kb.held.add(ord("F"))
        self.submit()
        self.kb.held.clear()
        for channel in (True, True, None):
            self.submit(**{"player.channeling": channel})
        self.assertEqual(self.kb.taps, [])
        self.submit()
        self.assertEqual(self.kb.taps, [ord("2")])

    def test_window_loss_disarms_until_toggled(self):
        self.toggle()
        self.worker.offer(self.frame())
        self.kb.focus = (303, 404)
        self.worker.step()
        self.kb.focus = (101, 202)
        self.submit()
        self.assertEqual(self.kb.taps, [])
        self.toggle()
        self.submit()
        self.assertEqual(self.kb.taps, [ord("2")])

    def test_reused_handle_different_pid(self):
        self.toggle()
        self.kb.focus = (101, 303)
        self.submit(pid=303)
        self.submit(pid=303)
        self.assertEqual(self.kb.taps, [])

    def test_stale_future_and_repeated_frame(self):
        self.toggle()
        self.submit(age=.51)
        self.submit(age=-.1)
        self.assertEqual(self.kb.taps, [])
        frame = self.frame()
        self.worker.offer(frame)
        self.worker.step()
        self.worker.step()
        self.worker.offer(frame)
        self.worker.step()
        self.assertEqual(self.kb.taps, [ord("2")])

    def test_unavailable_unbound_other_spec(self):
        self.toggle()
        for skill, ready in (("spirit_bomb", False), ("spirit_bomb", None),
                             ("soul_cleave", True), ("eye_beam", True), ("demon_spikes", True)):
            self.submit(skill, ready)
        self.assertEqual(self.kb.taps, [])

    def test_chat_menu_ground_cursor_and_invalid_targets(self):
        self.toggle()
        for mode in (0, 3, 4, None):
            self.submit(**{"player.input_context": mode})
        for attackable in (False, None):
            self.submit(**{"target.attackable": attackable})
        self.assertEqual(self.kb.taps, [])

    def test_death_disarms_and_resurrection_requires_rearm_and_fresh_frame(self):
        self.toggle()
        self.submit("", **{"player.input_context": 2, "target.attackable": False})
        self.assertFalse(self.worker.active)
        self.submit("immolation_aura", **{"player.input_context": 0})
        self.submit("fracture")
        self.toggle()
        self.worker.step()
        self.assertEqual(self.kb.taps, [])
        self.submit("immolation_aura", **{"player.input_context": 0})
        self.assertEqual(self.kb.taps, [ord("5")])

    def test_relocation_drops_pending_frame_and_disarms(self):
        self.toggle()
        self.worker.offer(self.frame())
        self.worker.invalidate("重新定位")
        self.worker.step()
        self.submit()
        self.assertEqual(self.kb.taps, [])

    def test_hotkey_unavailable_or_stop_pending(self):
        self.toggle()
        self.kb.pending = True
        self.submit()
        self.kb.pending = False
        self.kb.presses = None
        self.submit()
        self.submit()
        self.assertEqual(self.kb.taps, [])

    def test_missing_combat_gcd_requires_a_fresh_sample(self):
        self.toggle()
        self.submit(**{"gcd.remains": None})
        self.worker.step()
        self.assertEqual(self.kb.taps, [])
        self.submit(**{"gcd.remains": 0., "gcd.max": None})
        self.assertEqual(self.kb.taps, [ord("2")])

    def test_gcd_lead_uses_capture_time_and_only_one_tap(self):
        self.toggle()
        self.submit(**{"gcd.remains": .45})
        self.kb.time += .22  # 450 ms in the source minus 20 ms of age and 220 ms of waiting.
        self.worker.step()
        self.assertEqual(self.kb.taps, [])
        self.kb.time += .02
        self.worker.step()
        self.worker.step()
        self.assertEqual(self.kb.taps, [ord("2")])
        events = self.worker.report()[2]
        self.assertEqual([e["gcdLeftMs"] for e in events if e["event"] == "yolo_tap"], [190])

    def test_toggle_cancels_pending_gcd(self):
        self.toggle()
        self.submit(**{"gcd.remains": .45})
        self.toggle()
        self.kb.time += .25
        self.worker.step()
        self.assertEqual(self.kb.taps, [])

    def test_manual_channel_key_cancels_pending_gcd(self):
        self.toggle()
        self.submit(**{"gcd.remains": .45})
        self.kb.time += .10
        self.kb.held.add(ord("F"))
        self.worker.step()
        self.kb.held.clear()
        self.kb.time += .15
        self.worker.step()
        self.submit()  # Prevent a fresh, pre-channel sample from undoing the manual guard.
        self.assertEqual(self.kb.taps, [])
        self.submit()
        self.assertEqual(self.kb.taps, [ord("2")])

    def test_new_channel_frame_replaces_pending_gcd(self):
        self.toggle()
        self.submit(**{"gcd.remains": .45})
        self.kb.time += .10
        self.seq += 1
        self.worker.offer(Sample(self.seq, 101, 202, self.kb.time - .02, "fracture",
                                 {"player.input_context": 1, "player.channeling": True,
                                  "target.attackable": True, "fury": 80, "soul_fragments": 6},
                                 {"fracture": True}))
        self.worker.step()
        self.kb.time += .15
        self.worker.step()
        self.assertEqual(self.kb.taps, [])

    def test_no_pending_tap_after_expiration(self):
        self.toggle()
        self.submit(**{"gcd.remains": .45})
        self.kb.time += .49
        self.worker.step()
        self.assertEqual(self.kb.taps, [])

    def test_metamorphosis_ignores_active_gcd(self):
        self.toggle()
        self.submit("metamorphosis", **{"gcd.remains": 1.1})
        self.assertEqual(self.kb.taps, [ord("4")])

    def test_missing_resource_even_with_generator_recommendation(self):
        self.toggle()
        for key in ("fury", "soul_fragments"):
            self.submit("fracture", **{key: None})
        self.assertEqual(self.kb.taps, [])
