# SPDX-License-Identifier: GPL-3.0-only
"""Affliction ST, retail 12.1.7. Refresh only the player's current target."""
from .priority import Answer, wait


def _maintenance(s, key, threshold, permanent=False):
    """Return (confirmed active, needs refresh, long enough to channel)."""
    seconds = s.num('dot.' + key + '.remains')
    visible = s.f.get('dot.' + key + '.up')
    if permanent:
        # Absolute Corruption has no timer even while the aura is present.
        return visible is True, visible is False, visible is True
    if seconds is None:
        return visible is True, visible is False, False
    if visible is not None and visible != (seconds > 0):
        return False, False, False
    return seconds > 0, seconds <= threshold, seconds > 3


def choose(s):
    can, t, shards = s.can, s.talents, s.shards
    sh = s.profile.hero == 'soul_harvester'
    dot = 'wither' if s.hc else 'corruption'
    harvest = can('dark_harvest')
    eye = can('summon_darkglare')
    night = s.num('buff.nightfall.stack')
    free = s.num('buff.shard_instability.stack')
    proc = free is not None and free > 0
    instant = night is not None and night > 0
    ua = can('unstable_affliction') and (proc or (shards is not None and shards >= 1))
    grasp = can('malefic_grasp')
    # A live replacement is useful evidence of the Darkglare window. Never
    # derive a pet's lifetime from its most recent cooldown or an old frame.
    active = grasp or s.positive('pet.darkglare.remains') or s.positive('buff.malevolence.remains')
    fill = 'malefic_grasp' if grasp else ('drain_soul' if 'drain_soul' in t else 'shadow_bolt')
    # Soul Harvester's normal single-target refresh is late. Refresh earlier
    # immediately before cooldowns so the dots survive a full channel.
    early = s.hc or eye or harvest
    agony_up, agony_due, agony_safe = _maintenance(s, 'agony', 5 if early else 2)
    other_up, other_due, other_safe = _maintenance(
        s, dot, (5 if s.hc else 4) if early else 2, 'absolute_corruption' in t)
    prepared = agony_up and other_up
    if can('haunt'):
        return Answer('haunt', 'pull_haunt' if s.pull else 'haunt')
    if agony_due and can('agony'):
        return Answer('agony', 'maintain_agony')
    if other_due and can(dot):
        return Answer(dot, 'maintain_' + dot)
    if s.pull:
        return wait('等目标进入战斗')
    if prepared and agony_safe and other_safe:
        if eye:
            return Answer('summon_darkglare', 'darkglare')
        if s.hc and can('malevolence') and not s.positive('buff.malevolence.remains'):
            return Answer('malevolence', 'malevolence')

    if ua and shards is not None and shards >= 5:
        return Answer('unstable_affliction', 'shard_cap')
    if ua and free is not None and free > 2:
        return Answer('unstable_affliction', 'free_ua_cap')
    if night is not None and night > 1 and can(fill):
        return Answer(fill, 'nightfall_cap')

    # A free Seed only appears in this specific MID2 Soul Harvester exception.
    # The single-target spender remains UA for every other configuration.
    four = s.profile.season_set.active(4) is True
    if sh and four and 'siphon_life' in t and proc and can('seed_of_corruption'):
        return Answer('seed_of_corruption', 'free_seed_4pc')
    if ua and (proc or active):
        return Answer('unstable_affliction', 'free_ua' if proc else 'window_ua')
    if harvest and agony_safe and other_safe:
        # Shadow of Death generates three shards across the channel.
        room = 'shadow_of_death' not in t or (shards is not None and shards <= 1)
        primed = ('cascading_calamity' not in t or s.positive('buff.cascading_calamity.remains'))
        if room and (not sh or (primed and (not four or s.positive('buff.unstable_empowerment.remains')))
                     or shards == 0):
            return Answer('dark_harvest', 'channel_harvest')
    if ua:
        if sh:
            return Answer('unstable_affliction', 'spend_ua')
        # Hold shards for Malevolence while the haste refresh still has time.
        remaining = s.num('buff.cascading_calamity.remains')
        if (shards >= 4 or s.hold or 'cascading_calamity' not in t
                or (remaining is not None and remaining <= 1)):
            return Answer('unstable_affliction', 'calamity_ua')
    if can(fill):
        hint = '目标持续伤害未读清' if not prepared and not (agony_due or other_due) else ''
        return Answer(fill, 'nightfall' if instant else 'filler', hint)
    if s.moving:
        return wait('移动中')
    if shards is None:
        return wait('碎片未读清')
    return wait('等待技能就绪')
