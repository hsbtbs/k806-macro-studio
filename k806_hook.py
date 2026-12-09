"""
Windows Low-Level Keyboard & Mouse Hook (WH_KEYBOARD_LL / WH_MOUSE_LL) in pure ctypes.
Provides two effortless capture modes:
  1. MacroRecorder: captures real-time key/mouse press & release sequences with accurate ms timing.
  2. ShortcutCapturer: captures a single key or modifier+key chord (e.g. Ctrl+Shift+S, Alt+F4)
     while optionally swallowing the keys so binding Alt+F4 or Win+D doesn't trigger Windows actions.
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import threading
import time
from typing import Callable, List, Optional, Set, Tuple

from k806_hid import (
    HID_MOUSE_LEFT,
    HID_MOUSE_MIDDLE,
    HID_MOUSE_RIGHT,
    HID_MOUSE_WHEEL,
    MODIFIER_HIDS,
    VK_TO_HID,
)

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

WH_KEYBOARD_LL = 13
WH_MOUSE_LL = 14

WM_KEYDOWN = 0x0100
WM_KEYUP = 0x0101
WM_SYSKEYDOWN = 0x0104
WM_SYSKEYUP = 0x0105

WM_LBUTTONDOWN = 0x0201
WM_LBUTTONUP = 0x0202
WM_RBUTTONDOWN = 0x0204
WM_RBUTTONUP = 0x0205
WM_MBUTTONDOWN = 0x0207
WM_MBUTTONUP = 0x0208
WM_MOUSEWHEEL = 0x020A

WM_QUIT = 0x0012
LLKHF_EXTENDED = 0x01
LLKHF_INJECTED = 0x10

LRESULT = ctypes.c_ssize_t
WPARAM = ctypes.c_size_t
LPARAM = ctypes.c_ssize_t
HHOOK = ctypes.c_void_p

HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, WPARAM, LPARAM)


class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [
        ("vkCode", wt.DWORD),
        ("scanCode", wt.DWORD),
        ("flags", wt.DWORD),
        ("time", wt.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class POINT(ctypes.Structure):
    _fields_ = [("x", wt.LONG), ("y", wt.LONG)]


class MSLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [
        ("pt", POINT),
        ("mouseData", wt.DWORD),
        ("flags", wt.DWORD),
        ("time", wt.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


user32.SetWindowsHookExW.restype = HHOOK
user32.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, wt.HINSTANCE, wt.DWORD]
user32.UnhookWindowsHookEx.restype = wt.BOOL
user32.UnhookWindowsHookEx.argtypes = [HHOOK]
user32.CallNextHookEx.restype = LRESULT
user32.CallNextHookEx.argtypes = [HHOOK, ctypes.c_int, WPARAM, LPARAM]
user32.GetMessageW.restype = wt.BOOL
user32.GetMessageW.argtypes = [ctypes.POINTER(wt.MSG), wt.HWND, wt.UINT, wt.UINT]
user32.PostThreadMessageW.restype = wt.BOOL
user32.PostThreadMessageW.argtypes = [wt.DWORD, wt.UINT, WPARAM, LPARAM]
kernel32.GetCurrentThreadId.restype = wt.DWORD


def vk_struct_to_hid(vk: int, flags: int) -> Optional[int]:
    if vk == 0x0D and (flags & LLKHF_EXTENDED):
        return 0x58  # NumEnter
    return VK_TO_HID.get(vk)


class MacroRecorder:
    """
    Records live keyboard (and optionally mouse) events on a dedicated Windows hook thread.
    Calls `on_event(kind, hid_code, timestamp_sec)` for each captured event.
    """

    def __init__(
        self,
        on_event: Callable[[str, int, float], None],
        capture_mouse: bool = False,
        ignore_rect_provider: Optional[Callable[[], Optional[Tuple[int, int, int, int]]]] = None,
        stop_vk: Optional[int] = None,
        on_stop_key: Optional[Callable[[], None]] = None,
    ) -> None:
        self.on_event = on_event
        self.capture_mouse = capture_mouse
        self.ignore_rect_provider = ignore_rect_provider
        self.stop_vk = stop_vk
        self.on_stop_key = on_stop_key

        self._thread: Optional[threading.Thread] = None
        self._thread_id: Optional[int] = None
        self._running = False
        self._held: Set[int] = set()
        self._kb_proc = None
        self._ms_proc = None
        self._ready = threading.Event()

    @property
    def is_recording(self) -> bool:
        return self._running

    def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._held.clear()
        self._ready.clear()
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()
        self._ready.wait(timeout=1.0)

    def stop(self) -> None:
        if not self._running:
            return
        self._running = False
        tid = self._thread_id
        if tid:
            user32.PostThreadMessageW(tid, WM_QUIT, 0, 0)
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.0)
        self._thread = None
        self._thread_id = None

    def _point_in_ignore_rect(self, x: int, y: int) -> bool:
        if not self.ignore_rect_provider:
            return False
        rect = self.ignore_rect_provider()
        if not rect:
            return False
        x1, y1, x2, y2 = rect
        return x1 <= x <= x2 and y1 <= y <= y2

    def _run_loop(self) -> None:
        self._thread_id = kernel32.GetCurrentThreadId()
        kb_hook = None
        ms_hook = None

        def kb_callback(nCode: int, wParam: int, lParam: int) -> int:
            if nCode >= 0 and self._running:
                info = ctypes.cast(lParam, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
                if not (info.flags & LLKHF_INJECTED):
                    is_down = wParam in (WM_KEYDOWN, WM_SYSKEYDOWN)
                    is_up = wParam in (WM_KEYUP, WM_SYSKEYUP)
                    if self.stop_vk and info.vkCode == self.stop_vk:
                        if is_down and self.on_stop_key:
                            self._running = False
                            self.on_stop_key()
                            user32.PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0)
                        return 1
                    hid = vk_struct_to_hid(info.vkCode, info.flags)
                    if hid is not None:
                        now = time.perf_counter()
                        if is_down:
                            # Skip Windows OS auto-repeat while key is held down
                            if hid not in self._held:
                                self._held.add(hid)
                                self.on_event("down", hid, now)
                        elif is_up:
                            if hid in self._held:
                                self._held.discard(hid)
                            self.on_event("up", hid, now)
            return user32.CallNextHookEx(kb_hook, nCode, wParam, lParam)

        def ms_callback(nCode: int, wParam: int, lParam: int) -> int:
            if nCode >= 0 and self._running:
                info = ctypes.cast(lParam, ctypes.POINTER(MSLLHOOKSTRUCT)).contents
                if not self._point_in_ignore_rect(info.pt.x, info.pt.y):
                    now = time.perf_counter()
                    if wParam == WM_LBUTTONDOWN:
                        self.on_event("down", HID_MOUSE_LEFT, now)
                    elif wParam == WM_LBUTTONUP:
                        self.on_event("up", HID_MOUSE_LEFT, now)
                    elif wParam == WM_RBUTTONDOWN:
                        self.on_event("down", HID_MOUSE_RIGHT, now)
                    elif wParam == WM_RBUTTONUP:
                        self.on_event("up", HID_MOUSE_RIGHT, now)
                    elif wParam == WM_MBUTTONDOWN:
                        self.on_event("down", HID_MOUSE_MIDDLE, now)
                    elif wParam == WM_MBUTTONUP:
                        self.on_event("up", HID_MOUSE_MIDDLE, now)
                    elif wParam == WM_MOUSEWHEEL:
                        delta = ctypes.c_short((info.mouseData >> 16) & 0xFFFF).value
                        if delta > 0:
                            self.on_event("wheel_up", HID_MOUSE_WHEEL, now)
                        elif delta < 0:
                            self.on_event("wheel_down", HID_MOUSE_WHEEL, now)
            return user32.CallNextHookEx(ms_hook, nCode, wParam, lParam)

        self._kb_proc = HOOKPROC(kb_callback)
        kb_hook = user32.SetWindowsHookExW(WH_KEYBOARD_LL, self._kb_proc, None, 0)
        if self.capture_mouse:
            self._ms_proc = HOOKPROC(ms_callback)
            ms_hook = user32.SetWindowsHookExW(WH_MOUSE_LL, self._ms_proc, None, 0)

        self._ready.set()
        msg = wt.MSG()
        try:
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                pass
        finally:
            if kb_hook:
                user32.UnhookWindowsHookEx(kb_hook)
            if ms_hook:
                user32.UnhookWindowsHookEx(ms_hook)


class ShortcutCapturer:
    """
    Captures one single key or multi-key shortcut chord (e.g. Ctrl+Shift+S, Win+Shift+S, Alt+F4).
    Swallows keystrokes while listening so binding Alt+F4 or Win+E won't disturb Windows.
    Calls `on_complete(ordered_hid_codes)` as soon as a non-modifier key is released (or all keys up).
    """

    def __init__(
        self,
        on_update: Callable[[List[int]], None],
        on_complete: Callable[[List[int]], None],
        single_key_only: bool = False,
        timeout_sec: float = 10.0,
    ) -> None:
        self.on_update = on_update
        self.on_complete = on_complete
        self.single_key_only = single_key_only
        self.timeout_sec = timeout_sec

        self._thread: Optional[threading.Thread] = None
        self._thread_id: Optional[int] = None
        self._active = False
        self._kb_proc = None
        self._held: Set[int] = set()
        self._pressed_order: List[int] = []
        self._timer: Optional[threading.Timer] = None

    @property
    def is_active(self) -> bool:
        return self._active

    def start(self) -> None:
        if self._active:
            return
        self._active = True
        self._held.clear()
        self._pressed_order.clear()
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()
        self._timer = threading.Timer(self.timeout_sec, self.cancel)
        self._timer.daemon = True
        self._timer.start()

    def cancel(self) -> None:
        if not self._active:
            return
        self._active = False
        if self._timer:
            self._timer.cancel()
            self._timer = None
        tid = self._thread_id
        if tid:
            user32.PostThreadMessageW(tid, WM_QUIT, 0, 0)

    def _finish(self, codes: List[int]) -> None:
        if not self._active:
            return
        self._active = False
        if self._timer:
            self._timer.cancel()
            self._timer = None
        tid = self._thread_id
        if tid:
            user32.PostThreadMessageW(tid, WM_QUIT, 0, 0)
        self.on_complete(codes)

    def _run_loop(self) -> None:
        self._thread_id = kernel32.GetCurrentThreadId()
        kb_hook = None

        def kb_callback(nCode: int, wParam: int, lParam: int) -> int:
            if nCode >= 0 and self._active:
                info = ctypes.cast(lParam, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
                if not (info.flags & LLKHF_INJECTED):
                    is_down = wParam in (WM_KEYDOWN, WM_SYSKEYDOWN)
                    is_up = wParam in (WM_KEYUP, WM_SYSKEYUP)
                    hid = vk_struct_to_hid(info.vkCode, info.flags)
                    if hid is not None:
                        if is_down:
                            if self.single_key_only:
                                self._pressed_order = [hid]
                                self.on_update([hid])
                                self._finish([hid])
                                return 1
                            if hid not in self._pressed_order:
                                self._pressed_order.append(hid)
                            self._held.add(hid)
                            # Keep modifiers ordered before non-modifiers for display
                            ordered = [c for c in self._pressed_order if c in MODIFIER_HIDS] + [
                                c for c in self._pressed_order if c not in MODIFIER_HIDS
                            ]
                            self.on_update(ordered)
                            return 1
                        elif is_up:
                            self._held.discard(hid)
                            if self._pressed_order and (not self._held or hid not in MODIFIER_HIDS):
                                ordered = [c for c in self._pressed_order if c in MODIFIER_HIDS] + [
                                    c for c in self._pressed_order if c not in MODIFIER_HIDS
                                ]
                                self._finish(ordered)
                            return 1
            return user32.CallNextHookEx(kb_hook, nCode, wParam, lParam)

        self._kb_proc = HOOKPROC(kb_callback)
        kb_hook = user32.SetWindowsHookExW(WH_KEYBOARD_LL, self._kb_proc, None, 0)
        msg = wt.MSG()
        try:
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                pass
        finally:
            if kb_hook:
                user32.UnhookWindowsHookEx(kb_hook)


class ProbeKeyListener:
    """
    Listens for and swallows only HID codes in `target_hids` (e.g. F13..F21 during pad calibration).
    Calls `on_press(hid_code)` once per physical press (ignores OS auto-repeat).
    """

    def __init__(self, target_hids: Set[int], on_press: Callable[[int], None]) -> None:
        self.target_hids = set(target_hids)
        self.on_press = on_press
        self._thread: Optional[threading.Thread] = None
        self._thread_id: Optional[int] = None
        self._running = False
        self._held: Set[int] = set()
        self._kb_proc = None
        self._ready = threading.Event()

    def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._held.clear()
        self._ready.clear()
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()
        self._ready.wait(timeout=1.0)

    def stop(self) -> None:
        if not self._running:
            return
        self._running = False
        tid = self._thread_id
        if tid:
            user32.PostThreadMessageW(tid, WM_QUIT, 0, 0)
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.0)
        self._thread = None
        self._thread_id = None

    def _run_loop(self) -> None:
        self._thread_id = kernel32.GetCurrentThreadId()
        kb_hook = None

        def kb_callback(nCode: int, wParam: int, lParam: int) -> int:
            if nCode >= 0 and self._running:
                info = ctypes.cast(lParam, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
                if not (info.flags & LLKHF_INJECTED):
                    hid = vk_struct_to_hid(info.vkCode, info.flags)
                    if hid in self.target_hids:
                        if wParam in (WM_KEYDOWN, WM_SYSKEYDOWN):
                            if hid not in self._held:
                                self._held.add(hid)
                                self.on_press(hid)
                        elif wParam in (WM_KEYUP, WM_SYSKEYUP):
                            self._held.discard(hid)
                        return 1  # Swallow probe key cleanly
            return user32.CallNextHookEx(kb_hook, nCode, wParam, lParam)

        self._kb_proc = HOOKPROC(kb_callback)
        kb_hook = user32.SetWindowsHookExW(WH_KEYBOARD_LL, self._kb_proc, None, 0)
        self._ready.set()
        msg = wt.MSG()
        try:
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                pass
        finally:
            if kb_hook:
                user32.UnhookWindowsHookEx(kb_hook)
