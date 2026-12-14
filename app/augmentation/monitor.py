"""Augmentation status only. No priority calls, synthetic timers or key bindings."""
from dataclasses import dataclass
import time
import tkinter as tk
from overlay_scale import load_sizes, save_sizes
from .plan import (CAST_EBON, FLY_FIRST, HOLD_EBON, ebon_call,
                   prescience_hint, refresh_window)

BG, CARD, LINE = "#10121e", "#1c2133", "#363d56"
WHITE, MUTED, MINT = "#f6f7ff", "#b1bbd2", "#70ebc1"
GOLD, RED, LILAC = "#ffca6b", "#ff777c", "#c3acff"
WIDTH, HEIGHT = 386, 160
STALE_MS = 1000  # Two missed 500 ms updates. Hide counters until a new sample arrives.
STALE_HINT = "等待新画面 · 计时已隐藏"
EXTEND = "喷发可续时"
TIGHT = "喷发时间紧"
CASTING_ERUPTION = "正在读喷发"
NEXT_EBON = "下一手黑檀"
SOON_EBON = "黑檀将好"
EMPOWER_TIGHT = "蓄力时间紧"
RUSH = {"fire_breath": "火焰抢1档", "upheaval": "地壳抢1档"}
SOON_EMPOWER = {"fire_breath": "火焰将好", "upheaval": "地壳将好"}
REACTION_S = .5
CARDS = {"ebon_might": (8,194), "fire_breath": (200,286), "upheaval": (292,378)}
LIT_GOLD, LIT_RED = "#ffdc72", "#ff8885"
ORBIT_S = 1.8


@dataclass(frozen=True)
class Snapshot:
    ebon: int | None
    refresh: str
    fire: str
    earth: str
    charges: int | None
    tipped: bool | None
    burst: int | None
    burst_limit: int
    empower_rank: str
    earth_hold: str
    message: str
    solo: bool
    prescience_self: int | None
    prescience_alert: str
    eons: str
    ebon_call: str
    hold: bool
    flight: str
    flight_state: str
    threshold: int
    skip: str
    highlight: str

    @property
    def color(self):
        if self.ebon is None:
            return MUTED
        if self.ebon <= 2:
            return RED
        if self.ebon_call == CAST_EBON:
            return GOLD
        return GOLD if self.ebon <= 4 else MINT


def extension_hint(facts, buttons, age_ms, em, burst, fire, earth):
    """Use the current Dash price/availability. No cast tracking or assumed discounts."""
    if not (em is not None and 2 <= em <= 5 and burst is not None
            and facts.get("target.attackable") is True and buttons.get("eruption") is True
            and facts.get("cooldown.ebon_might.up") is False
            and all(x.endswith(" 秒") or x in ("冷却中", "未选") for x in (fire, earth))):
        return ""
    # A paid cast needs a positive resource reading and an explicitly usable
    # spell. Its actual cost can vary in flight windows and between builds.
    if burst == 0 and (em == 2 or not facts.get("essence")):
        return ""
    # Dash rounds the aura UP. observe() already converted cast_ms to seconds,
    # including haste and the free proc. Reaction time can overlap the GCD.
    cast, gcd = facts.get("eruption.cast_ms"), facts.get("gcd.remains")
    if not (cast is not None and .2 <= cast <= 2.5 and gcd is not None and 0 <= gcd <= 4
            and age_ms is not None and 0 <= age_ms < STALE_MS):
        return ""
    cost = cast + max(gcd, age_ms / 1000 + REACTION_S)
    if em > 2 and cost < em - 1:
        return EXTEND
    # Only the upper bound fits. Do not suggest a guaranteed save.
    return TIGHT if cost < em else ""


