"""Five-minute dummy review. Timings and edges are measurements, never recommendation input."""
from collections import Counter

EBON = "buff.ebon_might_self.remains"
RAGE = "buff.dragonrage.remains"
TRACK = {"augmentation": ("ebon_might", "fire_breath", "upheaval", "breath_of_eons", "deep_breath"),
         "devastation": ("dragonrage", "fire_breath", "eternity_surge", "deep_breath")}
WINDOW = 300.0
GAP = 1.20


def _devastation_spend(before, old, current):
    """Recover transitions split over three consecutive samples, without consulting hints."""
    if not before or before.get("player.input_context") not in (0, 1) or old.get("player.input_context") != 1:
        return None
    # The first flight can grant Strafing Run a sample before the buttons lock.
    # Expiration without another flight must never count as a return.
    run = "buff.strafing_run.remains"
    if (before.get(run) == 0 and (old.get(run) or 0) > 3
            and 0 < (current.get(run) or 0) <= old[run]
            and before.get("cooldown.deep_breath.up") is True
            and before.get("deep_breath.usable") is True
            and old.get("player.deep_breath_flight") is not True
            and current.get("cooldown.deep_breath.up") is True
            and all(current.get("player." + k) is False for k in ("casting", "channeling", "empowering"))
            and all(current.get(k + ".usable") is False for k in ("deep_breath", "living_flame", "disintegrate"))):
        return "deep_breath"

    if (before.get("player.input_context") != 1 or before.get("player.empowering") is not False
            or old.get("player.empowering") is not True or current.get("player.empowering") is not True):
        return None
    charges = "fire_breath.charges"
    surge = "cooldown.eternity_surge.up"
    # Reacquiring a target can clear preview history. Require observed readiness,
    # one obscured sample, a fresh cooldown and an unspent Fire Breath charge.
    if (before.get(surge) is True and old.get(surge) is None and current.get(surge) is False
            and (current.get("cooldown.eternity_surge.remains") or 0) > 10
            and (before.get(charges) or 0) > 0 and before[charges] == old.get(charges) == current.get(charges)
            and all(f.get("player.empower_spent") != "fire_breath" for f in (old, current))):
        return "eternity_surge"
    # Fire Breath can recharge and be spent between samples. Require a reset
    # from the last second to a sustained long recharge, not a lone timer jump.
    timer = "cooldown.fire_breath.remains"
    if (before.get(charges) == old.get(charges) == current.get(charges) == 0
            and before.get(timer) == 1 and 10 < (current.get(timer) or 0) <= (old.get(timer) or 0)
            and all(f.get(surge) is False for f in (before, old, current))
            and all(f.get("player.empower_spent") != "eternity_surge" for f in (old, current))):
        return "fire_breath"
    return None


