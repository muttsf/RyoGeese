"""Single target, 12.1.7, SimC b89849b9 evoker_augmentation.simc lines 38–67.

Current visual sample plus witnessed pull transitions. No party assignment, encounter end, items,
movement CDs, external buffs or manual aura cancellation are modelled here.
"""
from .plan import CAST_EBON, FLY_FIRST, Plan, ebon_call, prescience_hint

NAMES = {
    "ebon_might": "黑檀之力", "prescience": "先知先觉",
    "breath_of_eons": "亘古吐息", "deep_breath": "深呼吸",
    "tip_the_scales": "扭转天平", "fire_breath": "火焰吐息",
    "upheaval": "地壳激变", "eruption": "喷发",
    "living_flame": "活化烈焰", "azure_strike": "碧蓝打击",
    "time_skip": "时间跳跃",
}
BURST = frozenset(("breath_of_eons", "deep_breath", "tip_the_scales", "time_skip"))


def display_names(profile):
    # A replacement still uses the base action slot, including its key binding.
    if profile and "chrono_flame" in profile.talents:
        return {**NAMES, "living_flame": "时序烈焰"}
    return NAMES


def decide(profile, facts, buttons, *, hold=False, group=False):
    """Return (button key or None, short Chinese instruction). Times are in seconds."""
    context = facts.get("player.input_context")
    if context == 3:
        return None, "输入中，暂停推荐"
    if context == 4:
        return None, "请选择落点"
    if context not in (0, 1):
        return None, "战斗状态未读清"
    if facts.get("target.attackable") is not True:
        return None, "请选择可攻击的目标"
    if facts.get("player.empowering") is True:
        return None, "蓄力中，按提示档位松开"
    if facts.get("player.channeling") is True:
        return None, "正在引导或蓄力"
    if facts.get("player.eons_flight"):
        if ("doubletime" in profile.talents and facts.get("cooldown.ebon_might.up") is True):
            return "ebon_might", "落地后 · 黑檀"
        return None, "飞过目标后转身"
    if facts.get("player.casting") is True:
        return _after_cast(profile, facts, buttons, hold, group)
    if context == 0:
        return ("living_flame", "战前预读") if buttons.get("living_flame") is True else (None, "等待战斗")
    return _priority(profile, facts, buttons, hold, group)


def _after_cast(profile, facts, buttons, hold, group):
    """Preview only. Completion is never written into observed auras or counters."""
    kind = facts.get("player.cast_kind")
    if kind == 9:
        return None, "非循环读条"
    future, available = facts.copy(), buttons.copy()
    left = facts.get("player.cast_left")
    if left is not None:
        for key in ("buff.ebon_might_self.remains", "buff.prescience.remains"):
            if future.get(key) is not None:
                future[key] = max(0., future[key] - left)
    if facts.get("player.input_context") == 0 and kind in (1, None, 0):
        # Living/Chrono Flame is the actual pull. Its successor is the first combat GCD.
        future["combat.seconds"] = 0
    if kind == 2:
        available["ebon_might"] = False
        future["buff.ebon_might_self.remains"] = 10.
    elif kind == 3:
        # Use the base noncritical extension. Do not assume a proc or renewed essence.
        aura = "buff.ebon_might_self.remains"
        if (future.get(aura) or 0) > 0:
            future[aura] += 1.
        stacks = facts.get("buff.essence_burst.stack")
        essence = facts.get("essence")
        if stacks:
            future["buff.essence_burst.stack"] = stacks - 1
        # Volcanism removes one point from each paid cast. Dash does not show
        # Imminent Destruction stacks, so do not infer that discount from flight CD.
        cost = 2 if "volcanism" in profile.talents else 3
        if stacks is None or (stacks < 2 and (essence is None or essence < (cost if stacks else cost * 2))):
            available["eruption"] = False
    skill, reason = _priority(profile, future, available, hold, group)
    if not skill:
        return None, reason
    return skill, ("下一招 · " if kind in (1, 2, 3) else "预计 · ") + reason


