"""Local Havoc setup and recommendation overlay."""
from dataclasses import replace
import json
import os
from pathlib import Path
from queue import Empty
import tempfile
import time
import tkinter as tk
from tkinter import ttk
from log_files import default_logs, local_time
from package_paths import ROOT
from .frame import FrameOrder, observe
from .priority import NAMES, decide, fragment_hint
from .profile import parse
from .session import Session
from .keyboard import bindings
from .yolo import Sample, Yolo
from pipeline_types import View
from trinket_hint import MAX_AGE_MS, frame_age_ms, trinket_ready
from recommendation_window import RecommendationWindow
from main_window import BG, MUTED, setup_cards
from setup_dialogs import SimcDialog, KeyMappingDialog

HERO = {"felscarred":"邪痕","aldrachi_reaver":"奥达奇收割者"}
SHARED_KEY = {"abyssal_gaze":"eye_beam","death_sweep":"blade_dance","annihilation":"chaos_strike",
              "consuming_fire":"immolation_aura"}
KEY_LABEL = {"eye_beam":"眼棱 / 深渊凝视","blade_dance":"刃舞 / 死亡横扫",
             "chaos_strike":"混乱打击 / 毁灭","immolation_aura":"献祭光环 / 吞噬之焰",
             "reavers_glaive":"投掷利刃 / 收割者战刃"}
CONFIG = Path(os.environ["LOCALAPPDATA"])/"RyoGeese/havoc/setup.json"

def save(data):
    CONFIG.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w",encoding="utf8",dir=CONFIG.parent,delete=False) as out:
        path=Path(out.name)
        try: json.dump(data,out,ensure_ascii=False)
        except BaseException:
            out.close(); path.unlink(missing_ok=True); raise
    try: os.replace(path,CONFIG)
    finally: path.unlink(missing_ok=True)