class Review:
    def __init__(self, spec):
        self.spec = spec
        self.aura = EBON if spec == "augmentation" else RAGE
        self.started = None
        self.prev = None
        self._before = None
        self.partial = False
        self.ended = False
        self.elapsed = self.known = self.uptime = self.block = self.longest = 0.
        self.readable = self.target = 0.
        self.events = Counter()
        self.last_event = {}
        self.observed = Counter()
        self.held = False
        self.last = None

    def prepare(self, now, facts):
        """Determine time since an observed pull. Do not infer the pull when attaching mid-fight."""
        context = facts.get("player.input_context")
        if context == 0:
            if self.started is not None and not self.ended:
                self.ended = True
                self.last = self.summary()
            self.prev = (now, facts, False)
        elif context == 1 and (self.started is None or self.ended):
            before, previous = self.prev, self.last
            self.__init__(self.spec)
            self.prev, self.last = before, previous
            self.started = now
            self.partial = not (before and before[1].get("player.input_context") == 0
                                and 0 < now - before[0] <= GAP)
        facts["combat.seconds"] = (round(now - self.started, 3) if self.started is not None
                                   and context == 1 and not self.partial else None)

    def observe(self, now, facts, skill, hold=False):
        if self.started is None or self.ended or self.elapsed >= WINDOW:
            return False
        context = facts.get("player.input_context")
        if context == 0:
            return False
        self.held |= hold
        t = max(0., now - self.started)
        self.elapsed = min(WINDOW, t)
        before, self._before = self._before, None
        # Unknown, relocation or lost frames must never pad aura uptime.
        if self.prev:
            prior, old, blocked = self.prev
            step = now - prior
            if 0 < step <= GAP:
                if t <= WINDOW and context == 1:
                    recovered = None
                    if self.spec == "devastation" and step < 1:
                        recovered = _devastation_spend(before, old, facts)
                        self._before = old
                    for name in TRACK[self.spec]:
                        key = "cooldown." + name + ".up"
                        edge = old.get(key) is True and facts.get(key) is False
                        if self.spec == "devastation" and name == "deep_breath":
                            # Strafing Run can start without a cooldown and expire
                            # without a second flight. Count observed flight entries.
                            edge = (facts.get("player.deep_breath_flight") is True
                                    and old.get("player.deep_breath_flight") is not True)
                        if name == "eternity_surge":
                            # At empower start the cooldown may be unread for a sample.
                            # Require the observed spend from this same empower.
                            edge |= (facts.get("player.empower_spent") == name
                                     and old.get("player.empower_spent") != name
                                     and old.get(key) is None and facts.get(key) is False)
                        if name == "fire_breath":
                            a, b = old.get("fire_breath.charges"), facts.get("fire_breath.charges")
                            edge |= a is not None and b is not None and a-b == 1
                        if name == "dragonrage":
                            edge |= old.get(RAGE) == 0 and (facts.get(RAGE) or 0) > 0
                        # An aura/charge and its timer can update one frame apart.
                        limit = 2.0 if name == "dragonrage" else .8
                        if (edge or recovered == name) and now - self.last_event.get(name,-10) > limit:
                            self.events[name] += 1
                            self.last_event[name] = now
                    if self.spec == "augmentation":
                        n, m = old.get("charges"), facts.get("charges")
                        if n is not None and m is not None and n - m == 1:
                            self.events["prescience"] += 1
                dt = max(0., self.elapsed - max(0., prior - self.started))
                if old.get("player.input_context") == 1 and context == 1:
                    self.readable += dt
                    for name in TRACK[self.spec]:
                        key = "cooldown." + name + ".up"
                        if all(frame.get(key) is not None or
                               (name == "dragonrage" and frame.get(RAGE) is not None) or
                               (name == "fire_breath" and frame.get("fire_breath.charges") is not None)
                               for frame in (old,facts)):
                            self.observed[name] += dt
                    if old.get("target.attackable") is True and facts.get("target.attackable") is True:
                        self.target += dt
                    a, b = old.get(self.aura), facts.get(self.aura)
                    if a is not None and b is not None:
                        self.known += dt
                        self.uptime += dt * ((a > 0) + (b > 0)) / 2
                self.block = self.block + dt if blocked else 0.
                self.longest = max(self.block, self.longest)
            else:
                self.block = 0.
        # Flag a *candidate* only. A cast, empower, channel or GCD is not an empty recommendation.
        stalled = (not skill and context == 1 and facts.get("target.attackable") is True
                   and facts.get("gcd.remains") == 0
                   and all(facts.get("player." + k) is False for k in ("casting","channeling","empowering")))
        self.prev = now, facts, stalled
        if t >= WINDOW:
            self.last = self.summary()
            return True
        return False

    def gap(self):
        self.prev = None
        self._before = None
        self.block = 0.

    def summary(self):
        return dict(seconds=round(self.elapsed, 2), midPull=self.partial, held=self.held,
                    panelSeconds=round(self.readable, 2), targetSeconds=round(self.target, 2),
                    aura=self.aura, knownSeconds=round(self.known, 2),
                    coveredSeconds=round(self.uptime, 2), downSeconds=round(self.known-self.uptime, 2),
                    unknownSeconds=round(max(0., self.elapsed-self.known), 2),
                    coverage=round(100*self.uptime/self.known, 2) if self.known else None,
                    longestPossibleGap=round(self.longest, 2), observedEdges=dict(self.events),
                    skillReadSeconds={k:round(v,2) for k,v in self.observed.items()})


def comparison(record, baseline, names):
    valid = record["seconds"] >= WINDOW and not record["midPull"] and not record["held"]
    label = "黑檀" if record["aura"] == EBON else "龙怒"
    pct = record["coverage"]
    title = "前 5 分钟" if valid else f'本段 {record["seconds"]:.0f} 秒'
    lines = [title, f"{label} {pct:.1f}%" if pct is not None else f"{label}未读清"]
    if not valid:
        lines.append("仅记录，需从脱战开始连续打满 5 分钟且不暂缓爆发")
    elif min(record["targetSeconds"], record["knownSeconds"]) < WINDOW*.98:
        lines.append("目标或增益读数不完整，先核对录像")
        valid = False
    elif baseline and label == "黑檀":
        diff = pct - baseline["ebon_might_self_uptime_pct"]
        lines.append(f"比个人模拟 {diff:+.1f} 个百分点")
    if record["longestPossibleGap"] >= 2:
        lines.append(f'疑似空档 {record["longestPossibleGap"]:.1f} 秒')
    if valid and baseline:
        lines.append("观察次数 / 模拟均值")
        for k in ("fire_breath", "upheaval", "eternity_surge", "dragonrage", "breath_of_eons"):
            casts = baseline["casts_mean"].get(k, 0)
            if k in names and casts >= 1:
                actual = record["observedEdges"].get(k,0) if record["skillReadSeconds"].get(k,0) >= WINDOW*.90 else "?"
                lines.append(f'{names[k]} {actual}/{casts:.0f}')
    if valid and baseline:
        if label == "黑檀":
            lines.append(f'可见断档 {record["downSeconds"]:.1f} 秒')
        else:
            lines.append(f'个人模拟 {baseline["dps_mean"]:,.0f} DPS')
    return " · ".join(lines)
