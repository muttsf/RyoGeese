# SPDX-License-Identifier: GPL-3.0-only
"""Warlock single-target setup. Profiles and key mappings are per specialization."""
from functools import partial
import os
from pathlib import Path
from tkinter import ttk

from single_target_window import SingleTargetWindow
from .frame import observe
from .priority import NAMES, decide
from .profile import SPECS, parse

# Method 12.1.7, single-target builds, 2026-12-10.
# https://www.method.gg/guides/destruction-warlock/talents
# https://www.method.gg/guides/affliction-warlock/talents
RAID_BUILDS = {
    "destruction": ("地狱召唤者", "CsQAAAAAAAAAAAAAAAAAAAAAAwMmZmpZbMMzMmtZxMzMLGjFzAAgZmxMzsZBGYWMaMDgZL2YAAgxAjNAgZGYmxMDAAAzMzAAwYYA"),
    "affliction": ("灵魂收割者", "CkQAAAAAAAAAAAAAAAAAAAAAAwMzMzoZjhZmZmlBAAYmZZ2mZmFzAAjttBGwAmhlADbDAAAzAAAYmZMjZGDDzYmZGDmZmBAYGYA"),
}

SHARED_KEYS = {
    "destruction": {"wither": "immolate", "ruination": "chaos_bolt", "infernal_bolt": "incinerate"},
    "affliction": {"wither": "corruption", "drain_soul": "shadow_bolt", "malefic_grasp": "shadow_bolt"},
}


class Window(SingleTargetWindow):
    decide = staticmethod(decide)
    key_hint = "同一行的替换技能共用按键。只填写你实际使用的技能即可。"

    def __init__(self, main, spec, switch):
        self.spec = spec
        self.label = SPECS[spec][1]
        self.title = self.label + "术士"
        self.switch = switch
        self.other = "destruction" if spec == "affliction" else "affliction"
        self.config = Path(os.environ["LOCALAPPDATA"]) / "RyoGeese" / spec / "setup.json"
        self.template_id = "warlock." + spec + ".single"
        self.parse = partial(parse, spec=spec)
        self.observe = partial(observe, spec=spec)
        self.names = NAMES[spec]
        self.shared_keys = SHARED_KEYS[spec]
        self.key_labels = {}
        for spell, base in self.shared_keys.items():
            label = self.key_labels.get(base, self.names[base])
            self.key_labels[base] = label + " / " + self.names[spell]
        self.start_help = f"待实测。请显示{self.label} Dash 面板，并保持目标可见。"
        self.footer = ("暂缓爆发会保留召唤地狱火和怨毒。" if spec == "destruction" else
                       "暂缓爆发会保留召唤黑眼、幽冥收割和怨毒。")
        super().__init__(main)

    def add_switch(self, header):
        self.switch_button = ttk.Button(header, text=f"切到{SPECS[self.other][1]}术", command=self.switch_spec)
        self.switch_button.grid(row=0, column=2, padx=(6, 0))

    def switch_spec(self):
        if self.session is not None or self.overlay is not None:
            return
        self.stop()
        self.root.destroy()
        self.switch(self.other)

    @staticmethod
    def profile_label(p):
        return f"{p.name} · {p.hero_label}\n{p.season_set.label}"

    def copy_build(self):
        label, code = RAID_BUILDS[self.spec]
        self.copy(code, f"已复制{self.label}术士 · {label}单体天赋。游戏里导入后，请重新导出 /simc。")