def ebon_preview(plan, facts, em, hold, flight_state):
    """Non-lit heads-up. A positive timer is never a cast instruction."""
    left = facts.get("cooldown.ebon_might.remains")
    if facts.get("cooldown.ebon_might.up") is not False or left not in (1, 2):
        return ""
    if not plan.double and em > refresh_window(facts):
        return ""
    # If Eons may win the opener when the aura drops, leave the choice open.
    if plan.double and em <= left and not hold and plan.flight == "breath_of_eons":
        if (flight_state in ("?", "就绪", "不可用", "冷却中") or
                (facts.get("cooldown.breath_of_eons.remains") or 0) <= left):
            return ""
    # On a free global, a displayed 2 s can still fit a filler. Never ask
    # the player to stand idle until the solid Ebon card appears.
    busy = facts.get("player.casting") is True or (facts.get("gcd.remains") or 0) > .5
    return NEXT_EBON if left == 1 or busy else SOON_EBON


def last_chance(facts, age_ms, em, fire, earth, fate):
    """Show a possibility, never a promised extension or a pre-lit button."""
    if em not in (1, 2) or facts.get("target.attackable") is not True:
        return ""
    ready = fire == "就绪" or (earth == "就绪" and not fate)
    if not ready:
        # The next sample may already be an empower. Say which timer is
        # close, without implying that the spell is usable or will land.
        if fire == "1 秒":
            return SOON_EMPOWER["fire_breath"] + " · 时间很紧"
        if earth == "1 秒" and not fate:
            return SOON_EMPOWER["upheaval"] + " · 时间很紧"
        return ""
    if em != 2 or facts.get("player.channeling") is not False:
        return EMPOWER_TIGHT
    gcd = facts.get("gcd.remains")
    casting = facts.get("player.casting")
    tail = facts.get("player.cast_left") if casting is True else 0
    if (gcd is None or tail is None or casting is None or not 0 <= gcd <= 4
            or not 0 <= tail <= 4 or (casting and facts.get("player.cast_kind") not in (1, 3))):
        return EMPOWER_TIGHT
    # Dash rounds up to 2 s. Budget an unhasted first stage plus release
    # margin, allowing GCD/remaining cast to overlap the reaction time.
    if max(gcd, tail, age_ms / 1000 + REACTION_S) + 1.0 + .15 >= em:
        return EMPOWER_TIGHT
    return RUSH["fire_breath" if fire == "就绪" else "upheaval"]


def strategy(em, tip, extend, refresh, ready, context, fly, call, skip, fate):
    """Describe the active window using current facts only, without a rotation or cast bars."""
    if context == 3:
        return "输入中 · 仅显示计时"
    if context == 4:
        return "选择落点中 · 仅显示计时"
    if context == 0:
        # This also occurs mid-flight and while dead. It cannot prove a pull ended.
        return "天平生效 · 蓄力瞬发满档" if tip is True else "仅显示计时"
    if context != 1:
        return "战斗状态未读清"
    if em is None:
        return "黑檀未读清 · 检查面板"
    if refresh == "?":
        return "黑檀冷却未读清"
    if call == FLY_FIRST:
        return f"{call} · 落地开黑檀"
    if call == CAST_EBON:
        if fly:
            return f"{call} · 再飞{fly}"
        return call
    if refresh == "就绪" and not call:
        return "亘古未读清 · 看技能栏"
    if fly:
        action = f"{fly}已好 · 可配爆发"
        return f"{call} · {fly}已好" if call == HOLD_EBON else action
    if not em:
        if refresh == "不可用":
            return "黑檀暂不可用 · 留蓄力"
        return "黑檀空窗 · 天平已亮，保留蓄力" if tip else "黑檀空窗 · 留蓄力等黑檀"
    if call == HOLD_EBON:
        # Keep the decision visible even when the empower hint changes.
        if tip is True:
            return f"{call} · 天平瞬发满档"
        if tip is None:
            return f"{call} · 天平未读清"
        return f"{call} · 可用时间跳跃" if skip else call
    if tip is True:
        return "天平生效 · 蓄力瞬发满档"
    if tip is None:
        return "天平未读清 · 请看增益"
    if extend:
        return extend
    if em <= 4:
        if ready:
            if em <= 2:
                return EMPOWER_TIGHT
            return ""  # The chosen empower has its own card. Keep the Ebon cooldown.
        return "黑檀快断"
    if fate:
        return "套装生效 · 地壳稍等" if fate == "稍等" else "套装未读清 · 看地壳"
    if skip:
        return "蓄力已交 · 可用时间跳跃"
    return ""


