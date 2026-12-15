# SPDX-License-Identifier: GPL-3.0-only
"""Destruction ST, retail 12.1.7. No guessed projectile or pet state."""
from .priority import Answer, wait


def choose(s):
    t, can, shards = s.talents, s.can, s.shards
    dot = 'wither' if s.hc else 'immolate'
    remains = s.num('dot.' + dot + '.remains')
    # Both Soul Fire and Cataclysm apply the selected target DoT on hit.
    applying = s.cast in (dot, 'soul_fire', 'cataclysm')
    dia = s.profile.hero == 'diabolist'
    art = dia and s.f.get('buff.demonic_art.up') is True
    ritual = [s.num('buff.ritual_of_' + name + '.remains')
              for name in ('overlord', 'mother', 'pit_lord')]
    # Only one ritual may run. A blank timer is not a completed ritual.
    active = [n for n in ritual if n is not None and n > 0]
    ritual_left = active[0] if dia and len(active) == 1 else None
    draft = s.num('buff.backdraft.stack')
    charges = s.num('conflagrate.charges')
    fury = s.positive('buff.fiendish_cruelty.remains')
    hp = s.num('target.health.pct')
    execute = hp is not None and hp <= 20
    bolt = dia and can('infernal_bolt')
    meteor = dia and can('ruination')
    cb = can('chaos_bolt') and shards is not None and shards >= 2 and not meteor
    burn = can('shadowburn') and (fury or (execute and shards is not None and shards >= 1))
    sf = can('soul_fire') and shards is not None and shards <= 4
    active_burst = s.positive('buff.malevolence.remains') or s.positive('pet.infernal.remains')
    cap = shards is not None and shards >= 4.5
    conflag = can('conflagrate') and charges != 0

    if s.pull:
        if sf:
            return Answer('soul_fire', 'pull_soul_fire')
        if can('cataclysm'):
            return Answer('cataclysm', 'pull_cataclysm')
        if can(dot) and not applying:
            return Answer(dot, 'pull_dot')
        if can('incinerate'):
            return Answer('incinerate', 'pull_incinerate')
        return wait('等待开怪')

    if art and meteor:
        return Answer('ruination', 'demonic_art_meteor')
    if cb and (art or (ritual_left is not None and ritual_left <= (1 if draft else 2))):
        return Answer('chaos_bolt', 'demonic_art_bolt')

    refresh = 7 if 'internal_combustion' in t and cb else 5
    if not applying and remains is not None and remains <= refresh:
        if sf:
            return Answer('soul_fire', 'soul_fire_refresh')
        if can('cataclysm'):
            return Answer('cataclysm', 'cataclysm_refresh')
        if can(dot):
            return Answer(dot, 'apply_dot' if remains == 0 else 'refresh_dot')
    # A target must actually be burning. An in-progress cast isn't proof it hit.
    burning = remains is not None and remains > 0
    if meteor:
        return Answer('ruination', 'ruination_override')
    if cap:
        if burn and execute and not fury:
            return Answer('shadowburn', 'execute_cap')
        if cb:
            return Answer('chaos_bolt', 'avoid_overcap')
    if burning and can('summon_infernal'):
        return Answer('summon_infernal', 'infernal')
    if burning and s.hc and can('malevolence') and not s.positive('buff.malevolence.remains'):
        return Answer('malevolence', 'malevolence')
    if burn and fury:
        return Answer('shadowburn', 'fiendish_cruelty')
    if burn and execute and ('conflagration_of_chaos' in t or s.moving or s.num('shadowburn.charges') == 2):
        return Answer('shadowburn', 'execute')
    if conflag and shards is not None and shards <= 4.4 and (charges == 2 or
            ('backdraft' in t and draft == 0 and shards <= 4.2)):
        return Answer('conflagrate', 'backdraft' if charges != 2 else 'conflag_cap')
    if sf:
        return Answer('soul_fire', 'soul_fire')
    if 'lake_of_fire' in t and can('cataclysm'):
        return Answer('cataclysm', 'lake_of_fire')
    if cb and (shards >= 4 or active_burst or (dia and ritual_left is not None and ritual_left > 4)):
        return Answer('chaos_bolt', 'spend_bolt')
    if bolt and shards is not None and shards <= 3:
        return Answer('infernal_bolt', 'infernal_bolt_override')
    if conflag and (s.moving or (shards is not None and shards <= 4.4 and
                               (draft == 0 or 'backdraft' not in t))):
        return Answer('conflagrate', 'conflag')
    if burn and execute:
        return Answer('shadowburn', 'execute_filler')
    if cb and (bolt or (dia and not can('incinerate'))):
        return Answer('chaos_bolt', 'make_space')
    if not bolt and can('incinerate'):
        return Answer('incinerate', 'filler', '目标持续伤害未读清' if remains is None else '')
    if s.moving:
        return wait('移动中')
    if shards is None:
        return wait('碎片未读清')
    return wait('等待技能就绪')
