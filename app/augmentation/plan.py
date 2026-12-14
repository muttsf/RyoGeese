"""Shared combat rules. Talent selections come from the parsed SIMC export."""
from dataclasses import dataclass


CAST_EBON = "现在开黑檀"
FLY_FIRST = "先飞亘古"
HOLD_EBON = "黑檀先不开"
PRESCIENCE_LOW = 3


@dataclass(frozen=True)
class Plan:
    hero: str
    talents: frozenset
    four_piece: bool | None = None

    @classmethod
    def from_profile(cls, profile):
        return cls(profile.hero, profile.talents, profile.season_set.active(4))

    @property
    def double(self):
        return "doubletime" in self.talents

    @property
    def label(self):
        return "鳞长" if self.hero == "scalecommander" else ("时空守卫" if self.double else "时空·续时")

    @property
    def flight(self):
        return "breath_of_eons" if "breath_of_eons" in self.talents else "deep_breath"

    @property
    def skip(self):
        return "time_skip" in self.talents and "interwoven_threads" not in self.talents

    @property
    def limit(self):
        return 2 if "essence_attunement" in self.talents else 1

    def full_proc(self, stacks):
        return "afterimage" in self.talents and stacks == self.limit

    def can_skip(self, eons_cd, tip_cd, tipped):
        return self.skip and (("chronoboon" not in self.talents and self.flight == "breath_of_eons"
                               and eons_cd is not None and eons_cd >= 15)
                              or (tip_cd is not None and tip_cd >= 6 and tipped is False))


def refresh_window(facts):
    # Non-Double-time APL checks the remaining buff at cast completion against
    # 40% of duration. Approximate with the 10 s base and the visible cast time.
    cast = facts.get("ebon_might.cast_ms") or facts.get("gcd.max")
    return 4 + (cast if cast and .5 <= cast <= 1.5 else 0.)


def ebon_call(plan, facts, buttons, hold=False):
    """Called during combat or on the previewed first combat GCD. Never guess a blank aura."""
    em = facts.get("buff.ebon_might_self.remains")
    if type(em) not in (int, float) or not 0 <= em < 100 or buttons.get("ebon_might") is not True:
        return ""
    if not plan.double:
        return CAST_EBON if em <= refresh_window(facts) else HOLD_EBON
    if em == 0 and plan.flight == "breath_of_eons" and not hold:
        fly = buttons.get("breath_of_eons")
        if fly is None or (fly and facts.get("target.attackable") is not True):
            return ""
        if fly:
            return FLY_FIRST
    return CAST_EBON


def prescience_hint(charges, left, solo):
    if charges not in (1, 2):
        return ""
    if solo and left is not None and left <= PRESCIENCE_LOW:
        return "补先知"
    return "先知满" if charges == 2 else ""