def _priority(profile, facts, buttons, hold, group):
    talents = profile.talents
    plan = Plan.from_profile(profile)

    def ready(skill):
        return buttons.get(skill) is True and not (hold and skill in BURST)

    def remaining(skill):
        return facts.get("cooldown." + skill + ".remains")

    def cooldown_up(skill):
        value = facts.get("cooldown." + skill + ".up")
        return True if ready(skill) else value

    def empower(skill):
        # Manual single-target rule shared with the strategy window.
        if tipped is True:
            return skill, "扭转天平 · 瞬发满档"
        if tipped is None and "tip_the_scales" in talents:
            return skill, "天平未读清 · 常规 1 档"
        return skill, "蓄力 1 档松开"

    # The regular cast time is a better haste reference than an empower GCD.
    # Native cast duration takes precedence over fallbacks for both spells.
    cast = facts.get("ebon_might.cast_ms")
    gcd = facts.get("gcd.max")
    gcd = gcd if gcd and .75 <= gcd <= 1.5 else None
    cast = cast if cast and .5 <= cast <= 1.5 else gcd or 1.5
    gcd = max(.75, cast)
    em = facts.get("buff.ebon_might_self.remains")
    em_up = em is not None and em > 0
    pre = facts.get("buff.prescience.remains")
    elapsed = facts.get("combat.seconds")
    stacks = facts.get("buff.essence_burst.stack")
    limit = plan.limit
    tipped = facts.get("buff.tip_the_scales.up")
    has_eons = "breath_of_eons" in talents
    if em is None:
        return None, "黑檀剩余时间未读清"
    if buttons.get("ebon_might") is None:
        return None, "黑檀冷却未读清"
    if ready("ebon_might"):
        call = ebon_call(plan, facts, buttons, hold)
        if call == CAST_EBON:
            return "ebon_might", call
        if call == FLY_FIRST:
            return "breath_of_eons", "先飞亘古 · 落地开黑檀"
        if not call:
            return None, "亘古未读清 · 看技能栏"

    charges = facts.get("charges")
    can_pre = ("prescience" in talents and ready("prescience") and charges in (1, 2))
    # Dash cannot see a teammate's buff. Never treat the player's expiry as theirs.
    alert = prescience_hint(charges, pre, not group)
    pre_reason = "先知给输出队友" if group else "先知给自己"

    fire_cd = remaining("fire_breath")
    if ("tip_the_scales" in talents and ready("tip_the_scales") and tipped is False
            and (not has_eons or cooldown_up("breath_of_eons") is False)
            and (cooldown_up("fire_breath") is True
                 or ("temporal_burst" in talents and fire_cd is not None and fire_cd > gcd * 2))):
        return "tip_the_scales", "开启爆发"
    if ready(plan.flight):
        return plan.flight, "飞过目标"
    if ready("eruption") and plan.full_proc(stacks) and not tipped:
        return "eruption", "精华迸发已满"
    opener = (elapsed is not None and 0 <= elapsed <= 8 and not facts.get("pull.prescience_spent"))
    if can_pre and alert and opener and not tipped and not (0 < em <= 2):
        return "prescience", pre_reason

    if em_up and (em > 1 or tipped) and ready("fire_breath"):
        return empower("fire_breath")
    if em_up and (em > 1 or tipped) and "upheaval" in talents and ready("upheaval"):
        # Magnified Fate is only relevant with MID2 four-piece.
        fate = facts.get("buff.magnified_fate.remains")
        if profile.season_set.active(4) is not True or fate == 0:
            return empower("upheaval")

    space = "anachronism" not in talents or (stacks is not None and stacks < limit)
    if can_pre and space and (group or alert) and not (0 < em <= 2):
        return "prescience", pre_reason
    eons_cd, tip_cd = remaining("breath_of_eons"), remaining("tip_the_scales")
    if (em > 4 and tipped is False and ready("time_skip") and plan.can_skip(eons_cd, tip_cd, tipped)
            and cooldown_up("fire_breath") is False
            and ("upheaval" not in talents or cooldown_up("upheaval") is False)):
        return "time_skip", "引导加快冷却"

    if em_up and ready("eruption"):
        cast_time = facts.get("eruption.cast_ms")
        if cast_time is None or not .2 <= cast_time <= 2.5:
            cast_time = 2.5 * cast / 1.5
            if "natural_convergence" in talents:
                cast_time *= .8
            if "ignition_rush" in talents and stacks:
                cast_time *= .6
        if em > cast_time:
            return "eruption", "延长黑檀"

    # SimC's single-target azure_st_filler and spam_heal defaults are 1 and 0.
    if ready("living_flame") and ("chrono_flame" in talents or facts.get("buff.leaping_flames.up")):
        return "living_flame", "填充"
    if ready("azure_strike"):
        return "azure_strike", "填充"
    if ready("living_flame"):
        return "living_flame", "填充"
    if any(buttons.get(key) is None for key in ("azure_strike", "living_flame", "ebon_might")):
        return None, "技能状态未读清"
    return None, "请检查距离和目标"
