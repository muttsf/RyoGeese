"""Bounded static SIMC admission to one implemented built-in rule set.

SPDX-License-Identifier: GPL-3.0-only
No actions/includes are executed. This is an exact supported-build matcher,
not a general talent-path legality checker or an APL generator.
"""
from dataclasses import dataclass
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import re
from types import MappingProxyType
from foundation.simc_runtime.simc_export_version import export_header
from .model import TEMPLATE, REVISION, SIMC, SKILLS
from .pins import CATALOG_SHA256, APL_SHA256

ROOT = Path(__file__).resolve().parent
B64 = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"
ACTORS = frozenset(("priest", "warrior", "paladin", "hunter", "rogue", "shaman",
                   "mage", "warlock", "monk", "druid", "death_knight", "demon_hunter", "evoker"))
SLOTS = frozenset(("head", "neck", "shoulder", "back", "chest", "tabard", "shirt",
                   "wrist", "hands", "waist", "legs", "feet", "finger1", "finger2",
                   "trinket1", "trinket2", "main_hand", "off_hand"))


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


@lru_cache(maxsize=1)
def _catalog():
    for name, expected in (("catalog.json", CATALOG_SHA256), ("apl_reference.txt", APL_SHA256)):
        if hashlib.sha256((ROOT/name).read_bytes()).hexdigest() != expected:
            raise ValueError("DEMONOLOGY_SOURCE_CHANGED:" + name)
    data = json.loads((ROOT/"catalog.json").read_text("utf-8"))
    if data["commit"] != SIMC or len(data["nodes"]) != data["node_count"]:
        raise ValueError("DEMONOLOGY_CATALOG_IDENTITY")
    return data


def decode_supported(text):
    data = _catalog()
    if type(text) is not str or not 30 <= len(text) <= 4096 or any(c not in B64 for c in text):
        raise ValueError("INVALID_TALENT_TEXT")
    bits = [(B64.index(c) >> i) & 1 for c in text for i in range(6)]
    position = 0

    def get(n):
        nonlocal position
        if position+n > len(bits):
            raise ValueError("TRUNCATED_TALENT_TEXT")
        value = sum(bits[position+i] << i for i in range(n))
        position += n
        return value

    version, spec = get(8), get(16)
    tree_hash = bytes(get(8) for _ in range(16)).hex()
    if version != 2 or spec != 266:
        raise ValueError("NOT_V2_DEMONOLOGY")
    if tree_hash != data["client_tree_hash"]:
        raise ValueError("UNVERIFIED_CLIENT_TREE_HASH")
    chosen = []
    for node, entries in sorted(data["nodes"].items(), key=lambda kv: int(kv[0])):
        if not get(1):
            continue
        entry = entries[0]
        maximum = sum(x["ranks"] for x in entries) if entry["type"] == 1 else entry["ranks"]
        purchased = get(1)
        rank = maximum if purchased else 1
        if purchased:
            if get(1):
                rank = get(6)
                if not 0 < rank < maximum:
                    raise ValueError("INVALID_PARTIAL_RANK")
            if get(1):
                choice = get(2)
                if entry["type"] not in (2, 3) or choice >= len(entries):
                    raise ValueError("INVALID_CHOICE")
                entry = entries[choice]
            elif entry["type"] in (2, 3):
                raise ValueError("MISSING_CHOICE")
        if any(entry["specs"]) and spec not in entry["specs"]:
            raise ValueError("FOREIGN_SPEC_NODE")
        chosen.append((entry, rank))
    if len(bits)-position > 5 or any(bits[position:]):
        raise ValueError("EXTRA_TALENT_DATA")
    heroes = {e["sub"] for e, rank in chosen if e["tree"] == 4}
    if heroes != {59}:
        raise ValueError("FIRST_IMPLEMENTED_HERO_IS_DIABOLIST")
    effective = [(e, rank) for e, rank in chosen if e["tree"] != 4 and (e["tree"] != 3 or e["sub"] == 59)]
    signature = tuple(sorted((e["node"], e["entry"], rank) for e, rank in effective))
    if signature != tuple(tuple(x) for x in data["baseline_selected"]):
        raise ValueError("TALENT_VARIANT_NOT_YET_IMPLEMENTED")
    return signature, effective


@dataclass(frozen=True)
class Profile:
    selections: tuple
    learned: object
    reign: bool
    hell_back: bool
    doom: bool

    def __post_init__(self):
        # Serialized bundles are not an alternate route around admission.
        expected = tuple(tuple(x) for x in _catalog()["baseline_selected"])
        if (type(self.selections) is not tuple or
                any(type(x) is not tuple or len(x) != 3 or any(type(n) is not int for n in x) for x in self.selections) or
                self.selections != expected):
            raise ValueError("UNSUPPORTED_PROFILE_SELECTIONS")
        skills = dict(self.learned)
        if set(skills) != set(SKILLS) or any(type(v) is not bool for v in skills.values()):
            raise ValueError("INVALID_STATIC_SKILL_SET")
        entries = {e["entry"]: e for entries in _catalog()["nodes"].values() for e in entries}
        selected_names = {entries[entry]["name"] for node, entry, rank in expected}
        required = _learned(selected_names)
        if skills != required or (self.reign, self.hell_back, self.doom) != (True, True, False):
            raise ValueError("PROFILE_METADATA_CONFLICT")
        if any(type(x) is not bool for x in (self.reign, self.hell_back, self.doom)):
            raise ValueError("INVALID_PROFILE_TALENT_TYPE")
        object.__setattr__(self, "learned", MappingProxyType(skills))

    def as_dict(self):
        return dict(schema="demonology_static_profile/1", template=TEMPLATE, revision=REVISION,
                    commit=SIMC, selections=[list(x) for x in self.selections], learned=dict(self.learned),
                    reign=self.reign, hell_back=self.hell_back, doom=self.doom)

    @classmethod
    def from_dict(cls, value):
        if type(value) is not dict or set(value) != {"schema", "template", "revision", "commit", "selections", "learned", "reign", "hell_back", "doom"}:
            raise ValueError("INVALID_PROFILE_FIELDS")
        if (value["schema"], value["template"], value["revision"], value["commit"]) != ("demonology_static_profile/1", TEMPLATE, REVISION, SIMC):
            raise ValueError("INVALID_PROFILE_IDENTITY")
        selections = value["selections"]
        if type(selections) is not list or any(type(x) is not list or len(x) != 3 or any(type(n) is not int for n in x) for x in selections):
            raise ValueError("INVALID_PROFILE_SELECTION_TYPES")
        return cls(tuple(tuple(x) for x in selections), value["learned"], value["reign"], value["hell_back"], value["doom"])


