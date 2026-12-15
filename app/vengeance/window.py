"""Vengeance setup for the standard single-target window."""
import os
from pathlib import Path
from tkinter import ttk
from single_target_window import SingleTargetWindow
from .frame import observe
from .priority import NAMES, decide
from .profile import parse
from .yolo import MANUAL, SHARED_KEY, Yolo, prepare_bindings

CONFIG = Path(os.environ["LOCALAPPDATA"]) / "RyoGeese/vengeance/setup.json"
# MID2 Annihilator single target, Retaliation switched to Feed the Demon.
RAID_BUILD = "CUkAAAAAAAAAAAAAAAAAAAAAAAAYMzMjZmZkZmBzmZmZMYMzYGzMzYYmZmx2YmtxAAAAAAAABMzM2AAAAwgxMzMzSbzMzAgBAAAgB"
SPIKES_MACRO = "#showtooltip 破裂\n/cast 恶魔尖刺\n/cast 破裂"
TEMPLATE = "demonhunter.vengeance.single"


class Window(SingleTargetWindow):
    spec, title, label = "vengeance", "复仇恶魔猎手", "复仇"
    config, template_id = CONFIG, TEMPLATE
    parse, observe, decide = staticmethod(parse), staticmethod(observe), staticmethod(decide)
    names, shared_keys = NAMES, SHARED_KEY
    start_opens_import = True
    manual_keys = MANUAL
    key_labels = {"throw_glaive": "投掷利刃 / 收割者战刃"}
    key_hint = "两种变身共用按键。没学的技能可以留空。"
    empty_keys = "可留空。破裂与尖刺宏使用同一个按键。"
    start_help = ""
    footer = "暂缓爆发会保留常规变身和烙印，仍提醒免费变身。"

    def add_start_tools(self, start):
        self.unlock = ttk.Entry(start, width=8)
        self.unlock.grid(row=0, column=1, padx=(8, 12), ipady=3)

    def create_control(self):
        handlers = {"YOLO": lambda: Yolo(prepare_bindings(self.keys))}
        handler = handlers.get(self.unlock.get().strip())
        self.unlock.delete(0, "end")
        return handler() if handler else None

    def add_key_tools(self, keys):
        ttk.Button(keys, text="复制尖刺宏", command=self.copy_macro).grid(row=0, column=1, padx=(4, 8))

    @staticmethod
    def profile_label(p):
        flags = [label for key, label in (("last_resort", "最后一搏"), ("feed_the_demon", "喂食恶魔"),
                                          ("down_in_flames", "双烙印")) if key in p.talents]
        return f"{p.name} · {p.hero_label} · 炸弹 {p.max_souls} 魂\n" + " · ".join(flags or [p.season_set.label])

    def copy_build(self):
        self.copy(RAID_BUILD, "已复制湮灭者单体天赋，含最后一搏、喂食恶魔和双烙印。游戏内导入后请重新导出 /simc。")

    def copy_macro(self):
        self.copy(SPIKES_MACRO, "已复制尖刺宏。在游戏中输入 /宏，粘贴到新宏，再放到破裂的按键位置。")
