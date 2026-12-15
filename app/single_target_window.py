"""RyoGeese single-target setup, live recommendations and optional spec controls."""
from dataclasses import replace
import json
import os
from pathlib import Path
from queue import Empty
import tempfile
import tkinter as tk
from tkinter import ttk

from havoc.session import Session
from log_files import default_logs, local_time
from main_window import BG, MUTED, setup_cards
from package_paths import ROOT
from pipeline_types import View
from recommendation_window import RecommendationWindow
from setup_dialogs import KeyMappingDialog, SimcDialog
from havoc.frame import FrameOrder
from trinket_hint import trinket_ready, MAX_AGE_MS, frame_age_ms
from time import monotonic


def save(config, export, keys):
    config.parent.mkdir(parents=True, exist_ok=True)
    temp = tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=config.parent, delete=False)
    try:
        with temp:
            json.dump({"simc": export, "keys": keys}, temp, ensure_ascii=False)
        os.replace(temp.name, config)
    finally:
        Path(temp.name).unlink(missing_ok=True)


class SingleTargetWindow:
    """Each spec supplies its own parser, decision function, visible layout and key aliases."""

    start_opens_import = False
    manual_keys = {}
    key_hint = ""
    empty_keys = "可留空。未填写时显示技能名。"

    def __init__(self, main):
        self.trinket_until = 0.
        self.control = None
        self.control_status = ""
        self.main = main
        self.root = tk.Toplevel(main)
        self.root.title(f"RyoGeese · {self.title} · 单体测试")
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.build = json.loads((ROOT / "runtime_metadata.json").read_bytes())["version"]
        self.simc_dialog = self.keys_dialog = self.overlay = None
        self.session = self.timer = self.profile = None
        self.hold = False
        self.export, self.keys = "", {}
        try:
            data = json.loads(self.config.read_bytes())
            if isinstance(data.get("keys"), dict):
                self.keys = {k: v for k, v in data["keys"].items()
                             if (k in self.names or k in self.manual_keys) and k not in self.shared_keys and isinstance(v, str) and len(v) <= 16}
            if isinstance(data.get("simc"), str) and data["simc"]:
                self.export = data["simc"]
                self.profile = self.parse(self.export)
        except (OSError, ValueError, AttributeError, IndexError, KeyError, TypeError):
            pass
        self.setup()
        main.withdraw()

    def setup(self):
        self.root.geometry("980x660")
        self.root.minsize(890, 620)
        self.root.configure(bg=BG)
        outer = ttk.Frame(self.root, style="Page.TFrame", padding=20)
        outer.pack(fill="both", expand=True)
        outer.columnconfigure(0, weight=1)
        outer.rowconfigure(1, weight=1)
        header = ttk.Frame(outer, style="Page.TFrame")
        header.grid(row=0, column=0, sticky="ew", pady=(0, 16))
        header.columnconfigure(1, weight=1)
        ttk.Label(header, text="RyoGeese", style="Page.TLabel",
                  font=("Segoe UI", 25, "bold")).grid(row=0, column=0)
        ttk.Label(header, text=f"{self.label} · 单目标", style="Page.TLabel", foreground=MUTED
                  ).grid(row=0, column=1, padx=12, sticky="w")
        self.add_switch(header)
        ttk.Button(header, text="返回职业选择", command=self.close).grid(row=0, column=3, padx=8)
        ttk.Button(header, text="打开日志", command=self.logs).grid(row=0, column=4)

        _, (profile, keys, start) = setup_cards(outer, ("1  导入 SIMC", "2  技能按键", "3  开始"))
        self.import_status = tk.StringVar(self.root)
        ttk.Label(profile, textvariable=self.import_status, wraplength=490,
                  foreground=MUTED).grid(row=0, column=0, sticky="w")
        ttk.Button(profile, text="复制推荐天赋", command=self.copy_build
                   ).grid(row=0, column=1, padx=(4, 8))
        ttk.Button(profile, text="导入 SIMC", command=self.open_simc).grid(row=0, column=2)
        self.key_status = tk.StringVar(self.root)
        ttk.Label(keys, textvariable=self.key_status, foreground=MUTED).grid(row=0, column=0, sticky="w")
        self.add_key_tools(keys)
        ttk.Button(keys, text="设置技能按键", command=self.open_keys).grid(row=0, column=2)
        ttk.Label(start, text=self.start_help, foreground=MUTED,
                  wraplength=490).grid(row=0, column=0, sticky="w")
        self.add_start_tools(start)
        self.start_button = ttk.Button(start, text="定位并开始推荐", style="Primary.TButton",
                                       command=self.start)
        self.start_button.grid(row=0, column=2, sticky="e")
        self.status = tk.StringVar(self.root)
        ttk.Label(outer, textvariable=self.status, style="Page.TLabel",
                  foreground=MUTED, wraplength=820).grid(row=2, column=0, sticky="ew")
        self.refresh_setup()

    def refresh_setup(self):
        p = self.profile
        self.start_button.state(["!disabled" if p or self.start_opens_import else "disabled"])
        if p:
            self.import_status.set(self.profile_label(p))
        else:
            msg = (f"请在{self.label}专精下输入 /simc，粘贴完整导出。" if not self.export else
                   "上次的角色资料无法识别，请重新导入完整的 /simc。")
            self.import_status.set(msg)
        count = sum(bool(self.keys.get(k)) for k in self.names if k not in self.shared_keys)
        self.key_status.set(f"已填写 {count} 项，未填写时显示技能名。" if count else self.empty_keys)
        self.status.set(self.footer)

    def add_start_tools(self, start):
        pass

    def create_control(self):
        return None

    def add_switch(self, header):
        pass

    def add_key_tools(self, keys):
        pass

    def copy(self, text, message):
        try:
            self.root.clipboard_clear()
            self.root.clipboard_append(text)
        except tk.TclError:
            self.status.set("剪贴板正忙，请再点一次。")
            return
        self.status.set(message)

    def get_text(self):
        return self.export

    def open_simc(self):
        if self.simc_dialog is None:
            self.simc_dialog = SimcDialog(self, lambda: self.export or None)
        else:
            self.simc_dialog.window.lift()

    def import_simc(self, text):
        profile = self.parse(text)
        save(self.config, text, self.keys)
        self.export, self.profile = text, profile
        self.refresh_setup()
        return True

    def open_keys(self):
        if self.keys_dialog is None:
            labels = {k: name for k, name in self.names.items() if k not in self.shared_keys}
            labels.update(self.key_labels)
            labels.update(self.manual_keys)
            self.keys_dialog = KeyMappingDialog(self, labels, self.keys, self.save_key_mapping,
                hint=self.key_hint)
        else:
            self.keys_dialog.window.lift()

    def save_key_mapping(self, values):
        keys = {k: v.strip()[:16] for k, v in values.items() if (k in self.names or k in self.manual_keys) and k not in self.shared_keys}
        save(self.config, self.export, keys)
        self.keys = keys
        self.refresh_setup()

    def logs(self):
        path = default_logs().directory
        path.mkdir(parents=True, exist_ok=True)
        os.startfile(path)

    def log(self, event, **fields):
        default_logs().write("推荐", dict(time=local_time(), spec=self.spec, event=event,
                                          session=self.order.session, **fields))

    def start(self):
        if self.session is not None:
            return
        if self.profile is None:
            if self.start_opens_import:
                self.open_simc()
            return
        self.order = FrameOrder()
        self.hold = False
        self.last_reason = ""
        try:
            self.control = self.create_control()
            self.control_status = "○" if self.control else ""
            self.session = Session(spec=self.spec)
        except (OSError, ValueError, RuntimeError) as exc:
            self.stop()
            self.status.set(str(exc))
            return
        self.log("session_start", build=self.build, hero=self.profile.hero, yoloUnlocked=bool(self.control),
                 setPieces=self.profile.set_pieces, setEffects=self.profile.season_set.effects,
                 talents=sorted(self.profile.talents))
        self.root.withdraw()
        child = tk.Toplevel(self.root)
        self.display(status=f"正在定位{self.label}面板…")
        try:
            self.overlay = RecommendationWindow(child, self, None, on_close=self.end, on_locate=self.relocate,
                specialization_name=self.label, template_id=self.template_id, mini_name_if_unbound=True)
            if self.control:
                self.control.start()
        except Exception:
            child.destroy()
            self.stop()
            self.root.deiconify()
            raise
        self.poll()

    @property
    def mode(self):
        return "hold" if self.hold else "auto"

    def view(self):
        return self.current

    def request_mode(self, mode):
        if self.session is not None:
            if self.control:
                self.control.invalidate("爆发设置已改")
            self.hold = mode == "hold"
            self.display(status="等待新画面…")

    def relocate(self):
        if self.session is None:
            return
        if self.control:
            self.control.invalidate("重新定位")
        self.display(status="正在重新定位…")
        try:
            self.session.send("relocate", revision=self.order.relocate())
        except (ValueError, OSError):
            self.display(status="读取已结束")

    def sync_control(self):
        status, _, events = self.control.report()
        for event in events:
            self.log(**event)
        if status != self.control_status:
            self.control_status = status
            self.render()

    def display(self, skill="", status="", hint="", trinket=False):
        key = self.keys.get(self.shared_keys.get(skill, skill), "")
        self.base_view = View(skill or None, self.names.get(skill, status), key, "",
                              self.mode, self.mode, False, False, details_json="{}", auxiliary_hint=hint,
                              trinket13_ready=bool(skill and not self.hold and trinket is True))
        self.render()

    def render(self):
        self.current = self.base_view
        if self.control_status:
            text = " · ".join(filter(None, (self.control_status, self.base_view.auxiliary_hint)))
            self.current = replace(self.base_view, auxiliary_hint=text)
        if self.overlay:
            self.overlay.render(self.current)

    def accept_frame(self, packet):
        if not self.order.accept(packet):
            if self.control:
                self.control.discard_pending()
            if self.base_view.trinket13_ready:
                self.base_view = replace(self.base_view, trinket13_ready=False)
                self.render()
            return
        if packet["kind"] == "clear":
            reason = packet.get("reason", "")
            if self.control:
                self.control.invalidate("等待定位", disarm=reason != "NO_NEW_FRAME")
            self.display(status=f"寻找{self.label}面板…" if "LOCAT" in reason else "等待新画面…")
            self.log("clear", seq=self.order.seq, reason=reason)
            return
        try:
            facts, buttons = self.observe(packet)
            answer = self.decide(self.profile, facts, buttons, hold=self.hold)
        except (ValueError, TypeError, KeyError, IndexError) as exc:
            if self.control:
                self.control.invalidate("画面未读清")
            faults = packet.get("faults") or []
            reason = (f"请显示{self.label}面板" if self.spec.upper() + "_PANEL_IDENTITY_UNCONFIRMED" in faults
                      else "画面未读清")
            self.display(status=reason)
            self.log("unreadable", seq=self.order.seq, faults=faults, reason=str(exc))
            return
        show = trinket_ready(packet, answer.skill, hold=self.hold, facts=facts)
        if show:
            age = frame_age_ms(packet)
            show = age is not None
            if show:
                self.trinket_until = monotonic() + (MAX_AGE_MS - age) / 1000
        self.display(answer.skill, answer.wait_status or "等待技能", answer.hint, show)
        if self.control:
            if self.session.events.empty():
                self.control.offer_packet(packet, answer.skill, facts, buttons)
            else:
                self.control.discard_pending()
        self.log("frame", seq=self.order.seq, revision=self.order.revision, stamp=self.order.stamp,
                 hero=self.profile.hero, hold=self.hold, skill=answer.skill, rule=answer.rule,
                 displayText=self.current.skill_name, displayHint=answer.hint, trinket13=self.current.trinket13_ready, state=facts, ready=buttons,
                 unknownCells={row["name"]: [row.get("raw_text"), row.get("confidence"), row.get("reason")]
                               for row in packet["facts"] if row.get("status")=="unknown"},
                 nativeFrameTicks=packet.get("nativeFrameTicks"), readMs=packet.get("readMs"),
                 receivedAgeMs=packet.get("receivedAgeMs"), overruns=packet.get("overrunRounds"),
                 **({"furyRetry": packet["retries"]} if self.spec == "vengeance" and packet.get("retries") else {}))

    def poll(self):
        self.timer = None
        for _ in range(32):
            try:
                packet = self.session.events.get_nowait()
            except Empty:
                break
            kind = packet.get("kind")
            if self.control and kind == "initializing" and packet.get("phase") == "GAME_WINDOW_SELECTED":
                self.control.select_target(packet.get("window"), packet.get("gamePid"))
            if kind in ("error", "stopped", "eof"):
                if self.control:
                    self.control.invalidate("读取已结束")
                self.last_reason = packet.get("reason") or self.last_reason
                self.display(status="读取已结束")
                self.status.set("读取已结束。"+self.last_reason)
                self.log(kind, reason=self.last_reason)
                if kind == "eof":
                    self.stop()
                    return
            elif kind in ("facts", "clear"):
                self.accept_frame(packet)
        if self.base_view.trinket13_ready and monotonic() >= self.trinket_until:
            self.base_view = replace(self.base_view, trinket13_ready=False)
            self.render()
        if self.control:
            self.sync_control()
        self.timer = self.root.after(60, self.poll)

    def stop(self):
        if self.control:
            self.control.close()
            self.sync_control()
            self.control = None
            self.control_status = ""
        if self.timer is not None:
            self.root.after_cancel(self.timer)
            self.timer = None
        if self.session is not None:
            self.session.close()
            self.session = None

    def end(self):
        self.stop()
        if self.overlay:
            self.overlay.root.destroy()
            self.overlay = None
        self.root.deiconify()
        if not self.last_reason:
            self.status.set("推荐已结束，可以重新定位。")

    def close(self):
        self.stop()
        self.root.destroy()
        self.main.deiconify()
