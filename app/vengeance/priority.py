# SPDX-License-Identifier: GPL-3.0-only
"""One current-frame suggestion for single-target Vengeance.

The user controls Fel Devastation and Demon Spikes. The bomb budget is a
reason to defer a spender, never a source of extra fragments or readiness.
"""
from dataclasses import dataclass
import math

from .profile import catalog

NAMES = {k: v[0] for k, v in catalog()['spells'].items()}
BURST = frozenset(('fiery_brand', 'metamorphosis'))
OPTIONAL = frozenset(('fiery_brand', 'spirit_bomb', 'sigil_of_spite', 'soul_carver', 'felblade'))
BOMB_COST, CLEAVE_COST = 40, 35
BOMB_AND_CLEAVE = BOMB_COST + CLEAVE_COST
SETUP_MARGIN = .20
PULL = ('immolation_aura', 'sigil_of_flame', 'fracture')


@dataclass(frozen=True)
class Answer:
    skill: str = ''
    rule: str = ''
    hint: str = ''
    wait_status: str = ''


def _wait(reason):
    return Answer(rule='wait', wait_status=reason)


def _normal_gcd(facts):
    """Estimate only future ordinary actions. Felblade's 0.5s belongs to this GCD."""
    duration = facts.get('gcd.max')
    return duration if duration is not None and duration >= .75 else 1.5


def _bomb_target(facts, talents, void, fury, fracture, meta, brand):
    """Minimum for this frame. Never count fragments in flight as available."""
    if void == 3 and 'meteoric_fall' in talents and fury >= BOMB_AND_CLEAVE:
        return 3
    # Spend four now unless a Fracture is ready and one extra GCD is affordable.
    # Leave room for its fury, and avoid losing the end of Fiery Brand.
    gcd = _normal_gcd(facts)
    left = facts.get('gcd.remains') or 0
    expiring = brand is not None and 0 < brand <= left + 2 * gcd
    if not fracture or meta is not False or fury >= 95 or expiring:
        return 4
    return 5


def _budget(facts, cd, souls, fury, target, cleave_cap, fracture, meta):
    """Return (start building, defer Soul Cleave) without forecasting a button.

    Countdown cells round up. Count how many ordinary actions could start
    before the countdown's lower bound, including the proposed spender.
    Ignore random or in-flight souls, future charges and possible refunds.
    """
    if cd is None:
        return False, None
    gcd = _normal_gcd(facts)
    left = facts.get('gcd.remains') or 0
    if cd > left + 3 * gcd + 1:
        return False, False
    before = max(0, math.ceil((cd - 1 - left) / gcd))
    charges = facts.get('fracture.charges')
    supply = min(charges if charges is not None else 1, max(0, before - 1)) if fracture else 0
    after = max(0, souls - cleave_cap) + supply * (3 if meta else 2)
    after_fury = fury - CLEAVE_COST + 25 * supply
    protect = after < target or after_fury < BOMB_COST
    return protect and souls < target, protect


