"""Act on visible Havoc recommendations and the timed Retreat/Felblade pair."""
from collections import deque
from dataclasses import dataclass
import threading

from .keyboard import Keyboard, PLUS

EYES = {"eye_beam", "abyssal_gaze"}
# A physical modifier or opening a chat/menu invalidates the current visual sample.
CONTROL_KEYS = (0x10, 0x11, 0x12, 0x5B, 0x5C, 0x0D, 0x1B, 0xBF)
MAX_AGE = .50
PANEL_REFRESH = .18
EYE_HOLD = 1.5
EYE_STATUS = f"YOLO 开 · 眼棱停键 {EYE_HOLD:g} 秒"
RETURN_DELAY = .4
RETURN_FOLLOWUP = .70
RETURN_ACK_WAIT = 1.
RETURN_LOST_AFTER = 2.
CONTEXT = {0: "等进战", 2: "请 /reload 更新 Dash", 3: "输入框或菜单", 4: "手动选落点"}


def melee_available(facts):
    return facts.get("chaos_strike.usable") is True or facts.get("annihilation.usable") is True


@dataclass(frozen=True)
class Sample:
    seq: int
    hwnd: int
    pid: int
    captured: float
    skill: str
    facts: dict
    ready: dict
    primary: str = ""


class Yolo:
    def __init__(self, keys, keyboard=None, *, retreat_resets_felblade=False):
        self.keys = keys
        self.retreat_resets_felblade = retreat_resets_felblade
        self.keyboard = keyboard or Keyboard()
        self.manual_keys = set(keys.values()).union(CONTROL_KEYS)
        self.lock = threading.Lock()
        self.stopping = threading.Event()
        self.worker = None
        self.events = deque(maxlen=128)
        self.target = (0, 0)
        self.hotkey_unavailable = False
        self.latest = None
        self.active = False
        self.fence = self.keyboard.now()
        self.last_capture = 0
        self.seen = 0
        self.status = "YOLO 待命"
        self.eye_until = 0.
        self.armed_at = self.fence
        self.reset_sequence()

    def start(self):
        self.worker = threading.Thread(target=self.run, name="Havoc YOLO", daemon=True)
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

    def record(self, event, **more):
        self.events.append(dict(event="yolo_" + event, seq=self.seen, **more))

    def reset_sequence(self):
        self.pending_eye = ""
        self.eye_queue_end = None
        self.manual_meta = False
        self.return_phase = ""
        self.return_started = 0.
        self.return_due = 0.
        self.return_since = 0.
        self.return_attempts = 0
        self.return_blocked = False
        self.return_retry_frame = None
        self.return_reset_seen = False
        self.jump_seen = False
        self.return_observed_at = 0.
        self.return_first_tap = None
        self.last_felblade_seconds = None
        self.manual_felblade_at = None
        self.last_retreat_up = None

    def start_return(self, stamp, source):
        self.return_phase = "wait"
        self.return_started = stamp
        self.return_due = stamp + RETURN_DELAY if source == "auto_key" else 0.
        self.return_since = stamp
        self.manual_felblade_at = None
        self.return_attempts = 0
        self.return_blocked = False
        self.return_retry_frame = None
        self.return_reset_seen = False
        self.jump_seen = source == "visible_cooldown"
        self.return_observed_at = stamp
        self.return_first_tap = None
        self.status = "YOLO 开 · 邪能之刃回位"
        self.record("return_begin", source=source)

    def finish_return(self, event):
        if self.return_phase == "sent":
            self.fence = max(self.fence, self.return_since + PANEL_REFRESH)
        self.return_phase = ""
        self.return_blocked = False
        self.return_retry_frame = None
        self.status = "YOLO 开启"
        self.record(event)

    def observe_sequence(self, frame):
        facts = frame.facts
        context = facts.get("player.input_context")
        if (context != 1 or facts.get("target.attackable") is not True
                or facts.get("player.channeling") is True
                or facts.get("cooldown.eye_beam.up") is False):
            self.pending_eye = ""
        if context == 0:
            self.reset_sequence()
            return
        if self.return_phase and frame.captured - self.return_observed_at > RETURN_LOST_AFTER:
            # A stale reset cannot authorize a gap closer after losing the
            # panel, spending time in chat, or leaving the previous target.
            self.finish_return("return_observation_lost")
            self.last_retreat_up = None
        if context != 1:
            return
        retreat = facts.get("cooldown.vengeful_retreat.up")
        felblade = facts.get("cooldown.felblade.up")
        cooling = retreat is False and (facts.get("cooldown.vengeful_retreat.remains") or 0) > 2
        retreat_started = self.last_retreat_up is True and cooling
        if retreat_started and not self.return_phase:
            self.start_return(frame.captured, "visible_cooldown")
        if self.return_phase and frame.captured >= self.return_started:
            if facts.get("target.attackable") is True:
                self.return_observed_at = frame.captured
            if cooling:
                self.jump_seen = True
                self.return_reset_seen = self.retreat_resets_felblade
            elif (retreat is True and not self.jump_seen
                  and frame.captured - self.return_started >= RETURN_ACK_WAIT):
                self.finish_return("return_no_retreat_confirmed")
        seconds = facts.get("cooldown.felblade.remains")
        felblade_cooling = felblade is False and (seconds or 0) > 2
        if self.return_phase and frame.captured >= self.return_started and felblade_cooling:
            vk = self.keys.get("felblade")
            manually_pressed = vk is not None and self.keyboard.down(vk)
            if self.manual_felblade_at is not None:
                manually_pressed |= 0 <= frame.captured - self.manual_felblade_at <= 1.
            sent = self.return_first_tap is not None and frame.captured >= self.return_first_tap
            new_cooldown = self.last_felblade_seconds is None or seconds > self.last_felblade_seconds
            if (sent and (not self.return_reset_seen or new_cooldown)) or (manually_pressed and new_cooldown):
                self.finish_return("return_confirmed")
        if (self.return_phase and frame.captured > self.return_since
                and facts.get("target.attackable") is True and facts.get("player.channeling") is False):
            if felblade is True and facts.get("felblade.usable") is False and not self.return_blocked:
                self.return_blocked = True
                self.record("return_blocked")
            # Allow manual movement or a different gap closer to finish recovery.
            # Check a targeted melee attack as well: Felblade can reach farther.
            if ((self.return_blocked or frame.captured - self.return_started >= 2.)
                    and melee_available(facts) and facts.get("felblade.usable") is True):
                self.finish_return("return_melee_restored")
        if retreat is True or (retreat is False and (facts.get("cooldown.vengeful_retreat.remains") or 0) > 2):
            self.last_retreat_up = retreat
        if felblade is True or seconds is not None:
            self.last_felblade_seconds = 0 if felblade is True else seconds
        if self.manual_meta and facts.get("cooldown.metamorphosis.up") is False:
            self.manual_meta = False
            self.status = "YOLO 开启"
            self.record("meta_confirmed")

    def off(self, message):
        if self.active:
            self.record("off", reason=message)
        self.active = False
        self.status = message
        self.latest = None
        self.reset_sequence()

    def invalidate(self, reason, *, disarm=True):
        with self.lock:
            self.pending_eye = ""
            self.last_capture = 0
            self.latest = None
            self.fence = self.keyboard.now()
            if self.active:
                if disarm:
                    self.off("YOLO 已关 · " + reason)
                else:
                    self.status = "YOLO 开 · 等新画面"

    def select_target(self, hwnd, pid):
        if not hwnd or not pid:
            return
        with self.lock:
            if self.target != (hwnd, pid):
                if self.active:
                    self.off("YOLO 已关 · 窗口已变")
                self.latest = None
                self.last_capture = 0
                self.target = (hwnd, pid)

    def offer(self, frame):
        with self.lock:
            if not frame.hwnd or not frame.pid or frame.captured <= self.last_capture:
                self.latest = None
                return
            if self.target != (frame.hwnd, frame.pid) and self.active:
                self.off("YOLO 已关 · 窗口已变")
            self.target = (frame.hwnd, frame.pid)
            self.last_capture = frame.captured
            self.latest = frame
            if self.active and frame.captured > self.armed_at and 0 <= self.keyboard.now() - frame.captured <= MAX_AGE:
                self.seen = frame.seq
                self.observe_sequence(frame)

    def report(self):
        with self.lock:
            events = list(self.events)
            self.events.clear()
            override = ""
            if self.return_phase:
                override = "felblade"
            elif self.manual_meta:
                override = "metamorphosis"
            return ("●" if self.active else "○"), override, events

    def close(self):
        self.stopping.set()
        with self.lock:
            self.off("YOLO 已关")
        if self.worker:
            self.worker.join()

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
            if not self.hotkey_unavailable:
                reason = "小键盘 + 被其他程序占用" if kb.hotkey_error == 1409 else f"Windows 热键注册失败 ({kb.hotkey_error})"
                self.off("YOLO 待命 · " + reason)
                self.record("hotkey_unavailable", error=kb.hotkey_error)
                self.hotkey_unavailable = True
            return
        if self.hotkey_unavailable:
            self.status = "YOLO 待命"
            self.hotkey_unavailable = False
        if presses:
            if kb.foreground(*self.target):
                for _ in range(presses):
                    if self.active:
                        self.off("YOLO 已关")
                    else:
                        self.active = True
                        self.fence = self.armed_at = now
                        if self.latest and 0 <= now - self.latest.captured <= MAX_AGE:
                            self.observe_sequence(self.latest)
                        self.latest = None
                        self.status = "YOLO 开启"
                        self.record("on")
            return
        if not self.active:
            return
        vk = self.keys.get("felblade")
        if self.return_phase and vk is not None and kb.down(vk):
            if self.manual_felblade_at is None:
                self.record("return_manual_key")
            self.manual_felblade_at = now
        if now - self.last_capture > 1.25:
            self.pending_eye = ""
            self.status = "YOLO 开 · 等新画面"
            self.latest = None
            return
        if any(kb.down(key) for key in self.manual_keys):
            self.pending_eye = ""
            eye = self.keys.get("eye_beam")
            guard = .75 if eye and kb.down(eye) else PANEL_REFRESH
            self.fence = max(self.fence, now + guard)
            self.latest = None
            self.status = "YOLO 开 · 手动优先"
            return
        # Keep the newest post-Retreat sample for the input worker's due tick.
        # New frames, manual input and invalidation can replace or discard it.
        if self.return_phase == "wait" and now < self.return_due:
            return
        if self.return_phase == "sent" and now < self.return_since + PANEL_REFRESH:
            return
        followup = self.latest is not None and self.latest is self.return_retry_frame
        if followup and now < self.return_started + RETURN_FOLLOWUP:
            return
        frame, self.latest = self.latest, None
        self.return_retry_frame = None
        if frame is None:
            return
        self.seen = frame.seq
        if (not followup and frame.captured <= self.fence) or not 0 <= now - frame.captured <= MAX_AGE:
            self.status = "YOLO 开 · 等新画面"
            return
        retry_eye = ""
        if frame.captured < self.eye_until:
            action = self.unconfirmed_eye_action(frame)
            if not action:
                self.status = EYE_STATUS
                return
            if action == self.pending_eye:
                retry_eye = action
            elif action != "vengeful_retreat":
                self.record("eye_queue_released", skill=action)
                self.pending_eye = ""
                self.eye_until = 0.
        self.act(frame, retry_eye)

    def unconfirmed_eye_action(self, frame):
        eye, facts = self.pending_eye, frame.facts
        if (not eye or self.return_phase or facts.get("player.channeling") is not False
                or facts.get("cooldown.eye_beam.up") is not True or frame.ready.get(eye) is not True):
            return ""
        gcd = facts.get("gcd.remains")
        if gcd is None:
            return ""
        if self.eye_queue_end is None:
            # The first tap had no known running GCD. Only retry the same Eye
            # on positive evidence that the GCD is now open and no channel began.
            return eye if gcd == 0 and frame.skill == eye else ""
        if frame.skill == eye:
            # An early press may fall outside the game's queue. Retry the same
            # recommendation on a fresh sample without racing a ready Retreat.
            if gcd == 0 or frame.ready.get("vengeful_retreat") is False:
                return eye
        elif gcd == 0 and frame.skill == "vengeful_retreat" and frame.primary == eye:
            if frame.ready.get(frame.skill) is True and melee_available(facts) and self.can_pair_retreat(facts):
                return frame.skill
            return eye
        elif (gcd == 0 and frame.captured >= self.eye_queue_end + PANEL_REFRESH
                and frame.skill == frame.primary and frame.skill != "vengeful_retreat"
                and frame.ready.get(frame.skill) is True):
            # The original GCD has expired, Eye is still available and the
            # current APL has changed. There is no observed channel to protect.
            return frame.skill
        return ""

    def act(self, frame, retry_eye=""):
        facts = frame.facts
        context = facts.get("player.input_context")
        if context != 1:
            self.status = "YOLO 开 · " + CONTEXT.get(context, "输入环境未读清")
            return
        if facts.get("target.attackable") is not True:
            self.status = "YOLO 开 · 等敌对目标"
            return
        channel = facts.get("player.channeling")
        if channel is not False:
            self.status = "YOLO 开 · " + ("引导中" if channel else "引导未读清")
            return
        skill = "felblade" if self.return_phase else (retry_eye or frame.skill)
        ready = frame.ready.get(skill) is True
        if self.return_phase:
            self.status = "YOLO 开 · 等邪能之刃回位"
            if not self.jump_seen and facts.get("cooldown.vengeful_retreat.up") is True:
                self.status = "YOLO 开 · 等回避确认"
                return
            ready = ready or self.return_reset_seen
            if not ready and facts.get("cooldown.felblade.up") is True and facts.get("felblade.usable") is False:
                self.status = "YOLO 回位 · 手动突进或靠近，回到近战后继续"
        elif skill == "vengeful_retreat" and not self.can_pair_retreat(facts):
            self.status = "YOLO 开 · 回避等邪能之刃"
            return
        elif self.manual_meta or (skill == "metamorphosis" and frame.ready.get(skill) is True):
            if not self.manual_meta:
                self.manual_meta = True
                self.record("meta_manual")
            self.status = "YOLO 暂停 · 手动按恶魔变形并选落点"
            return
        if not skill or not ready:
            if not self.return_phase:
                self.status = "YOLO 开启"
            return
        vk = self.keys.get(skill)
        if vk is None:
            self.status = "YOLO 开 · 此键手动"
            return
        if self.stopping.is_set() or self.keyboard.plus_pending() or self.keyboard.down(PLUS) or any(
                self.keyboard.down(key) for key in self.manual_keys):
            return
        try:
            if not self.keyboard.tap(frame.hwnd, frame.pid, vk):
                self.off("YOLO 已关 · 已切窗")
                return
        except OSError as exc:
            self.off("YOLO 已关 · " + str(exc))
            return
        sent_at = self.keyboard.now()
        # Normal actions need a refreshed panel; return spacing is enforced
        # by the worker, independently of the visual sampling interval.
        self.fence = sent_at if self.return_phase else sent_at + PANEL_REFRESH
        self.status = "YOLO 开启"
        self.record("tap", skill=skill, vk=vk, sentMonotonicMs=round(sent_at * 1000))
        if skill in EYES:
            remaining = facts.get("gcd.remains")
            self.pending_eye = skill
            # Remaining GCD is measured in the captured frame. The channel
            # guard itself still starts at the physical key event.
            self.eye_queue_end = frame.captured + remaining if remaining is not None and remaining > 0 else None
            if retry_eye:
                self.record("eye_retry", skill=skill)
            self.eye_until = sent_at + EYE_HOLD
            self.status = EYE_STATUS
        elif skill == "vengeful_retreat":
            self.pending_eye = ""
            self.eye_until = 0.
            self.start_return(sent_at, "auto_key")
        elif self.return_phase:
            self.return_phase = "sent"
            self.return_since = sent_at
            self.return_attempts += 1
            if self.return_attempts == 1:
                self.return_first_tap = sent_at
                # Cover the movement lock ending between two 500 ms samples.
                # Any intervening frame or input cancellation replaces latest.
                if self.return_reset_seen and sent_at < self.return_started + RETURN_FOLLOWUP:
                    self.latest = self.return_retry_frame = frame
            self.status = ("YOLO 开 · 回位未确认，检查面向和路径" if self.return_attempts >= 3
                           else "YOLO 开 · 等回位确认")

    def defer_retreat(self, primary, auxiliary, facts):
        # A queued Glaive can still be lit. Re-evaluate Retreat on the first
        # frame after Glaive is spent, before starting a new movement pair.
        return (self.active and auxiliary == "vengeful_retreat"
                and (primary == "reavers_glaive" or not self.can_pair_retreat(facts)))

    def can_pair_retreat(self, facts):
        if not self.keys.get("felblade") or facts.get("felblade.usable") is not True:
            return False
        if facts.get("cooldown.felblade.up") is True:
            return True
        countdown = facts.get("felblade.countdown")
        if not self.retreat_resets_felblade or countdown is None:
            return False
        # Unhindered Assault resets a running cooldown when Retreat succeeds.
        # Use that reset from visible melee reach; the return still needs its
        # own fresh post-jump evidence before we can send Felblade.
        return countdown <= 1 or melee_available(facts)

