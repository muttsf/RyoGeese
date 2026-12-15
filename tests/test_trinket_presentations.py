"""Synthetic slot-13 presentation checks. No capture, desktop or input session."""
import importlib.util
import json
from pathlib import Path
from queue import Queue
import sys
import unittest
from unittest.mock import Mock, patch

APP = Path(__file__).resolve().parents[1] / 'app'
sys.path.insert(0, str(APP))
from havoc.frame import FrameOrder
from havoc.priority import Answer
from pipeline_types import Outcome, Stamp
from presentation_state import PresentationState
from trinket_hint import trinket_ready


def packet(n=1):
    return dict(kind="facts", session="reader", revision=0, generation=1, seq=n,
                sourceOrdinal=n, nativeFrameTicks=10_000_000 + n, facts=[], faults=[],
                trinket13Ready=True, receivedAgeMs=35)


def facts():
    return {"player.input_context": 1, "target.attackable": True, "player.channeling": False}


class StrictSourceHint(unittest.TestCase):
    def setUp(self):
        self.now = 1_000_000_000
        self.state = PresentationState({"test": "Test"}, clock_ns=lambda: self.now)
        self.state.start("QPC_NS_FIFO_NO_DISPLAY_TTL")
        self.state.set_profile("config")

    def offer(self, n, *, demo=False, edit=None):
        state = self.state
        p = packet(n)
        stamp = Stamp(state.session, state.clock, 0, 1, n, n, self.now, p["nativeFrameTicks"] * 100,
                      self.now, self.now)
        frame = dict(session=state.session, revision=0, generation=1, ordinal=n)
        work = state.offer(stamp, dict(frame=frame, packet=p))
        projection = dict(schema="reader-source-current-projection/1", raw_packet=p,
                          target_context="unconfirmed" if demo else "numeric_observation")
        details = dict(inputEvidence="WGC_CURRENT_SOURCE_TRIAL_ONLY",
                       providerFrame=frame, readerSourceProjection=projection,
                       recommendationDisposition="replace",
                       template=("warlock.demonology.diabolist.single" if demo else
                                 "priest.shadow.voidweaver.single"))
        if edit:
            edit(details, projection, p)
        retain = details["recommendationDisposition"] == "retain"
        return Outcome(work, None if retain else "test", "status", state.mode, json.dumps(details))

    def test_demonstrably_current_only_both_specs(self):
        for n in range(1, 3):
            self.state.accept(self.offer(n, demo=n == 2))
            self.assertTrue(self.state.view().trinket13_ready)
            self.state.note_waiting("WAITING_FACTS")
            self.assertTrue(self.state.view().trinket13_ready)
            self.state.note_waiting("NO_NEW_FRAME")
            self.assertFalse(self.state.view().trinket13_ready)
            self.assertEqual(self.state.view().skill, "test")
        self.state.accept(self.offer(3))
        self.now += 1_000_000_000
        self.assertFalse(self.state.view().trinket13_ready)
        self.assertEqual(self.state.view().skill, "test")

    def test_retain_control_and_previous_frame_do_not_relight(self):
        state = self.state
        state.accept(self.offer(1))
        stale, latest = self.offer(2), self.offer(3)
        self.assertFalse(state.view().trinket13_ready)
        state.accept(stale)
        self.assertFalse(state.view().trinket13_ready)
        state.accept(latest)
        self.assertTrue(state.view().trinket13_ready)
        state.request_mode("hold")
        self.assertFalse(state.view().trinket13_ready)
        state.accept(self.offer(4))
        self.assertFalse(state.view().trinket13_ready)
        state.request_mode("auto")
        self.assertFalse(state.view().trinket13_ready)
        state.accept(self.offer(5))
        self.assertTrue(state.view().trinket13_ready)
        state.accept(self.offer(6, edit=lambda d, r, p: d.update(recommendationDisposition="retain")))
        self.assertFalse(state.view().trinket13_ready)
        self.assertEqual(state.view().skill, "test")
        state.accept(self.offer(7))
        state.invalidate("RELOCATING")
        self.assertFalse(state.view().trinket13_ready)
        state.accept(self.offer(8))
        state.stop()
        self.assertFalse(state.view().trinket13_ready)

    def test_reject_offline_other_frame_and_no_target(self):
        for n, edit in enumerate((
                lambda d, r, p: d.update(inputEvidence="OFFLINE_CURRENT_FRAME_FIXTURE_ONLY"),
                lambda d, r, p: r.update(target_context="no_target"),
                lambda d, r, p: r.update(schema="reader-source-replay-projection/1"),
                lambda d, r, p: p.update(session="other"),
                lambda d, r, p: p.update(sourceOrdinal=100),
                lambda d, r, p: p.update(nativeFrameTicks=33),
                lambda d, r, p: p.pop("trinket13Ready")), 1):
            self.state.accept(self.offer(n, edit=edit))
            self.assertFalse(self.state.view().trinket13_ready)