class Window:
    def __init__(self,main):
        self.main=main
        self.root=tk.Toplevel(main)
        self.build=json.loads((ROOT/"runtime_metadata.json").read_text("utf8"))["version"]
        self.root.title("RyoGeese · 浩劫单体测试 "+self.build.rsplit("-",1)[-1])
        self.root.protocol("WM_DELETE_WINDOW",self.close)
        self.simc_dialog = None
        self.keys_dialog = None
        self.session=None
        self.yolo=None
        self.yolo_status=""
        self.yolo_override=""
        self.timer=None
        self.hold=False
        self.overlay=None
        self.profile=None
        self.keys={}
        self.export=""
        try:
            data=json.loads(CONFIG.read_text("utf8"))
            self.export=data.get("simc","")
            self.keys=data.get("keys",{})
            if not isinstance(self.export,str) or not isinstance(self.keys,dict):
                self.export=""; self.keys={}
            self.keys={skill:key for skill,key in self.keys.items() if skill in NAMES}
        except (OSError,ValueError,AttributeError): pass
        self.setup()
        main.withdraw()

    def setup(self):
        self.root.geometry("960x630")
        self.root.minsize(820, 560)
        self.root.configure(bg=BG)
        outer = ttk.Frame(self.root, style="Page.TFrame", padding=20)
        outer.pack(fill="both", expand=True)
        outer.columnconfigure(0, weight=1)
        outer.rowconfigure(1, weight=1)

        header = ttk.Frame(outer, style="Page.TFrame")
        header.grid(row=0, column=0, sticky="ew", pady=(0, 18))
        header.columnconfigure(0, weight=1)
        ttk.Label(header, text="RyoGeese", style="Page.TLabel",
                  font=("Segoe UI", 25, "bold")).grid(row=0, column=0, sticky="w")
        ttk.Label(header, text="浩劫 · 单目标", style="Page.TLabel",
                  foreground=MUTED).grid(row=0, column=1, padx=(8, 16))
        ttk.Button(header, text="返回职业选择", command=self.close).grid(row=0, column=2, padx=(0, 8))
        ttk.Button(header, text="打开日志", command=self.logs).grid(row=0, column=3)

        _, (profile, keys, start) = setup_cards(outer, ("1  导入 SIMC", "2  技能按键", "3  开始"))
        self.import_status = tk.StringVar(self.root)
        ttk.Label(profile, textvariable=self.import_status, foreground=MUTED,
                  wraplength=480).grid(row=0, column=0, sticky="w")
        ttk.Button(profile, text="导入SIMC", command=self.open_simc).grid(row=0, column=1, sticky="e")
        self.key_status = tk.StringVar(self.root)
        ttk.Label(keys, textvariable=self.key_status, foreground=MUTED).grid(row=0, column=0, sticky="w")
        ttk.Button(keys, text="设置技能按键", command=self.open_keys).grid(row=0, column=1, sticky="e")
        ttk.Label(start, text="请在游戏中显示浩劫 Dash 面板。", foreground=MUTED).grid(row=0, column=0, sticky="w")
        self.unlock = ttk.Entry(start, width=8)
        self.unlock.grid(row=0, column=1, padx=(8, 12), ipady=3)
        self.start_button = ttk.Button(start, text="定位并开始推荐", style="Primary.TButton", command=self.start)
        self.start_button.grid(row=0, column=2, sticky="e")
        self.status = tk.StringVar(self.root)
        ttk.Label(outer, textvariable=self.status, style="Page.TLabel",
                  foreground=MUTED, wraplength=760).grid(row=2, column=0, sticky="ew")

        if self.export:
            try: self.profile = parse(self.export)
            except (ValueError, IndexError): pass
        self.refresh_setup()

    def refresh_setup(self):
        if self.profile:
            p = self.profile
            self.import_status.set(f"已导入 · {p.name} · {HERO[p.hero]} · {p.season_set.label}")
            self.start_button.state(["!disabled"])
        else:
            self.import_status.set("未导入")
            self.start_button.state(["disabled"])
        count = sum(bool(self.keys.get(k)) for k in NAMES if k not in SHARED_KEY)
        self.key_status.set(f"已填写 {count} 项（可留空）" if count else "未设置（可留空）")

    def get_text(self):
        return self.export

    def open_simc(self):
        if self.simc_dialog is None:
            self.simc_dialog = SimcDialog(self, lambda: self.export or None)
        else:
            self.simc_dialog.window.lift()

    def import_simc(self, text):
        if len(text.encode("utf8")) > 262144:
            raise ValueError("内容过大，请只导入一个角色的 SIMC。")
        profile = parse(text)
        save({"simc": text, "keys": self.keys})
        self.export, self.profile = text, profile
        self.refresh_setup()
        return True

    def open_keys(self):
        if self.keys_dialog is None:
            labels = {k: KEY_LABEL.get(k, NAMES[k]) for k in NAMES if k not in SHARED_KEY}
            self.keys_dialog = KeyMappingDialog(self, labels, self.keys, self.save_key_mapping)
        else:
            self.keys_dialog.window.lift()

    def save_key_mapping(self, values):
        keys = {k: v.strip()[:16] for k, v in values.items()}
        save({"simc": self.export, "keys": keys})
        self.keys = keys
        self.refresh_setup()

    def logs(self):
        path=default_logs().directory;path.mkdir(parents=True,exist_ok=True)
        os.startfile(path)

    def start(self):
        if self.session is not None or self.profile is None:
            return
        keys = self.keys
        try:
            if self.unlock.get() == "YOLO":
                bound=bindings(keys,NAMES)
                for alias,base in SHARED_KEY.items():
                    if base in bound: bound[alias]=bound[base]
                self.yolo=Yolo(bound,retreat_resets_felblade="unhindered_assault" in self.profile.talents)
            self.session=Session()
        except (OSError,ValueError,IndexError,RuntimeError) as exc:
            self.stop();self.status.set(str(exc));return
        self.unlock.delete(0,"end")
        self.yolo_status="○" if self.yolo else ""
        self.status.set("")
        self.order=FrameOrder();self.hold=False;self.last_reason=""
        default_logs().write("推荐",dict(time=local_time(),spec="havoc",event="session_start",build=self.build,
                                         yoloUnlocked=self.yolo is not None))
        self.root.withdraw()
        child=tk.Toplevel(self.root)
        self.blank("正在定位浩劫面板…")
        try:
            self.overlay=RecommendationWindow(child,self,None,on_close=self.end,on_locate=self.relocate,
                specialization_name="浩劫",template_id="demonhunter.havoc.single",mini_name_if_unbound=True)
        except Exception:
            child.destroy();self.stop();self.root.deiconify();raise
        if self.yolo: self.yolo.start()
        self.poll()

    @property
    def mode(self):
        return "hold" if self.hold else "auto"

    def view(self):
        return self.current

    def request_mode(self,mode):
        if self.session is None:return
        if self.yolo: self.yolo.invalidate("爆发设置已改")
        self.hold=mode=="hold"
        self.blank("等待新画面…")

    def relocate(self):
        if self.session is None: return
        if self.yolo: self.yolo.invalidate("重新定位")
        self.blank("正在重新定位…")
        try: self.session.send("relocate",revision=self.order.relocate())
        except (ValueError,OSError): self.blank("读取已结束")

    def display(self,skill="",note="",auxiliary="",status="",hint="",followup="",movement="",*,trinket=False):
        key=self.keys.get(SHARED_KEY.get(skill,skill),"")
        if auxiliary and skill=="metamorphosis":
            retreat=" ".join(filter(None,(NAMES[auxiliary],self.keys.get(auxiliary))))
            hint=" · ".join(filter(None,(hint,retreat)))
        elif auxiliary:
            skill=auxiliary
            key=self.keys.get(SHARED_KEY.get(skill,skill),"")
        if followup: hint=" · ".join(filter(None,(hint,followup)))
        self.base_view=View(skill or None,NAMES.get(skill,status),key,"",self.mode,self.mode,False,False,
                          details_json="{}",note=note,auxiliary_hint=hint,movement_hint=movement,
                          trinket13_ready=bool(skill and trinket and not self.hold))
        self.render_status()

    def clear_trinket(self):
        if getattr(self,"base_view",None) and self.base_view.trinket13_ready:
            self.base_view=replace(self.base_view,trinket13_ready=False)
            self.render_status()

    def render_status(self):
        self.current=self.base_view
        status=getattr(self,"yolo_status","")
        override=getattr(self,"yolo_override","")
        if override and status:
            self.current=replace(self.current,skill=override,skill_name=NAMES[override],
                                 key=self.keys.get(override,""),note="",auxiliary_hint="",movement_hint="",trinket13_ready=False)
        if status:
            hint=" · ".join(filter(None,(status,self.current.auxiliary_hint)))
            self.current=replace(self.current,auxiliary_hint=hint)
        if self.overlay:
            self.overlay.render(self.current)

    def sync_yolo(self):
        status,override,events=self.yolo.report()
        for event in events:
            default_logs().write("推荐",dict(time=local_time(),spec="havoc",session=self.order.session,**event))
        if (status,override)!=(self.yolo_status,self.yolo_override):
            self.yolo_status,self.yolo_override=status,override
            self.render_status()

    def blank(self,text):
        self.display(note=text)

    def show_wait(self,facts,buttons,movement):
        if any(value is None for value in buttons.values()):
            self.display(status="可用性未读清")
            return
        fury=facts.get("fury")
        self.display(status="保持近战",note=f"怒气 {fury}" if fury is not None else "",movement=movement)

    def poll(self):
        self.timer=None
        for _ in range(32):
            try: packet=self.session.events.get_nowait()
            except Empty: break
            kind=packet.get("kind")
            if self.yolo and kind=="initializing" and packet.get("phase")=="GAME_WINDOW_SELECTED":
                self.yolo.select_target(packet.get("window"),packet.get("gamePid"))
            if kind in ("error","stopped","eof"):
                if self.yolo: self.yolo.invalidate("读取已结束")
                reason=packet.get("reason") or self.last_reason
                self.last_reason=reason
                self.blank("读取已结束 · "+reason)
                if kind=="eof":
                    self.stop()
                    self.render_status()
                    return
                continue
            if kind not in ("facts","clear"): continue
            if not self.order.accept(packet):
                self.clear_trinket()
                continue
            if kind=="clear":
                reason=packet.get("reason","")
                if self.yolo: self.yolo.invalidate("等待定位",disarm=reason!="NO_NEW_FRAME")
                self.last_reason=reason
                if "RELOCAT" in reason:
                    self.blank("正在重新定位…")
                else:
                    self.blank("寻找浩劫面板…" if "LOCAT" in reason else "等待新画面…")
                default_logs().write("推荐",{"time":local_time(),"spec":"havoc","event":"clear","seq":self.order.seq,"reason":reason})
                continue
            try:
                facts,buttons=observe(packet)
            except (ValueError,TypeError,KeyError) as exc:
                if self.yolo: self.yolo.invalidate("画面未读清")
                reason=str(exc)
                if "HAVOC_PANEL_IDENTITY_UNCONFIRMED" in (packet.get("faults") or []):
                    reason="请保持浩劫面板完整可见，移开遮挡后会自动恢复"
                self.blank(reason)
                default_logs().write("推荐",{"time":local_time(),"spec":"havoc","event":"unreadable","seq":self.order.seq,"faults":packet.get("faults")})
                continue
            answer=decide(self.profile,facts,buttons,hold=self.hold)
            movement=fragment_hint(facts,answer)
            defer_retreat=self.yolo is not None and self.yolo.defer_retreat(answer.skill,answer.auxiliary,facts)
            auxiliary="" if defer_retreat else answer.auxiliary
            if answer.skill or auxiliary:
                hint="引导完再按" if facts.get("player.channeling") is True else ""
                if answer.wait_status: hint=" · ".join(filter(None,(hint,answer.wait_status)))
                followup=""
                if (answer.skill=="metamorphosis"
                        and self.profile.hero=="aldrachi_reaver" and buttons.get("reavers_glaive") is True
                        and facts.get("buff.reavers_glaive.up") is True
                        and facts.get("buff.rending_strike.up") is False and facts.get("buff.glaive_flurry.up") is False):
                    followup=" ".join(filter(None,("变身后接收割者战刃",self.keys.get("reavers_glaive"))))
                trinket=False
                if packet.get("trinket13Ready") is True and not answer.wait_status and not defer_retreat:
                    age=frame_age_ms(packet)
                    trinket=age is not None and trinket_ready(
                        packet,answer.skill or auxiliary,hold=self.hold,facts=facts,age_ms=age)
                    if trinket:self.trinket_until=time.monotonic()+(MAX_AGE_MS-age)/1000
                self.display(answer.skill,auxiliary=auxiliary,hint=hint,followup=followup,movement=movement,
                             trinket=trinket)
            elif defer_retreat:
                self.display(status=answer.wait_status or "保持近战",hint="回避等邪能之刃")
            elif answer.wait_status:
                self.display(status=answer.wait_status,hint=answer.detail,movement=movement)
            elif answer.preview:
                self.display(answer.preview,hint=answer.detail)
            elif facts.get("target.attackable") is False:
                self.blank(answer.detail)
            elif facts.get("target.attackable") is None:
                self.blank("尚未读清敌对目标")
            else:
                self.show_wait(facts,buttons,movement)
            if self.yolo and self.session.events.empty():
                skill=self.base_view.skill if answer.skill or auxiliary else ""
                sample=Sample(packet["seq"],packet.get("sourceHwnd",0),packet.get("sourcePid",0),
                              packet.get("nativeFrameTicks",0)/10_000_000,skill or "",facts,buttons,answer.skill)
                # Apply return/ground-cast acknowledgments before logging the
                # rendered view. Only the newest fresh sample reaches input.
                self.yolo.offer(sample)
                self.sync_yolo()
            default_logs().write("推荐",{"time":local_time(),"spec":"havoc","hero":self.profile.hero,"setPieces":self.profile.set_pieces,
                "setEffectIds":self.profile.season_set.effects,"unknownSetSlots":self.profile.season_set.unknown_slots,
                "session":self.order.session,"seq":self.order.seq,"revision":self.order.revision,"stamp":self.order.stamp,"hold":self.hold,
                "nativeFrameTicks":packet.get("nativeFrameTicks"),
                "skill":answer.skill,"auxiliary":answer.auxiliary,"rule":answer.rule,"yoloRetreatDeferred":defer_retreat,
                "displaySkill":self.current.skill,"displayText":self.current.skill_name or self.current.note,
                "displayHint":self.current.auxiliary_hint,"movementHint":self.current.movement_hint,"preview":answer.preview,
                "state":facts,"ready":buttons,
                "unknownCells":{row["name"]:[row.get("raw_text"),row.get("confidence"),row.get("reason")] for row in packet["facts"] if row.get("status")=="unknown"},
                "readMs":packet.get("readMs"),"receivedAgeMs":packet.get("receivedAgeMs"),"overruns":packet.get("overrunRounds")})
        if self.base_view.trinket13_ready and time.monotonic()>=self.trinket_until:
            self.clear_trinket()
        if self.yolo:
            self.sync_yolo()
        self.timer=self.root.after(60,self.poll)

    def stop(self):
        self.clear_trinket()
        if self.yolo:
            self.yolo.close()
            if hasattr(self,"base_view"): self.sync_yolo()
            self.yolo=None
            self.yolo_status=""
            self.yolo_override=""
        if self.timer is not None:
            self.root.after_cancel(self.timer);self.timer=None
        if self.session:
            self.session.close();self.session=None

    def end(self):
        self.stop()
        if self.overlay:
            self.overlay.root.destroy();self.overlay=None
        self.root.deiconify()
        self.status.set("测试已结束。可再次定位并开始测试。")

    def close(self):
        self.stop(); self.root.destroy();self.main.deiconify()
