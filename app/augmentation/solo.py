r"""Private 300s Evoker dummy benchmark. Python 3.10+, trusted local SimC.

Example: python tools/augmentation_solo.py --export aug.txt --simc C:\simc\simc.exe --output solo.json
Only the selected character's race, talents and numeric equipment fields reach SimC.
The original export is never passed to the executable. No app imports or configuration.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import subprocess
import sys
import tempfile
from pathlib import Path

SLOTS = ("head neck shoulders back chest wrists hands waist legs feet finger1 finger2 "
         "trinket1 trinket2 main_hand off_hand").split()
ITEM_FIELDS = frozenset(("id ilevel enchant_id addon_id bonus_id drop_level context crafting_quality "
                         "crafted_stats gem_id gem_bonus_id gem_ilevel titan_disc_id content_tuning "
                         "redirected_base_stats").split())
CONSUMABLES = ("potion", "flask", "food", "augmentation", "temporary_enchant")
SPECS = {"augmentation": "Augmentation Evoker", "devastation": "Devastation Evoker"}
SPELLS = {"augmentation": ("ebon_might", "prescience", "breath_of_eons", "deep_breath", "fire_breath",
          "upheaval", "eruption", "tip_the_scales", "time_skip", "living_flame",
          "azure_strike", "hover", "blistering_scales", "fury_of_the_aspects"),
          "devastation": ("dragonrage", "fire_breath", "eternity_surge", "tip_the_scales",
          "disintegrate", "unbound_flame", "azure_sweep", "pyre", "living_flame",
          "azure_strike", "deep_breath", "hover", "emerald_blossom", "verdant_embrace")}
# Discard these lines entirely, including any embedded tokens. Never copy an arbitrary line.
IGNORED = {"region", "server", "role", "position", "professions", "guild", "origin", "source",
           "set_bonus", "set_bonus+", "shirt", "tabard", *CONSUMABLES}
FIXED = """item_db_source=local
cache_items=only
cache_players=only
fight_style=Patchwerk
optimal_raid=0
override.bloodlust=0
disable_set_bonuses=1
desired_targets=1
fixed_time=1
max_time=300
vary_combat_length=0
threads=1
seed=447120
target_error=0
calculate_scale_factors=0
report_details=1
json2=report.json
evoker=SoloEvoker
level=90
spec={spec}
role=spell
position=back
evoker.make_simplified_if_alone=0
save_gear=checked.simc
"""


def require(ok, message):
    if not ok:
        raise ValueError(message)


def item_fields(value: str) -> dict[str, str]:
    parts = value.split(",")
    if "=" not in parts[0]:  # /simc uses ",id=..." or "item_name,id=...".
        parts.pop(0)
    fields = {}
    for part in parts:
        key, _, token = part.strip().partition("=")
        require(key in ITEM_FIELDS and key not in fields, "装备字段不支持或重复")
        pattern = r"[0-9]{1,9}"
        if key == "gem_bonus_id":
            pattern = r"[0-9]{1,9}(?::[0-9]{1,9}){0,31}(?:/[0-9]{1,9}(?::[0-9]{1,9}){0,31}){0,2}"
        elif key in ("bonus_id", "gem_id", "gem_ilevel", "crafted_stats"):
            limit = {"bonus_id": 127, "crafted_stats": 1}.get(key, 2)
            pattern += rf"(?:/[0-9]{{1,9}}){{0,{limit}}}"
        require(re.fullmatch(pattern, token), f"装备字段 {key} 不是有效数字或数字列表")
        fields[key] = token
    require(int(fields.get("id", "0")) > 0, "装备缺少 id")
    return fields


def parse_export(text: str, *, spec: str = "augmentation") -> str:
    """Build an anonymous character from an allowlist, not by filtering SimC commands."""
    require(spec in SPECS, "仅支持增辉或湮灭")
    fields = {}
    for n, raw in enumerate(text.lstrip("\ufeff").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        key, sep, value = line.partition("=")
        key, value = key.strip(), value.strip()
        key = {"shoulder": "shoulders", "wrist": "wrists"}.get(key, key)
        if key in IGNORED:
            continue
        require(sep and key in {"evoker", "level", "spec", "race", "talents", *SLOTS},
                f"第 {n} 行不是支持的 /simc 导出字段")
        require(key not in fields, f"第 {n} 行有重复字段，请只导出一个角色")
        if key in SLOTS:
            gear = item_fields(value)
            value = "".join(f",{k}={v}" for k, v in gear.items())
        fields[key] = value
    require("evoker" in fields and fields.get("level") == "90" and fields.get("spec") == spec,
            "仅支持选定专精的 90 级唤魔师，请检查导出")
    require(fields.get("race") in ("dracthyr", "dracthyr_horde", "dracthyr_alliance"), "请检查龙希尔种族字段")
    require(re.fullmatch(r"[A-Za-z0-9+/]{25,1024}", fields.get("talents", "")), "缺少有效的当前天赋字符串")
    require("main_hand" in fields, "缺少主手装备")
    keys = ["race", "talents", *(s for s in SLOTS if s in fields)]
    return "".join(f"{k}={fields[k]}\n" for k in keys)


def summary(report, gear_text, character, iterations, *, spec="augmentation"):
    sim = report["sim"]
    opts = sim["options"]
    require(len(sim["players"]) == len(sim["targets"]) == 1, "模拟中存在额外玩家或目标")
    actor = sim["players"][0]
    require(actor["name"] == "SoloEvoker" and actor["specialization"] == SPECS[spec]
            and actor["level"] == 90 and actor["talents"], "模拟角色不符")
    require(opts["fight_style"] == "Patchwerk" and opts["fixed_time"] and opts["iterations"] == iterations
            and opts["desired_targets"] == 1 and opts["vary_combat_length"] == 0, "场景设置不符")
    duration = sim["statistics"]["simulation_length"]
    require(duration["min"] == duration["max"] == 300, "模拟时长偏离 300 秒")
    require(not opts["optimal_raid"] and not sim["overrides"] and not sim["sim_auras"],
            "模拟包含额外团队增益")
    require(not actor["potion_used"] and all(actor[k] == "disabled" for k in CONSUMABLES),
            "模拟意外开启消耗品")
    ilvl = re.search(r"(?m)^# gear_ilvl=([0-9.]+)", gear_text)
    require(ilvl and not re.search(r"(?m)^(?:#\s*)?set_bonus\+?=", gear_text), "未核实零套装效果")
    exported = dict(x.split("=", 1) for x in character.splitlines())
    for slot in SLOTS:
        if slot in exported:
            item_id = item_fields(exported[slot])["id"]
            encoded = actor["gear"].get(slot, {}).get("encoded_item", "")
            require(re.search(rf"(?:^|,)id={item_id}(?:,|$)", encoded), f"装备载入不符 {slot}")
    buffs = {b["name"]: b for b in actor["buffs"]}
    dps = actor["collected_data"]["dps"]
    require(math.isfinite(dps["mean"]) and dps["mean"] > 0 and dps["count"] > 0, "缺少有效伤害样本")
    casts = {a["name"]: a["num_executes"]["mean"] for a in actor["stats"] if a["name"] in SPELLS[spec]}
    if spec == "augmentation":
        require("ebon_might_self" in buffs, "未记录个人黑檀增益，请核实天赋和 SimC 版本")
        uptime = buffs["ebon_might_self"]["uptime"]
        require(0 < uptime <= 100 and casts.get("ebon_might", 0) > 0, "个人黑檀覆盖或施放次数异常")
        metrics = {"ebon_might_self_uptime_pct": round(uptime, 3),
                   "ebon_might_self_down_seconds_mean": round(300 * (1 - uptime / 100), 3),
                   "prescience_self_uptime_pct": round(buffs.get("prescience", {}).get("uptime", 0), 3)}
    else:
        require(casts.get("fire_breath", 0) > 0, "未记录火焰吐息，请核实天赋和 SimC 版本")
        metrics = {"dragonrage_uptime_pct": round(buffs.get("dragonrage", {}).get("uptime", 0), 3)}
    return {
        "schema": f"{spec}_solo_v1", "spec": spec,
        "simc": {"version": report["version"], "revision": report.get("git_revision"),
                 "wow": actor["dbc"][actor["dbc"]["version_used"]]["wow_version"]},
        "character_sha256": hashlib.sha256(character.encode("ascii")).hexdigest(),
        "gear_ilvl": float(ilvl.group(1)),
        "scenario": {"seconds": 300, "players": 1, "targets": 1, "fight_style": "Patchwerk",
                     "set_bonuses": False, "consumables": False, "raid_buffs": False,
                     "iterations": iterations, "samples": dps["count"], "seed": opts["seed"]},
        "dps_mean": round(dps["mean"], 2),
        "dps_std_dev": round(dps["std_dev"], 2),
        **metrics,
        "casts_mean": {k: round(casts.get(k, 0), 3) for k in SPELLS[spec]},
        "notes": [
            "仅表示本人单体木桩表现，禁用套装效果但保留装备属性。不能据此估算团队增伤。",
            "覆盖率单位为百分比。casts_mean 是 SimC 各主动作每场平均执行次数，可能包含起手预读。"
            "不将额外伤害触发、引导跳数或持续时间延长另算手动施放。",
            "samples 是实际计入统计的样本数。dps_std_dev 为各场 DPS 标准差。"
        ],
    }


def simulate_text(text: str, exe: str | Path, iterations: int = 1000, *, spec: str = "augmentation") -> dict:
    """Run synchronously on a worker thread. Only the caller supplies the trusted binary path."""
    require(type(iterations) is int, "迭代次数应为整数")
    require(2 <= iterations <= 100000, "迭代次数应在 2 到 100000 之间")
    exe = Path(exe).resolve(strict=True)
    require(exe.is_file() and (sys.platform != "win32" or exe.suffix.lower() == ".exe"),
            "请指定可信本地 SimC 可执行程序")
    require(isinstance(text, str) and len(text) <= 2_000_000, "请检查角色导出文本")
    character = parse_export(text, spec=spec)
    config = FIXED.format(spec=spec) + f"iterations={iterations}\n" + character
    config += "".join(f"{k}=disabled\n" for k in CONSUMABLES)
    with tempfile.TemporaryDirectory(prefix="ryogeese-aug-") as folder:
        root = Path(folder)
        (root / "solo.simc").write_text(config, encoding="ascii")
        proc = subprocess.run([str(exe), "solo.simc"], cwd=root, capture_output=True,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                              stdin=subprocess.DEVNULL, timeout=600, check=False)
        if proc.returncode or not (root / "report.json").is_file():
            error = (proc.stderr or proc.stdout).decode("utf-8", errors="replace")
            raise ValueError("SimC 运行失败 " + error.replace(exported_talents(character), "[talents]")[-500:])
        report = json.loads((root / "report.json").read_text(encoding="utf-8-sig"))
        require(not report.get("logs"), "SimC 返回警告或错误，请检查本机数据库、导出装备与天赋版本")
        return summary(report, (root / "checked.simc").read_text(encoding="utf-8-sig"), character,
                       iterations, spec=spec)


def exported_talents(character):
    return dict(line.split("=", 1) for line in character.splitlines())["talents"]


def main():
    cli = argparse.ArgumentParser(description="增辉或湮灭单人 300 秒木桩离线基准")
    cli.add_argument("--spec", choices=tuple(SPECS), default="augmentation")
    cli.add_argument("--export", required=True, type=Path, help="本机 /simc 导出文本，UTF-8")
    cli.add_argument("--simc", required=True, type=Path, help="可信的本机 SimC 可执行程序")
    cli.add_argument("--iterations", type=int, default=1000)
    cli.add_argument("--output", type=Path, help="写入 JSON 文件，省略则输出到终端")
    args = cli.parse_args()
    try:
        if args.output:
            require(args.output.resolve() not in (args.export.resolve(), args.simc.resolve())
                    and args.output.suffix.lower() == ".json", "结果需另存为 .json 文件")
        require(args.export.is_file() and args.export.stat().st_size <= 2_000_000, "请检查角色导出文件")
        result = simulate_text(args.export.read_text(encoding="utf-8-sig"), args.simc, args.iterations,
                               spec=args.spec)
        payload = json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
        if args.output:
            args.output.write_text(payload, encoding="utf-8")
        else:
            sys.stdout.buffer.write(payload.encode("utf-8"))
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
        cli.exit(1, f"无法生成唤魔师单人基准，{error}\n")


if __name__ == "__main__":
    main()
