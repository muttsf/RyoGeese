# SPDX-License-Identifier: GPL-3.0-only
"""Parse one retail 12.1.7 Affliction or Destruction character entirely offline."""
from dataclasses import dataclass
from functools import lru_cache
import json
from pathlib import Path
import re

from foundation.simc_runtime.simc_export_version import export_header
from foundation.simc_runtime.strict_talents import Reader
from havoc.profile import ACTORS, SLOTS, SeasonSet as SetCount
from strict_static import SLOTS as INVENTORY_TYPES, source_catalog

SPECS = {"destruction": (267, "毁灭", (58, 59)), "affliction": (265, "痛苦", (57, 58))}
HEROES = {57: ("soul_harvester", "灵魂收割者", "demonic_soul"),
          58: ("hellcaller", "地狱召唤者", "wither"),
          59: ("diabolist", "恶魔使徒", "diabolic_ritual")}


@lru_cache(maxsize=1)
def catalog():
    return json.loads(Path(__file__).with_name("catalog.json").read_bytes())


@dataclass(frozen=True)
class SeasonSet(SetCount):
    spec: str

    @property
    def effects(self):
        return tuple(effect for count, effect in catalog()["setBonuses"][self.spec].items()
                     if self.active(int(count)) is True)


@dataclass(frozen=True)
class Profile:
    name: str
    build: str
    spec: str
    hero: str
    talents: frozenset
    season_set: SeasonSet

    @property
    def set_pieces(self):
        return self.season_set.pieces

    @property
    def hero_label(self):
        return next(label for key, label, _ in HEROES.values() if key == self.hero)


def _decode(code, spec):
    spec_id, name, allowed = SPECS[spec]
    reader = Reader(code)
    if (reader.get(8), reader.get(16)) != (2, spec_id):
        raise ValueError(f"请切换到{name}术士后重新导出。")
    reader.get(128)
    heroes, selected = set(), []
    for _, entries in catalog()["nodes"]:
        if not reader.get(1):
            continue
        entry = entries[0]
        kind = entry[4]
        maximum = sum(row[1] for row in entries) if kind == 1 else entry[1]
        purchased = reader.get(1)
        rank = maximum if purchased else 1
        if purchased:
            if reader.get(1):
                rank = reader.get(6)
                if not 0 < rank < maximum:
                    raise ValueError("天赋等级无效。")
            if reader.get(1):
                index = reader.get(2)
                if kind not in (2, 3) or index >= len(entries):
                    raise ValueError("天赋选项无效。")
                entry = entries[index]
            elif kind in (2, 3):
                raise ValueError("天赋选项缺失。")
        _, _, tree, hero, _, _, specs, _ = entry
        if tree != 3 and specs and spec_id not in specs:
            raise ValueError("天赋中包含其他专精的节点。")
        if tree == 4:
            if not purchased or hero not in allowed:
                raise ValueError("英雄天赋与专精不匹配。")
            heroes.add(hero)
        elif kind == 1:
            for i, tier in enumerate(entries, 1):
                if rank <= 0:
                    break
                selected.append((tier, i))
                rank -= tier[1]
        else:
            selected.append((entry, None))
    if len(reader.bits) - reader.pos > 5 or any(reader.bits[reader.pos:]):
        raise ValueError("天赋代码末尾有多余数据。")
    if len(heroes) != 1:
        raise ValueError("请先选择英雄天赋。")
    active = heroes.pop()
    key, _, root = HEROES[active]
    names = set()
    # Inactive hero branches may remain in a saved retail export.
    for entry, tier in selected:
        if entry[2] == 3 and entry[3] != active:
            continue
        token = re.sub(r"[^a-z0-9_]", "", entry[5].lower().replace(" ", "_"))
        names.add(token)
        if tier is not None:
            names.add(f"{token}_{tier}")
    if root not in names or not any(row[2] == 2 for row, _ in selected):
        raise ValueError("天赋未完整激活，请在游戏内应用后重新导出。")
    return key, frozenset(names)


def decode_talents(code, spec):
    if spec not in SPECS or not isinstance(code, str) or not re.fullmatch(r"[A-Za-z0-9+/]{25,4096}", code):
        raise ValueError("请导入完整的毁灭或痛苦术士天赋。")
    try:
        return _decode(code, spec)
    except ValueError as exc:
        if str(exc) == "truncated input":
            raise ValueError("天赋代码不完整。") from None
        raise


def _gear(data, spec, toc):
    _, items = source_catalog(toc)
    count, unknown = 0, []
    for slot in SLOTS:
        raw = data.get(slot, "")
        if raw.lower() in ("none", "empty", "nothing"):
            continue
        ids = [part.strip()[3:] for part in raw.split(",") if part.strip().startswith("id=")]
        item = items.get(ids[0]) if len(ids) == 1 else None
        if item is None:
            unknown.append(slot)
        elif item["inventory_type"] not in INVENTORY_TYPES[slot]:
            raise ValueError("装备与栏位不符：" + slot)
        elif item["set_id"] == catalog()["setID"]:
            count += 1
    return SeasonSet(count, tuple(unknown), spec)


def parse(text, spec):
    if spec not in SPECS or not isinstance(text, str) or len(text.encode("utf8")) > 262144:
        raise ValueError("请粘贴一名术士的完整 SIMC 导出。")
    text = text.lstrip("\ufeff")
    build, toc = export_header(text)
    if toc != 120107:
        raise ValueError("请使用正式服 12.1.7 的完整导出。")
    actors, data = [], {}
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("#") or "=" not in line:
            continue
        key, value = (token.strip() for token in line.split("=", 1))
        if key == "shoulders":
            key = "shoulder"
        if key in ACTORS or key == "copy":
            actors.append((key, value.strip('"').strip()))
        if key in ("spec", "talents", "level", *SLOTS):
            if key in data:
                raise ValueError("角色信息或装备栏重复，请仅导入一名角色。")
            data[key] = value
    if (len(actors) != 1 or actors[0][0] != "warlock" or not actors[0][1]
            or data.get("spec") != spec or data.get("level") != "90"):
        raise ValueError(f"请粘贴一名 90 级{SPECS[spec][1]}术士的完整导出。")
    hero, learned = decode_talents(data.get("talents", ""), spec)
    return Profile(actors[0][1], build, spec, hero, learned, _gear(data, spec, toc))
