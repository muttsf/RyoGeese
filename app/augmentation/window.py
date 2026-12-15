"""Shared Evoker setup, manual overlay, supervised read-only session and local review."""
from dataclasses import replace
from hashlib import sha256
import json
import os
from pathlib import Path
from queue import Empty, Queue
import re
import subprocess
import tempfile
import threading
import time

import tkinter as tk
from tkinter import ttk

from havoc.session import Session
from log_files import default_logs, local_time
from main_window import BG, MUTED, setup_cards
from package_paths import ROOT
from pipeline_types import View
from trinket_hint import trinket_ready
from recommendation_window import RecommendationWindow
from setup_dialogs import KeyMappingDialog, SimcDialog
from .monitor import MonitorWindow, STALE_HINT, STALE_MS, snapshot
from .plan import Plan
from .frame import FrameOrder, PullTransitions, layout, observe
from .review import Review, comparison, WINDOW

SPECS = {"augmentation": "增辉", "devastation": "湮灭"}
HERO = {"scalecommander": "鳞长", "chronowarden": "时空守卫", "flameshaper": "塑焰者"}
CONFIG = Path(os.environ["LOCALAPPDATA"]) / "RyoGeese"
EMPOWER = {"fire_breath", "upheaval", "eternity_surge"}


# Replacements are still distinct actions in the reader, recommendations and logs.
REPLACEMENT_KEYS = {"unbound_flame": "dragonrage", "azure_sweep": "azure_strike"}


def button_keys(names, values):
    keys = {k: v.strip()[:16] for k, v in values.items()
            if k in names and k not in REPLACEMENT_KEYS and isinstance(v, str)}
    # Older profiles could set only the replacement. Prefer the base if both were set.
    for replacement, base in REPLACEMENT_KEYS.items():
        previous = values.get(replacement)
        if base in names and not keys.get(base) and isinstance(previous, str) and previous.strip():
            keys[base] = previous.strip()[:16]
    return keys


def modules(spec):
    if spec == "augmentation":
        from . import profile, priority
    elif spec == "devastation":
        from flameshaper import profile, priority
    else:
        raise ValueError("请导入增辉或湮灭的角色")
    if set(layout(spec)[2]) != set(priority.NAMES):
        raise ValueError("插件与推荐技能列表不相符")
    return profile, priority


def save(spec, text, keys):
    parent = CONFIG / spec
    parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf8", dir=parent, delete=False) as f:
        tmp = Path(f.name)
        json.dump({"simc": text, "keys": keys}, f, ensure_ascii=False)
    try:
        os.replace(tmp, parent / "setup.json")
    finally:
        tmp.unlink(missing_ok=True)


def benchmark(text, spec, version, results):
    """Only this private build can point to a hash-pinned, local SimC binary."""
    try:
        from .solo import simulate_text
        pin = json.loads((CONFIG / "benchmark.local.json").read_bytes())
        exe = Path(pin["path"])
        if not exe.is_absolute() or sha256(exe.read_bytes()).hexdigest() != pin["sha256"]:
            raise ValueError("本机模拟器版本已改变")
        data = simulate_text(text, exe, iterations=600, spec=spec)
        results.put((version, data, ""))
    except (OSError, ValueError, TypeError, ImportError, KeyError, subprocess.SubprocessError) as exc:
        error = str(exc).splitlines()[0][:74] if isinstance(exc, ValueError) and str(exc) else "未取得本机模拟结果"
        results.put((version, None, error))


