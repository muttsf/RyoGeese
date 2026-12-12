"""Foreground keyboard I/O for the explicitly unlocked Havoc session."""
import ctypes as ct
from ctypes import wintypes as w
import re

PLUS = 0x6B  # VK_ADD, separate from the main keyboard +
HOTKEY_ID = 0x5247
WM_HOTKEY = 0x0312


def binding(text):
    key = text.strip().upper()
    if not key:
        return None
    # US/Chinese PC layout: the physical key immediately left of the top-row 1.
    if key in ("`", "·", "~", "～", "｀"):
        return 0xC0
    if re.fullmatch(r"[A-Z0-9]", key):
        return ord(key)
    if re.fullmatch(r"F(?:[1-9]|1[0-2])", key):
        return 0x6F + int(key[1:])
    match = re.fullmatch(r"(?:NUMPAD|NUM)([0-9])", key)
    if match:
        return 0x60 + int(match[1])
    raise ValueError("支持字母、数字、1 左边的键、F1–F12 和 Num0–Num9；小键盘 + 用于开关。")


def bindings(keys, labels=None):
    result = {}
    used = set()
    for skill, key in keys.items():
        try:
            vk = binding(key)
        except ValueError as exc:
            raise ValueError(f"{(labels or {}).get(skill, skill)} 的键位「{key}」无效。{exc}") from exc
        if vk is None:
            continue
        if vk in used:
            raise ValueError(f"YOLO 技能键重复 · {key}")
        used.add(vk)
        result[skill] = vk
    return result


class KeyboardInput(ct.Structure):
    _fields_ = [("vk", w.WORD), ("scan", w.WORD), ("flags", w.DWORD),
                ("time", w.DWORD), ("extra", ct.c_size_t)]


class MouseInput(ct.Structure):
    _fields_ = [("x", w.LONG), ("y", w.LONG), ("data", w.DWORD),
                ("flags", w.DWORD), ("time", w.DWORD), ("extra", ct.c_size_t)]


class InputData(ct.Union):
    _fields_ = [("keyboard", KeyboardInput), ("mouse", MouseInput)]


class Input(ct.Structure):
    _fields_ = [("type", w.DWORD), ("data", InputData)]


class Keyboard:
    def __init__(self):
        self.user = ct.WinDLL("user32", use_last_error=True)
        self.user.GetForegroundWindow.restype = w.HWND
        self.user.GetWindowThreadProcessId.argtypes = [w.HWND, ct.POINTER(w.DWORD)]
        self.user.GetAsyncKeyState.argtypes = [ct.c_int]
        self.user.GetAsyncKeyState.restype = w.SHORT
        self.user.SendInput.argtypes = [w.UINT, ct.POINTER(Input), ct.c_int]
        self.user.SendInput.restype = w.UINT
        self.user.RegisterHotKey.argtypes = [w.HWND, ct.c_int, w.UINT, w.UINT]
        self.user.UnregisterHotKey.argtypes = [w.HWND, ct.c_int]
        self.user.PeekMessageW.argtypes = [ct.POINTER(w.MSG), w.HWND, w.UINT, w.UINT, w.UINT]
        self.plus_registered = False
        self.next_register = 0.
        self.hotkey_error = 0
        self.kernel = ct.WinDLL("kernel32")
        self.frequency = ct.c_longlong()
        self.kernel.QueryPerformanceFrequency(ct.byref(self.frequency))

    def now(self):
        # Same absolute QPC epoch used by WGC SystemRelativeTime.
        ticks = ct.c_longlong()
        self.kernel.QueryPerformanceCounter(ct.byref(ticks))
        return ticks.value / self.frequency.value

    def _plus_message(self, message, remove):
        return self.user.PeekMessageW(ct.byref(message), w.HWND(-1), WM_HOTKEY, WM_HOTKEY, int(remove))

    def release_plus(self):
        # Called only by the owning worker, including its finally block.
        if self.plus_registered:
            self.user.UnregisterHotKey(None, HOTKEY_ID)
            self.plus_registered = False
            message = w.MSG()
            while self._plus_message(message, True):
                pass
        self.next_register = 0.

    def plus_presses(self, focused, now):
        if not focused:
            self.release_plus()
            return 0
        if not self.plus_registered:
            if now < self.next_register:
                return None
            # The worker registers bare VK_ADD on its thread only while the game has focus.
            if not self.user.RegisterHotKey(None, HOTKEY_ID, 0x4000, PLUS):
                self.hotkey_error = ct.get_last_error()
                self.next_register = now + 1
                return None
            self.plus_registered = True
        count = 0
        message = w.MSG()
        while self._plus_message(message, True):
            if message.wParam == HOTKEY_ID and ((message.lParam >> 16) & 0xFFFF) == PLUS:
                count += 1
        return count

    def plus_pending(self):
        return bool(self._plus_message(w.MSG(), False))

    def down(self, vk):
        return bool(self.user.GetAsyncKeyState(vk) & 0x8000)

    def foreground(self, hwnd, pid):
        if not hwnd or self.user.GetForegroundWindow() != hwnd:
            return False
        actual = w.DWORD()
        self.user.GetWindowThreadProcessId(hwnd, ct.byref(actual))
        return pid == actual.value

    def tap(self, hwnd, pid, vk):
        scan = 0x29 if vk == 0xC0 else self.user.MapVirtualKeyW(vk, 0)
        if not scan:
            raise OSError("找不到按键扫描码")
        if 0x60 <= vk <= 0x69 and not self.user.GetKeyState(0x90) & 1:
            raise OSError("请打开 Num Lock 后重新开启")
        events = (Input * 2)()
        for i, flags in enumerate((8, 10)):  # SCANCODE, then SCANCODE | KEYUP
            events[i].type = 1
            events[i].data.keyboard = KeyboardInput(0, scan, flags, 0, 0)
        if not self.foreground(hwnd, pid):
            return False
        sent = self.user.SendInput(2, events, ct.sizeof(Input))
        if sent != 2:
            if sent == 1:
                self.user.SendInput(1, ct.byref(events[1]), ct.sizeof(Input))
            raise OSError("Windows 按键发送失败")
        return True