def _learned(names):
    # Basic specialization spells are checked again through live readiness.
    result = {s: True for s in SKILLS}
    for skill, name in (("power_siphon", "Power Siphon"), ("grimoire_imp_lord", "Grimoire: Imp Lord"),
                        ("grimoire_fel_ravager", "Grimoire: Fel Ravager"), ("summon_doomguard", "Summon Doomguard"),
                        ("call_dreadstalkers", "Call Dreadstalkers"), ("summon_demonic_tyrant", "Summon Demonic Tyrant"),
                        ("implosion", "Implosion"), ("ruination", "Ruination")):
        result[skill] = name in names
    return result


def _item(value):
    parameters = {}
    for part in value.split(",")[1:]:
        if "=" not in part:
            continue
        key, val = (x.strip() for x in part.split("=", 1))
        if key in parameters:
            raise ValueError("DUPLICATE_ITEM_PARAMETER")
        parameters[key] = val
    if not re.fullmatch(r"[0-9]{1,10}", parameters.get("id", "")):
        raise ValueError("INVALID_ITEM_ID")
    return dict(id=int(parameters["id"]), parameters=parameters)


class Importer:
    def parse(self, text):
        if type(text) is not str or not text.strip() or len(text.encode("utf-8")) > 262144 or len(text.splitlines()) > 4096:
            raise ValueError("请提供一份完整、大小正常的恶魔术SIMC导出。")
        build, _ = export_header(text)
        fields, equipment, actors, ignored = {}, {}, [], []
        for line in text.lstrip("\ufeff").splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if "=" not in line:
                raise ValueError("SIMC包含无法识别的行。")
            key, value = (x.strip() for x in line.split("=", 1))
            if key in ACTORS:
                actors.append(key)
            if key in SLOTS:
                if key in equipment:
                    raise ValueError("重复装备槽位：" + key)
                equipment[key] = _item(value)
            elif key in ACTORS or key in ("spec", "level", "talents", "race", "region", "server"):
                if key in fields:
                    raise ValueError("重复角色字段：" + key)
                fields[key] = value
            else:
                ignored.append(key)
        if actors != ["warlock"] or fields.get("spec") != "demonology" or fields.get("level") != "90":
            raise ValueError("首版需要一份90级恶魔术角色的完整SIMC。")
        signature, effective = decode_supported(fields.get("talents", ""))
        names = {e["name"] for e, rank in effective}
        profile = Profile(signature, _learned(names), "Reign of Tyranny" in names,
                          "To Hell and Back" in names, "Doom" in names)
        warnings = ["当前为恶魔术离线接入候选；图像读取、完整可用性和第一推荐尚待验证。"]
        if not build.startswith("12.1.5."):
            warnings.append("当前天赋已核对。12.1.7 使用新版 SimC 优先级和装备目录，静态消耗沿用已核对的记录。")
        elif build != "12.1.5.70448":
            warnings.append("同补丁构建号不同；天赋身份已核对，未据此声明热修已适配。")
        return dict(schema="demonology_static_import_preview/1", sourceSHA256=digest(text),
                    character=fields["warlock"].strip('"'), versionProvided=build,
                    profile=profile.as_dict(), equipment=equipment,
                    equipmentIdentity=digest(json.dumps(equipment, sort_keys=True, separators=(",", ":"))),
                    ignoredDirectives=sorted(set(ignored)), ready=True, live_ready=False, warnings=warnings)

    def build_bundle(self, preview, text, previous=None):
        current = self.parse(text)
        if current != preview:
            raise ValueError("核对结果或文本已变化，请重新核对。")
        return dict(schema="demonology_startup_profile/1", template=TEMPLATE,
                    sourceText=text, sourceSHA256=digest(text), character=current["character"],
                    equipmentIdentity=current["equipmentIdentity"], preview=current,
                    talentProfile=current["profile"], gearProfile=dict(equipment=current["equipment"], mechanismVerification="PENDING"),
                    liveEnabled=False)


def profile_from_bundle(bundle):
    if type(bundle) is not dict or bundle.get("schema") != "demonology_startup_profile/1" or bundle.get("template") != TEMPLATE or bundle.get("liveEnabled") is not False:
        raise ValueError("INVALID_DEMONOLOGY_BUNDLE")
    # Reparse and compare all metadata, including equipment and ignored inputs.
    importer = Importer()
    if importer.build_bundle(bundle["preview"], bundle["sourceText"]) != bundle:
        raise ValueError("DEMONOLOGY_BUNDLE_RECHECK_FAILED")
    return Profile.from_dict(bundle["talentProfile"])
