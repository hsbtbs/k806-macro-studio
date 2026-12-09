<p align="center">
  <img src="docs/logo.png" alt="K806 Macro Studio Logo" width="110" />
</p>

<h1 align="center">K806 Macro Studio</h1>

<p align="center">
  <strong>Modern Open-Source Alternative to <code>X806.exe</code> for K806 / X806 8-Key USB Macro Pads</strong><br/>
  Record macros, shortcuts, text snippets, F13–F24 keys, and media controls — flashed directly to onboard EEPROM.<br/>
  <em>Zero background software required once flashed. Works on Windows, macOS &amp; Linux after programming.</em>
</p>

<p align="center">
  <a href="https://github.com/RidhwanHossainAfridi/k806-macro-studio/releases/latest">
    <img src="https://img.shields.io/github/v/release/RidhwanHossainAfridi/k806-macro-studio?style=for-the-badge&color=0284C7&label=Download%20EXE" alt="Download Latest Release" />
  </a>
  <img src="https://img.shields.io/badge/Platform-Windows%2010%20%2F%2011-10B981?style=for-the-badge" alt="Windows 10/11" />
  <img src="https://img.shields.io/badge/Hardware-K806%20%2F%20X806%20(VID%2030FA%20%2F%2018F8)-818CF8?style=for-the-badge" alt="K806 Hardware" />
  <img src="https://img.shields.io/badge/License-MIT-F59E0B?style=for-the-badge" alt="MIT License" />
</p>

---

<p align="center">
  <img src="docs/screenshot-main.png" alt="K806 Macro Studio Main Interface — Live Macro Recorder" width="960" />
</p>

## Why K806 Macro Studio?

Budget 8-key **K806 / X806** macro pads (built on Wuxi Instant `VID_30FA` / `PID_1340` and `VID_18F8` chips) are great hardware, but the stock `X806.exe` software is clunky, confusing, and hard to find safely online.

**K806 Macro Studio** replaces `X806.exe` with a fast, clean, open-source Windows app:
- **Standalone Portable `.exe`** — No Python, no drivers, no installer, no admin privileges required.
- **True Onboard EEPROM Flashing** — Writes directly to the pad's built-in **2KB or 4KB EEPROM** (`3 onboard profiles`, 24 bindings total). Close the app and plug the pad into any Windows, Mac, or Linux machine—your macros keep working natively.
- **Zero-Conflict Global Capture** — Safely bind `Alt+F4`, `Win+Shift+S`, `Ctrl+Shift+Esc`, or `Win+L` without triggering Windows while capturing.
- **Works on Every K806 Revision** — Includes an **8-Tap Auto-Detect Calibration Wizard** and **1-click 180° Rotate** in case your PCB switch matrix or desk orientation differs from stock.
- **Automatic Factory Backup & Safety Guards** — Validates the Instant EEPROM header before writing, auto-backs up each pad on first connect, verifies write readback, and warns if stock `X806.exe` is still running in the tray.

---

## Supported Hardware

<p align="center">
  <img src="docs/k806-hardware-layout.png" alt="K806 / X806 8-Key USB Macro Pad Hardware Layout & Slot Map" width="960" />
</p>

| Property | Supported Values |
|---|---|
| **Models** | K806, X806, and white-label 8-key Wuxi Instant macro pads |
| **USB Vendor / Product IDs** | `VID 0x30FA / PID 0x1340` (primary), plus compatible `VID 0x30FA` &amp; `VID 0x18F8` (`UsagePage 0xFF01`, 8-byte Feature Report) |
| **Onboard EEPROM** | Auto-detects both **2KB** (`0x07F8`) and **4KB** (`0x0FF8`) chips |
| **Profiles** | All 3 hardware profiles (24 total key bindings) |
| **OS Support** | **Programmer:** Windows 10 / 11 (x64) &nbsp;•&nbsp; **Flashed Pad Playback:** Windows, macOS, Linux, Android (standard USB HID keyboard/media/mouse) |

---

## Quick Start (Standalone `.exe`)

