# SPDX-License-Identifier: GPL-3.0-only
"""Vengeance-only, explicitly armed foreground control for the current recommendation."""
from collections import deque
from math import isfinite
import threading

from havoc.keyboard import Keyboard, PLUS, bindings
from havoc.yolo import Sample, CONTROL_KEYS, MAX_AGE, PANEL_REFRESH
from .priority import NAMES, PULL

SHARED_KEY = {"reavers_glaive": "throw_glaive"}
MANUAL = {"fel_devastation": "邪能毁灭（大喷，仅停键）"}
QUEUE_LEAD = .20  # Timing target only. Does not read or write the game's CVar.
CHANNEL_GUARD = .80
WAIT = {3: "输入中", 4: "手动选点"}


def prepare_bindings(keys):
    labels = {**NAMES, **MANUAL}
    if any(key not in labels or key in SHARED_KEY or not isinstance(value, str)
           for key, value in keys.items()):
        raise ValueError("请检查复仇的技能按键。")
    result = bindings(keys, labels)
    for alias, base in SHARED_KEY.items():
        if base in result:
            result[alias] = result[base]
    if not result.keys() & NAMES.keys():
        raise ValueError("请至少填写一个复仇技能的按键。")
    return result


class Yolo:
    """Keep a single replaceable sample. Never enqueue a sequence or click a ground target."""

    def __init__(self, keys, keyboard=None):
        self.keys = {name: key for name, key in keys.items() if name in NAMES}
        self.manual_keys = set(keys.values()).union(CONTROL_KEYS)
        self.fel_devastation = keys.get("fel_devastation")
        self.keyboard = keyboard or Keyboard()
        self.lock = threading.Lock()
        self.stopping = threading.Event()
        self.events = deque(maxlen=128)
        self.worker = None
        self.active = False
        self.target = (0, 0)
        self.latest = None
        self.seq = -1
        self.stamp = self.fence = self.keyboard.now()
        self.status = "YOLO 待命"

    def start(self):
        self.worker = threading.Thread(target=self.run, name="Vengeance YOLO", daemon=True)
        self.worker.start()

    def run(self):
        try:
            while not self.stopping.wait(.01):
                with self.lock:
                    self.step()
        except Exception as exc:
            with self.lock:
                self.off("YOLO 已关 · " + str(exc))
                self.stopping.set()
        finally:
            self.keyboard.release_plus()

    def record(self, event, **fields):
        self.events.append(dict(event="yolo_" + event, seq=self.seq, **fields))

    def report(self):
        with self.lock:
            events = list(self.events)
            self.events.clear()
            return ("●" if self.active else "○"), "", events

    def off(self, status="YOLO 已关"):
        if self.active:
            self.record("off", reason=status)
        self.latest = None
        self.active = False
        self.status = status

    def close(self):
        self.stopping.set()
        with self.lock:
            self.off()
        if self.worker and self.worker.is_alive():
            self.worker.join()

    def select_target(self, hwnd, pid):
        # Only GAME_WINDOW_SELECTED is allowed to establish the target.
        with self.lock:
            if not all(type(v) is int and v > 0 for v in (hwnd, pid)):
                self.off("YOLO 已关 · 窗口未确认")
                self.target = (0, 0)
            elif self.target != (hwnd, pid):
                if self.active:
                    self.off("YOLO 已关 · 窗口已变")
                self.target = (hwnd, pid)
                self.latest = None

    def invalidate(self, reason, *, disarm=True):
        with self.lock:
            self.latest = None
            self.fence = max(self.fence, self.keyboard.now())
            if self.active:
                if disarm:
                    self.off("YOLO 已关 · " + reason)
                else:
                    self.status = "YOLO 开 · 等新画面"

    def discard_pending(self):
        with self.lock:
            self.latest = None

    def offer_packet(self, packet, skill, facts, buttons):
        hwnd, pid, ticks = (packet.get(k) for k in ("sourceHwnd", "sourcePid", "nativeFrameTicks"))
        if not all(type(value) is int and value > 0 for value in (hwnd, pid, ticks)):
            self.invalidate("来源未确认")
            return
        self.offer(Sample(packet["seq"], hwnd, pid, ticks / 10_000_000, skill, facts, buttons))

    def offer(self, frame):
        with self.lock:
            self.latest = None
            if not self.active or self.stopping.is_set():
                return
            if self.target != (frame.hwnd, frame.pid):
                self.off("YOLO 已关 · 窗口已变")
                return
            if (frame.seq <= self.seq or not isfinite(frame.captured)
                    or frame.captured <= max(self.stamp, self.fence)
                    or not 0 <= self.keyboard.now() - frame.captured <= MAX_AGE):
                self.status = "YOLO 开 · 等新画面"
                return
            self.seq, self.stamp = frame.seq, frame.captured
            self.latest = frame

    def manual(self, now):
        kb = self.keyboard
        if kb.down(PLUS) or kb.plus_pending() or any(kb.down(key) for key in self.manual_keys):
            channel = self.fel_devastation is not None and kb.down(self.fel_devastation)
            self.fence = max(self.fence, now + (CHANNEL_GUARD if channel else PANEL_REFRESH))
            self.latest = None
            self.status = "YOLO 开 · " + ("手动大喷" if channel else "手动优先")
            return True
        return False

    def step(self):
        if self.stopping.is_set():
            return
        kb = self.keyboard
        now = kb.now()
        focused = kb.foreground(*self.target)
        presses = kb.plus_presses(focused, now)
        if not focused:
            if self.active:
                self.off("YOLO 已关 · 已切窗")
            return
        if presses is None:
            self.off("YOLO 待命 · 小键盘 + 不可用")
            return
        if self.status.endswith("不可用"):
            self.status = "YOLO 待命"
        if presses:
            if self.active or presses != 1:
                self.off()
            elif kb.foreground(*self.target):
                self.fence = max(self.fence, now)
                self.latest = None
                self.active = True
                self.status = "YOLO 已开"
                self.record("on")
            return
        if not self.active or self.manual(now):
            return
        frame = self.latest
        if frame is None:
            if now - max(self.stamp, self.fence) > 1.25:
                self.status = "YOLO 开 · 等新画面"
            return
        self.latest = None
        if not 0 <= now - frame.captured <= MAX_AGE or frame.captured <= self.fence:
            self.status = "YOLO 开 · 等新画面"
            return
        f, skill = frame.facts, frame.skill
        context = f.get("player.input_context")
        if context == 2:
            self.off()
            return
        if type(context) is not int or context not in (0, 1) or (context == 0 and skill not in PULL):
            self.status = "YOLO 开 · " + WAIT.get(context, "环境未读清")
            return
        if f.get("target.attackable") is not True:
            self.status = "YOLO 开 · 等目标"
            return
        if f.get("player.channeling") is not False:
            self.status = "YOLO 开 · " + ("引导中" if f.get("player.channeling") else "引导未读清")
            return
        if type(f.get("fury")) is not int or type(f.get("soul_fragments")) is not int:
            self.status = "YOLO 开 · 资源未读清"
            return
        self.status = "YOLO 已开"
        if skill not in NAMES or frame.ready.get(skill) is not True:
            return
        vk = self.keys.get(skill)
        if vk is None:
            self.status = "YOLO 开 · 此键手动"
            return
        # In combat, zero confirms an idle GCD. Wait for a fresh sample on
        # an unreadable timer instead of repeating the preceding action.
        gcd = f.get("gcd.remains")
        if context == 1 and skill != "metamorphosis" and gcd is None:
            return
        gated = skill != "metamorphosis" and gcd is not None and gcd > 0
        if gated and frame.captured + gcd - now > QUEUE_LEAD:
            self.latest = frame
            return
        if (self.stopping.is_set() or self.manual(kb.now())
                or not 0 <= kb.now() - frame.captured <= MAX_AGE):
            return
        try:
            if not kb.tap(frame.hwnd, frame.pid, vk):
                self.off("YOLO 已关 · 已切窗")
                return
        except OSError as exc:
            self.off("YOLO 已关 · " + str(exc))
            return
        sent = kb.now()
        self.fence = max(sent, frame.captured + gcd if gated else sent) + PANEL_REFRESH
        self.record("tap", skill=skill, sentMonotonicMs=round(sent * 1000),
                    frameAgeMs=round((sent-frame.captured)*1000),
                    gcdLeftMs=round(max(0, frame.captured+gcd-sent)*1000) if gcd is not None else None)
