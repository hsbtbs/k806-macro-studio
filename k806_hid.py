"""
K806 / X806 (VID_30FA & PID_1340) Native Windows USB HID Driver & EEPROM Compiler.
Pure Python + ctypes (hid.dll, setupapi.dll, kernel32.dll, winmm.dll) — zero third-party deps.
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import json
import os
import struct
import threading
import time
from dataclasses import dataclass, field, asdict
from typing import Callable, Dict, List, Optional, Tuple

VID = 0x30FA
PID = 0x1340
SUPPORTED_VIDS = (0x30FA, 0x18F8)  # Wuxi Instant / Instant Microelectronics
USAGE_PAGE = 0xFF01
USAGE = 0x0001
REPORT_ID = 0x07

# Default Physical Key (1..8, 2x4 grid left-to-right top-to-bottom, LED button on right) -> 0-based hardware slot index
# Verified against K806 config.ini [KEYMAP] and original factory EEPROM dump:
#   Top row:    Key 1 -> slot 6, Key 2 -> slot 2, Key 3 -> slot 1, Key 4 -> slot 0
#   Bottom row: Key 5 -> slot 8, Key 6 -> slot 5, Key 7 -> slot 4, Key 8 -> slot 3
DEFAULT_KEY_TO_SLOT: Dict[int, int] = {
    1: 6,
    2: 2,
    3: 1,
    4: 0,
    5: 8,
    6: 5,
    7: 4,
    8: 3,
}
# Rotated 180° preset (if user keeps LED button / USB on the left side)
ROTATED_180_KEY_TO_SLOT: Dict[int, int] = {
    1: 3,
    2: 4,
    3: 5,
    4: 8,
    5: 0,
    6: 1,
    7: 2,
    8: 6,
}
KEY_TO_SLOT: Dict[int, int] = dict(DEFAULT_KEY_TO_SLOT)
SLOT_TO_KEY: Dict[int, int] = {v: k for k, v in KEY_TO_SLOT.items()}

USAGE_PAGE_NOTIFY = 0xFF00
USAGE_NOTIFY = 0x0001

# Hardware profile IDs supported by K806 (profile 1 is unused/zeroed by X806 firmware)
PROFILE_IDS = [0, 2, 3]
PROFILE_NAMES = {0: "Profile 1 (Office)", 2: "Profile 2 (Game I)", 3: "Profile 3 (Game II)"}

# Base EEPROM address for each profile's 9 slot action bytes (slots 0..8)
PROFILE_KEYTYPE_BASE = {
    0: 0x0008,  # 0x0008..0x0010
    2: 0x0050,  # 0x0050..0x0058
    3: 0x0060,  # 0x0060..0x0068
}

MACRO_TABLE_BASE = 0x00A0
MACRO_TABLE_SIZE = 0x0230  # 4 profiles * 14 slots * 10 bytes = 560 bytes (0x00A0..0x02CF)
MACRO_DATA_BASE = 0x0400

# Action codes (lower 5 bits of key-type byte; bit 5 = LED reactive on press)
# Verified against X806.exe 0x00413E55..0x00413F08:
#   0x0D = Normal user macro (Play N times / Repeat while held) -> 0x2D with LED reactive
#   0x0E = Single key (when desc[2] != 0) OR Toggle macro (when desc[1] & 0x80) -> 0x2E with LED
#   0x1E/0x1F are ONLY for FPS Gun Recoil / LEFT_MAC (left-button trigger), NOT normal macros!
ACT_DISABLED = 0x00
ACT_MOUSE_LEFT = 0x01
ACT_MOUSE_MIDDLE = 0x02
ACT_MOUSE_RIGHT = 0x03
ACT_MOUSE_BACK = 0x04
ACT_MOUSE_FORWARD = 0x05
ACT_MACRO = 0x0D
ACT_SINGLE_KEY = 0x0E
ACT_MACRO_TOGGLE = 0x0E
ACT_MEDIA = 0x0F
ACT_LEGACY_GUN_MACRO = 0x1E
ACT_LEGACY_GUN_TOGGLE = 0x1F
ACT_PROFILE_1 = 0x17
ACT_PROFILE_2 = 0x18
ACT_PROFILE_3 = 0x19

# Special K806 macro event codes (beyond standard USB HID Keyboard usages 0x04..0xE7)
HID_MOUSE_LEFT = 0xF1
HID_MOUSE_MIDDLE = 0xF2
HID_MOUSE_RIGHT = 0xF3
HID_MOUSE_WHEEL = 0xF8

# Standard Consumer Control usages supported natively by K806 (ACT_MEDIA = 0x0F)
MEDIA_KEYS: Dict[str, Tuple[int, str]] = {
    "vol_up": (0x00E9, "Volume Up"),
    "vol_down": (0x00EA, "Volume Down"),
    "mute": (0x00E2, "Mute Audio"),
    "play_pause": (0x00CD, "Play / Pause"),
    "next_track": (0x00B5, "Next Track"),
    "prev_track": (0x00B6, "Previous Track"),
    "stop": (0x00B7, "Stop Media"),
    "calc": (0x0192, "Calculator"),
    "browser_home": (0x0223, "Browser Home"),
    "media_player": (0x0183, "Media Player"),
    "mail": (0x018A, "Email"),
}
MEDIA_USAGE_TO_ID: Dict[int, str] = {v[0]: k for k, v in MEDIA_KEYS.items()}

MOUSE_DIRECT_KEYS: Dict[str, Tuple[int, str]] = {
    "mouse_left": (ACT_MOUSE_LEFT, "Mouse Left Click"),
    "mouse_right": (ACT_MOUSE_RIGHT, "Mouse Right Click"),
    "mouse_middle": (ACT_MOUSE_MIDDLE, "Mouse Middle Click"),
    "mouse_back": (ACT_MOUSE_BACK, "Mouse Back"),
    "mouse_forward": (ACT_MOUSE_FORWARD, "Mouse Forward"),
    "profile_1": (ACT_PROFILE_1, "Switch to Pad Profile 1"),
    "profile_2": (ACT_PROFILE_2, "Switch to Pad Profile 2"),
    "profile_3": (ACT_PROFILE_3, "Switch to Pad Profile 3"),
}
MOUSE_DIRECT_ACT_TO_ID: Dict[int, str] = {v[0]: k for k, v in MOUSE_DIRECT_KEYS.items()}

# Complete USB HID Usage ID <-> Friendly Name & Windows VK mapping
HID_NAMES: Dict[int, str] = {
    0x00: "Delay",
    # Letters A-Z
    **{0x04 + i: chr(ord("A") + i) for i in range(26)},
    # Top row numbers
    0x1E: "1", 0x1F: "2", 0x20: "3", 0x21: "4", 0x22: "5",
    0x23: "6", 0x24: "7", 0x25: "8", 0x26: "9", 0x27: "0",
    # Control / editing
    0x28: "Enter", 0x29: "Esc", 0x2A: "Backspace", 0x2B: "Tab", 0x2C: "Space",
    0x2D: "-", 0x2E: "=", 0x2F: "[", 0x30: "]", 0x31: "\\",
    0x33: ";", 0x34: "'", 0x35: "`", 0x36: ",", 0x37: ".", 0x38: "/",
    0x39: "CapsLock",
    # F1-F12
    **{0x3A + i: f"F{i + 1}" for i in range(12)},
    0x46: "PrintScreen", 0x47: "ScrollLock", 0x48: "Pause",
    0x49: "Insert", 0x4A: "Home", 0x4B: "PageUp",
    0x4C: "Delete", 0x4D: "End", 0x4E: "PageDown",
    0x4F: "Right", 0x50: "Left", 0x51: "Down", 0x52: "Up",
    # Numpad
    0x53: "NumLock", 0x54: "Num/", 0x55: "Num*", 0x56: "Num-", 0x57: "Num+",
    0x58: "NumEnter",
    0x59: "Num1", 0x5A: "Num2", 0x5B: "Num3", 0x5C: "Num4", 0x5D: "Num5",
    0x5E: "Num6", 0x5F: "Num7", 0x60: "Num8", 0x61: "Num9", 0x62: "Num0",
    0x63: "Num.", 0x65: "Menu",
    # F13-F24 (great for OBS/Discord/AHK hotkeys!)
    **{0x68 + i: f"F{i + 13}" for i in range(12)},
    # Modifiers
    0xE0: "LCtrl", 0xE1: "LShift", 0xE2: "LAlt", 0xE3: "LWin",
    0xE4: "RCtrl", 0xE5: "RShift", 0xE6: "RAlt", 0xE7: "RWin",
    # K806 Mouse opcodes in macros
    HID_MOUSE_LEFT: "Left Click",
    HID_MOUSE_MIDDLE: "Middle Click",
    HID_MOUSE_RIGHT: "Right Click",
    HID_MOUSE_WHEEL: "Mouse Wheel",
}

NAME_TO_HID: Dict[str, int] = {v.lower(): k for k, v in HID_NAMES.items()}

# Windows Virtual Key (VK) -> USB HID Usage ID (matches X806.exe 0x42E1C0)
VK_TO_HID: Dict[int, int] = {
    0x08: 0x2A,  # Backspace
    0x09: 0x2B,  # Tab
    0x0D: 0x28,  # Enter
    0x13: 0x48,  # Pause
    0x14: 0x39,  # CapsLock
    0x1B: 0x29,  # Esc
    0x20: 0x2C,  # Space
    0x21: 0x4B,  # PageUp
    0x22: 0x4E,  # PageDown
    0x23: 0x4D,  # End
    0x24: 0x4A,  # Home
    0x25: 0x50,  # Left
    0x26: 0x52,  # Up
    0x27: 0x4F,  # Right
    0x28: 0x51,  # Down
    0x2C: 0x46,  # PrintScreen
    0x2D: 0x49,  # Insert
    0x2E: 0x4C,  # Delete
    0x30: 0x27,  # 0
    **{0x31 + i: 0x1E + i for i in range(9)},   # 1-9
    **{0x41 + i: 0x04 + i for i in range(26)},  # A-Z
    0x5B: 0xE3,  # LWin
    0x5C: 0xE7,  # RWin
    0x5D: 0x65,  # Apps/Menu
    0x60: 0x62,  # Num0
    **{0x61 + i: 0x59 + i for i in range(9)},   # Num1-9
    0x6A: 0x55,  # Num*
    0x6B: 0x57,  # Num+
    0x6D: 0x56,  # Num-
    0x6E: 0x63,  # Num.
    0x6F: 0x54,  # Num/
    **{0x70 + i: 0x3A + i for i in range(12)},  # F1-F12
    **{0x7C + i: 0x68 + i for i in range(12)},  # F13-F24
    0x90: 0x53,  # NumLock
    0x91: 0x47,  # ScrollLock
    0xA0: 0xE1,  # LShift
    0xA1: 0xE5,  # RShift
    0xA2: 0xE0,  # LCtrl
    0xA3: 0xE4,  # RCtrl
    0xA4: 0xE2,  # LAlt
    0xA5: 0xE6,  # RAlt
    # Generic modifier fallbacks
    0x10: 0xE1,
    0x11: 0xE0,
    0x12: 0xE2,
    0xBA: 0x33,  # ;
    0xBB: 0x2E,  # =
    0xBC: 0x36,  # ,
    0xBD: 0x2D,  # -
    0xBE: 0x37,  # .
    0xBF: 0x38,  # /
    0xC0: 0x35,  # `
    0xDB: 0x2F,  # [
    0xDC: 0x31,  # \
    0xDD: 0x30,  # ]
    0xDE: 0x34,  # '
}

# ASCII character -> (hid_usage, needs_shift) for "Type Text" macro generator (US QWERTY)
CHAR_TO_HID: Dict[str, Tuple[int, bool]] = {
    **{chr(ord("a") + i): (0x04 + i, False) for i in range(26)},
    **{chr(ord("A") + i): (0x04 + i, True) for i in range(26)},
    "1": (0x1E, False), "!": (0x1E, True),
    "2": (0x1F, False), "@": (0x1F, True),
    "3": (0x20, False), "#": (0x20, True),
    "4": (0x21, False), "$": (0x21, True),
    "5": (0x22, False), "%": (0x22, True),
    "6": (0x23, False), "^": (0x23, True),
    "7": (0x24, False), "&": (0x24, True),
    "8": (0x25, False), "*": (0x25, True),
    "9": (0x26, False), "(": (0x26, True),
    "0": (0x27, False), ")": (0x27, True),
    "\n": (0x28, False), "\t": (0x2B, False), " ": (0x2C, False),
    "-": (0x2D, False), "_": (0x2D, True),
    "=": (0x2E, False), "+": (0x2E, True),
    "[": (0x2F, False), "{": (0x2F, True),
    "]": (0x30, False), "}": (0x30, True),
    "\\": (0x31, False), "|": (0x31, True),
    ";": (0x33, False), ":": (0x33, True),
    "'": (0x34, False), '"': (0x34, True),
    "`": (0x35, False), "~": (0x35, True),
    ",": (0x36, False), "<": (0x36, True),
    ".": (0x37, False), ">": (0x37, True),
    "/": (0x38, False), "?": (0x38, True),
}

MODIFIER_HIDS = {0xE0, 0xE1, 0xE2, 0xE3, 0xE4, 0xE5, 0xE6, 0xE7}


def hid_name(code: int) -> str:
    return HID_NAMES.get(code, f"0x{code:02X}")


@dataclass
class MacroEvent:
    """One atomic action inside a hardware macro."""
    kind: str       # 'down', 'up', 'delay', 'wheel_up', 'wheel_down'
    code: int       # HID usage ID (or 0xF1..0xF3 mouse, 0x00 for delay, 0xF8 for wheel)
    delay_ms: int = 16  # Wait AFTER this event (rounded to 4ms hardware ticks; >= 4ms)
    count: int = 1      # Only for wheel_up / wheel_down

    def label(self) -> str:
        if self.kind == "delay":
            return f"Wait {self.delay_ms} ms"
        if self.kind == "wheel_up":
            return f"Scroll Up x{self.count}"
        if self.kind == "wheel_down":
            return f"Scroll Down x{self.count}"
        arrow = "▼ Down" if self.kind == "down" else "▲ Up"
        return f"{arrow}  {hid_name(self.code)}"


@dataclass
class KeyBinding:
    """Configuration for a single physical key (1..8) on a profile."""
    mode: str = "single"            # 'single', 'macro', 'media', 'mouse', 'disabled'
    label: str = ""                 # Optional friendly display label
    hid_code: int = 0x1E            # Used when mode == 'single'
    media_id: str = "play_pause"    # Used when mode == 'media'
    mouse_id: str = "mouse_left"    # Used when mode == 'mouse'
    events: List[MacroEvent] = field(default_factory=list)  # Used when mode == 'macro'
    loop_mode: int = 0              # 0 = play repeat_count times, 1 = hold to repeat, 2 = toggle
    repeat_count: int = 1           # Used when loop_mode == 0 (1..65535)
    led_reactive: bool = True       # Bit 5 of key-type byte (LED reacts when key pressed)
    source_text: str = ""           # Optional saved source text if built via Type Text

    def summary(self) -> str:
        if self.label.strip():
            return self.label.strip()
        if self.mode == "disabled":
            return "Disabled"
        if self.mode == "single":
            return f"Key: {hid_name(self.hid_code)}"
        if self.mode == "media":
            return MEDIA_KEYS.get(self.media_id, (0, self.media_id))[1]
        if self.mode == "mouse":
            return MOUSE_DIRECT_KEYS.get(self.mouse_id, (0, self.mouse_id))[1]
        if self.mode == "macro":
            if self.source_text:
                preview = self.source_text.replace("\n", "↵")
                if len(preview) > 16:
                    preview = preview[:15] + "…"
                return f'"{preview}"'
            # Check if it looks like a clean chord (modifiers down, key down, key up, modifiers up)
            chord = detect_chord_label(self.events)
            if chord:
                return chord
            return f"Macro ({len(self.events)} steps)"
        return "Unset"

    def to_dict(self) -> dict:
        return {
            "mode": self.mode,
            "label": self.label,
            "hid_code": self.hid_code,
            "media_id": self.media_id,
            "mouse_id": self.mouse_id,
            "events": [asdict(e) for e in self.events],
            "loop_mode": self.loop_mode,
            "repeat_count": self.repeat_count,
            "led_reactive": self.led_reactive,
            "source_text": self.source_text,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "KeyBinding":
        evs = [MacroEvent(**e) for e in d.get("events", [])]
        return cls(
            mode=d.get("mode", "single"),
            label=d.get("label", ""),
            hid_code=int(d.get("hid_code", 0x1E)),
            media_id=d.get("media_id", "play_pause"),
            mouse_id=d.get("mouse_id", "mouse_left"),
            events=evs,
            loop_mode=int(d.get("loop_mode", 0)),
            repeat_count=max(1, min(65535, int(d.get("repeat_count", 1)))),
            led_reactive=bool(d.get("led_reactive", True)),
            source_text=d.get("source_text", ""),
        )


def detect_chord_label(events: List[MacroEvent]) -> Optional[str]:
    """If events form a simple shortcut chord like Ctrl+Shift+S, return 'Ctrl+Shift+S'."""
    if not events or len(events) > 10 or len(events) % 2 != 0:
        return None
    half = len(events) // 2
    downs = events[:half]
    ups = events[half:]
    if not all(e.kind == "down" for e in downs) or not all(e.kind == "up" for e in ups):
        return None
    if {e.code for e in downs} != {e.code for e in ups}:
        return None
    short_mod = {
        0xE0: "Ctrl", 0xE4: "RCtrl",
        0xE1: "Shift", 0xE5: "RShift",
        0xE2: "Alt", 0xE6: "RAlt",
        0xE3: "Win", 0xE7: "RWin",
    }
    parts = [short_mod.get(e.code, hid_name(e.code)) for e in downs]
    return "+".join(parts)


def build_chord_events(codes: List[int], hold_ms: int = 20) -> List[MacroEvent]:
    """Build clean press-all -> release-reverse-order macro events for a key chord."""
    evs: List[MacroEvent] = []
    for c in codes:
        evs.append(MacroEvent("down", c, hold_ms))
    for c in reversed(codes):
        evs.append(MacroEvent("up", c, hold_ms))
    return evs


def build_text_events(text: str, key_delay_ms: int = 16, press_enter: bool = False) -> Tuple[List[MacroEvent], List[str]]:
    """Convert an ASCII string into K806 HID macro events. Returns (events, unsupported_chars)."""
    evs: List[MacroEvent] = []
    unsupported: List[str] = []
    shift_held = False
    d = max(8, int(key_delay_ms))

    def release_shift():
        nonlocal shift_held
        if shift_held:
            evs.append(MacroEvent("up", 0xE1, d))
            shift_held = False

    for ch in text:
        if ch == "\r":
            continue
        info = CHAR_TO_HID.get(ch)
        if not info:
            if ch not in unsupported:
                unsupported.append(ch)
            continue
        code, need_shift = info
        if need_shift and not shift_held:
            evs.append(MacroEvent("down", 0xE1, d))
            shift_held = True
        elif not need_shift and shift_held:
            release_shift()
        evs.append(MacroEvent("down", code, d))
        evs.append(MacroEvent("up", code, d))

    release_shift()
    if press_enter:
        evs.append(MacroEvent("down", 0x28, d))
        evs.append(MacroEvent("up", 0x28, d))
    return evs, unsupported


def default_profile_bindings() -> Dict[int, KeyBinding]:
    """Default K806 factory bindings: Keys 1..8 -> digits '1'..'8'."""
    return {
        k: KeyBinding(mode="single", hid_code=0x1E + (k - 1), led_reactive=True)
        for k in range(1, 9)
    }


def encode_macro_payload(
    events: List[MacroEvent],
    loop_mode: int = 0,
    repeat_count: int = 1,
    tick_ms: int = 4,
) -> Tuple[bytes, int]:
    """
    Encode a list of MacroEvents into K806 hardware EEPROM payload bytes (8-byte padded).
    Returns (payload_bytes, total_event_units).
    Matches X806.exe 0x00415F16..0x00416455 bit-for-bit!
    """
    rep = 1 if loop_mode in (1, 2) else max(1, min(65535, int(repeat_count)))
    buf = bytearray(struct.pack("<H", rep))
    units = 0

    for ev in events:
        d_ms = max(tick_ms, min(10000, int(ev.delay_ms)))
        ticks = max(1, d_ms // tick_ms)
        extra_127 = 0
        rem = ticks
        if ticks > 127:
            extra_127 = ticks // 127
            rem = ticks % 127
            if rem < 1:
                rem = 1

        if ev.kind == "down":
            buf.append(0x80 | (rem & 0x7F))
            buf.append(ev.code & 0xFF)
            units += 1
        elif ev.kind == "up":
            buf.append(rem & 0x7F)
            buf.append(ev.code & 0xFF)
            units += 1
        elif ev.kind == "delay":
            buf.append(rem & 0x7F)
            buf.append(0x00)
            units += 1
        elif ev.kind in ("wheel_down", "wheel_up"):
            flag = 0x80 if ev.kind == "wheel_down" else 0x00
            buf.append(flag | (rem & 0x7F))
            buf.append(HID_MOUSE_WHEEL)
            buf.append(max(1, min(255, int(ev.count))))
            buf.append(0x00)
            units += 2

        for _ in range(extra_127):
            buf.append(0x7F)
            buf.append(0x00)
            units += 1

    # Pad to 8-byte boundary
    rem8 = len(buf) % 8
    if rem8:
        buf.extend(b"\x00" * (8 - rem8))
    return bytes(buf), units


def decode_macro_payload(payload: bytes, event_units: int, tick_ms: int = 4) -> Tuple[List[MacroEvent], int]:
    """
    Decode raw K806 hardware EEPROM macro payload back into (events, repeat_count).
    Recombines [0x7F, 0x00] long-delay continuation chunks automatically.
    """
    if len(payload) < 2:
        return [], 1
    repeat_count = struct.unpack_from("<H", payload, 0)[0]
    events: List[MacroEvent] = []
    pos = 2
    u = 0
    while u < event_units and pos + 1 < len(payload):
        b0 = payload[pos]
        b1 = payload[pos + 1]
        is_down = bool(b0 & 0x80)
        ticks = b0 & 0x7F
        d_ms = max(tick_ms, ticks * tick_ms)

        if b1 == HID_MOUSE_WHEEL and pos + 3 < len(payload):
            cnt = payload[pos + 2] or 1
            events.append(MacroEvent("wheel_down" if is_down else "wheel_up", HID_MOUSE_WHEEL, d_ms, cnt))
            pos += 4
            u += 2
        elif b1 == 0xF6 and pos + 5 < len(payload):
            # Mouse move (6 bytes) — skip cleanly
            pos += 6
            u += 3
        elif b1 == 0x00:
            # Delay continuation or standalone delay
            if events:
                events[-1].delay_ms += d_ms
            else:
                events.append(MacroEvent("delay", 0x00, d_ms))
            pos += 2
            u += 1
        else:
            events.append(MacroEvent("down" if is_down else "up", b1, d_ms))
            pos += 2
            u += 1
    return events, max(1, repeat_count)


# ---------------------------------------------------------------------------
# Low-level Windows HID / SetupAPI / WinMM bindings
# ---------------------------------------------------------------------------

class _GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", ctypes.c_ulong),
        ("Data2", ctypes.c_ushort),
        ("Data3", ctypes.c_ushort),
        ("Data4", ctypes.c_ubyte * 8),
    ]


class _SP_DEVICE_INTERFACE_DATA(ctypes.Structure):
    _fields_ = [
        ("cbSize", wt.DWORD),
        ("InterfaceClassGuid", _GUID),
        ("Flags", wt.DWORD),
        ("Reserved", ctypes.c_void_p),
    ]


class _HIDD_ATTRIBUTES(ctypes.Structure):
    _fields_ = [
        ("Size", wt.ULONG),
        ("VendorID", wt.USHORT),
        ("ProductID", wt.USHORT),
        ("VersionNumber", wt.USHORT),
    ]


class _HIDP_CAPS(ctypes.Structure):
    _fields_ = [
        ("Usage", wt.USHORT),
        ("UsagePage", wt.USHORT),
        ("InputReportByteLength", wt.USHORT),
        ("OutputReportByteLength", wt.USHORT),
        ("FeatureReportByteLength", wt.USHORT),
        ("Reserved", wt.USHORT * 17),
        ("NumberLinkCollectionNodes", wt.USHORT),
        ("NumberInputButtonCaps", wt.USHORT),
        ("NumberInputValueCaps", wt.USHORT),
        ("NumberInputDataIndices", wt.USHORT),
        ("NumberOutputButtonCaps", wt.USHORT),
        ("NumberOutputValueCaps", wt.USHORT),
        ("NumberOutputDataIndices", wt.USHORT),
        ("NumberFeatureButtonCaps", wt.USHORT),
        ("NumberFeatureValueCaps", wt.USHORT),
        ("NumberFeatureDataIndices", wt.USHORT),
    ]


_hid = ctypes.windll.hid
_setupapi = ctypes.windll.setupapi
_kernel32 = ctypes.windll.kernel32
_kernel32_le = ctypes.WinDLL("kernel32", use_last_error=True)
_winmm = ctypes.windll.winmm

_setupapi.SetupDiGetClassDevsW.restype = ctypes.c_void_p
_setupapi.SetupDiGetClassDevsW.argtypes = [ctypes.POINTER(_GUID), wt.LPCWSTR, wt.HWND, wt.DWORD]
_setupapi.SetupDiEnumDeviceInterfaces.argtypes = [
    ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(_GUID), wt.DWORD, ctypes.POINTER(_SP_DEVICE_INTERFACE_DATA)
]
_setupapi.SetupDiGetDeviceInterfaceDetailW.argtypes = [
    ctypes.c_void_p, ctypes.POINTER(_SP_DEVICE_INTERFACE_DATA), ctypes.c_void_p, wt.DWORD, ctypes.POINTER(wt.DWORD), ctypes.c_void_p
]
_setupapi.SetupDiDestroyDeviceInfoList.argtypes = [ctypes.c_void_p]

class _OVERLAPPED(ctypes.Structure):
    _fields_ = [
        ("Internal", ctypes.c_size_t),
        ("InternalHigh", ctypes.c_size_t),
        ("Offset", wt.DWORD),
        ("OffsetHigh", wt.DWORD),
        ("hEvent", ctypes.c_void_p),
    ]


_kernel32.CreateFileW.restype = ctypes.c_void_p
_kernel32.CreateFileW.argtypes = [wt.LPCWSTR, wt.DWORD, wt.DWORD, ctypes.c_void_p, wt.DWORD, wt.DWORD, ctypes.c_void_p]
_kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
_kernel32_le.ReadFile.restype = wt.BOOL
_kernel32_le.ReadFile.argtypes = [ctypes.c_void_p, ctypes.c_void_p, wt.DWORD, ctypes.POINTER(wt.DWORD), ctypes.POINTER(_OVERLAPPED)]
_kernel32.GetOverlappedResult.restype = wt.BOOL
_kernel32.GetOverlappedResult.argtypes = [ctypes.c_void_p, ctypes.POINTER(_OVERLAPPED), ctypes.POINTER(wt.DWORD), wt.BOOL]
_kernel32.CancelIoEx.restype = wt.BOOL
_kernel32.CancelIoEx.argtypes = [ctypes.c_void_p, ctypes.POINTER(_OVERLAPPED)]
_kernel32.CreateEventW.restype = ctypes.c_void_p
_kernel32.CreateEventW.argtypes = [ctypes.c_void_p, wt.BOOL, wt.BOOL, wt.LPCWSTR]
_kernel32.SetEvent.restype = wt.BOOL
_kernel32.SetEvent.argtypes = [ctypes.c_void_p]
_kernel32.ResetEvent.restype = wt.BOOL
_kernel32.ResetEvent.argtypes = [ctypes.c_void_p]
_kernel32.WaitForMultipleObjects.restype = wt.DWORD
_kernel32.WaitForMultipleObjects.argtypes = [wt.DWORD, ctypes.c_void_p, wt.BOOL, wt.DWORD]

_hid.HidD_GetHidGuid.argtypes = [ctypes.POINTER(_GUID)]
_hid.HidD_GetAttributes.argtypes = [ctypes.c_void_p, ctypes.POINTER(_HIDD_ATTRIBUTES)]
_hid.HidD_GetPreparsedData.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
_hid.HidD_FreePreparsedData.argtypes = [ctypes.c_void_p]
_hid.HidP_GetCaps.argtypes = [ctypes.c_void_p, ctypes.POINTER(_HIDP_CAPS)]
_hid.HidD_GetFeature.argtypes = [ctypes.c_void_p, ctypes.c_void_p, wt.ULONG]
_hid.HidD_SetFeature.argtypes = [ctypes.c_void_p, ctypes.c_void_p, wt.ULONG]
_hid.HidD_GetManufacturerString.restype = wt.BOOL
_hid.HidD_GetManufacturerString.argtypes = [ctypes.c_void_p, ctypes.c_void_p, wt.ULONG]
_hid.HidD_GetProductString.restype = wt.BOOL
_hid.HidD_GetProductString.argtypes = [ctypes.c_void_p, ctypes.c_void_p, wt.ULONG]

_INVALID_HANDLE = ctypes.c_void_p(-1).value


class _PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", wt.DWORD),
        ("cntUsage", wt.DWORD),
        ("th32ProcessID", wt.DWORD),
        ("th32DefaultHeapID", ctypes.c_size_t),
        ("th32ModuleID", wt.DWORD),
        ("cntThreads", wt.DWORD),
        ("th32ParentProcessID", wt.DWORD),
        ("pcPriClassBase", wt.LONG),
        ("dwFlags", wt.DWORD),
        ("szExeFile", wt.WCHAR * 260),
    ]


_kernel32.CreateToolhelp32Snapshot.restype = ctypes.c_void_p
_kernel32.CreateToolhelp32Snapshot.argtypes = [wt.DWORD, wt.DWORD]
_kernel32.Process32FirstW.restype = wt.BOOL
_kernel32.Process32FirstW.argtypes = [ctypes.c_void_p, ctypes.POINTER(_PROCESSENTRY32W)]
_kernel32.Process32NextW.restype = wt.BOOL
_kernel32.Process32NextW.argtypes = [ctypes.c_void_p, ctypes.POINTER(_PROCESSENTRY32W)]


def find_conflicting_stock_processes() -> List[str]:
    """Detect if stock X806/K806 tray utilities are running (can collide on USB HID)."""
    suspects = {"x806.exe", "k806.exe", "ist_gmouse.exe"}
    found: List[str] = []
    snap = _kernel32.CreateToolhelp32Snapshot(0x00000002, 0)  # TH32CS_SNAPPROCESS
    if not snap or snap == _INVALID_HANDLE:
        return found
    try:
        pe = _PROCESSENTRY32W()
        pe.dwSize = ctypes.sizeof(pe)
        if _kernel32.Process32FirstW(snap, ctypes.byref(pe)):
            while True:
                name = pe.szExeFile
                if name.lower() in suspects and name not in found:
                    found.append(name)
                if not _kernel32.Process32NextW(snap, ctypes.byref(pe)):
                    break
    finally:
        _kernel32.CloseHandle(snap)
    return found


def _read_hid_string(handle: int, fn) -> str:
    buf = ctypes.create_unicode_buffer(128)
    try:
        if fn(handle, buf, ctypes.sizeof(buf)):
            return buf.value.strip()
    except Exception:
        pass
    return ""


@dataclass
class DeviceInfo:
    """Metadata for a detected K806 / Instant-compatible HID macro pad."""
    path: str
    vid: int
    pid: int
    feature_len: int
    input_len: int
    manufacturer: str = ""
    product: str = ""

    @property
    def is_native_k806(self) -> bool:
        return self.vid == VID and self.pid == PID

    @property
    def vid_pid_key(self) -> str:
        return f"{self.vid:04X}_{self.pid:04X}"

    def display_name(self) -> str:
        prod = self.product or "Instant HID Device"
        tag = "K806/X806" if self.is_native_k806 else prod
        return f"{tag} (VID {self.vid:04X} / PID {self.pid:04X})"


class K806Device:
    """Direct USB HID controller for K806 / X806 and compatible Instant macro pads."""

    def __init__(self, tr: Optional[Callable[..., str]] = None) -> None:
        self._tr = tr or (lambda _k, /, default="", **kw: default.format(**kw) if kw else default)
        self.handle: Optional[int] = None
        self.path: Optional[str] = None
        self.feature_len: int = 8
        self.detected_vid: int = VID
        self.detected_pid: int = PID
        self.manufacturer: str = ""
        self.product: str = ""
        self.eeprom_limit: int = 0x0FF8  # 4096 bytes default (0x07F8 for 2KB pads)
        self.active_profile: int = 0
        self.tick_ms: int = 4
        self.cached_header: Optional[bytearray] = None  # 0x0000..0x007F (128 bytes)
        self.key_to_slot: Dict[int, int] = dict(DEFAULT_KEY_TO_SLOT)

    @property
    def device_key(self) -> str:
        return f"{self.detected_vid:04X}_{self.detected_pid:04X}"

    @property
    def slot_to_key(self) -> Dict[int, int]:
        return {v: k for k, v in self.key_to_slot.items()}

    def set_key_map(self, mapping: Dict[int, int]) -> None:
        """Set physical Key (1..8) -> 0-based hardware slot (0..8) mapping."""
        if len(mapping) != 8 or set(mapping.keys()) != set(range(1, 9)):
            raise ValueError("Key map must assign keys 1..8.")
        if len(set(mapping.values())) != 8 or not all(0 <= s <= 8 for s in mapping.values()):
            raise ValueError("Key map slots must be 8 unique values in 0..8.")
        self.key_to_slot = {int(k): int(v) for k, v in mapping.items()}

    @staticmethod
    def list_compatible_devices(
        usage_page: int = USAGE_PAGE,
        usage: int = USAGE,
        filter_vid: Optional[int] = None,
        filter_pid: Optional[int] = None,
    ) -> List[DeviceInfo]:
        """Enumerate all connected K806 / Instant-protocol HID interfaces on Windows.
        Prioritizes native K806 (VID 30FA / PID 1340) first, then other VID 30FA, then VID 18F8.
        """
        guid = _GUID()
        _hid.HidD_GetHidGuid(ctypes.byref(guid))
        hdev = _setupapi.SetupDiGetClassDevsW(ctypes.byref(guid), None, None, 0x12)
        if not hdev or hdev == _INVALID_HANDLE:
            return []
        devices: List[DeviceInfo] = []
        try:
            idx = 0
            ifdata = _SP_DEVICE_INTERFACE_DATA()
            ifdata.cbSize = ctypes.sizeof(ifdata)
            detail_cb = 8 if ctypes.sizeof(ctypes.c_void_p) == 8 else 6
            while _setupapi.SetupDiEnumDeviceInterfaces(hdev, None, ctypes.byref(guid), idx, ctypes.byref(ifdata)):
                idx += 1
                req = wt.DWORD(0)
                _setupapi.SetupDiGetDeviceInterfaceDetailW(hdev, ctypes.byref(ifdata), None, 0, ctypes.byref(req), None)
                if req.value == 0:
                    continue
                buf = ctypes.create_string_buffer(req.value)
                ctypes.memmove(buf, ctypes.byref(wt.DWORD(detail_cb)), 4)
                if not _setupapi.SetupDiGetDeviceInterfaceDetailW(
                    hdev, ctypes.byref(ifdata), buf, req.value, ctypes.byref(req), None
                ):
                    continue
                path = ctypes.wstring_at(ctypes.addressof(buf) + 4)
                h = _kernel32.CreateFileW(path, 0, 3, None, 3, 0, None)
                if not h or h == _INVALID_HANDLE:
                    continue
                try:
                    attrs = _HIDD_ATTRIBUTES()
                    attrs.Size = ctypes.sizeof(attrs)
                    if _hid.HidD_GetAttributes(h, ctypes.byref(attrs)):
                        vid = int(attrs.VendorID)
                        pid = int(attrs.ProductID)
                        if filter_vid is not None and vid != filter_vid:
                            continue
                        if filter_pid is not None and pid != filter_pid:
                            continue
                        if vid not in SUPPORTED_VIDS:
                            continue
                        pp = ctypes.c_void_p()
                        caps = _HIDP_CAPS()
                        if _hid.HidD_GetPreparsedData(h, ctypes.byref(pp)):
                            try:
                                _hid.HidP_GetCaps(pp, ctypes.byref(caps))
                            finally:
                                _hid.HidD_FreePreparsedData(pp)
                            if caps.UsagePage == usage_page and caps.Usage == usage:
                                flen = int(caps.FeatureReportByteLength)
                                inlen = int(caps.InputReportByteLength)
                                ok_len = (
                                    (usage_page == USAGE_PAGE and flen == 8)
                                    or (usage_page == USAGE_PAGE_NOTIFY and inlen >= 3)
                                    or (vid == VID and pid == PID)
                                )
                                if ok_len:
                                    mfg = _read_hid_string(h, _hid.HidD_GetManufacturerString)
                                    prod = _read_hid_string(h, _hid.HidD_GetProductString)
                                    devices.append(
                                        DeviceInfo(
                                            path=path,
                                            vid=vid,
                                            pid=pid,
                                            feature_len=flen,
                                            input_len=inlen,
                                            manufacturer=mfg,
                                            product=prod,
                                        )
                                    )
                finally:
                    _kernel32.CloseHandle(h)
        finally:
            _setupapi.SetupDiDestroyDeviceInfoList(hdev)

        def _sort_key(d: DeviceInfo):
            return (0 if d.is_native_k806 else (1 if d.vid == VID else 2), d.pid, d.path)

        devices.sort(key=_sort_key)
        return devices

    @staticmethod
    def find_interface_info(
        usage_page: int = USAGE_PAGE,
        usage: int = USAGE,
        filter_vid: Optional[int] = None,
        filter_pid: Optional[int] = None,
    ) -> Optional[Tuple[str, int, int, int, int]]:
        devs = K806Device.list_compatible_devices(
            usage_page=usage_page, usage=usage, filter_vid=filter_vid, filter_pid=filter_pid
        )
        if not devs:
            return None
        d = devs[0]
        return d.path, d.feature_len, d.input_len, d.vid, d.pid

    @staticmethod
    def find_interface_path(
        usage_page: int = USAGE_PAGE,
        usage: int = USAGE,
        filter_vid: Optional[int] = None,
        filter_pid: Optional[int] = None,
    ) -> Optional[Tuple[str, int, int]]:
        found = K806Device.find_interface_info(usage_page, usage, filter_vid, filter_pid)
        if not found:
            return None
        return found[0], found[1], found[2]

    @staticmethod
    def find_device_path() -> Optional[Tuple[str, int]]:
        found = K806Device.find_interface_info(USAGE_PAGE, USAGE)
        if not found:
            return None
        return found[0], found[1]

    @staticmethod
    def validate_eeprom_header(hdr: bytes) -> bool:
        """Verify Instant K806/X806 EEPROM magic header (0x5A ... 0xA5) before writing."""
        if not hdr or len(hdr) < 8:
            return False
        return hdr[0x00] in (0x5A, 0xA5) and hdr[0x02] == 0xA5

    def connect(self, target_path: Optional[str] = None) -> bool:
        self.disconnect()
        devs = self.list_compatible_devices(USAGE_PAGE, USAGE)
        if not devs:
            return False
        chosen: Optional[DeviceInfo] = None
        if target_path:
            for d in devs:
                if d.path.lower() == target_path.lower():
                    chosen = d
                    break
        if chosen is None:
            chosen = devs[0]

        # Try GENERIC_WRITE (same as X806.exe), then R/W, then zero-access (works on standard non-admin accounts)
        for access in (0x40000000, 0xC0000000, 0):
            h = _kernel32.CreateFileW(chosen.path, access, 3, None, 3, 0, None)
            if not h or h == _INVALID_HANDLE:
                continue
            self.handle = h
            self.path = chosen.path
            self.feature_len = chosen.feature_len
            self.detected_vid = chosen.vid
            self.detected_pid = chosen.pid
            self.manufacturer = chosen.manufacturer
            self.product = chosen.product
            self.cached_header = None
            st = self.get_status()
            if st is not None:
                return True
            self.disconnect()
        return False

    def disconnect(self) -> None:
        if self.handle and self.handle != _INVALID_HANDLE:
            _kernel32.CloseHandle(self.handle)
        self.handle = None

    @property
    def is_connected(self) -> bool:
        return self.handle is not None and self.handle != _INVALID_HANDLE

    def _get_feature(self) -> Optional[bytes]:
        if not self.is_connected:
            return None
        b = (ctypes.c_ubyte * self.feature_len)()
        b[0] = REPORT_ID
        if not _hid.HidD_GetFeature(self.handle, b, self.feature_len):
            return None
        return bytes(b)

    def _set_feature(self, payload: List[int]) -> bool:
        if not self.is_connected:
            return False
        b = (ctypes.c_ubyte * self.feature_len)(*payload[: self.feature_len])
        return bool(_hid.HidD_SetFeature(self.handle, b, self.feature_len))

    def get_status(self) -> Optional[bytes]:
        st = self._get_feature()
        if st and len(st) >= 8:
            self.eeprom_limit = 0x07F8 | ((st[6] & 2) << 10)
            self.active_profile = (st[6] >> 2) & 3
            return st
        return None

    def read_eeprom(self, addr: int, length: int) -> bytes:
        """Read `length` bytes starting at `addr` using CMD 0x05 + idle handshake."""
        if not self.is_connected:
            raise RuntimeError("K806 device is not connected.")
        _winmm.timeBeginPeriod(1)
        try:
            out = bytearray(length)
            idle = [REPORT_ID, 0x18, 0x00, 0, 0, 0, 0, 0]
            self._set_feature(idle)
            for i in range(length):
                a = addr + i
                if not self._set_feature([REPORT_ID, 0x18, 0x05, 0x00, a & 0xFF, (a >> 8) & 0xFF, 0x00, 0x00]):
                    raise RuntimeError(f"HID read failed at 0x{a:04X}")
                time.sleep(0.0015)
                resp = self._get_feature()
                if not resp:
                    raise RuntimeError(f"HID GetFeature failed at 0x{a:04X}")
                out[i] = resp[1]
                self._set_feature(idle)
            return bytes(out)
        finally:
            _winmm.timeEndPeriod(1)

    def write_eeprom_block(self, addr: int, data: bytes) -> None:
        """Write 1..8 bytes to EEPROM at `addr` (matches X806.exe 0x0040D470)."""
        if not self.is_connected:
            raise RuntimeError("K806 device is not connected.")
        n = len(data)
        if not (1 <= n <= 8):
            raise ValueError("Block size must be 1..8 bytes.")
        alo, ahi = addr & 0xFF, (addr >> 8) & 0xFF
        for i, val in enumerate(data):
            if not self._set_feature([REPORT_ID, 0x18, 0x03, i, alo, ahi, val, n - 1]):
                raise RuntimeError(f"HID stage write failed at 0x{addr:04X}[{i}]")
        time.sleep(0.005)
        if not self._set_feature([REPORT_ID, 0x18, 0x09, 0x00, alo, ahi, 0x00, n - 1]):
            raise RuntimeError(f"HID commit failed at 0x{addr:04X}")
        time.sleep(0.005)
        self._set_feature([REPORT_ID, 0x18, 0x00, 0x00, alo, ahi, 0x00, 0x00])

    def apply_reload(self) -> None:
        """Tell K806 firmware to reload its configuration from EEPROM (CMD 0x10)."""
        if not self.is_connected:
            return
        self._set_feature([REPORT_ID, 0x18, 0x10, 0x00, 0x00, 0x00, 0x00, 0x00])
        time.sleep(0.025)
        self._set_feature([REPORT_ID, 0x18, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00])

    def read_all_profiles(
        self, progress_cb: Optional[Callable[[str, float], None]] = None
    ) -> Tuple[Dict[int, Dict[int, KeyBinding]], int]:
        """
        Read current header + all 3 profiles (0, 2, 3) from live K806 EEPROM.
        Returns (profiles_dict, active_profile).
        """
        self.get_status()
        if progress_cb:
            progress_cb(self._tr("hid.reading_header", "Reading pad header..."), 0.15)
        hdr = bytearray(self.read_eeprom(0x0000, 0x0080))
        self.cached_header = hdr
        tick_ms = (hdr[0x1E] & 0xFF) + 1
        if tick_ms < 1 or tick_ms > 20:
            tick_ms = 4
        self.tick_ms = tick_ms

        profiles: Dict[int, Dict[int, KeyBinding]] = {}
        total_keys = len(PROFILE_IDS) * 8
        done = 0

        for pid in PROFILE_IDS:
            p_map: Dict[int, KeyBinding] = {}
            kt_base = PROFILE_KEYTYPE_BASE[pid]
            for key_num in range(1, 9):
                slot = self.key_to_slot[key_num]
                raw_kt = hdr[kt_base + slot]
                act = raw_kt & 0x1F
                led_react = bool(raw_kt & 0x20)

                desc_addr = MACRO_TABLE_BASE + (pid * 14 + slot) * 10
                desc = self.read_eeprom(desc_addr, 10)
                done += 1
                if progress_cb:
                    progress_cb(
                        self._tr(
                            "hid.reading_key",
                            "Reading Profile {profile_idx} Key {key_num}...",
                            profile_idx=PROFILE_IDS.index(pid) + 1,
                            key_num=key_num,
                        ),
                        0.15 + 0.80 * (done / total_keys),
                    )

                kb = KeyBinding(led_reactive=led_react)
                is_single_0e = (act == ACT_SINGLE_KEY and desc[2] != 0 and not (desc[1] & 0x80))
                is_macro_act = (
                    act in (ACT_MACRO, ACT_LEGACY_GUN_MACRO, ACT_LEGACY_GUN_TOGGLE)
                    or (act == ACT_MACRO_TOGGLE and not is_single_0e)
                )
                if act == ACT_DISABLED:
                    kb.mode = "disabled"
                elif act in MOUSE_DIRECT_ACT_TO_ID:
                    kb.mode = "mouse"
                    kb.mouse_id = MOUSE_DIRECT_ACT_TO_ID[act]
                elif act == ACT_MEDIA:
                    usage = desc[3] | (desc[4] << 8)
                    kb.mode = "media"
                    kb.media_id = MEDIA_USAGE_TO_ID.get(usage, "play_pause")
                elif is_single_0e:
                    kb.mode = "single"
                    kb.hid_code = desc[2]
                elif is_macro_act:
                    kb.mode = "macro"
                    loop_toggle = bool(desc[1] & 0x80) or (act == ACT_LEGACY_GUN_TOGGLE)
                    loop_hold = bool(desc[6] & 0x80)
                    ev_units = (desc[1] & 0x7F) | ((desc[7] & 0x3F) << 7)
                    pay_addr = desc[5] | ((desc[6] & 0x3F) << 8)
                    kb.loop_mode = 2 if loop_toggle else (1 if loop_hold else 0)
                    if MACRO_DATA_BASE <= pay_addr < self.eeprom_limit and 0 < ev_units < 900:
                        raw_len = 2 + ev_units * 2
                        raw_len = ((raw_len + 7) // 8) * 8
                        raw_len = min(raw_len, self.eeprom_limit - pay_addr)
                        pay = self.read_eeprom(pay_addr, raw_len)
                        evs, rep = decode_macro_payload(pay, ev_units, tick_ms=tick_ms)
                        kb.events = evs
                        kb.repeat_count = rep
                    else:
                        kb.events = []
                        kb.repeat_count = 1
                else:
                    kb.mode = "single"
                    kb.hid_code = desc[2] if desc[2] else (0x1E + key_num - 1)

                p_map[key_num] = kb
            profiles[pid] = p_map

        if progress_cb:
            progress_cb(self._tr("hid.reading_done", "Done reading from K806 pad."), 1.0)
        active = self.active_profile if self.active_profile in PROFILE_IDS else 0
        return profiles, active

    def compile_eeprom_image(
        self,
        profiles: Dict[int, Dict[int, KeyBinding]],
        active_profile: int,
    ) -> Tuple[bytearray, bytearray, bytearray, int]:
        """
        Compile all 3 profiles into exact EEPROM sections:
          - header (0x0000..0x007F, preserving existing factory/LED bytes)
          - desc_table (0x00A0..0x02CF, 560 bytes)
          - macro_blob (starting at 0x0400, 8-byte aligned)
        Returns (header, desc_table, macro_blob, used_macro_bytes).
        Raises ValueError if macro data exceeds chip EEPROM capacity.
        """
        if self.cached_header and len(self.cached_header) == 0x80:
            hdr = bytearray(self.cached_header)
        else:
            hdr = bytearray(0x80)
            hdr[0x00] = 0x5A
            hdr[0x02] = 0xA5
            hdr[0x03] = self.detected_pid & 0xFF
            hdr[0x04] = (self.detected_pid >> 8) & 0xFF
            hdr[0x05] = self.detected_vid & 0xFF
            hdr[0x06] = (self.detected_vid >> 8) & 0xFF
            hdr[0x1E] = 0x03  # 4ms per tick

        if active_profile not in PROFILE_IDS:
            active_profile = 0

        # Active profile selector (matches X806.exe 0x00414118 and 0x00414F83)
        hdr[0x01] = ((active_profile & 3) << 5) | 0x03
        hdr[0x76] = (hdr[0x76] & ~0x03) | (active_profile & 3)
        tick_unit = hdr[0x1E] if 1 <= hdr[0x1E] <= 10 else 0x03
        hdr[0x1E] = tick_unit
        tick_ms = tick_unit + 1

        desc_table = bytearray(MACRO_TABLE_SIZE)
        macro_blob = bytearray()
        next_addr = MACRO_DATA_BASE
        max_macro_bytes = (self.eeprom_limit - MACRO_DATA_BASE)

        s2k = self.slot_to_key
        for pid in PROFILE_IDS:
            p_map = profiles.get(pid, default_profile_bindings())
            kt_base = PROFILE_KEYTYPE_BASE[pid]
            # Process slots in ascending order (0..8) just like X806.exe
            for slot in range(9):
                key_num = s2k.get(slot)
                if key_num is None:
                    hdr[kt_base + slot] = 0x00
                    continue
                kb = p_map.get(key_num, KeyBinding(mode="disabled"))
                led_bit = 0x20 if kb.led_reactive else 0x00
                desc_off = (pid * 14 + slot) * 10

                if kb.mode == "disabled":
                    hdr[kt_base + slot] = led_bit | ACT_DISABLED

                elif kb.mode == "mouse":
                    act = MOUSE_DIRECT_KEYS.get(kb.mouse_id, (ACT_MOUSE_LEFT, ""))[0]
                    hdr[kt_base + slot] = led_bit | act

                elif kb.mode == "media":
                    usage = MEDIA_KEYS.get(kb.media_id, (0x00CD, ""))[0]
                    hdr[kt_base + slot] = led_bit | ACT_MEDIA
                    desc_table[desc_off + 0] = tick_unit
                    desc_table[desc_off + 3] = usage & 0xFF
                    desc_table[desc_off + 4] = (usage >> 8) & 0xFF

                elif kb.mode == "single":
                    code = kb.hid_code & 0xFF
                    hdr[kt_base + slot] = led_bit | ACT_SINGLE_KEY
                    pay = bytes([0x01, 0x00, 0x80, code, 0x00, 0x00, 0x00, 0x00])
                    if len(macro_blob) + len(pay) > max_macro_bytes:
                        raise ValueError(
                            self._tr(
                                "hid.eeprom_full_limit",
                                "EEPROM macro storage full (limit {max_bytes} bytes).",
                                max_bytes=max_macro_bytes,
                            )
                        )
                    addr = next_addr
                    macro_blob.extend(pay)
                    next_addr += len(pay)

                    desc_table[desc_off + 0] = tick_unit
                    desc_table[desc_off + 1] = 0x01
                    desc_table[desc_off + 2] = code
                    desc_table[desc_off + 5] = addr & 0xFF
                    desc_table[desc_off + 6] = (addr >> 8) & 0x3F

                elif kb.mode == "macro":
                    if not kb.events:
                        hdr[kt_base + slot] = led_bit | ACT_DISABLED
                        continue
                    act = ACT_MACRO_TOGGLE if kb.loop_mode == 2 else ACT_MACRO
                    hdr[kt_base + slot] = led_bit | act
                    pay, units = encode_macro_payload(
                        kb.events,
                        loop_mode=kb.loop_mode,
                        repeat_count=kb.repeat_count,
                        tick_ms=tick_ms,
                    )
                    if len(macro_blob) + len(pay) > max_macro_bytes:
                        raise ValueError(
                            self._tr(
                                "hid.eeprom_full_over",
                                "EEPROM macro storage full ({needed} > {max_bytes} bytes).",
                                needed=len(macro_blob) + len(pay),
                                max_bytes=max_macro_bytes,
                            )
                        )
                    addr = next_addr
                    macro_blob.extend(pay)
                    next_addr += len(pay)

                    b1 = (0x80 if kb.loop_mode == 2 else 0x00) | (units & 0x7F)
                    b6 = (0x80 if kb.loop_mode == 1 else 0x00) | ((addr >> 8) & 0x3F)
                    b7 = (units >> 7) & 0x3F

                    desc_table[desc_off + 0] = tick_unit
                    desc_table[desc_off + 1] = b1
                    desc_table[desc_off + 5] = addr & 0xFF
                    desc_table[desc_off + 6] = b6
                    desc_table[desc_off + 7] = b7

        return hdr, desc_table, macro_blob, len(macro_blob)

    def flash_profiles(
        self,
        profiles: Dict[int, Dict[int, KeyBinding]],
        active_profile: int,
        progress_cb: Optional[Callable[[str, float], None]] = None,
    ) -> int:
        """
        Flash all profiles safely to the K806 EEPROM and trigger hardware reload.
        Only writes header blocks that hold keymaps/active-profile + descriptor table + macro payloads.
        Returns number of macro payload bytes written.
        """
        if not self.is_connected:
            raise RuntimeError("K806 device is not connected.")
        if self.cached_header is None:
            self.cached_header = bytearray(self.read_eeprom(0x0000, 0x0080))
        if not self.validate_eeprom_header(self.cached_header):
            raise RuntimeError(
                f"Connected device (VID {self.detected_vid:04X} / PID {self.detected_pid:04X}) "
                f"does not have a valid K806/Instant EEPROM header ({self.cached_header[:4].hex(' ')}). "
                "Aborted write to protect the device."
            )

        hdr, desc_table, macro_blob, macro_bytes = self.compile_eeprom_image(profiles, active_profile)

        # Header 8-byte blocks that contain profile selector and key-type slots (never touches 0x0000 magic or LED colors)
        hdr_blocks = [0x0008, 0x0010, 0x0050, 0x0058, 0x0060, 0x0068, 0x0070]
        total_blocks = 1 + len(hdr_blocks) + (len(desc_table) // 8) + (len(macro_blob) // 8)
        done = 0

        _winmm.timeBeginPeriod(1)
        try:
            # 1. Update active profile byte at 0x0001 (1 byte, exactly like X806.exe 0x004141C8)
            self.write_eeprom_block(0x0001, bytes([hdr[0x01]]))
            done += 1

            # 2. Write key-type blocks + 0x0070 block (with 0x0076 active profile bits)
            for b_addr in hdr_blocks:
                self.write_eeprom_block(b_addr, bytes(hdr[b_addr : b_addr + 8]))
                done += 1
                if progress_cb:
                    progress_cb(self._tr("hid.writing_keymap", "Writing key map..."), done / total_blocks)

            # 3. Write macro descriptor table (0x00A0..0x02CF)
            for off in range(0, len(desc_table), 8):
                self.write_eeprom_block(MACRO_TABLE_BASE + off, bytes(desc_table[off : off + 8]))
                done += 1
                if progress_cb and (off % 32 == 0):
                    progress_cb(self._tr("hid.writing_desc", "Writing macro descriptors..."), done / total_blocks)

            # 4. Write macro payloads (0x0400..)
            for off in range(0, len(macro_blob), 8):
                self.write_eeprom_block(MACRO_DATA_BASE + off, bytes(macro_blob[off : off + 8]))
                done += 1
                if progress_cb and (off % 32 == 0):
                    progress_cb(self._tr("hid.writing_seq", "Writing macro sequences..."), done / total_blocks)

            # 5. Reload firmware from EEPROM & verify active profile key-type bytes
            if progress_cb:
                progress_cb(self._tr("hid.verifying", "Reloading & verifying pad firmware..."), 0.96)
            self.apply_reload()
            kt_base = PROFILE_KEYTYPE_BASE.get(active_profile, 0x0008)
            verify = self.read_eeprom(kt_base, 9)
            expected = bytes(hdr[kt_base : kt_base + 9])
            if verify != expected:
                # Retry writing the active key-type blocks once if USB bus was busy
                self.write_eeprom_block(kt_base, bytes(hdr[kt_base : kt_base + 8]))
                self.write_eeprom_block(kt_base + 8, bytes(hdr[kt_base + 8 : kt_base + 16]))
                self.apply_reload()
                verify2 = self.read_eeprom(kt_base, 9)
                if verify2 != expected:
                    raise RuntimeError(
                        f"EEPROM verification mismatch at 0x{kt_base:04X}: "
                        f"wrote {expected.hex(' ')}, read {verify2.hex(' ')}"
                    )
            self.cached_header = hdr
            self.active_profile = active_profile
            if progress_cb:
                progress_cb(self._tr("hid.flashed_verified", "Flashed & verified!"), 1.0)
            return macro_bytes
        finally:
            _winmm.timeEndPeriod(1)

    def flash_calibration_probe(self) -> Dict[int, int]:
        """
        Temporarily program all 9 hardware slots (0..8) on the active profile to unique
        silent single keys (F13..F21: HID 0x68..0x70) so pressing any physical key on the pad
        unambiguously identifies its exact 0-based hardware slot index.
        Returns {hid_code: slot_index}.
        """
        if not self.is_connected:
            raise RuntimeError("K806 device is not connected.")
        if self.cached_header is None:
            self.cached_header = bytearray(self.read_eeprom(0x0000, 0x0080))
        if not self.validate_eeprom_header(self.cached_header):
            raise RuntimeError(
                f"Connected device (VID {self.detected_vid:04X} / PID {self.detected_pid:04X}) "
                f"does not have a valid K806/Instant EEPROM header ({self.cached_header[:4].hex(' ')}). "
                "Aborted write to protect the device."
            )
        hdr = bytearray(self.cached_header)
        pid = self.active_profile if self.active_profile in PROFILE_IDS else 0
        kt_base = PROFILE_KEYTYPE_BASE[pid]
        tick_unit = hdr[0x1E] if 1 <= hdr[0x1E] <= 10 else 0x03

        hid_to_slot: Dict[int, int] = {}
        desc_buf = bytearray(90)  # slots 0..8 -> 9 * 10 bytes
        pay_buf = bytearray()
        base_addr = MACRO_DATA_BASE
        for slot in range(9):
            code = 0x68 + slot  # F13..F21
            hid_to_slot[code] = slot
            hdr[kt_base + slot] = 0x20 | ACT_SINGLE_KEY
            addr = base_addr + slot * 8
            pay_buf.extend(bytes([0x01, 0x00, 0x80, code, 0x00, 0x00, 0x00, 0x00]))
            off = slot * 10
            desc_buf[off + 0] = tick_unit
            desc_buf[off + 1] = 0x01
            desc_buf[off + 2] = code
            desc_buf[off + 5] = addr & 0xFF
            desc_buf[off + 6] = (addr >> 8) & 0x3F

        _winmm.timeBeginPeriod(1)
        try:
            self.write_eeprom_block(kt_base, bytes(hdr[kt_base : kt_base + 8]))
            self.write_eeprom_block(kt_base + 8, bytes(hdr[kt_base + 8 : kt_base + 16]))
            desc_start = MACRO_TABLE_BASE + (pid * 14) * 10
            for off in range(0, len(desc_buf), 8):
                chunk = bytes(desc_buf[off : off + 8])
                self.write_eeprom_block(desc_start + off, chunk)
            for off in range(0, len(pay_buf), 8):
                self.write_eeprom_block(base_addr + off, bytes(pay_buf[off : off + 8]))
            self.apply_reload()
            return hid_to_slot
        finally:
            _winmm.timeEndPeriod(1)

    def create_backup(self, filepath: str, progress_cb: Optional[Callable[[str, float], None]] = None) -> None:
        """Save raw EEPROM sections (header, macro table, and macro data sized to 2KB/4KB chip) to JSON backup."""
        self.get_status()
        if progress_cb:
            progress_cb(self._tr("hid.backup_header", "Backing up pad header..."), 0.1)
        hdr = self.read_eeprom(0x0000, 0x0080)
        if progress_cb:
            progress_cb(self._tr("hid.backup_table", "Backing up macro table..."), 0.4)
        tbl = self.read_eeprom(MACRO_TABLE_BASE, MACRO_TABLE_SIZE)
        if progress_cb:
            progress_cb(self._tr("hid.backup_data", "Backing up macro data..."), 0.75)
        max_avail = max(0, self.eeprom_limit - MACRO_DATA_BASE)
        mac_len = min(0x0400, max_avail)
        # Ensure any existing macro payload beyond 0x0800 on 4KB pads is also captured
        for off in range(0, len(tbl), 10):
            ev_u = (tbl[off + 1] & 0x7F) | ((tbl[off + 7] & 0x3F) << 7)
            addr = tbl[off + 5] | ((tbl[off + 6] & 0x3F) << 8)
            if MACRO_DATA_BASE <= addr < self.eeprom_limit and 0 < ev_u < 1200:
                end = addr + (((2 + ev_u * 2 + 7) // 8) * 8)
                need = min(end, self.eeprom_limit) - MACRO_DATA_BASE
                if need > mac_len:
                    mac_len = need
        mac_len = (mac_len // 8) * 8
        mac = self.read_eeprom(MACRO_DATA_BASE, mac_len) if mac_len > 0 else b""
        os.makedirs(os.path.dirname(os.path.abspath(filepath)), exist_ok=True)
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(
                {
                    "device": self.product or "K806/X806",
                    "manufacturer": self.manufacturer or "INSTANT",
                    "vid": f"0x{self.detected_vid:04X}",
                    "pid": f"0x{self.detected_pid:04X}",
                    "eeprom_limit": f"0x{self.eeprom_limit:04X}",
                    "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
                    "header_0000_0080": hdr.hex(),
                    "table_00A0_02D0": tbl.hex(),
                    "macro_0400_0800": mac.hex(),
                },
                f,
                indent=2,
            )
        if progress_cb:
            progress_cb(self._tr("hid.backup_saved", "Backup saved."), 1.0)

    def restore_backup(self, filepath: str, progress_cb: Optional[Callable[[str, float], None]] = None) -> None:
        """Restore raw EEPROM backup created by create_backup() safely within chip EEPROM limits."""
        with open(filepath, "r", encoding="utf-8") as f:
            b = json.load(f)
        hdr = bytes.fromhex(b["header_0000_0080"])
        tbl = bytes.fromhex(b["table_00A0_02D0"])
        mac = bytes.fromhex(b["macro_0400_0800"])
        if not self.validate_eeprom_header(hdr) or len(hdr) < 0x80 or len(tbl) < MACRO_TABLE_SIZE:
            raise ValueError(self._tr("hid.backup_invalid", "Selected file is not a valid K806 EEPROM backup."))

        self.get_status()
        max_mac = max(0, ((self.eeprom_limit - MACRO_DATA_BASE) // 8) * 8)
        mac = mac[:max_mac]

        hdr_blocks = [0x0008, 0x0010, 0x0050, 0x0058, 0x0060, 0x0068, 0x0070]
        total = max(1, 1 + len(hdr_blocks) + (len(tbl) // 8) + ((len(mac) + 7) // 8))
        done = 0
        _winmm.timeBeginPeriod(1)
        try:
            self.write_eeprom_block(0x0001, bytes([hdr[0x01]]))
            done += 1
            for a in hdr_blocks:
                self.write_eeprom_block(a, hdr[a : a + 8])
                done += 1
            for off in range(0, len(tbl), 8):
                self.write_eeprom_block(MACRO_TABLE_BASE + off, tbl[off : off + 8])
                done += 1
                if progress_cb and off % 32 == 0:
                    progress_cb(self._tr("hid.restore_header", "Restoring backup..."), done / total)
            for off in range(0, len(mac), 8):
                chunk = mac[off : off + 8]
                if chunk:
                    self.write_eeprom_block(MACRO_DATA_BASE + off, chunk)
                done += 1
                if progress_cb and off % 64 == 0:
                    progress_cb(self._tr("hid.restore_data", "Restoring macro data..."), done / total)
            self.apply_reload()
            self.cached_header = bytearray(hdr)
            if progress_cb:
                progress_cb(self._tr("hid.restore_done", "Backup restored!"), 1.0)
        finally:
            _winmm.timeEndPeriod(1)


class K806ButtonMonitor:
    """
    Optional background listener for K806 vendor HID notifications on UsagePage 0xFF00
    (Report ID 0x06, byte 1 = 0xF1..0xF9 -> 0-based hardware slot 0..8).
    Safe to run alongside K806Device (separate HID collection MI_01&Col03).
    """

    def __init__(
        self,
        on_slot_event: Callable[[int, bool], None],
        filter_vid: Optional[int] = None,
        filter_pid: Optional[int] = None,
    ) -> None:
        self.on_slot_event = on_slot_event
        self.filter_vid = filter_vid
        self.filter_pid = filter_pid
        self._stop_evt: Optional[int] = None
        self._thread: Optional[threading.Thread] = None
        self._running = False

    def start(self) -> bool:
        if self._running:
            return True
        found = K806Device.find_interface_path(
            USAGE_PAGE_NOTIFY, USAGE_NOTIFY, filter_vid=self.filter_vid, filter_pid=self.filter_pid
        )
        if not found:
            return False
        path, _flen, in_len = found
        if in_len < 3:
            in_len = 3
        h = _kernel32.CreateFileW(path, 0x80000000, 3, None, 3, 0x40000000, None)
        if not h or h == _INVALID_HANDLE:
            return False
        self._stop_evt = _kernel32.CreateEventW(None, True, False, None)
        self._running = True
        self._thread = threading.Thread(target=self._loop, args=(h, in_len), daemon=True)
        self._thread.start()
        return True

    def stop(self) -> None:
        self._running = False
        if self._stop_evt:
            _kernel32.SetEvent(self._stop_evt)
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=0.6)
        self._thread = None
        if self._stop_evt:
            _kernel32.CloseHandle(self._stop_evt)
            self._stop_evt = None

    def _loop(self, h: int, in_len: int) -> None:
        io_evt = _kernel32.CreateEventW(None, True, False, None)
        ov = _OVERLAPPED()
        ov.hEvent = io_evt
        buf = (ctypes.c_ubyte * in_len)()
        nread = wt.DWORD(0)
        handles = (ctypes.c_void_p * 2)(self._stop_evt, io_evt)
        try:
            while self._running:
                _kernel32.ResetEvent(io_evt)
                ok = _kernel32_le.ReadFile(h, buf, in_len, ctypes.byref(nread), ctypes.byref(ov))
                if not ok:
                    err = ctypes.get_last_error()
                    if err != 997:  # ERROR_IO_PENDING
                        break
                    w = _kernel32.WaitForMultipleObjects(2, handles, False, 0xFFFFFFFF)
                    if w == 0 or not self._running:
                        _kernel32.CancelIoEx(h, ctypes.byref(ov))
                        break
                    if w != 1:
                        break
                    if not _kernel32.GetOverlappedResult(h, ctypes.byref(ov), ctypes.byref(nread), False):
                        break
                if nread.value >= 3 and buf[0] == 0x06:
                    code = buf[1]
                    if 0xF1 <= code <= 0xF9:
                        slot = code - 0xF1
                        pressed = not bool(buf[2] & 0x80)
                        try:
                            self.on_slot_event(slot, pressed)
                        except Exception:
                            pass
        finally:
            _kernel32.CloseHandle(io_evt)
            _kernel32.CloseHandle(h)
