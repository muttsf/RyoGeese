# SPDX-License-Identifier: GPL-3.0-only
"""Single-target Warlock decisions only from the current Dash observation."""
from dataclasses import dataclass, replace
import math

NAMES = {
    'destruction': {
        'soul_fire': '灵魂之火', 'conflagrate': '燃烧', 'chaos_bolt': '混乱之箭',
        'summon_infernal': '召唤地狱火', 'malevolence': '怨毒', 'shadowburn': '暗影灼烧',
        'wither': '枯萎', 'immolate': '献祭', 'ruination': '陨灭', 'cataclysm': '大灾变',
        'infernal_bolt': '狱火箭', 'incinerate': '烧尽',
    },
    'affliction': {
        'haunt': '鬼影缠身', 'agony': '痛楚', 'wither': '枯萎', 'corruption': '腐蚀术',
        'dark_harvest': '幽冥收割', 'malevolence': '怨毒', 'summon_darkglare': '召唤黑眼',
        'malefic_grasp': '灾难之握', 'drain_soul': '吸取灵魂', 'shadow_bolt': '暗影箭',
        'seed_of_corruption': '腐蚀之种', 'unstable_affliction': '痛苦无常',
    },
}

BURST = frozenset(('summon_infernal', 'malevolence', 'summon_darkglare', 'dark_harvest'))
BASE = frozenset(('immolate', 'incinerate', 'corruption', 'shadow_bolt'))
INSTANT = frozenset(('conflagrate', 'shadowburn', 'summon_infernal', 'malevolence',
                     'wither', 'agony', 'corruption', 'summon_darkglare'))
CHANNEL_FILLERS = ('malefic_grasp', 'drain_soul')


@dataclass(frozen=True)
class Answer:
    skill: str = ''
    rule: str = ''
    hint: str = ''
    wait_status: str = ''


def wait(reason):
    return Answer(rule='wait', wait_status=reason)


class State:
    def __init__(self, profile, facts, buttons, hold):
        self.profile = profile
        self.f = facts
        self.buttons = buttons
        self.hold = hold
        self.talents = profile.talents
        self.hc = profile.hero == 'hellcaller'
        self.pull = facts.get('player.input_context') == 0
        self.moving = facts.get('player.moving') is True
        self.cast = facts.get('player.cast_kind') if facts.get('player.casting') else None
        self.shards = self.num('soul_shard')
        if self.shards is not None and self.shards > 5:
            self.shards = None

    def num(self, key):
        x = self.f.get(key)
        return x if type(x) in (int, float) and math.isfinite(x) and x >= 0 else None

    def positive(self, key):
        value = self.num(key)
        return value is not None and value > 0

    def instant(self, key):
        if key in INSTANT:
            return True
        if key in ('unstable_affliction', 'seed_of_corruption'):
            if self.positive('buff.shard_instability.stack'):
                return True
        return key in ('shadow_bolt', 'seed_of_corruption') and self.positive('buff.nightfall.stack')

    def can(self, key):
        if self.buttons.get(key) is not True or (key in BURST and (self.pull or self.hold)):
            return False
        if self.moving and not self.instant(key):
            return False
        talent = 'secrets_of_the_coven' if key == 'infernal_bolt' else key
        if key not in BASE and talent not in self.talents:
            return False
        if self.cast == key and key not in ('incinerate', 'shadow_bolt'):
            return False
        # A single currently casting shard spender can consume the observed
        # shards. Wait for a fresh read before asking for another spender.
        if self.cast in ('unstable_affliction', 'seed_of_corruption', 'chaos_bolt', 'ruination'):
            if key in ('unstable_affliction', 'seed_of_corruption', 'chaos_bolt', 'ruination', 'shadowburn'):
                return False
        return True


def decide(profile, facts, buttons, hold=False):
    context = facts.get('player.input_context')
    if context == 3:
        return wait('输入中，暂停推荐')
    if context == 4:
        return wait('请选择落点')
    if context not in (0, 1):
        return wait('战斗状态未读清')
    if facts.get('target.attackable') is not True:
        return wait('请选择可攻击的目标')
    channeling, casting = facts.get('player.channeling'), facts.get('player.casting')
    if channeling is None or casting is None or (channeling and casting):
        return wait('施法状态未读清')
    channel = facts.get('player.channel_kind') if channeling else None
    if channeling and channel not in CHANNEL_FILLERS:
        return wait('幽冥收割中' if channel == 'dark_harvest' else '引导中')
    if profile.spec == 'destruction':
        from .destruction import choose
    elif profile.spec == 'affliction':
        from .affliction import choose
    else:
        raise ValueError('仅支持痛苦或毁灭专精。')
    state = State(profile, facts, buttons, hold)
    if casting and state.cast not in NAMES[profile.spec]:
        return wait('读条中')
    result = choose(state)
    if channeling:
        if not result.skill or result.skill == channel:
            return wait('继续引导')
        return replace(result, hint='跳完再接')
    if casting:
        if not result.skill:
            return wait('读条中')
        return replace(result, hint='读完再按')
    return result
