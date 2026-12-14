"""Single-target Devastation, SimC b89849b9 evoker_devastation.simc (fs/sc/es/fb).

No AoE, trinkets, external buffs, group utilities, mobility or healing prompts.
The visible channel timer is not a tick counter. Never tell the player to clip
a channel solely on a rounded timer.
"""
NAMES = {
    "dragonrage": "狂龙之怒", "tip_the_scales": "扭转天平", "eternity_surge": "永恒之涌",
    "fire_breath": "火焰吐息", "disintegrate": "裂解", "unbound_flame": "释缚烈焰",
    "living_flame": "活化烈焰", "azure_sweep": "碧蓝横扫", "azure_strike": "碧蓝打击",
    "deep_breath": "深呼吸",
}
BURST = frozenset(("dragonrage", "deep_breath", "tip_the_scales"))


EMPOWERS = ("eternity_surge", "fire_breath")


class PreviewTransitions:
    """Track observed edges only. Never hold the previous recommendation or change the raw buttons."""
    def __init__(self):
        self.previous = self.flight = self.empower = None

    def prepare(self, now, facts, buttons):
        ctx = facts.get("player.input_context")
        if ctx not in (0, 1) or facts.get("target.attackable") is not True:
            self.__init__()
            return buttons
        old = self.previous
        if old is None or not 0 < now - old[0] < 1.0:
            self.__init__()
            old = None
        self.previous = now, facts.copy(), buttons.copy()
        idle = all(facts.get("player." + k) is False for k in ("casting", "empowering", "channeling"))
        locked = all(buttons.get(k) is False for k in NAMES)
        if not old:
            return buttons
        _, prev, ready = old
        # A single sample can fall between the end of the precast and the projectile hitting.
        if (ctx == prev.get("player.input_context") == 0 and idle and prev.get("player.casting") is True
                and prev.get("player.channeling") is False and prev.get("player.empowering") is False
                and prev.get("gcd.remains") is not None and prev["gcd.remains"] <= now-old[0]+.1
                and facts.get("gcd.remains") == 0):
            facts["pull.opener_gap"] = True

        # Deep Breath's first flight can grant Strafing Run without starting the cooldown.
        if ctx == 1 and locked and idle:
            before, after = prev.get("buff.strafing_run.remains"), facts.get("buff.strafing_run.remains")
            new_run = before is not None and after is not None and before <= 3 and after > before + 3
            spent = (facts.get("cooldown.deep_breath.up") is False
                     and (facts.get("cooldown.deep_breath.remains") or 0) > 0)
            if ready.get("deep_breath") is True and (new_run or spent):
                self.flight = now, prev, ready
            if (self.flight and now-self.flight[0] < 2.5 and (spent or (after or 0) > 0)):
                facts["player.deep_breath_flight"] = True
                return self._after_lock(facts, self.flight, now)
        self.flight = None

        if (facts.get("player.empowering") is True and facts.get("player.channeling") is False
                and facts.get("player.casting") is False):
            if prev.get("player.empowering") is False:
                self.empower = now, prev, ready
            if self.empower and now-self.empower[0] < 4:
                _, start, available = self.empower
                # A rank / previous recommendation alone does not identify the actual spell.
                charges = start.get("fire_breath.charges")
                left = facts.get("fire_breath.charges")
                fire = (available.get("fire_breath") is True and charges is not None
                        and left is not None and left < charges)
                surge = (available.get("eternity_surge") is True
                         and (facts.get("cooldown.eternity_surge.remains") or 0) > 0)
                if fire != surge:
                    facts["player.empower_spent"] = "fire_breath" if fire else "eternity_surge"
                if locked:
                    return self._after_lock(facts, self.empower, now)
        else:
            self.empower = None
        return buttons

    @staticmethod
    def _after_lock(facts, edge, now):
        # Forecast only through the identified lock. Check current cooldowns and resources
        # against the last unlocked panel. A grey or unread ordinary frame is never upgraded.
        started, prev, ready = edge
        projected = {k: False for k in NAMES}
        for k in ("dragonrage", "tip_the_scales", "eternity_surge", "fire_breath",
                  "living_flame", "azure_strike", "azure_sweep", "unbound_flame"):
            projected[k] = ready.get(k) is True and facts.get("cooldown."+k+".up") is True
        if facts.get("player.deep_breath_flight") is True:
            # During flight every usable bit is false. An actual cooldown transition
            # (or a newly observed charge) can still make an empower ready on landing.
            if (prev.get("eternity_surge.usable") is True
                    and prev.get("cooldown.eternity_surge.up") is False
                    and facts.get("cooldown.eternity_surge.up") is True):
                projected["eternity_surge"] = True
            if (prev.get("fire_breath.charges") == 0 and (facts.get("fire_breath.charges") or 0) > 0
                    and facts.get("cooldown.fire_breath.up") is True):
                projected["fire_breath"] = True

        # An empower greys out the action bar. Only project an existing
        # second flight through a confirmed empower, never an initial flight.
        run = facts.get("buff.strafing_run.remains")
        if (facts.get("player.empowering") is True and facts.get("player.empower_spent") in EMPOWERS
                and ready.get("deep_breath") is True and facts.get("cooldown.deep_breath.up") is True
                and run and 0 < run <= (prev.get("buff.strafing_run.remains") or 0)):
            projected["deep_breath"] = True

        projected["disintegrate"] = _beam_after_lock(facts, prev, ready, now - started)
        return projected