def snapshot(facts, buttons, *, plan, solo=False, hold=False, age_ms=0):
    def cooldown(key):
        up = facts.get("cooldown." + key + ".up")
        left = facts.get("cooldown." + key + ".remains")
        if up is False:
            # A rounded zero with a running clock is not a ready button.
            if not left:
                return "冷却中"
            return f"{left} 秒" if 0 < left <= 120 else "?"
        if up is True:
            return "就绪" if buttons.get(key) is True else "不可用" if buttons.get(key) is False else "?"
        return "?"

    em = facts.get("buff.ebon_might_self.remains")
    talents = plan.talents
    tip = facts.get("buff.tip_the_scales.up") if "tip_the_scales" in talents else False
    if type(em) is not int or not 0 <= em < 100:
        em = None
    refresh, fire, earth = (cooldown(k) for k in ("ebon_might", "fire_breath", "upheaval"))
    if "upheaval" not in talents:
        earth = "未选"
    flight = "亘古" if plan.flight == "breath_of_eons" else "深呼吸"
    flight_state = cooldown(plan.flight)
    eons = flight_state if flight == "亘古" else "未选"
    fly = flight if (not hold and flight_state == "就绪" and facts.get("target.attackable") is True) else ""
    burst = facts.get("buff.essence_burst.stack")
    if type(burst) is not int or not 0 <= burst <= plan.limit:
        burst = None
    context = facts.get("player.input_context")
    call = (ebon_call(plan, facts, buttons, hold)
            if context == 1 and em is not None and refresh == "就绪" else "")
    skip = cooldown("time_skip") if plan.skip else "未选"
    skip_now = (not hold and em is not None and em > 4 and skip == "就绪" and tip is False
                and facts.get("cooldown.fire_breath.up") is False
                and ("upheaval" not in talents or facts.get("cooldown.upheaval.up") is False)
                and plan.can_skip(facts.get("cooldown.breath_of_eons.remains"),
                                  facts.get("cooldown.tip_the_scales.remains"), tip))
    fate = ""
    fate_blocked = plan.four_piece and facts.get("buff.magnified_fate.remains") != 0
    if fate_blocked and earth == "就绪":
        fate = "稍等" if facts.get("buff.magnified_fate.remains") else "待查"
    ready = fire == "就绪" or (earth == "就绪" and not fate)
    rank = ""
    if (context == 1 and em and em > 1 and ready and tip is not None
            and refresh != "?" and call not in (CAST_EBON, FLY_FIRST) and not fly):
        rank = "满档" if tip else "1 档"
    if context == 1 and em == 0 and refresh == "就绪" and not call and eons == "就绪":
        message = "先选好敌方目标"
    else:
        extend = extension_hint(facts, buttons, age_ms, em, burst, fire, earth)
        if extend and facts.get("player.casting") is True and facts.get("player.cast_kind") == 3:
            extend = CASTING_ERUPTION
        message = strategy(em, tip, extend, refresh, ready, context, fly, call, skip_now, fate)
    # A single solid card is the only recommendation. Keep both real cooldowns
    # visible even when a higher priority window or a short timer blocks a cast.
    highlight = ""
    capped = plan.full_proc(burst) and buttons.get("eruption") is True and not tip
    if call == CAST_EBON:
        highlight = "ebon_might"
    elif (rank and facts.get("target.attackable") is True and (em >= 3 or tip)
          and not (em > 5 and capped)):
        highlight = "fire_breath" if fire == "就绪" else "upheaval"
    if age_ms is not None and age_ms >= STALE_MS:
        highlight = ""
    # The preview only competes with low-priority text. Respect the active
    # build, opener, flight, Tip, set hold and any real, lit empower.
    if (context == 1 and em is not None and refresh.endswith(" 秒")
            and not fly and not call and not highlight and tip is False
            and not skip_now and age_ms is not None and 0 <= age_ms < 500
            and facts.get("player.channeling") is not True
            and facts.get("player.empowering") is False):
        preview = ebon_preview(plan, facts, em, hold, flight_state)
        if preview:
            message = preview
        elif message in ("黑檀快断", EMPOWER_TIGHT):
            message = last_chance(facts, age_ms, em, fire, earth, fate_blocked) or message
    charges = facts.get("charges")
    if type(charges) is not int or not 0 <= charges <= 2:
        charges = None
    left = facts.get("buff.prescience.remains")
    if type(left) is not int or not 0 <= left < 100:
        left = None
    # A ready charge says nothing about the time to the next charge. No estimates.
    alert = ""
    if (context == 1 and "prescience" in talents and buttons.get("prescience") is True
            and em is not None and refresh not in ("?", "不可用") and tip is False
            and not fly and burst != plan.limit
            and message not in (EXTEND, TIGHT, CASTING_ERUPTION, NEXT_EBON, SOON_EBON)
            and not highlight
            and (refresh != "就绪" or call == HOLD_EBON) and not (0 < em <= 2)):
        alert = prescience_hint(charges, left, solo)
    if "prescience" not in talents:
        charges = left = None
    return Snapshot(em, refresh, fire, earth, charges, tip, burst, plan.limit, rank, fate, message,
                    solo, left, alert, eons, call, hold, flight, flight_state,
                    int(refresh_window(facts)), skip, highlight)


