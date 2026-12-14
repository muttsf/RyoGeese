"""Synthetic panel transitions only. No character export, logs or game required."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from augmentation.review import Review


RUN = "buff.strafing_run.remains"
FLIGHT = "player.deep_breath_flight"
EMPOWER = "player.empowering"
CHARGES = "fire_breath.charges"
RECHARGE = "cooldown.fire_breath.remains"
SURGE = "cooldown.eternity_surge.up"


def count(rows, *, gap=False, step=.5, spec="devastation"):
    review = Review(spec)
    for n, row in enumerate(rows):
        if n == 2 and gap:
            review.gap()
        facts = {"player.input_context": 1, "target.attackable": True,
                 "player.casting": False, "player.channeling": False, EMPOWER: False, **row}
        review.prepare(n * step, facts)
        review.observe(n * step, facts, None)
    return review.summary()["observedEdges"]


class DevastationEdges(unittest.TestCase):
    def setUp(self):
        ready = {"cooldown.deep_breath.up": True, "deep_breath.usable": True}
        self.flight = [
            {**ready, "player.input_context": 0, RUN: 0},
            {**ready, RUN: 18},
            {RUN: 17, "cooldown.deep_breath.up": True, "deep_breath.usable": False,
             "living_flame.usable": False, "disintegrate.usable": False},
        ]
        self.surge = [
            {"target.attackable": False, SURGE: True, CHARGES: 1},
            {EMPOWER: True, SURGE: None, CHARGES: 1},
            {EMPOWER: True, SURGE: False, "cooldown.eternity_surge.remains": 27, CHARGES: 1},
        ]
        self.fire = [{CHARGES: 0, RECHARGE: cd, SURGE: False, EMPOWER: cd > 1}
                     for cd in (1, 30, 29)]

    def test_lock_after_strafing_run_counts_once_and_expiry_is_not_a_flight(self):
        expired = [{RUN: 1, "cooldown.deep_breath.up": True},
                   {RUN: 0, "cooldown.deep_breath.up": False}]
        self.assertEqual(count(self.flight + expired), {"deep_breath": 1})
        for i in (1, 2):
            self.flight[i][FLIGHT] = True
            self.assertEqual(count(self.flight, step=.9), {"deep_breath": 1})
            del self.flight[i][FLIGHT]
        self.flight[2]["living_flame.usable"] = True
        self.assertEqual(count(self.flight), {})

    def test_surge_after_retarget_needs_ready_then_obscured_then_fresh_cooldown(self):
        self.assertEqual(count(self.surge), {"eternity_surge": 1})
        self.surge[2]["player.empower_spent"] = "eternity_surge"
        self.assertEqual(count(self.surge), {"eternity_surge": 1})
        del self.surge[2]["player.empower_spent"]
        for index, field, value in ((0, SURGE, None), (1, EMPOWER, False),
                                    (2, CHARGES, None), (2, "cooldown.eternity_surge.remains", 1)):
            rows = self.surge.copy()
            rows[index] = {**rows[index], field: value}
            self.assertEqual(count(rows), {})

    def test_fire_recharged_and_spent_between_samples_needs_confirmed_reset(self):
        self.assertEqual(count(self.fire), {"fire_breath": 1})
        self.assertEqual(count(self.fire[:2]), {})
        self.fire[2][RECHARGE] = 1
        self.assertEqual(count(self.fire), {})
        self.fire[2][RECHARGE] = 29
        self.fire[1][EMPOWER] = False
        self.assertEqual(count(self.fire), {})

    def test_no_recovery_across_gap_or_other_spec(self):
        for rows in (self.flight, self.surge, self.fire):
            self.assertEqual(count(rows, gap=True), {})
            self.assertEqual(count(rows, step=1.5), {})
            self.assertEqual(count(rows, spec="augmentation"), {})


if __name__ == "__main__":
    unittest.main()