def _beam_after_lock(facts, prev, ready, elapsed):
    """Only for an observed all-disabled empower/flight. Never change the live button."""
    cd = facts.get("cooldown.disintegrate.up")
    empower = facts.get("player.empowering") is True
    if cd is False or (cd is None and not empower):
        return False
    essence, free = facts.get("essence"), facts.get("buff.essence_burst.stack")
    enough = (essence or 0) >= 3 or (free or 0) > 0
    was_ready = ready.get("disintegrate") is True
    same_cost = (essence is not None and essence == prev.get("essence")
                 and free == prev.get("buff.essence_burst.stack") == 0)
    if was_ready and (enough or (same_cost and cd is True and (facts.get("buff.dragonrage.remains") or 0) > 0)):
        return True

    # A short empower hides even zero-cooldown cells. Limit inference to the first
    # second of that lock and require recent player-side evidence, never the last hint.
    if not empower or elapsed >= 1 or facts.get("player.input_context") != prev.get("player.input_context"):
        return False
    if was_ready:
        return (same_cost and essence == 2 and prev.get("disintegrate.usable") is True
                and prev.get("cooldown.disintegrate.up") is True)
    # Essence can tick up while starting the empower. A more distant cooldown,
    # an unidentified cast or an unread previous button cannot establish readiness.
    prior_cost = prev.get("essence")
    gained = ((prior_cost is not None and prior_cost < 3 <= (essence or 0))
              or (prev.get("buff.essence_burst.stack") == 0 and (free or 0) > 0))
    return (ready.get("disintegrate") is False and gained and facts.get("player.empower_spent") in EMPOWERS
            and (cd is True or (prev.get("cooldown.disintegrate.up") is False
                               and prev.get("cooldown.disintegrate.remains") == 1)))


def previewing(facts):
    return any(facts.get(k) is True for k in ("player.casting", "player.empowering",
               "player.disintegrating", "player.deep_breath_flight", "pull.opener_gap"))


def caption(skill, reason, preview):
    """One short cue for the displayed action only. Detailed reasons stay in the log."""
    if not skill:
        return ""
    label = ""
    if skill in EMPOWERS:
        label = {"蓄力 1 档松开": "1档", "蓄力 2 档松开": "2档",
                 "扭转天平 · 瞬发满档": "瞬发满档"}.get(reason, "")
    elif skill == "deep_breath" and reason == "掠空扫射回飞":
        label = "回飞"
    elif reason == "消耗瞬发":
        label = "瞬发"
    return " · ".join(filter(None, ("下一招" if preview else "", label)))


def decide(profile, facts, buttons, *, hold=False):
    context = facts.get("player.input_context")
    if context not in (0, 1):
        return None, "输入中" if context == 3 else "等待可用画面"
    if facts.get("target.attackable") is not True:
        return None, "无可攻击目标"
    casting, channel, empower = (facts.get("player."+k) for k in ("casting","channeling","empowering"))
    if None in (casting, channel, empower) or sum((casting, channel, empower)) > 1:
        return None, "施法状态未读清"
    if channel and facts.get("player.disintegrating") is not True:
        return None, "未确认裂解"
    if empower:
        # Avoid repeating the current empower, including a second charge. If the
        # spell ID cannot be established, neither empower is a reliable next action.
        current = facts.get("player.empower_spent")
        buttons = buttons.copy()
        for skill in EMPOWERS:
            if current not in EMPOWERS or skill == current:
                buttons[skill] = False
    if context == 0 and not previewing(facts) and buttons.get("living_flame") is True:
        return "living_flame", "起手"
    # Disintegrate pays at channel start. Use this sample's buttons immediately,
    # including discounted casts. The rounded timer is not a channel clip signal.
    return _priority(profile, facts, buttons, hold)