1. Download **`K806_Macro_Studio_v2.0_Windows_x64.zip`** from the [**Latest Release**](https://github.com/RidhwanHossainAfridi/k806-macro-studio/releases/latest) and extract it anywhere (even a USB stick).
2. Close the stock `X806.exe` software (including from the Windows system tray) if installed.
3. Plug in your K806 macro pad via USB — Windows uses its built-in HID driver automatically.
4. Double-click **`K806_Macro_Studio.exe`**. Your pad is detected and read automatically (even if plugged in after opening the app).
5. Click any key `1`–`8`, record or choose an action, and click **⚡ Flash to Pad**.
6. *(Optional)* Run **`Create_Desktop_Shortcut.bat`** to add a Desktop shortcut with the app icon.

> **Note on Windows SmartScreen:** Because this is a free, unsigned open-source `.exe`, Windows may show *"Windows protected your PC"* on first run. Click **More info → Run anyway**, or verify the SHA-256 checksum in `SHA256SUMS.txt`—or inspect the pure Python source right in this repository and build the `.exe` yourself with `build_exe.bat`.

---

## Screenshots &amp; Features

### Instant Shortcut Capture &amp; 20 One-Click Presets
Bind complex chords like `Ctrl+Shift+V` (Paste Plain), `Win+Shift+S` (Screenshot), `Alt+F4`, or Virtual Desktop switching in one press.
<p align="center">
  <img src="docs/screenshot-shortcuts.png" alt="Instant Shortcut Capture & Presets" width="900" />
</p>

### Type Text Snippets &amp; Dedicated F13–F24 Keys
Turn emails, URLs, terminal commands (`git status`), or boilerplate into single-key macros—or bind **`F13`–`F24`** keys for conflict-free OBS, Discord, and AutoHotkey triggers.
<p align="center">
  <img src="docs/screenshot-text.png" alt="Type Text Macro Generator" width="465" />
  &nbsp;
  <img src="docs/screenshot-single.png" alt="Single Key and F13-F24 Support" width="465" />
</p>

### 8-Tap Key Calibration &amp; Multi-Device Diagnostics
Have a rotated pad (LED on the left), a different K806 PCB batch, or an Instant gaming mouse plugged in alongside your pad? Calibrate all 8 physical keys in 5 seconds or switch devices cleanly.
<p align="center">
  <img src="docs/screenshot-calibrate.png" alt="Physical Key Layout Calibration Wizard" width="440" />
  &nbsp;
  <img src="docs/screenshot-devices.png" alt="Multi-Device Picker & Hardware Diagnostics" width="470" />
</p>

---

## Macro Ideas for Your 3 Onboard Profiles

- **Profile 1 (Productivity):** Email/URL text snippets, Paste Plain (`Ctrl+Shift+V`), Snipping Tool (`Win+Shift+S`), Clipboard History (`Win+V`), Reopen Tab (`Ctrl+Shift+T`), Lock PC (`Win+L`), Switch Pad Profile.
- **Profile 2 (Coding / Dev):** `git status` + Enter, Command Palette (`Ctrl+Shift+P`), Toggle Terminal (`` Ctrl+` ``), Format Document (`Shift+Alt+F`), Comment Line (`Ctrl+/`), Task Manager (`Ctrl+Shift+Esc`).
- **Profile 3 (Media / Calls / Streaming):** Prev Track, Play/Pause, Next Track, Mute Audio, Vol Down/Up, `F13` (Discord/Zoom Mic Mute), `F14` (OBS Record / Instant Replay).

---

## Run or Build From Source

Requires **Python 3.10+** on Windows — **zero third-party runtime packages** (100% Python standard library + `ctypes` Win32 HID/SetupAPI/Hooks):

```bash
git clone https://github.com/RidhwanHossainAfridi/k806-macro-studio.git
cd k806-macro-studio

# Run directly from source:
pythonw K806_Macro_Studio.pyw

# Or compile your own standalone K806_Macro_Studio.exe:
build_exe.bat
```

---

## Technical Protocol Reference (K806 / Wuxi Instant HID)

For hardware hackers and open-source contributors, [k806_hid.py](k806_hid.py) documents and implements the complete native K806 EEPROM protocol:
- **Config Interface:** `UsagePage = 0xFF01`, `Usage = 0x0001`, 8-byte Feature Report (`Report ID = 0x07`).
- **EEPROM Read / Write / Reload:** Feature commands `0x18 0x05` (read byte + idle `0x00`), `0x18 0x03` / `0x18 0x09` (stage &amp; commit 1–8 bytes), `0x18 0x10` (firmware reload).
- **Action Codes:** `0x0D` normal user macro (N-times / hold), `0x0E` single key or toggle macro, `0x0F` Consumer Control media key, `0x01`–`0x05` mouse buttons, `0x17` profile cycle (`| 0x20` for reactive LED).
- **Notification Interface:** `UsagePage = 0xFF00`, `Usage = 0x0001`, 3-byte Input Report (`Report ID = 0x06`, hardware slot `0xF1`–`0xF9`).

---

## Troubleshooting

| Issue | Solution |
|---|---|
| Keys fire in a different physical position | Click **🎯 Calibrate Keys → Start 8-Key Auto-Detect Wizard** and tap keys `1` → `8` in order. |
| Pad isn't detected | Close stock `X806.exe` from the system tray, unplug/replug USB, or click **🔌 Devices → Rescan USB**. |
| Multiple Instant devices connected | Click **🔌 Devices** to choose your exact K806 pad instead of an Instant gaming mouse. |
| Want factory defaults back | Click **🛡 Restore Backup** (restores your pad's original factory EEPROM) or **↺ Reset Profile (1-8)** + **⚡ Flash**. |

---

## License

Released under the [MIT License](LICENSE).
