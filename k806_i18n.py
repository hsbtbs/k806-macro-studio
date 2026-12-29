"""
External UI localization support for K806 Macro Studio.

Loads translations from ``k806_studio_lang.json`` placed next to the executable
(or ``K806_Macro_Studio.pyw``). If the file does not exist, it writes out the
built-in English defaults to ``k806_studio_lang.json`` (when writable) and
uses the internal English defaults. Missing keys or malformed entries safely
fall back to the internal English defaults.
"""

from __future__ import annotations

import json
import os
from typing import Dict

LANG_FILENAME = "k806_studio_lang.json"

DEFAULTS: Dict[str, str] = {
    # Window & Header
    "app.window_title": "K806 Macro Studio — Hardware Macro Programmer",
    "conn.searching": "○ Searching for K806 pad...",
    "conn.connected": "● {tag} Connected ({kb_kb}KB EEPROM • VID {vid} / PID {pid})",
    "conn.disconnected": "○ K806 Pad Not Found — Plug in USB (auto-detecting...)",
    "profile.tab": "Profile {idx}",
    "profile.name.0": "Profile 1 (Office)",
    "profile.name.2": "Profile 2 (Game I)",
    "profile.name.3": "Profile 3 (Game II)",
    "btn.devices": "🔌 Devices",
    "btn.read_pad": "↻ Read Pad",
    "btn.flash_pad": "⚡ Flash to Pad",

    # Left Column: Pad & Legend
    "pad.header": "K806 8-KEY LAYOUT",
    "btn.calibrate": "🎯 Calibrate Keys",
    "pad.dirty": "● Unsaved changes (click Flash)",
    "pad.synced": "✓ Synced with pad",
    "legend.macro": "Macro",
    "legend.single": "Single Key",
    "legend.media": "Media",
    "legend.mouse": "Mouse",
    "legend.off": "Off",
    "pad.tag_hold": "HOLD",
    "pad.tag_toggle": "TOGGLE",

    # Left Column: Selected Key, Memory, Presets
    "sel.title": "Selected: Key {key}  •  {summary}",
    "sel.title_init": "Selected: Key {key}",
    "sel.custom_name": "Custom Name:",
    "sel.led_react": "Flash key LED on press",
    "btn.copy_key": "Copy Key →",
    "mem.header": "ONBOARD EEPROM MEMORY",
    "mem.full": "EEPROM FULL!",
    "tools.header": "PRESETS & SAFETY",
    "btn.save_preset": "💾 Save Preset",
    "btn.load_preset": "📂 Load Preset",
    "btn.reset_profile": "↺ Reset Profile (1-8)",
    "btn.restore_backup": "🛡 Restore Backup",

    # Bottom Status Bar
    "status.ready": "Ready — Select a key, record or pick an action, then click ⚡ Flash to K806 Pad.",

    # Tab 1: Record Macro
    "tab.record": " ● Record Macro ",
    "rec.start": "●  Start Recording",
    "rec.stop": "■  Stop Recording (Pause)",
    "rec.banner_idle": "Click Start, type your macro anywhere, then click Stop (or press Pause).",
    "rec.banner_live": "● RECORDING LIVE — Type your keys now...",
    "rec.banner_steps": "● RECORDING — {count} steps (last: {key})",
    "rec.banner_done": "Recorded {count} steps for Key {key}. Edit below or click ⚡ Flash!",
    "rec.real_timing": "Record real delays",
    "rec.default_ms": "Default (ms):",
    "rec.cap_mouse": "Capture mouse clicks",
    "rec.append": "Append to existing",
    "rec.playback_mode": "Playback Mode:",
    "rec.loop_n": "Play N times",
    "rec.loop_hold": "Repeat while held",
    "rec.loop_toggle": "Toggle (press start / press stop)",
    "rec.times": "Times:",
    "tree.col_idx": "#",
    "tree.col_action": "Action",
    "tree.col_key": "Key / Mouse",
    "tree.col_delay": "Delay After (ms)",
    "tree.act_down": "▼ Press",
    "tree.act_up": "▲ Release",
    "tree.act_delay": "⏱ Delay",
    "tree.act_wheel_up": "⇅ Scroll Up",
    "tree.act_wheel_down": "⇅ Scroll Down",
    "btn.delays": "⏱ Delays",
    "btn.edit": "✎ Edit",
    "btn.wait": "+ Wait",
    "btn.lclick": "+ L-Click",
    "btn.rclick": "+ R-Click",
    "btn.del": "✕ Del",
    "btn.clear": "Clear",

    # Tab 2: Shortcut
    "tab.shortcut": " ⚡ Shortcut ",
    "sc.header": "INSTANT KEYBOARD SHORTCUT CAPTURE",
    "sc.desc": "Click below and press any combo (like Ctrl+Shift+S, Win+Shift+S, or Alt+F4). Keys are safely swallowed while capturing.",
    "sc.btn_idle": "🎯  Click & Press Shortcut...",
    "sc.btn_listening": "Listening... Press Shortcut Now!",
    "sc.waiting": "Waiting for keys...",
    "sc.common_header": "ONE-CLICK COMMON SHORTCUTS",
    "sc.quick.copy": "Copy (Ctrl+C)",
    "sc.quick.paste": "Paste (Ctrl+V)",
    "sc.quick.cut": "Cut (Ctrl+X)",
    "sc.quick.undo": "Undo (Ctrl+Z)",
    "sc.quick.redo": "Redo (Ctrl+Y)",
    "sc.quick.select_all": "Select All (Ctrl+A)",
    "sc.quick.save": "Save (Ctrl+S)",
    "sc.quick.find": "Find (Ctrl+F)",
    "sc.quick.paste_plain": "Paste Plain",
    "sc.quick.screenshot": "Screenshot",
    "sc.quick.task_mgr": "Task Manager",
    "sc.quick.lock_pc": "Lock PC (Win+L)",
    "sc.quick.show_desktop": "Show Desktop",
    "sc.quick.close_app": "Close App (Alt+F4)",
    "sc.quick.switch_app": "Switch App (Alt+Tab)",
    "sc.quick.reopen_tab": "Reopen Tab",
    "sc.quick.new_tab": "New Tab (Ctrl+T)",
    "sc.quick.close_tab": "Close Tab (Ctrl+W)",
    "sc.quick.desktop_left": "Desktop Left",
    "sc.quick.desktop_right": "Desktop Right",

    # Tab 3: Type Text
    "tab.text": " ⌨ Type Text ",
    "txt.header": "TYPE ANY TEXT SNIPPET WITH ONE PRESS",
    "txt.desc": "Great for emails, code templates, terminal commands, signatures, or passwords (US QWERTY ASCII).",
    "txt.press_enter": "Press Enter at the end",
    "txt.key_delay": "Key delay (ms):",
    "txt.stats": "{chars} chars → {events} events (~{bytes} B EEPROM)",
    "txt.stats_init": "0 characters → 0 hardware events",
    "txt.stats_unsup": "  ⚠ Unsupported chars skipped: {chars}",
    "txt.btn_apply": "✓  Apply Text Macro to Key {key}",
    "txt.btn_apply_init": "✓  Apply Text Macro to Selected Key",
    "txt.btn_apply_pending": "●  Apply Text Macro to Key {key} (Click Before Flash)",
    "dlg.empty_text_title": "Empty Text",
    "dlg.empty_text_msg": "Type some text in the box first.",
    "dlg.no_ascii_title": "No Supported Characters",
    "dlg.no_ascii_msg": "Only standard ASCII characters can be typed via USB HID.",

    # Tab 4: Single Key
    "tab.single": " 🔑 Single Key ",
    "single.btn_idle": "🎯  Press Any Key to Bind...",
    "single.btn_listening": "Press Any Key Now...",
    "single.or_pick": "or pick:",
    "single.f13_header": "DEDICATED EXTRA KEYS (F13 – F24)  •  Ideal for OBS, Discord, AutoHotkey & Streamers",
    "single.quick_header": "QUICK STANDARD KEYS",

    # Tab 5: Media & Mouse
    "tab.media_mouse": " 🎵 Media & Mouse ",
    "mm.media_header": "NATIVE HARDWARE MEDIA KEYS",
    "mm.mouse_header": "NATIVE MOUSE & PAD CONTROLS",
    "mm.disable_btn": "⊘  Disable Selected Key",
    "media.vol_up": "Volume Up",
    "media.vol_down": "Volume Down",
    "media.mute": "Mute Audio",
    "media.play_pause": "Play / Pause",
    "media.next_track": "Next Track",
    "media.prev_track": "Previous Track",
    "media.stop": "Stop Media",
    "media.calc": "Calculator",
    "media.browser_home": "Browser Home",
    "media.media_player": "Media Player",
    "media.mail": "Email",
    "mouse.mouse_left": "Mouse Left Click",
    "mouse.mouse_right": "Mouse Right Click",
    "mouse.mouse_middle": "Mouse Middle Click",
    "mouse.mouse_back": "Mouse Back",
    "mouse.mouse_forward": "Mouse Forward",
    "mouse.profile_1": "Switch to Pad Profile 1",
    "mouse.profile_2": "Switch to Pad Profile 2",
    "mouse.profile_3": "Switch to Pad Profile 3",

    # KeyBinding Summary
    "summary.disabled": "Disabled",
    "summary.key": "Key: {key}",
    "summary.macro_steps": "Macro ({count} steps)",
    "summary.unset": "Unset",

    # Status Messages
    "status.switched_profile": "Switched to {profile}. Click ⚡ Flash to apply on pad.",
    "status.recording": "Recording macro for Key {key}... Press Pause or click Stop when done.",
    "status.bound_chord": "Bound Key {key} to {chord}. Click ⚡ Flash to write to pad.",
    "status.bound_text": "Text macro ({count} steps) assigned to Key {key}. Click ⚡ Flash to save to pad.",
    "status.bound_single": "Bound Key {key} to single key {name}.",
    "status.bound_media": "Bound Key {key} to {name}.",
    "status.bound_mouse": "Bound Key {key} to {name}.",
    "status.key_disabled": "Key {key} disabled.",
    "status.copied_key": "Copied Key {src} → Key {dst}.",
    "status.profile_reset": "Profile reset to 1–8. Click ⚡ Flash to apply on pad.",
    "status.saved_preset": "Saved preset to {filename}.",
    "status.loaded_preset": "Loaded preset {filename}. Click ⚡ Flash to apply on pad.",
    "status.connecting": "Connecting to K806 pad...",
    "status.loaded_conflicts": "⚠ Loaded pad — close stock {conflicts} in tray to avoid USB conflicts!",
    "status.loaded_ok": "Loaded live configuration from your K806 pad.",
    "status.flashing": "Flashing macros to K806 onboard EEPROM...",
    "status.flashed_ok": "✓ Flashed to K806 pad ({written} bytes macro data)! Ready to use immediately — you can close this app.",
    "status.restoring": "Restoring original EEPROM backup...",
    "status.restored_ok": "✓ Original EEPROM backup restored!",
    "status.disconnected": "K806 pad not detected yet. Plug in USB cable — it will auto-connect as soon as detected.",
    "status.diag_copied": "Copied K806 hardware diagnostics to clipboard.",

    # Dialogs & Prompts
    "dlg.norm_delays_title": "Set All Delays",
    "dlg.norm_delays_msg": "Set delay after every step (ms, multiples of 4ms):",
    "dlg.edit_delay_title": "Edit Delay",
    "dlg.edit_delay_msg": "Delay after step #{step} (ms):",
    "dlg.insert_wait_title": "Insert Wait / Delay",
    "dlg.insert_wait_msg": "Pause duration in milliseconds (e.g. 500 = 0.5 sec):",
    "dlg.copy_key_title": "Copy Key Binding",
    "dlg.copy_key_msg": "Copy Key {key} to which key number (1–8)?",
    "dlg.reset_profile_title": "Reset Profile",
    "dlg.reset_profile_msg": "Reset all 8 keys in {profile} back to factory 1–8?",
    "dlg.save_preset_title": "Save K806 Macro Preset",
    "dlg.preset_filetype": "K806 Preset JSON",
    "dlg.load_preset_title": "Load K806 Macro Preset",
    "dlg.load_err_title": "Load Error",
    "dlg.load_err_msg": "Could not load preset:\n{err}",
    "dlg.conflict_title": "Stock X806 Software Running",
    "dlg.conflict_msg": "Detected {conflicts} running in the background.\n\nRunning the stock software at the same time can interfere with USB flashing.\nClose it from your system tray first, or click Yes to flash anyway.",
    "dlg.macro_too_large_title": "Macro Too Large",
    "dlg.select_backup_title": "Select EEPROM Backup File",
    "dlg.backup_filetype": "K806 Backup JSON",
    "dlg.no_backup_title": "No Backup Found",
    "dlg.no_backup_msg": "No hardware backup file found yet.",
    "dlg.restore_confirm_title": "Restore Hardware Backup",
    "dlg.restore_confirm_msg": "Restore raw EEPROM backup from:\n{filename}?",
    "dlg.read_failed_title": "Read Failed",
    "dlg.flash_failed_title": "Flash Failed",
    "dlg.restore_failed_title": "Restore Failed",

    # Devices & Diagnostics Dialog
    "dev_dlg.title": "K806 Devices & Hardware Diagnostics",
    "dev_dlg.header": "DETECTED K806 / INSTANT MACRO PADS",
    "dev_dlg.desc": "Works with K806 / X806 and compatible Wuxi Instant (VID 30FA / 18F8) 8-key macro pads.\nIf you have multiple pads or an Instant mouse connected, pick the exact pad below.",
    "dev_dlg.none_found": "  No compatible K806 / Instant HID devices found.",
    "dev_dlg.diag_app": "App Version   : K806 Macro Studio v2.0",
    "dev_dlg.diag_conn": "Connected     : {state}",
    "dev_dlg.yes": "YES",
    "dev_dlg.no": "NO",
    "dev_dlg.diag_dev": "Active Device : {product} (VID {vid} / PID {pid})",
    "dev_dlg.diag_dev_none": "Active Device : None",
    "dev_dlg.diag_eeprom": "EEPROM Size   : {kb} KB (limit 0x{limit}, {usable} B macro space, {tick}ms tick)",
    "dev_dlg.diag_eeprom_none": "EEPROM Size   : —",
    "dev_dlg.diag_map": "Key->Slot Map : {kmap}",
    "dev_dlg.diag_dir": "Data Folder   : {app_dir}",
    "dev_dlg.diag_conflict": "Stock Conflict: {info}",
    "dev_dlg.diag_conflict_warn": "{conflicts} (CLOSE THIS TO AVOID USB CONFLICTS!)",
    "dev_dlg.diag_conflict_ok": "None detected (OK)",
    "dev_dlg.btn_connect": "⚡ Connect Selected",
    "dev_dlg.btn_rescan": "↻ Rescan USB",
    "dev_dlg.btn_copy": "📋 Copy Diagnostics",
    "dev_dlg.btn_close": "Close",

    # Calibrate Keys Dialog
    "cal_dlg.not_conn_title": "Pad Not Connected",
    "cal_dlg.not_conn_msg": "Connect your K806 pad via USB first, then try Calibrate Keys again.",
    "cal_dlg.title": "Calibrate K806 Physical Key Mapping",
    "cal_dlg.header": "PHYSICAL KEY LAYOUT CALIBRATION",
    "cal_dlg.desc": "If pressing a key on your pad triggers a different position than shown on screen, choose a quick layout preset or run the 8-tap Auto-Detect wizard below.",
    "cal_dlg.prompt_init": "Click 'Start 8-Key Auto-Detect' and tap each highlighted key 1 → 8.",
    "cal_dlg.key_label": "Key {k}",
    "cal_dlg.press_now": "PRESS NOW",
    "cal_dlg.slot_label": "Slot {slot}",
    "cal_dlg.applying": "Applying key map & flashing your macros...",
    "cal_dlg.flash_err_title": "Calibration Flash Error",
    "cal_dlg.dup_slot": "Slot {slot} already mapped to Key {prev_k} — press Key {step} instead!",
    "cal_dlg.row_top": "Top Row",
    "cal_dlg.row_bottom": "Bottom Row",
    "cal_dlg.step_next": "✓ Key {k} → Slot {slot}.  Now press physical Key {next_k} ({pos_hint})!",
    "cal_dlg.done_status": "✓ Physical key layout calibrated and all macros re-flashed!",
    "cal_dlg.prep": "Preparing pad for key detection (1 sec)...",
    "cal_dlg.press_key1": "Press physical Key 1 (Top-Left) on your K806 pad now!",
    "cal_dlg.err_prefix": "Error: {err}",
    "cal_dlg.cancelled": "Calibration cancelled — original pad macros restored.",
    "cal_dlg.btn_start": "▶  Start 8-Key Auto-Detect Wizard",
    "cal_dlg.btn_std": "Standard Layout (LED Right)",
    "cal_dlg.std_status": "✓ Applied Standard layout (LED Right) and re-flashed pad.",
    "cal_dlg.btn_rot": "Rotate 180° (LED Left)",
    "cal_dlg.rot_status": "✓ Applied Rotated 180° layout (LED Left) and re-flashed pad.",
    "cal_dlg.btn_cancel": "Close / Cancel",

    # HID Progress & Error Messages
    "hid.reading_header": "Reading pad header...",
    "hid.reading_key": "Reading Profile {profile_idx} Key {key_num}...",
    "hid.reading_done": "Done reading from K806 pad.",
    "hid.eeprom_full_limit": "EEPROM macro storage full (limit {max_bytes} bytes).",
    "hid.eeprom_full_over": "EEPROM macro storage full ({needed} > {max_bytes} bytes).",
    "hid.writing_keymap": "Writing key map...",
    "hid.writing_desc": "Writing macro descriptors...",
    "hid.writing_seq": "Writing macro sequences...",
    "hid.verifying": "Reloading & verifying pad firmware...",
    "hid.flashed_verified": "Flashed & verified!",
    "hid.backup_header": "Backing up pad header...",
    "hid.backup_table": "Backing up macro table...",
    "hid.backup_data": "Backing up macro data...",
    "hid.backup_saved": "Backup saved.",
    "hid.backup_invalid": "Selected file is not a valid K806 EEPROM backup.",
    "hid.restore_header": "Restoring backup...",
    "hid.restore_data": "Restoring macro data...",
    "hid.restore_done": "Backup restored!",
}