class Window:
    def __init__(self, main, spec="augmentation"):
        self.main = main
        self.root = tk.Toplevel(main)
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.root.geometry("960x700")
        self.root.minsize(840, 660)
        self.root.configure(bg=BG)
        self.build = json.loads((ROOT / "runtime_metadata.json").read_bytes())["version"]
        self.root.title("RyoGeese · 唤魔师 " + self.build.rsplit("-", 1)[-1])
        self.session = self.overlay = self.timer = self.simc_dialog = self.keys_dialog = None
        self.version = 0
        self.results = Queue()
        self.job_timer = None
        self.hold = False
        self.practice = tk.BooleanVar(self.root, value=False)
        self.setup()
        self.select(spec)
        self.main.withdraw()

    def setup(self):
        outer = ttk.Frame(self.root, style="Page.TFrame", padding=20)
        outer.pack(fill="both", expand=True)
        outer.columnconfigure(0, weight=1)
        outer.rowconfigure(1, weight=1)
        header = ttk.Frame(outer, style="Page.TFrame")
        header.grid(row=0, column=0, sticky="ew", pady=(0, 18))
        header.columnconfigure(2, weight=1)
        ttk.Label(header, text="RyoGeese", style="Page.TLabel", font=("Segoe UI",25,"bold")).grid(row=0,column=0)
        self.picker = ttk.Combobox(header, values=tuple(SPECS.values()), state="readonly", width=9)
        self.picker.grid(row=0, column=1, padx=12)
        self.picker.bind("<<ComboboxSelected>>", lambda _: self.select(tuple(SPECS)[self.picker.current()]))
        self.heading = tk.StringVar(self.root)
        scope = ttk.Frame(header, style="Page.TFrame")
        scope.grid(row=0,column=2,sticky="w")
        ttk.Label(scope, textvariable=self.heading, style="Page.TLabel", foreground=MUTED).grid(row=0,column=0,sticky="w")
        self.practice_box = ttk.Checkbutton(scope, text="单人练习", variable=self.practice,
                                            command=lambda:self.select("augmentation",monitor=False))
        ttk.Button(header, text="返回职业选择", command=self.close).grid(row=0, column=3, padx=(0,8))
        ttk.Button(header, text="打开日志", command=self.logs).grid(row=0, column=4)
        _, (profile, keys, start) = setup_cards(outer, ("1  导入 SIMC", "2  技能按键", "3  开始"))
        self.cards = profile.master.master
        panel = self.monitor_panel = ttk.Frame(outer, padding=24)
        panel.columnconfigure(0, weight=1)
        ttk.Label(panel,text="增辉 · 实战提醒",font=("Microsoft YaHei UI",19,"bold")).grid(row=0,column=0,sticky="w")
        self.character_text = tk.StringVar(self.root)
        ttk.Label(panel,textvariable=self.character_text,wraplength=680,font=("Microsoft YaHei UI",13,"bold")).grid(
            row=1,column=0,sticky="w",pady=(24,6))
        self.rule_text = tk.StringVar(self.root)
        ttk.Label(panel,textvariable=self.rule_text,wraplength=680,foreground=MUTED).grid(row=2,column=0,sticky="w")
        actions = ttk.Frame(panel)
        actions.grid(row=3,column=0,sticky="w",pady=(22,12))
        self.monitor_start = ttk.Button(actions,text="开始提醒",style="Primary.TButton",command=self.start)
        self.monitor_start.grid(row=0,column=0,padx=(0,12))
        self.monitor_import = ttk.Button(actions,command=self.open_simc)
        self.monitor_import.grid(row=0,column=1)
        self.monitor_tip = ttk.Label(panel,text="紫字预告黑檀，别停手等。亮框后，手里的读完就接。黄字抢 1 档有风险。\n保持 Dash 面板可见。换天赋后，重新导入一次 SIMC。",foreground=MUTED,wraplength=680)
        self.monitor_tip.grid(row=4,column=0,sticky="w")
        self.switch = ttk.Button(outer,command=lambda:self.select("augmentation",monitor=not self.monitoring))
        self.import_status = tk.StringVar(self.root)
        self.key_status = tk.StringVar(self.root)
        self.guide = tk.StringVar(self.root)
        for row, var, label, command in ((profile,self.import_status,"导入 SIMC",self.open_simc),
                                         (keys,self.key_status,"设置技能按键",self.open_keys)):
            ttk.Label(row,textvariable=var,foreground=MUTED,wraplength=540).grid(row=0,column=0,sticky="w")
            ttk.Button(row,text=label,command=command).grid(row=0,column=1,sticky="e")
        ttk.Label(start,textvariable=self.guide,foreground=MUTED,wraplength=520).grid(row=0,column=0,sticky="w")
        self.start_button = ttk.Button(start,text="定位并开始推荐",style="Primary.TButton",command=self.start)
        self.start_button.grid(row=0,column=1,sticky="e")
        self.status = tk.StringVar(self.root)
        ttk.Label(outer,textvariable=self.status,style="Page.TLabel",foreground=MUTED,wraplength=790).grid(row=2,column=0,sticky="ew")

    def refresh_monitor(self):
        if self.profile is None:
            self.character_text.set("请重新导入 SIMC" if self.status.get() else "首次使用，导入一次 SIMC")
            self.rule_text.set("在游戏里输入 /simc，复制完整内容。导入后会自动识别天赋。")
            self.status.set("")
            self.monitor_start.grid_remove()
            self.monitor_tip.grid_remove()
            self.monitor_import.configure(text="导入 SIMC",style="Primary.TButton")
            return
        self.plan = Plan.from_profile(self.profile)
        details = [self.profile.name[:16], HERO[self.plan.hero]]
        if self.plan.skip:
            details.append("时间跳跃")
        elif "interwoven_threads" in self.plan.talents:
            details.append("丝缕交织")
        self.character_text.set("已识别   " + " · ".join(details))
        self.rule_text.set("黑檀好了就开。" if self.plan.double else "黑檀剩约 4 至 5 秒再补，断了立即开。")
        self.monitor_start.grid()
        self.monitor_tip.grid()
        self.monitor_import.configure(text="更新 SIMC",style="TButton")

    def select(self, spec, text=None, parsed=None, *, monitor=True):
        self.spec = spec
        self.monitoring = spec == "augmentation" and monitor
        self.group_rotation = spec == "augmentation" and not self.monitoring and not self.practice.get()
        self.heading.set("策略提醒" if self.monitoring else ("实战单体" if self.group_rotation else
                         "单体练习" if spec=="augmentation" else "技能推荐"))
        if spec == "augmentation" and not self.monitoring:
            self.practice_box.grid(row=0,column=1,padx=(8,0))
        else:
            self.practice_box.grid_remove()
        if spec == "augmentation":
            self.switch.configure(text="切换到技能推荐" if self.monitoring else "切换到策略提醒")
            self.switch.grid(row=3,column=0,sticky="e",pady=(8,0))
        else:
            self.switch.grid_remove()
        if self.monitoring:
            self.cards.grid_remove()
            self.monitor_panel.grid(row=1,column=0,sticky="nsew",pady=(0,12))
        else:
            self.monitor_panel.grid_remove()
            self.cards.grid()
        self.picker.set(SPECS[spec])
        self.parser, self.engine = modules(spec)
        self.names = self.engine.NAMES
        self.keys, self.export, self.profile, self.plan = {}, "", None, None
        self.status.set("")
        self.guide.set("按导入天赋练实战单体。先知给输出队友，按团队安排暂缓爆发。" if self.group_rotation
                       else "先知给自己。5 分钟单人模拟用默认蓄力档位，仅供练习参考。" if spec=="augmentation"
                       else "看到「下一招」先准备，手里这招打完再接。保持 Dash 可见。")
        if self.job_timer is not None:
            self.root.after_cancel(self.job_timer)
            self.job_timer = None
        self.version += 1
        self.baseline = self.review = None
        self.bench_message = ""
        try:
            cfg = json.loads((CONFIG / spec / "setup.json").read_bytes())
            keys = cfg.get("keys")
            if isinstance(keys,dict):
                self.keys = button_keys(self.names, keys)
            if text is None and isinstance(cfg.get("simc"),str):
                self.export = cfg["simc"]
                self.profile = self.parser.parse(self.export) if self.export else None
        except FileNotFoundError:
            pass
        except (OSError, ValueError, KeyError, AttributeError, TypeError, IndexError):
            self.status.set("请重新导入该专精的 /simc 导出。")
        if text is not None:
            try:
                save(spec, text, self.keys)
            except OSError:
                self.select(spec, monitor=monitor)
                raise
            self.profile, self.export = parsed, text
            self.status.set("")
        if spec == "augmentation":
            self.names = self.engine.display_names(self.profile)
        if self.monitoring:
            self.refresh_monitor()
            return
        if self.profile and not self.group_rotation:
            if self.profile.season_set.active(2) is not False:
                self.bench_message = "当前只比较无套装加成的角色，请核对装备栏。"
            elif (CONFIG / "benchmark.local.json").is_file():
                self.bench_message = "正在计算个人基准…"
                threading.Thread(target=benchmark, args=(self.export,spec,self.version,self.results),
                                 daemon=True, name="Evoker solo baseline").start()
                if self.job_timer is None:
                    self.job_timer = self.root.after(120,self.collect)
        self.refresh()

    def refresh(self):
        p = self.profile
        msg = "请粘贴游戏里的 /simc 完整导出，可自动识别增辉或湮灭。"
        if p:
            msg = f"{p.name} · {SPECS[self.spec]} · {HERO[p.hero]} · {p.season_set.label}"
            if self.bench_message:
                msg += "\n" + self.bench_message
        self.import_status.set(msg)
        self.start_button.state(["!disabled" if p else "disabled"])
        count = sum(bool(v) for v in self.keys.values())
        self.key_status.set(f"已填写 {count} 项 · 只显示按键，可留空" if count else "可留空，直接显示技能名。")

    def collect(self):
        self.job_timer = None
        while True:
            try:
                version, data, err = self.results.get_nowait()
            except Empty:
                self.job_timer = self.root.after(150,self.collect)
                return
            if version == self.version:
                break
            if not self.profile or not self.bench_message.startswith("正在"):
                return
        self.baseline = data
        if data:
            if self.spec == "augmentation":
                self.bench_message = f"个人模拟 · 黑檀 {data['ebon_might_self_uptime_pct']:.1f}% · 火焰吐息 {data['casts_mean']['fire_breath']:.1f} 次"
            else:
                self.bench_message = f"个人模拟 · {data['dps_mean']:,.0f} DPS · 火焰吐息 {data['casts_mean']['fire_breath']:.1f} 次"
        else:
            self.bench_message = "暂缺模拟基准 · " + err
        self.refresh()
        if self.session:
            self.log("baseline",baseline=data,error=err)
        elif self.review and self.review.started is not None:
            self.status.set(comparison(self.review.summary(),data,self.names))

    def logs(self):
        folder = default_logs().directory
        folder.mkdir(parents=True,exist_ok=True)
        os.startfile(folder)

    def get_text(self):
        return self.export

    def open_simc(self):
        if self.simc_dialog is None:
            self.simc_dialog = SimcDialog(self,lambda: self.export or None)
            if self.monitoring and self.export:
                self.simc_dialog.text.tag_add("sel","1.0","end-1c")
        else:
            self.simc_dialog.window.lift()

    def import_simc(self, text):
        match = re.search(r"(?m)^\s*spec\s*=\s*(augmentation|devastation)\s*$",text)
        if not match:
            raise ValueError("需要增辉或湮灭的 /simc 完整导出。")
        spec = match[1]
        profile = modules(spec)[0].parse(text)
        self.select(spec,text,profile,monitor=self.monitoring)
        return True

    def open_keys(self):
        if self.keys_dialog is None:
            labels = {k: v for k, v in self.names.items() if k not in REPLACEMENT_KEYS}
            hint = "释缚烈焰用狂龙之怒键，碧蓝横扫用碧蓝打击键。" if self.spec == "devastation" else ""
            self.keys_dialog = KeyMappingDialog(self, labels, self.keys, self.save_key_mapping, hint=hint)
        else:
            self.keys_dialog.window.lift()

    def save_key_mapping(self, values):
        keys = button_keys(self.names, values)
        if self.spec == "augmentation":
            if not self.profile:
                raise ValueError("请先导入增辉 SIMC。")
            saved = json.loads((CONFIG / self.spec / "setup.json").read_bytes())
            if not isinstance(saved,dict) or saved.get("simc") != self.export:
                raise ValueError("角色导出已更新，请重新打开增辉后设置按键。")
        save(self.spec,self.export,keys)
        self.keys = keys
        self.refresh()

    def log(self, event, **values):
        hero = self.profile.hero if self.profile else None
        default_logs().write("推荐",dict(time=local_time(),spec=self.spec,
            hero=hero,mode="strategy" if self.monitoring else "rotation",
            event=event,session=self.order.session,seq=self.order.seq,revision=self.order.revision,**values))

    def start(self):
        if self.session or self.profile is None or (self.monitoring and self.plan is None):
            return
        try:
            self.session = Session(spec=self.spec)
        except (OSError,ValueError,RuntimeError) as exc:
            self.status.set(str(exc))
            return
        self.hold = False
        self.last_reason = ""
        self.order = FrameOrder()
        self.last_rotation = None
        self.review = Review(self.spec)
        self.reset_transitions()
        self.empower_hint = None
        if self.monitoring:
            self.log("session_start",build=self.build,planSource="export",
                     exportHash=sha256(self.export.encode("utf8")).hexdigest(),
                     doubletime=self.plan.double,activeSkip=self.plan.skip,flight=self.plan.flight,
                     talents=sorted(self.plan.talents),fourPiece=self.plan.four_piece)
        else:
            self.log("session_start",build=self.build,setPieces=self.profile.set_pieces,baseline=self.baseline,
                     group=self.group_rotation,exportHash=sha256(self.export.encode("utf8")).hexdigest(),
                     talents=sorted(self.profile.talents))
        self.root.withdraw()
        child = tk.Toplevel(self.root)
        self.display(None,"正在定位"+SPECS[self.spec]+"面板…")
        try:
            if self.monitoring:
                self.overlay = MonitorWindow(child, self.end, self.relocate, CONFIG / "augmentation_monitor.json",self.plan)
            else:
                self.overlay = RecommendationWindow(child,self,None,on_close=self.end,on_locate=self.relocate,
                    size_file=CONFIG / "evoker_overlay.json",
                    specialization_name=SPECS[self.spec],template_id="evoker."+self.spec+".single",mini_name_if_unbound=True)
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

    def reset_transitions(self):
        self.pull = PullTransitions() if self.spec == "augmentation" else self.engine.PreviewTransitions()

    def request_mode(self,mode):
        if not self.session:
            return
        self.hold = mode == "hold"
        if self.spec == "devastation":
            self.reset_transitions()
        self.empower_hint = None
        self.display(None,"等待新画面…")

    def relocate(self):
        if not self.session:
            return
        self.review.gap()
        self.reset_transitions()
        self.empower_hint = None
        self.display(None,"重新定位中…")
        try:
            self.session.send("relocate",revision=self.order.relocate())
        except (ValueError,OSError):
            self.display(None,"读取已结束")

    def display(self, skill, reason, extra="", *, caption=None, trinket=False):
        if self.monitoring:
            if self.overlay:
                self.overlay.show(message=reason)
            return
        key = self.keys.get(REPLACEMENT_KEYS.get(skill, skill), "")
        title = self.names.get(skill,reason)
        if caption is not None and not skill:
            title = ""
        self.current = View(skill,title,key,reason,
                            self.mode,self.mode,False,False,details_json="{}",
                            auxiliary_hint=(reason if skill else "") if caption is None else caption,
                            movement_hint=extra, trinket13_ready=bool(skill and trinket and not self.hold))
        if self.overlay:
            self.overlay.render(self.current)

    def clear_trinket(self):
        if not self.monitoring and getattr(self, "current", None) and self.current.trinket13_ready:
            self.current = replace(self.current, trinket13_ready=False)
            if self.overlay:
                self.overlay.render(self.current)

    def expire_rotation(self):
        self.last_rotation = None
        self.review.gap()
        self.reset_transitions()
        self.empower_hint = None
        self.display(None,"等待新画面…")
        self.log("rotation_stale")

    def present(self, packet):
        facts, buttons = observe(packet,self.spec)
        stamp = packet.get("nativeFrameTicks")
        if type(stamp) is not int or stamp <= 0:
            raise ValueError("采样时间未读清")
        age = packet.get("receivedAgeMs")
        if packet.get("receivedTicks") and packet.get("qpcFrequency"):
            from visual_backend import qpc_ns
            age = max(age or 0, (qpc_ns() / 1e9 - packet["receivedTicks"] / packet["qpcFrequency"]) * 1000)
        if not self.monitoring:
            if (age or 0) >= STALE_MS:
                self.expire_rotation()
                return
            self.last_rotation = time.monotonic() - max(0,age or 0) / 1000
        if self.monitoring:
            sample = snapshot(facts, buttons, solo=self.overlay.solo, plan=self.plan,
                              hold=self.overlay.hold, age_ms=age)
            self.overlay.show(sample, age_ms=age)
            self.log("strategy",nativeFrameTicks=stamp,
                     displayHint=STALE_HINT if self.overlay.delayed else sample.message,
                     context=facts.get("player.input_context"), delayed=self.overlay.delayed,
                     attackable=facts.get("target.attackable"),prescienceReady=buttons.get("prescience"),
                     eruptionReady=buttons.get("eruption"),fate=facts.get("buff.magnified_fate.remains"),
                     essence=facts.get("essence"),gcdLeftSec=facts.get("gcd.remains"),
                     eruptionCastSec=facts.get("eruption.cast_ms"),ebonCastSec=facts.get("ebon_might.cast_ms"),
                     castKind=facts.get("player.cast_kind"),castLeftSec=facts.get("player.cast_left"),
                     casting=facts.get("player.casting"),empowering=facts.get("player.empowering"),
                     channeling=facts.get("player.channeling"),
                     snapshot=vars(sample),ageMs=age,readMs=packet.get("readMs"))
            return
        now = stamp / 10_000_000
        decision_buttons = self.pull.prepare(now, facts, buttons)
        if decision_buttons is None:
            decision_buttons = buttons
        self.review.prepare(now,facts)
        options = {"group":True} if self.group_rotation else {}
        skill, reason = self.engine.decide(self.profile,facts,decision_buttons,hold=self.hold,**options)
        if self.spec == "augmentation":
            # Only remember the displayed rank as a reminder, never a previous recommendation.
            if facts.get("player.empowering") and self.empower_hint:
                started, previous = self.empower_hint
                if 0 < now-started <= 5:
                    reason = "刚才提示 · " + previous
                else:
                    self.empower_hint = None
            elif skill in EMPOWER and "蓄力" in reason:
                self.empower_hint = (now,reason.split(" · ")[-1])
            else:
                self.empower_hint = None
        finished = self.review.observe(now,facts,skill,self.hold)
        if finished and not self.group_rotation:
            self.log("five_minutes",summary=self.review.last,baseline=self.baseline)
        extra = ""
        caption = None
        details = {}
        if self.spec == "devastation":
            preview = bool(skill and self.engine.previewing(facts))
            caption = self.engine.caption(skill, reason, preview)
            details = dict(preview=preview, uiHint=caption, projected=decision_buttons is not buttons)
        elif self.group_rotation:
            extra = HERO[self.profile.hero] + " · 实战单体"
        elif self.review.started is not None and not self.review.ended:
            if self.review.elapsed >= WINDOW:
                extra = "已记录前 5 分钟" if not self.review.partial else "中途开始 · 仅记录"
            else:
                seconds = int(self.review.elapsed)
                remaining = facts.get(self.review.aura)
                aura = "黑檀"
                label = "?" if remaining is None else f"{remaining} 秒"
                extra = f"{seconds//60}:{seconds%60:02}  {aura} {label}"
        trinket = (not details.get("preview") and trinket_ready(
            packet, skill, hold=self.hold, facts=facts, age_ms=age))
        self.display(skill,reason,extra,caption=caption,trinket=trinket)
        self.log("frame",nativeFrameTicks=stamp,skill=skill,displayHint=reason,ready=buttons,state=facts,**details,
                 readMs=packet.get("readMs"),receivedAgeMs=packet.get("receivedAgeMs"),hold=self.hold,
                 unknownCells={r["name"]:[r.get("raw_text"),r.get("confidence")] for r in packet["facts"]
                               if r.get("status")!="known"})

    def poll(self):
        self.timer = None
        for _ in range(32):
            try:
                packet = self.session.events.get_nowait()
            except Empty:
                break
            kind = packet.get("kind")
            if kind in ("error","stopped","eof"):
                self.clear_trinket()
                self.last_reason = packet.get("reason") or self.last_reason
                if kind=="eof":
                    self.end()
                    self.status.set("读取已结束，请检查游戏窗口和 Dash。" + str(self.last_reason)[:120])
                    return
                continue
            if kind not in ("facts","clear"):
                continue
            if not self.order.accept(packet):
                self.clear_trinket()
                continue
            if kind == "clear":
                self.last_rotation = None
                self.review.gap()
                self.reset_transitions()
                self.empower_hint = None
                reason = packet.get("reason","")
                self.log("clear",reason=reason)
                self.display(None, "等待新画面…" if reason=="NO_NEW_FRAME" else "寻找"+SPECS[self.spec]+"面板…")
                continue
            try:
                self.present(packet)
            except (ValueError,TypeError,KeyError) as exc:
                self.last_rotation = None
                self.review.gap()
                self.reset_transitions()
                self.empower_hint = None
                self.display(None,"请检查"+SPECS[self.spec]+"面板")
                self.log("unreadable",reason=str(exc)[:120],faults=packet.get("faults"))
        if self.monitoring:
            was_delayed = self.overlay.delayed
            self.overlay.check_delay()
            if self.overlay.delayed and not was_delayed:
                self.log("strategy_stale",displayHint=STALE_HINT)
        elif (self.last_rotation is not None
              and (time.monotonic()-self.last_rotation)*1000 >= STALE_MS):
            self.expire_rotation()
        self.timer = self.root.after(60,self.poll)

    def stop(self):
        self.clear_trinket()
        if self.timer is not None:
            self.root.after_cancel(self.timer)
            self.timer = None
        if self.session:
            r = self.review
            record = None if self.group_rotation else r.summary() if r.started is not None else r.last
            self.log("session_end",summary=record,baseline=self.baseline)
            self.session.close()
            self.session = None
            if self.monitoring:
                self.status.set("策略提醒已停止。")
            elif self.group_rotation:
                self.status.set("实战单体推荐已停止，已记录提示与读屏状态。")
            else:
                self.status.set(comparison(record,self.baseline,self.names) if record else "未记录到战斗，请在脱战时开始。")

    def end(self):
        self.stop()
        if self.overlay:
            self.overlay.root.destroy()
            self.overlay = None
        self.root.deiconify()

    def close(self):
        self.stop()
        if self.job_timer is not None:
            self.root.after_cancel(self.job_timer)
        self.root.destroy()
        self.main.deiconify()