def _priority(profile, facts, buttons, hold):
    talents = profile.talents
    sc = profile.hero == "scalecommander"
    gcd = facts.get("gcd.max")
    gcd = gcd if gcd and .75 <= gcd <= 1.5 else 1.5
    tipped = facts.get("buff.tip_the_scales.up")
    burnout = facts.get("buff.burnout.up")
    leaping = facts.get("buff.leaping_flames.up")
    stationary = facts.get("player.moving") is not True or facts.get("buff.hover.up") is True

    def ready(skill):
        return buttons.get(skill) is True and not (hold and skill in BURST)

    def timer(skill):
        return 0 if ready(skill) else facts.get("cooldown." + skill + ".remains")

    def empower(skill, rank):
        if tipped is True:
            return skill, "扭转天平 · 瞬发满档"
        return skill, f"蓄力 {rank} 档松开"

    return_left = None
    if sc and ready("deep_breath"):
        strafing = facts.get("buff.strafing_run.remains")
        if "strafing_run" not in talents or strafing == 0:
            return "deep_breath", "深呼吸就绪"
        if strafing is not None:
            # The APL tests its two-GCD window at the next decision. The GCD and
            # Disintegrate run concurrently. Keep the original rounded buff in the log.
            wait = facts.get("gcd.remains") or 0
            if facts.get("player.channeling") is True and facts.get("player.disintegrating") is True:
                wait = max(wait, facts.get("player.channel_remains") or 0)
            return_left = strafing - wait
            if 0 < return_left <= 2 * gcd:
                return "deep_breath", "掠空扫射回飞"

    rage = facts.get("buff.dragonrage.remains")
    rage_up = rage is not None and rage > 0
    if ("dragonrage" in talents and ready("dragonrage") and not rage_up
            and not ready("unbound_flame")):
        return "dragonrage", "开启爆发"

    surge = "eternity_surge" in talents and ready("eternity_surge")
    fire = ready("fire_breath") and facts.get("fire_breath.charges") != 0
    tip = "tip_the_scales" in talents and ready("tip_the_scales") and tipped is not True
    # The single-target ES list reaches rank 2 only with Star Salvo and no Span.
    surge_rank = 2 if "star_salvo" in talents and "eternitys_span" not in talents else 1
    burn = facts.get("debuff.fire_breath_damage.remains")
    if sc:
        # Tip is evaluated independently during a running GCD. On the SC
        # opener it fires during Dragonrage's GCD before the first Surge.
        if tip and fire and (facts.get("gcd.remains") or 0) > 0:
            return "tip_the_scales", "接永恒之涌" if surge else "接火焰吐息"
        if surge:
            return empower("eternity_surge", surge_rank)
        if tip and fire:
            return "tip_the_scales", "接火焰吐息"
        if fire:
            return empower("fire_breath", 1)
    else:
        surge_cd, fire_cd = timer("eternity_surge"), timer("fire_breath")
        if (tip and rage_up and "legacy_of_the_lifebinder" in talents
                and surge_cd is not None and fire_cd is not None and surge_cd <= fire_cd):
            return "tip_the_scales", "接永恒之涌"
        # Animosity holds empowers for the six GCDs before Dragonrage.
        # The button can become Unbound Flame after Dragonrage ends, hiding
        # its timer. This override is not a fresh Dragonrage.
        rage_cd = timer("dragonrage")
        can_empower = (hold or "animosity" not in talents or "dragonrage" not in talents
                       or rage_up or ready("unbound_flame")
                       or (rage_cd is not None and rage_cd >= gcd * 6))
        if surge and (can_empower or tipped is True):
            return empower("eternity_surge", surge_rank)
        # Rank 1, as in sc_evoker.cpp fire_breath_damage_t. Pandemic is 30%.
        dot_duration = 20 + 4 * ("blast_furnace" in talents) + 4 * ("deep_exhalation" in talents)
        if (fire and can_empower and (tipped is False or "tip_the_scales" not in talents)
                and burn is not None and burn <= .30 * dot_duration):
            return empower("fire_breath", 1)

    if stationary and ready("disintegrate"):
        # A second channel would commit the player before the next sample.
        # Budget a full beam, whole-second UI rounding, one 500 ms sample
        # and half a second for input. This only changes a *new* beam choice.
        # The beam already in progress was accounted for in return_left.
        beam_budget = 2.5 + 1.0 + .5 + .5
        if return_left is not None and 0 < return_left <= beam_budget:
            return "deep_breath", "掠空扫射回飞"
        # Both SC's Mass Disintegrate branch and its ST fallback use the same
        # button. Charged Blast only affects the earlier branch, not fallback.
        if sc and facts.get("buff.mass_disintegrate_stacks.up") is True:
            return "disintegrate", "强化裂解"
        return "disintegrate", "引导裂解"

    stacks = facts.get("buff.essence_burst.stack")
    room = stacks is not None and stacks < (2 if "essence_attunement" in talents else 1)
    unbound = ready("unbound_flame") and room
    living = ready("living_flame") and (stationary or burnout)
    if sc:
        if living and burnout and leaping:
            return "living_flame", "消耗瞬发"
        if unbound:
            return "unbound_flame", "获得精华迸发"
    else:
        if unbound and ("scorching_embers" not in talents or (burn is not None and burn > 0)):
            return "unbound_flame", "获得精华迸发"
        if living and (burnout or leaping or facts.get("buff.ancient_flame.up")):
            return "living_flame", "优先填充"

    if ready("azure_sweep"):
        return "azure_sweep", "碧蓝打击已强化"
    if living:
        return "living_flame", "填充"
    if ready("azure_strike"):
        return "azure_strike", "移动填充" if not stationary else "填充"
    if not sc and fire and burn is None:
        return None, "目标吐息时间未读清"
    if any(buttons.get(key) is None for key in ("living_flame", "disintegrate")):
        return None, "技能状态未读清"
    return None, "暂无可用技能"