def window_module(spec):
    """Load the real controller while stubbing the packaged widgets and the capture backend."""
    m = importlib.util.spec_from_file_location(spec + "._hint_window", APP / spec / "window.py")
    module = importlib.util.module_from_spec(m)
    modules = {key: Mock() for key in ("main_window", "recommendation_window", "setup_dialogs",
                                      "package_paths", "log_files", "havoc.session")}
    with patch.dict(sys.modules, modules):
        m.loader.exec_module(module)
    return module


class DirectHints(unittest.TestCase):
    def test_requires_positive_boolean_current_and_in_combat(self):
        self.assertTrue(trinket_ready(packet(), "skill", facts=facts()))
        for changes in (dict(trinket13Ready=1), dict(trinket13Ready="true"), dict(faults=["wrong"]),
                        dict(receivedAgeMs=1000), dict(receivedAgeMs=-1), dict(kind="clear")):
            self.assertFalse(trinket_ready({**packet(), **changes}, "skill", facts=facts()))
        self.assertFalse(trinket_ready(packet(), None, facts=facts()))
        for k, v in (("player.input_context", 0), ("player.channeling", True),
                     ("player.casting", True), ("player.empowering", True), ("target.attackable", False)):
            self.assertFalse(trinket_ready(packet(), "skill", facts={**facts(), k: v}))

    def test_havoc_wait_preview_and_loss(self):
        m = window_module("havoc")
        ui = m.Window.__new__(m.Window)
        ui.root, ui.order, ui.profile = Mock(), FrameOrder(), Mock()
        ui.keys, ui.hold, ui.overlay, ui.yolo = {}, False, None, None
        ui.session = Mock(events=Queue())
        ui.blank("loading")
        m.observe = Mock(return_value=(facts(), {"eye_beam": True}))
        m.decide = Mock(return_value=Answer("eye_beam"))
        def show(p):
            ui.session.events.put(p)
            ui.poll()
            return ui.view().trinket13_ready
        self.assertTrue(show(packet(1)))
        self.assertFalse(show(packet(1)))
        self.assertTrue(show(packet(2)))
        ui.trinket_until = 0
        ui.poll()
        self.assertFalse(ui.view().trinket13_ready)
        self.assertEqual(ui.view().skill, "eye_beam")
        ui.hold = True
        self.assertFalse(show(packet(3)))
        ui.hold = False
        m.decide.return_value = Answer(preview="eye_beam")
        self.assertFalse(show(packet(4)))
        m.decide.return_value = Answer("eye_beam")
        self.assertTrue(show(packet(5)))
        self.assertFalse(show(dict(packet(6), kind="clear")))
        self.assertTrue(show(packet(7)))
        ui.stop()
        self.assertFalse(ui.view().trinket13_ready)

    def test_evoker_recommendations_only(self):
        m = window_module("augmentation")
        for spec in ("augmentation", "devastation"):
            ui = m.Window.__new__(m.Window)
            ui.spec, ui.monitoring, ui.hold, ui.group_rotation = spec, False, False, False
            ui.profile, ui.log, ui.review, ui.pull = Mock(), Mock(), Mock(started=None), Mock()
            ui.review.observe.return_value = False
            ui.names, ui.keys, ui.overlay = {"living_flame": "test"}, {}, None
            ui.engine = Mock()
            ui.engine.decide.return_value = ("living_flame", "test")
            ui.engine.previewing.return_value = False
            ui.engine.caption.return_value = ""
            m.observe = Mock(return_value=(facts(), {"living_flame": True}))
            ui.present(packet())
            self.assertTrue(ui.view().trinket13_ready)
            ui.hold = True
            ui.present(packet(2))
            self.assertFalse(ui.view().trinket13_ready)
            ui.hold = False
            ui.present(packet(3))
            self.assertTrue(ui.view().trinket13_ready)
            ui.present(dict(packet(4), receivedAgeMs=1000))
            self.assertFalse(ui.view().trinket13_ready)
            ui.present(packet(5))
            self.assertTrue(ui.view().trinket13_ready)
            ui.engine.decide.return_value = (None, "wait")
            ui.present(packet(6))
            self.assertFalse(ui.view().trinket13_ready)
