"""Import one Havoc character using the retail 12.1.7 trait ordering."""
from dataclasses import dataclass
from functools import lru_cache
import json
from pathlib import Path
import re

from foundation.simc_runtime.simc_export_version import export_header
from foundation.simc_runtime.strict_talents import Reader
from strict_static import SLOTS as INVENTORY_TYPES, source_catalog

HEROES = {34: 'felscarred', 35: 'aldrachi_reaver'}
SLOTS = ('head','shoulder','chest','hands','legs')
ACTORS = frozenset(('deathknight','death_knight','demonhunter','demon_hunter','druid','evoker','hunter',
                    'mage','monk','paladin','priest','rogue','shaman','warlock','warrior'))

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

    def active(self,threshold):
        if self.confirmed >= threshold:
            return True
        if self.confirmed + len(self.unknown_slots) < threshold:
            return False
        return None

    @property
    def effects(self):
        return tuple(spell for threshold,spell in catalog()['setBonuses'].items()
                     if self.active(int(threshold)) is True)

    @property
    def label(self):
        if self.unknown_slots:
            count=f'已确认 {self.confirmed} 件，{len(self.unknown_slots)} 栏未知'
        else:
            count=f'{self.confirmed}/5'
        two,four=self.active(2),self.active(4)
        if four is True: effect='2 件 + 4 件效果生效'
        elif two is True: effect='2 件效果生效' if four is False else '2 件生效，4 件待核对'
        elif two is False: effect='无套装效果'
        else: effect='套装效果待核对'
        return f'本季套装 {count} · {effect}'

def read_season_set(data,toc):
    _,items=source_catalog(toc)
    set_id=catalog()['setID']
    confirmed=0
    unknown=[]
    for slot in SLOTS:
        raw=data.get(slot)
        if raw is not None and raw.strip().lower() in ('none','empty','nothing'):
            continue
        ids=[part.strip()[3:] for part in (raw or '').split(',') if part.strip().startswith('id=')]
        item=items.get(ids[0]) if len(ids)==1 else None
        if item is None:
            unknown.append(slot)
        elif item['inventory_type'] not in INVENTORY_TYPES[slot]:
            raise ValueError('装备与栏位不符：'+slot)
        elif item['set_id']==set_id:
            confirmed+=1
    return SeasonSet(confirmed,tuple(unknown))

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

def decode_talents(code):
    if not 25 <= len(code) <= 4096 or not re.fullmatch(r'[A-Za-z0-9+/]+',code):
        raise ValueError('天赋代码不完整。')
    reader = Reader(code)
    if (reader.get(8), reader.get(16)) != (2, 577):
        raise ValueError('需要浩劫专精的天赋代码。')
    for _ in range(16):
        reader.get(8)
    selected = []
    purchased_heroes = set()
    for _, entries in catalog()['nodes']:
        if not reader.get(1):
            continue
        row = entries[0]
        kind = row[5]
        max_rank = sum(e[2] for e in entries) if kind == 1 else row[2]
        learned = reader.get(1)
        rank = max_rank if learned else 1
        if learned:
            if reader.get(1):
                rank = reader.get(6)
                if not 0 < rank < max_rank:
                    raise ValueError('天赋等级超出数据范围。')
            if reader.get(1):
                index = reader.get(2)
                if kind not in (2,3) or index >= len(entries):
                    raise ValueError('天赋选项无效。')
                row = entries[index]
            elif kind in (2,3):
                raise ValueError('天赋选项缺失。')
            if row[3] == 3:
                purchased_heroes.add(row[4])
        elif row[3] == 4:
            raise ValueError('英雄天赋选项缺失。')
        if row[7] and 577 not in row[7]:
            raise ValueError('天赋包含其他专精的节点。')
        if kind == 1:
            for tier in entries:
                if rank <= 0:
                    break
                selected.append(tier)
                rank -= tier[2]
        else:
            selected.append(row)
    if len(reader.bits)-reader.pos > 5 or any(reader.bits[reader.pos:]):
        raise ValueError('天赋代码末尾有多余数据。')
    heroes = {row[4] for row in selected if row[3] == 4}
    if len(heroes) != 1 or not heroes.issubset(HEROES):
        raise ValueError('无法确定浩劫的英雄天赋。')
    hero = heroes.pop()
    # Grants on inactive roots are normal in retail exports, but bought nodes
    # on a different tree indicate a mismatched selector or damaged code.
    if purchased_heroes - {hero}:
        raise ValueError('天赋包含其他英雄天赋树的已选节点。')
    # SimC util::tokenize removes apostrophes and replaces spaces with '_'.
    enabled = frozenset(re.sub(r'[^a-z0-9_+.%]', '', row[6].lstrip('_+').lower().replace(' ', '_'))
                        for row in selected if row[3] != 4 and (row[3] != 3 or row[4] == hero))
    return HEROES[hero], enabled

def parse(text):
    if not isinstance(text,str) or len(text.encode('utf8')) > 262144:
        raise ValueError('请导入一个浩劫角色的完整 SIMC。')
    text = text.lstrip('\ufeff')
    build,toc = export_header(text)
    if toc != 120107:
        raise ValueError('浩劫当前适配正式服 12.1.7，请重新导出。')
    data = {}
    actors = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue
        key,value = (part.strip() for part in line.split('=',1))
        if key == 'shoulders': key = 'shoulder'
        if key in ACTORS:
            actors.append((key,value.strip('"')))
        if key in ('spec','talents','level',*SLOTS):
            if key in data:
                raise ValueError('SIMC 含有重复的角色字段或装备槽。')
            data[key] = value
    if len(actors) != 1 or actors[0][0] not in ('demonhunter','demon_hunter') or not actors[0][1] or data.get('spec') != 'havoc' or data.get('level') != '90':
        raise ValueError('需要一名 90 级浩劫恶魔猎手的完整导出。')
    hero,talents = decode_talents(data.get('talents',''))
    return Profile(actors[0][1],build,hero,talents,read_season_set(data,toc))