def edge_path(left, top, right, bottom, phase, length):
    """Clockwise section of the perimeter. Keep the corners even across phase zero."""
    w, h = right - left, bottom - top
    perimeter = 2 * (w + h)
    end = (1 + phase % 1) * perimeter
    start = end - length
    def at(t):
        v = t % perimeter
        if v <= w:
            return left + v, top
        if v <= w + h:
            return right, top + v - w
        if v <= 2*w + h:
            return right - (v-w-h), bottom
        return left, bottom - (v-2*w-h)
    turns = (w, w+h, 2*w+h, perimeter, perimeter+w, perimeter+w+h, perimeter+2*w+h)
    return [v for t in (start, *(x for x in turns if start < x < end), end) for v in at(t)]


class MonitorWindow:
    """The clock only drives stale detection and cosmetic border motion."""
    def __init__(self, root, on_close, on_locate, size_file, plan):
        self.root, self.path = root, size_file
        self.on_close, self.on_locate = on_close, on_locate
        self.size = max(70, load_sizes(size_file)["standard"])
        self.sample = None
        self.plan = plan
        self.solo = self.hold = False  # Session-local. Only Prescience changes for a dummy.
        self.message = "正在定位增辉面板…"
        self.last_update = None
        self.delayed = False
        self.drag = None
        self.orbit_timer = None
        self.trails = []
        root.withdraw()
        from spell_icons import SpellIcons
        self.icons = SpellIcons(root, template_id="evoker.augmentation.single")
        self.scaled = {}
        root.title("RyoGeese · 增辉策略提醒")
        root.overrideredirect(True)
        root.attributes("-topmost", True)
        root.protocol("WM_DELETE_WINDOW", on_close)
        self.canvas = tk.Canvas(root, bd=0, highlightthickness=0, bg=BG)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<ButtonPress-1>", self._press)
        self.canvas.bind("<B1-Motion>", self._motion)
        self.canvas.bind("<ButtonRelease-1>", self._release)
        self.canvas.bind("<Motion>", self._cursor)
        self.canvas.bind("<Destroy>", self._stop_orbit)
        self._resize(self.size)
        root.geometry("+60+80")
        root.deiconify()

    def _px(self, n):
        return round(n * self.size / 100)

    def _resize(self, size):
        self.size = max(70, min(200, size))
        self.scaled.clear()
        self.root.geometry(f"{self._px(WIDTH)}x{self._px(HEIGHT)}")
        self._paint()

    def _zone(self, event):
        x, y = event.x * 100 / self.size, event.y * 100 / self.size
        if x >= WIDTH - 22 and y >= HEIGHT - 22:
            return "resize"
        if y <= 32 and x >= 345:
            return "close"
        if y <= 32 and 258 <= x < 342:
            return "locate"
        if y <= 32 and 78 <= x < 174:
            return "group" if x < 126 else "solo"
        if y <= 32 and 180 <= x < 257:
            return "hold"
        return "move"

    def _cursor(self, event):
        self.canvas.configure(cursor={"resize":"bottom_right_corner", "move":"fleur"}.get(self._zone(event), "hand2"))

    def _press(self, event):
        self.drag = (self._zone(event), event.x_root, event.y_root,
                     self.root.winfo_x(), self.root.winfo_y(), self.size)

    def _motion(self, event):
        if not self.drag:
            return
        kind, x, y, left, top, size = self.drag
        dx, dy = event.x_root - x, event.y_root - y
        if kind == "move":
            self.root.geometry(f"+{left+dx}+{top+dy}")
        elif kind == "resize":
            self._resize(size + round(100 * max(dx/WIDTH, dy/HEIGHT, key=abs)))

    def _release(self, event):
        if not self.drag:
            return
        kind = self.drag[0]
        self.drag = None
        if kind == "resize":
            try:
                save_sizes(self.path, {"standard":self.size})
            except OSError:
                pass  # The live zoom still works on a read-only configuration.
        elif kind == self._zone(event):
            if kind == "close":
                self.on_close()
            elif kind == "locate":
                self.on_locate()
            elif kind == "hold":
                self.hold = not self.hold
                self.show(None, "等待新画面…")
            elif kind in ("solo", "group") and self.solo != (kind == "solo"):
                self.solo = kind == "solo"
                self.show(None, "等待木桩画面…" if self.solo else "等待组队画面…")

    def show(self, sample=None, message="", age_ms=0):
        self.last_update = None if sample is None else time.monotonic() - max(0, age_ms or 0) / 1000
        delayed = sample is not None and (age_ms or 0) >= STALE_MS
        if (sample, message, delayed) != (self.sample, self.message, self.delayed):
            self.sample, self.message, self.delayed = sample, message, delayed
            self._paint()

    def check_delay(self):
        if self.last_update is not None and not self.delayed and (time.monotonic()-self.last_update)*1000 >= STALE_MS:
            self.delayed = True
            self._paint()

    def _stop_orbit(self, event=None):
        if self.orbit_timer is not None:
            self.root.after_cancel(self.orbit_timer)
            self.orbit_timer = None
        self.trails.clear()

    def _orbit(self):
        self.orbit_timer = None
        if not self.trails:
            return
        self.check_delay()
        if not self.trails:
            return
        left, right = CARDS[self.sample.highlight]
        phase = time.monotonic() / ORBIT_S
        # Only move the light. No frame reads, countdowns, or card redraws here.
        for item, length in self.trails:
            path = edge_path(left, 38, right, 110, phase, length)
            self.canvas.coords(item, *(self._px(v) for v in path))
        self.orbit_timer = self.root.after(33, self._orbit)

    def _light_card(self, key, urgent):
        left, right = CARDS[key]
        c, px = self.canvas, self._px
        shades = (("#812d30","#ff524a","#ffc7ad") if urgent else
                  ("#885012","#ffad13","#fff4a2"))
        for width, shade in zip((6,4,2),shades):
            c.create_rectangle(px(left),px(38),px(right),px(110),outline=shade,
                               width=max(1,px(width)),tags="lit_frame")
        for length, width, shade in ((99,4,shades[1]), (76,4,shades[2]), (48,4,"#fffbd6"),
                                     (26,5,WHITE), (7,7,"#ffffff")):
            item = c.create_line(0,0,1,1,fill=shade,width=max(1,px(width)),capstyle="round",
                                 joinstyle="round",tags="orbit")
            self.trails.append((item,length))
        self._orbit()

    def _paint(self):
        c, px = self.canvas, self._px
        self._stop_orbit()
        c.delete("all")

        def text(x, y, value, size=14, color=WHITE, anchor="w", bold=False, limit=None):
            weight = "bold" if bold else "normal"
            item = c.create_text(px(x), px(y), text=value, fill=color, anchor=anchor,
                                 font=("Microsoft YaHei UI", -px(size), weight))
            while limit and size > 10 and c.bbox(item)[2] - c.bbox(item)[0] > px(limit):
                size -= 1
                c.itemconfigure(item, font=("Microsoft YaHei UI", -px(size), weight))

        def box(x, y, right, bottom, color):
            c.create_rectangle(px(x),px(y),px(right),px(bottom),fill=color,outline="")

        def icon(key, x, y, side, color):
            source = self.icons.get(key, 96)
            if source is self.icons.empty[96]:
                # Small, original symbols if this machine has no matching icon pack.
                def symbol(points, fill):
                    coords = [px((x if i%2 == 0 else y) + v * side/20) for i,v in enumerate(points)]
                    c.create_polygon(*coords,fill=fill)
                if key == "ebon_might":
                    symbol((0,-10,9,-5,7,4,0,10,-7,4,-9,-5),color)
                    symbol((0,-7,2,-1,6,0,2,1,0,7,-2,1,-6,0,-2,-1),BG)
                elif key == "fire_breath":
                    symbol((-2,-10,4,-5,5,0,8,-3,9,3,6,8,0,10,-6,8,-9,3,-8,-3,-5,-1,-2,-5),color)
                    symbol((0,-2,4,5,0,9,-4,5),"#ffe1a8")
                elif key == "upheaval":
                    symbol((-10,7,-3,-8,1,1,5,-5,10,7),color)
                    symbol((-7,7,-3,-2,-4,4,0,7),BG)
                elif key in ("breath_of_eons", "deep_breath"):
                    symbol((-10,8,-4,-3,10,-9,6,-3,-1,0,5,-1,1,4,-4,4),color)
                else:
                    symbol((-10,0,-6,-5,0,-7,6,-5,10,0,6,5,0,7,-6,5),color)
                    symbol((0,-5,5,0,0,5,-5,0),BG)
                    symbol((0,-2,2,0,0,2,-2,0),color)
                return
            if key not in self.scaled:
                square = tk.PhotoImage(master=self.root,width=96,height=96)
                left, top = (source.width()-96)//2, (source.height()-96)//2
                square.tk.call(str(square),"copy",str(source),"-from",left,top,left+96,top+96)
                factor = max(1,round(px(side)/4))
                self.scaled[key] = square.zoom(factor,1).subsample(24,1).zoom(1,factor).subsample(1,24)
            c.create_image(px(x),px(y),image=self.scaled[key])

        box(0,0,WIDTH,32,CARD)
        text(39,16,self.plan.label,13,LILAC,"center",True)
        for x, label, selected in ((78, "实战", not self.solo), (126, "木桩", self.solo)):
            box(x,4,x+48,28,LILAC if selected else BG)
            text(x+24,16,label,13,BG if selected else MUTED,"center",True)
        box(180,4,257,28,GOLD if self.hold else BG)
        skill = "亘古" if self.plan.flight == "breath_of_eons" else "深呼吸"
        text(218,16,("已留" if self.hold else "留")+skill,13,BG if self.hold else MUTED,"center",True)
        text(300,16,"重新定位",13,MUTED,"center")
        text(363,16,"退出",13,MUTED,"center")
        s = self.sample
        if self.delayed:
            text(193,94,STALE_HINT,18,GOLD,"center")
        elif not s:
            text(193,94,self.message,18,MUTED,"center")
        else:
            # The only solid fill in the top row is the next recommended spell.
            # Readiness, timing cautions and other alerts never get that fill.
            casting = s.highlight == "ebon_might"
            fill = (LIT_RED if s.ebon <= 4 else LIT_GOLD) if casting else CARD
            ink = BG if casting else s.color
            left, right = CARDS["ebon_might"]
            box(left,38,right,110,fill)
            icon("ebon_might",29,52,18,ink)
            text(43,52,"黑檀",14,BG if casting else WHITE,bold=True)
            value = "?" if s.ebon is None else f"{s.ebon} 秒"
            text(48,85,value,30,ink,"center",True,78)
            main, _, detail = s.message.partition(" · ")
            if not main:
                main, detail = "黑檀技能" if s.refresh == "不可用" else "黑檀冷却", s.refresh
            elif main == "黑檀空窗" and s.refresh.endswith(" 秒"):
                main = "冷却 " + s.refresh
            elif not detail and s.ebon_call == HOLD_EBON:
                detail = f"剩 {s.threshold} 秒再开"
            elif not detail and not s.ebon_call and s.refresh not in ("?", "就绪"):
                detail = "冷却 " + s.refresh if s.refresh.endswith(" 秒") else s.refresh
            if not s.message:
                text(140,56,main,13,MUTED,"center")
                text(140,85,detail,22,WHITE,"center",True,100)
            else:
                accent = (LILAC if main in (NEXT_EBON, SOON_EBON) else
                          MUTED if main == CASTING_ERUPTION else
                          GOLD if main in RUSH.values() or main in SOON_EMPOWER.values() else
                          MINT if s.message == EXTEND else GOLD if s.message == TIGHT else
                          LILAC if s.ebon_call == FLY_FIRST else ink)
                text(140,59 if detail else 73,main,19,accent,"center",True,101)
                if detail:
                    text(140,88,detail,14,BG if casting else WHITE,"center",True,101)

            for key,title,state,hue in (
                ("fire_breath","火焰吐息",s.fire,"#ff966e"),
                ("upheaval","地壳激变",s.earth_hold or s.earth,"#f3c67a")):
                x, right = CARDS[key]
                chosen = s.highlight == key
                box(x,38,right,110,LIT_GOLD if chosen else CARD)
                icon(key,x+14,53,17,BG if chosen else hue)
                text(x+53,53,title,13,BG if chosen else WHITE,"center",True,61)
                if chosen:
                    text(x+43,84,"瞬发满档" if s.tipped else "蓄 1 档",20,BG,"center",True,74)
                else:
                    color = GOLD if main in (RUSH[key], SOON_EMPOWER[key]) else MUTED if state=="就绪" else WHITE
                    text(x+43,84,state,21,color,"center",True,80)

            full = s.burst == s.burst_limit
            alert = s.prescience_alert
            count = "?" if s.burst is None else s.burst
            accent = (MINT if s.message == EXTEND else GOLD if s.message == TIGHT else
                      LILAC if full else WHITE if s.burst else MUTED)
            box(8,115,150,155,CARD)
            text(16,135,"免费喷发已满" if full else "免费喷发",14,accent,bold=True,limit=81)
            text(142,135,f"{count}/{s.burst_limit}",21,accent,"e",True,42)
            if s.message in (EXTEND,TIGHT):
                box(8,115,11,155,accent)
            charge = "?层" if s.charges is None else f"{s.charges}层"
            duration = "?秒" if s.prescience_self is None else f"{s.prescience_self}秒"
            prescience = f"{charge} · {duration}" if s.solo else charge
            if "prescience" not in self.plan.talents:
                prescience = "未选"
            for x,right,key,title,value,hue in (
                (156,257,self.plan.flight,s.flight,s.flight_state,LILAC),
                (263,378,"prescience",alert or "先知",prescience,GOLD if alert else LILAC)):
                last = key == "prescience"
                lit = last and alert
                if not last and s.hold and value == "就绪":
                    value = "已留"
                box(x,115,right,155,CARD)
                icon(key,x+17,135,21,hue)
                center = x + (68 if last else 64)
                text(center,125,title,13,GOLD if lit else MUTED,"center",True)
                text(center,145,value,14,GOLD if lit else LILAC if value=="就绪" else WHITE,
                     "center",True,78 if last else 66)
            if s.highlight:
                self._light_card(s.highlight, casting and s.ebon <= 4)
        for n in (5,10):
            c.create_line(px(WIDTH-4-n),px(HEIGHT-4),px(WIDTH-4),px(HEIGHT-4-n),fill=MUTED,width=px(1))
