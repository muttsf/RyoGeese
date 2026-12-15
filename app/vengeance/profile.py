"""Vengeance 581. Decode the active retail loadout, never run imported actions."""
from dataclasses import dataclass
from functools import lru_cache
import json
from pathlib import Path
import re

from foundation.simc_runtime.simc_export_version import export_header
from foundation.simc_runtime.strict_talents import Reader
from havoc.profile import (ACTORS, SLOTS, SeasonSet as DemonHunterSet,
                           catalog as class_catalog, read_season_set)

HEROES = {35: 'aldrachi_reaver', 124: 'annihilator'}
LABELS = {'annihilator': '湮灭者', 'aldrachi_reaver': '奥达奇收割者'}


@lru_cache(maxsize=1)
def catalog():
    # Blizzard serializes the entire class in node order, including inactive specs.
    # The same class nodes and set items ship with Havoc; only the bonuses differ.
    data = json.loads(Path(__file__).with_name('catalog.json').read_bytes())
    shared = class_catalog()
    if any(shared[k] != data[k] for k in ('client', 'traitSourceSHA256', 'setID', 'setItems')):
        raise ValueError('恶魔猎手天赋或套装资料版本不一致。')
    return dict(data, nodes=shared['nodes'])


class SeasonSet(DemonHunterSet):
    @property
    def effects(self):
        return tuple(spell for threshold, spell in catalog()['setBonuses'].items()
                     if self.active(int(threshold)) is True)


@dataclass(frozen=True)
class Profile:
    name: str
    build: str
    hero: str
    talents: frozenset
    season_set: SeasonSet

    @property
    def hero_label(self):
        return LABELS[self.hero]

    @property
    def set_pieces(self):
        return self.season_set.pieces

    @property
    def max_souls(self):
        return 5 + int('untethered_rage_2' in self.talents)

    @property
    def max_cleave(self):
        return 2 + int('untethered_rage_2' in self.talents)


def _decode(code):
    reader = Reader(code)
    if (reader.get(8), reader.get(16)) != (2, 581):
        raise ValueError('需要复仇专精的天赋代码。')
    reader.get(128)  # A simulator export may have an all-zero tree hash.
    selected, purchased_heroes = [], set()
    for _, entries in catalog()['nodes']:
        if not reader.get(1):
            continue
        row = entries[0]
        kind = row[5]
        maximum = sum(e[2] for e in entries) if kind == 1 else row[2]
        purchased = reader.get(1)
        rank = maximum if purchased else 1
        if purchased:
            if reader.get(1):
                rank = reader.get(6)
                if not 0 < rank < maximum:
                    raise ValueError('复仇天赋等级无效。')
            if reader.get(1):
                index = reader.get(2)
                if kind not in (2, 3) or index >= len(entries):
                    raise ValueError('复仇天赋选项无效。')
                row = entries[index]
            elif kind in (2, 3):
                raise ValueError('复仇天赋选项缺失。')
            if row[3] == 3:
                purchased_heroes.add(row[4])
        elif row[3] == 4:
            raise ValueError('英雄天赋选择缺失。')
        if row[3] != 3 and row[7] and 581 not in row[7]:
            raise ValueError('天赋包含其他专精的节点。')
        if kind == 1:
            for tier in entries:
                if rank <= 0:
                    break
                selected.append(tier)
                rank -= tier[2]
        else:
            selected.append(row)
    if len(reader.bits) - reader.pos > 5 or any(reader.bits[reader.pos:]):
        raise ValueError('天赋代码末尾有多余数据。')
    heroes = {row[4] for row in selected if row[3] == 4}
    if len(heroes) != 1 or not heroes.issubset(HEROES):
        raise ValueError('请选择复仇的英雄天赋再导出。')
    hero = heroes.pop()
    # Saved loadouts may retain purchases on the inactive hero tree.
    if not purchased_heroes.issubset(HEROES) or hero not in purchased_heroes:
        raise ValueError('复仇英雄天赋与已选节点不匹配。')
    enabled = set()
    for row in selected:
        if row[3] == 4 or (row[3] == 3 and row[4] != hero):
            continue
        enabled.add(re.sub(r'[^a-z0-9_+.%]', '', row[6].lower().replace(' ', '_')))
        # These three distinct nodes share the same English name.
        if row[8] in (1270444, 1270448, 1270449):
            enabled.add({1270444: 'untethered_rage_1', 1270448: 'untethered_rage_2',
                         1270449: 'untethered_rage_3'}[row[8]])
    if ('voidfall' if hero == 124 else 'art_of_the_glaive') not in enabled:
        raise ValueError('当前英雄天赋缺少关键节点，请在游戏里激活天赋后重新导出。')
    return HEROES[hero], frozenset(enabled)


def decode_talents(code):
    if not isinstance(code, str) or not re.fullmatch(r'[A-Za-z0-9+/]{25,4096}', code):
        raise ValueError('请重新导出完整的复仇天赋代码。')
    try:
        return _decode(code)
    except ValueError as exc:
        if str(exc) == 'truncated input':
            raise ValueError('复仇天赋代码不完整，请重新导出。') from None
        raise


def parse(text):
    if not isinstance(text, str) or len(text.encode('utf8')) > 262144:
        raise ValueError('请粘贴一名复仇恶魔猎手的完整 SIMC 导出。')
    text = text.lstrip('\ufeff')
    build, toc = export_header(text)
    if toc != 120107:
        raise ValueError('复仇当前适配正式服 12.1.7，请重新导出。')
    actors, data = [], {}
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith('#') or '=' not in line:
            continue
        key, value = (s.strip() for s in line.split('=', 1))
        if key == 'shoulders':
            key = 'shoulder'
        if key in ACTORS or key == 'copy':
            actors.append((key, value.strip('"').strip()))
        if key in ('spec', 'talents', 'level', *SLOTS):
            if key in data:
                raise ValueError('角色信息或装备栏重复，请仅导入一名角色。')
            data[key] = value
    if (len(actors) != 1 or actors[0][0] not in ('demonhunter', 'demon_hunter')
            or not actors[0][1] or data.get('spec') != 'vengeance' or data.get('level') != '90'):
        raise ValueError('需要一名 90 级复仇恶魔猎手的完整导出。')
    hero, talents = decode_talents(data.get('talents', ''))
    gear = read_season_set(data, toc)
    return Profile(actors[0][1], build, hero, talents, SeasonSet(gear.confirmed, gear.unknown_slots))