def load_translations(exe_dir: str, filename: str = LANG_FILENAME) -> Dict[str, str]:
    """Load translations from ``exe_dir/filename`` or write English defaults if missing."""
    strings = dict(DEFAULTS)
    path = os.path.join(exe_dir, filename)
    if not os.path.exists(path):
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(DEFAULTS, f, ensure_ascii=False, indent=2)
        except Exception:
            pass
        return strings

    try:
        with open(path, "r", encoding="utf-8-sig") as f:
            raw = json.load(f)
        if isinstance(raw, dict):
            for k, v in raw.items():
                if k in strings and isinstance(v, str):
                    strings[k] = v
    except Exception:
        pass
    return strings


class Translator:
    """Simple key-based UI translator with safe format fallback."""

    def __init__(self, strings: Dict[str, str]) -> None:
        self._strings = strings

    @classmethod
    def from_dir(cls, exe_dir: str, filename: str = LANG_FILENAME) -> "Translator":
        return cls(load_translations(exe_dir, filename))

    def __call__(self, key: str, /, default: str | None = None, **kwargs) -> str:
        tmpl = self._strings.get(key)
        if tmpl is None:
            tmpl = default if default is not None else DEFAULTS.get(key, key)
        if not kwargs:
            return tmpl
        try:
            return tmpl.format(**kwargs)
        except Exception:
            fallback = DEFAULTS.get(key, default if default is not None else key)
            try:
                return fallback.format(**kwargs)
            except Exception:
                return fallback