def decide(profile, facts, buttons, hold=False):
    """Assess just this frame. The caller owns sequencing and spell bindings."""
    context = facts.get('player.input_context')
    if context == 2:
        return _wait('等待复活')
    if context == 3:
        return _wait('输入中，暂停推荐')
    if context == 4:
        return _wait('请选择落点')
    if facts.get('target.attackable') is not True:
        return _wait('请选择可攻击的目标')
    if facts.get('player.channeling') is True:
        return _wait('引导中')
    if type(context) is not int or context not in (0, 1):
        return _wait('战斗状态未读清')
    if facts.get('player.channeling') is not False:
        return _wait('引导状态未读清')

    talents = profile.talents
    ar = profile.hero == 'aldrachi_reaver'

    def can(key):
        return buttons.get(key) is True and (key not in OPTIONAL or key in talents)

    def first(keys, rule, hint=''):
        return next((Answer(key, rule, hint) for key in keys if can(key)), None)

    if context == 0:
        # Prepare before contact. Major cooldowns stay in the combat list.
        return first(PULL, 'pull') or _wait('等待开怪')

    souls, fury = facts.get('soul_fragments'), facts.get('fury')
    if type(souls) is not int or not 0 <= souls <= 6 or type(fury) is not int or not 0 <= fury <= 200:
        # Never infer zero souls from a blank aura. Do not spend on contradictory reads.
        missing = '残片未读清' if type(souls) is not int or not 0 <= souls <= 6 else '怒气未读清'
        return first(('immolation_aura', 'sigil_of_flame', 'fracture'), 'generator_unknown', missing) or _wait(missing)

    cap, cleave_cap = profile.max_souls, profile.max_cleave
    meta = facts.get('buff.metamorphosis.up')
    free_time = facts.get('buff.untethered_rage.remains')
    free = ('untethered_rage' in talents and free_time is not None and free_time >= 3
            and facts.get('buff.untethered_rage.up') is True)
    void = facts.get('buff.voidfall_spending.stack') if not ar else 0
    building = facts.get('buff.voidfall_building.stack') if not ar else 0
    ready_void = void is not None and void > 0
    transformed_reset = 'mass_acceleration' in talents and 'spirit_bomb' in talents
    brand = facts.get('dot.fiery_brand.remains')
    own_brand = facts.get('buff.fiery_brand.remains')
    charges = facts.get('fiery_brand.charges')
    # Enemy fire vulnerability and the player's mitigation can expire separately.
    # Unknown target aura never authorizes consuming both charges in succession.
    new_brand = brand == 0 or (brand is None and (own_brand == 0 or charges == 2))
    branded = brand is not None and brand > 0

    bomb = 'spirit_bomb' in talents
    cd = facts.get('cooldown.spirit_bomb.remains') if bomb else None
    if can('spirit_bomb'):
        cd = 0
    ready_bomb = can('spirit_bomb') and souls > 0 and fury >= BOMB_COST
    full = souls >= cap
    fracture = can('fracture')
    adaptive = bomb and profile.hero == 'annihilator'
    gcd = _normal_gcd(facts)
    left = facts.get('gcd.remains')
    short_gcd = facts.get('gcd.max') is not None and facts['gcd.max'] < .75
    # The button can still show ready on the first sample of Felblade's GCD.
    felblade = can('felblade') and not short_gcd
    target = _bomb_target(facts, talents, void, fury, fracture, meta, brand) if adaptive else cap
    if bomb:
        # A cleave consumes the meteor window. Do not budget a future three-soul bomb.
        reserve = max(4, target)
        build, protect = _budget(facts, cd, souls, fury, reserve, cleave_cap, fracture, meta)
    else:
        build, protect = False, False
    cleave = can('soul_cleave') and fury >= CLEAVE_COST and protect is False
    imminent = cd is not None and cd <= (left or 0) + gcd + 1
    enough = souls >= cap - (3 if meta is True else 2)
    # A rounded countdown can leave room for one non-spender. Do not use
    # this opportunity to forecast a spend, or trust a stale short-GCD cell.
    setup_bomb = (adaptive and protect is True and not short_gcd
                  and left is not None and cd in (2, 3) and cd - left >= gcd + SETUP_MARGIN
                  and fury >= BOMB_COST and souls >= 3)

    # The bomb may leave exactly 35 fury. Allow new fragments to land
    # without delaying the follow-up while the full meteor set is still up.
    if (adaptive and cleave and void == 3 and 'meteoric_fall' in talents
            and souls < cleave_cap and cd is not None and cd > 4 * gcd):
        return Answer('soul_cleave', 'spend_voidfall')

    if not hold and can('fiery_brand') and new_brand and charges != 0:
        # Both charges are available to the rotation. Prefer a damage window
        # rather than refreshing an already active application.
        if ((setup_bomb and brand == 0 and own_brand == 0 and charges == 1)
                or charges == 2 or ready_void or (full and ready_bomb) or can('metamorphosis')
                or can('soul_carver') or can('sigil_of_spite') or 'fiery_demise' not in talents):
            return Answer('fiery_brand', 'brand_window')

    if full and ready_bomb:
        return Answer('spirit_bomb', 'full_bomb')
    if adaptive and ready_bomb and souls >= target:
        return Answer('spirit_bomb', 'meteor_bomb' if souls == 3 else 'flex_bomb')

    # Do not throw away an available bomb or an unspent set of meteors by
    # resetting too early. Never turn a fading free charge into a regular cast.
    if can('metamorphosis'):
        if free and (free_time <= 4 or not ready_void):
            if not (transformed_reset and imminent and free_time > 4):
                return Answer('metamorphosis', 'free_meta', '免费变身')
        # Auto allows either charge. A missing buff timer never authorizes
        # calling one free. Only commit a confirmed ready button while auto
        # is on and the reset won't overwrite an imminent bomb.
        ordinary = 'untethered_rage' not in talents or free_time in (None, 0)
        if (not hold and ordinary and meta is not True and not ready_void
                and building not in (2, 3) and (not transformed_reset or (cd is not None and not imminent))):
            return Answer('metamorphosis', 'regular_meta')

    # When the timer is readable, start collecting before it expires. Prioritize
    # a known two/three-fragment hit over waiting on a placed sigil.
    if build:
        if fracture and (enough or imminent or facts.get('fracture.charges') == 2):
            return Answer('fracture', 'build_bomb', '留魂炸弹')
        if not imminent and souls <= 2 and can('sigil_of_spite'):
            return Answer('sigil_of_spite', 'build_spite', '留魂炸弹')
        if fracture:
            return Answer('fracture', 'build_bomb', '留魂炸弹')
        if can('soul_carver'):
            return Answer('soul_carver', 'build_carver', '留魂炸弹')
        recharge = facts.get('fracture.recharge')
        next_charge = recharge is not None and 0 < recharge <= gcd + 1
        if ar and ready_bomb and souls >= cap - 1 and not next_charge and buttons.get('fracture') is False:
            return Answer('spirit_bomb', 'one_short_no_generator')
        if souls <= 2 and can('sigil_of_spite'):
            return Answer('sigil_of_spite', 'build_spite', '留魂炸弹')

    if ar:
        strike = facts.get('buff.rending_strike.up')
        flurry = facts.get('buff.glaive_flurry.up')
        if strike and fracture and not full:
            return Answer('fracture', 'glaive_strike')
        if flurry and cleave and (not strike or full):
            return Answer('soul_cleave', 'glaive_finish')
        if (can('reavers_glaive') and facts.get('buff.reavers_glaive.up') is True
                and strike is False and flurry is False):
            return Answer('reavers_glaive', 'reaver_combo')
    elif ready_void and cleave and (souls >= cleave_cap or fury >= BOMB_AND_CLEAVE):
        return Answer('soul_cleave', 'spend_voidfall')

    if cleave and (souls >= cleave_cap or fury >= 90):
        return Answer('soul_cleave', 'cleave_surplus')
    if adaptive and full and fury < CLEAVE_COST and felblade:
        return Answer('felblade', 'full_souls_fury')
    banked = full or (adaptive and protect is True and not build)
    if banked and protect is not False:
        # Already enough souls. Don't shatter more just to fill a GCD.
        fillers = ['immolation_aura']
        if fury < BOMB_COST and felblade:
            fillers.insert(0, 'felblade')
        if 'soul_sigils' not in talents:
            fillers.append('sigil_of_flame')
        action = first(fillers, 'pool_full', '留魂炸弹' if protect else '炸弹冷却未读清')
        if action:
            return action
        if fury < BOMB_COST and fracture:
            return Answer('fracture', 'need_fury', '留魂炸弹')
        if setup_bomb and not full:
            if can('sigil_of_flame'):
                return Answer('sigil_of_flame', 'prepare_flame', '留魂炸弹')
            if fracture and souls + (3 if meta else 2) <= cap:
                return Answer('fracture', 'prepare_fracture', '留魂炸弹')
    if not banked and fracture and facts.get('fracture.charges') == 2:
        return Answer('fracture', 'avoid_overcap')
    if not full and souls <= 2 and can('sigil_of_spite'):
        return Answer('sigil_of_spite', 'spite')
    if not banked and can('soul_carver') and (branded or souls <= 1):
        return Answer('soul_carver', 'carver')
    if not banked and (souls <= (3 if adaptive else 2) or 'soul_sigils' not in talents) and can('sigil_of_flame'):
        return Answer('sigil_of_flame', 'flame')
    if adaptive and build and souls == 3 and 'soul_sigils' in talents and can('sigil_of_spite'):
        return Answer('sigil_of_spite', 'build_spite', '留魂炸弹')
    if can('immolation_aura'):
        return Answer('immolation_aura', 'immolation')
    if fracture and (not banked or fury < CLEAVE_COST):
        return Answer('fracture', 'fracture')
    if felblade and (fury < BOMB_AND_CLEAVE or (adaptive and not cleave and fury < 120)):
        return Answer('felblade', 'generate_fury')
    if cleave:
        return Answer('soul_cleave', 'cleave_filler')
    if adaptive and protect:
        # Do not burn a GCD on Throw Glaive while reserving a bomb. Spend
        # high fury with few souls only when there is time before it is due.
        if not imminent and fury >= 95 and souls <= 1 and can('soul_cleave'):
            return Answer('soul_cleave', 'cleave_excess_fury')
        return _wait('留魂等炸弹' if fury >= BOMB_COST else '等怒气')
    if can('throw_glaive') and (not ar or facts.get('buff.reavers_glaive.up') is False):
        return Answer('throw_glaive', 'filler', '留魂炸弹' if protect else '')
    if bomb and cd is None:
        return _wait('炸弹冷却未读清')
    if protect:
        return _wait('留魂等炸弹' if fury >= BOMB_COST else '等怒气')
    return _wait('等待技能就绪')
