"""12.1.7 solo Evoker imports. Read only the equipped items and active talent build."""
from dataclasses import dataclass
from functools import lru_cache
import json
from pathlib import Path
import re

from foundation.simc_runtime.simc_export_version import export_header
from foundation.simc_runtime.strict_talents import Reader
from strict_static import SLOTS as INVENTORY_TYPES, source_catalog

HEROES = {36: 'scalecommander', 37: 'flameshaper', 38: 'chronowarden'}
SPECS = {'augmentation': (1473, '增辉', {36, 38}), 'devastation': (1467, '湮灭', {36, 37})}
SLOTS = ('head', 'shoulder', 'chest', 'hands', 'legs')
ACTORS = frozenset(('deathknight', 'death_knight', 'demonhunter', 'demon_hunter', 'druid',
                    'evoker', 'hunter', 'mage', 'monk', 'paladin', 'priest', 'rogue',
                    'shaman', 'warlock', 'warrior', 'copy'))


@lru_cache(maxsize=1)
def catalog():
    return json.loads(Path(__file__).with_name('catalog.json').read_bytes())


@dataclass(frozen=True)
class SeasonSet:
    confirmed: int
    unknown_slots: tuple

    @property
    def pieces(self):
        return None if self.unknown_slots else self.confirmed

    def active(self, threshold):
        if self.confirmed >= threshold:
            return True
        if self.confirmed + len(self.unknown_slots) < threshold:
            return False
        return None

    @property
    def label(self):
        count = (f'已确认 {self.confirmed} 件，{len(self.unknown_slots)} 栏未知'
                 if self.unknown_slots else f'{self.confirmed}/5')
        if self.active(2) is False:
            status = '无套装效果'
        elif self.active(2) is None:
            status = '套装效果待核对'
        else:
            status = '套装循环尚未实测'
        return f'本季套装 {count} · {status}'


@dataclass(frozen=True)
class Profile:
    name: str
    build: str
    hero: str
    talents: frozenset
    season_set: SeasonSet

    @property
    def set_pieces(self):
        return self.season_set.pieces


def read_season_set(data, toc):
    _, items = source_catalog(toc)
    confirmed = 0
    unknown = []
    for slot in SLOTS:
        raw = data.get(slot, '')
        if raw.lower() in ('none', 'empty', 'nothing'):
            continue
        ids = [v.strip()[3:] for v in raw.split(',') if v.strip().startswith('id=')]
        item = items.get(ids[0]) if len(ids) == 1 else None
        if item is None:
            unknown.append(slot)
        elif item['inventory_type'] not in INVENTORY_TYPES[slot]:
            raise ValueError('装备与栏位不符：' + slot)
        elif item['set_id'] == catalog()['setID']:
            confirmed += 1
    return SeasonSet(confirmed, tuple(unknown))


def decode_talents(code, spec='augmentation'):
    spec_id, label, allowed = SPECS[spec]
    if not re.fullmatch(r'[A-Za-z0-9+/]{25,4096}', code):
        raise ValueError('请重新导出完整的天赋代码。')
    reader = Reader(code)
    if (reader.get(8), reader.get(16)) != (2, spec_id):
        raise ValueError(f'需要{label}专精的天赋代码。')
    reader.get(128)  # Tree hash is zero in simulator exports.
    selected = []
    purchased_heroes = set()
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
                    raise ValueError('天赋等级超出范围。')
            if reader.get(1):
                index = reader.get(2)
                if kind not in (2, 3) or index >= len(entries):
                    raise ValueError('天赋选项无效。')
                row = entries[index]
            elif kind in (2, 3):
                raise ValueError('天赋选项缺失。')
            if row[3] == 3:
                purchased_heroes.add(row[4])
        elif row[3] == 4:
            raise ValueError('缺少英雄天赋选择。')
        # SimC player.cpp parse_traits_hash exempts HERO nodes from id_spec.
        # Augmentation shares Chronowarden with Preservation and Scalecommander
        # with Devastation. Their shared traits often only list the other spec.
        if row[3] != 3 and row[7] and spec_id not in row[7]:
            raise ValueError('天赋中含有其他专精的节点。')
        if kind == 1:
            for tier in entries:
                if rank <= 0:
                    break
                selected.append(tier)
                rank -= tier[2]
        else:
            selected.append(row)
    if len(reader.bits) - reader.pos > 5 or any(reader.bits[reader.pos:]):
        raise ValueError('天赋代码尾部异常。')
    heroes = {row[4] for row in selected if row[3] == 4}
    if len(heroes) != 1 or not heroes.issubset(allowed):
        raise ValueError(f'未识别{label}英雄天赋，请激活天赋后重新导出。')
    hero = heroes.pop()
    # Live exports may retain purchased nodes in BOTH saved hero trees.
    # Match the actual selector, never activate talents by name across trees.
    if not purchased_heroes.issubset(allowed) or (purchased_heroes and hero not in purchased_heroes):
        raise ValueError('英雄天赋选择与已购买节点不一致。')
    # Match SimC tokens, notably Double-time -> doubletime.
    enabled = frozenset(re.sub(r'[^a-z0-9_+.%]', '', row[6].lower().replace(' ', '_'))
                        for row in selected if row[3] != 4 and (row[3] != 3 or row[4] == hero))
    if spec_id == 1473 and 'ebon_might' not in enabled:
        raise ValueError('没有识别到黑檀之力，请核对天赋。')
    # A selector can survive a partial export without its active hero choices.
    # Do not silently turn a missing Chronowarden choice into the refresh build.
    if spec_id == 1473:
        if hero == 38 and ('chrono_flame' not in enabled or
                           len(enabled & {'doubletime', 'time_convergence'}) != 1):
            raise ValueError('时空守卫关键天赋不完整，请在游戏里检查天赋后重新导出 /simc。')
        if hero == 36 and not {'mass_eruption', 'bombardments'}.issubset(enabled):
            raise ValueError('鳞长关键天赋不完整，请在游戏里检查天赋后重新导出 /simc。')
    return HEROES[hero], enabled


def parse(text):
    return parse_evoker(text, 'augmentation')


def parse_evoker(text, spec):
    _, label, _ = SPECS[spec]
    if not isinstance(text, str) or len(text.encode('utf8')) > 262144:
        raise ValueError(f'请粘贴一名{label}角色的完整 SIMC 导出。')
    text = text.lstrip('\ufeff')
    build, toc = export_header(text)
    if toc != 120107:
        raise ValueError(f'{label}当前适配正式服 12.1.7，请重新导出。')
    data = {}
    actors = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue
        key, value = (part.strip() for part in line.split('=', 1))
        if key == 'shoulders':
            key = 'shoulder'
        if key in ACTORS:
            actors.append((key, value.strip('"').strip()))
        if key in ('spec', 'talents', 'level', *SLOTS):
            if key in data:
                raise ValueError('角色信息或装备栏重复，请仅导入一名角色。')
            data[key] = value
    if (len(actors) != 1 or actors[0][0] != 'evoker' or not actors[0][1]
            or data.get('spec') != spec or data.get('level') != '90'):
        raise ValueError(f'需要一名 90 级{label}唤魔师的完整导出。')
    try:
        hero, talents = decode_talents(data.get('talents', ''), spec)
    except ValueError as exc:
        if str(exc) == 'truncated input':
            raise ValueError('天赋代码不完整，请重新导出。') from None
        raise
    return Profile(actors[0][1], build, hero, talents, read_season_set(data, toc))
