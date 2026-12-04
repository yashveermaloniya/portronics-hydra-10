# Hydra 10 RGB Control (2.4 GHz receiver)

Software RGB control for the **Portronics Hydra 10** over its **Compx
`3554:FA09` 2.4 GHz receiver**, using only the verified live-lighting command
`0x88` on HID output report `0x13`.

> **Status: verified working on this unit (2026-11-30).**
> Solid colour (RGB order), single-key control, rainbow animation, screen sync,
> and music-reactive modes were tested on hardware; typing and the Fn lighting
> controls survived every stop. See `docs/verification.md`. Only command `0x88`
> was ever sent.

---

## Project layout

```
hydra10-rgb/
├── gui_qt.py            entry point (PySide6)
├── hydra_ui/            Qt GUI: shell, pages, widgets, theme, profiles
├── backend/             hardware backend (rgb_controller.py, unchanged)
├── assets/              application icon
├── launchers/           double-click Windows launcher
├── docs/                hardware, protocol, safety, rollback, verification
├── legacy/              old Tkinter GUI (reference only)
├── tools/               read-only discovery and diagnostic scripts
├── requirements.txt
└── README.md
```

| Path | Purpose |
|---|---|
| `docs/hardware_report.md` | USB/HID identification of the receiver |
| `docs/protocol_analysis.md` | verified frame format, checksum, LED map, limits |
| `docs/safety_report.md` | risks, prohibitions, approval gate |
| `docs/rollback.md` | exact recovery procedure |
| `docs/verification.md` | on-hardware and GUI verification log |
| `backend/rgb_controller.py` | controller + CLI (read-only by default) |
| `gui_qt.py` | PySide6 desktop GUI entry point |
| `hydra_ui/` | Qt shell, Lighting/Settings pages, keyboard and colour widgets |
| `legacy/gui.py` | legacy Tkinter GUI (kept for reference) |
| `assets/hydra10.ico` | application and shortcut icon |
| `launchers/Launch Hydra 10 RGB.cmd` | console-free launcher |
| `tools/discover_hid.py` | read-only HID enumeration + descriptor parser |
| `tools/dump_descriptor.py` | read-only report-descriptor dump |
| `tools/snapshot.ps1` | records PnP/driver config locally |
| `profiles/` | saved lighting profiles (created on first save) |

---

## Requirements

- Windows 10/11
- Python 3.12 (tested: 3.12.10)
- The 2.4 GHz receiver plugged in, keyboard switched to **2.4 GHz mode**

```powershell
python -m pip install -r requirements.txt
```

Core needs only `hidapi`. `PySide6` provides the Qt GUI. `Pillow`, `numpy`, and
`soundcard` enable the optional screen-sync and music-reactive effects.

### Double-click launcher

- `launchers/Launch Hydra 10 RGB.cmd` starts the Qt GUI with `pythonw`, so no
  console window appears.
- `Hydra 10 RGB.lnk` (created in the project folder and on the Desktop) does the
  same and uses the project icon.

### Standalone executable

```powershell
py -3.12 -m pip install pyinstaller
py -3.12 -m PyInstaller --noconfirm --clean --onefile --windowed ^
  --name Hydra10RGB --icon assets\hydra10.ico ^
  --add-data "assets;assets" ^
  --collect-all hid --collect-all soundcard gui_qt.py
```

The result is `dist/Hydra10RGB.exe`. A one-file Qt build is large and takes a
few seconds to unpack at launch. Some managed Windows machines enable **Smart
App Control**, which blocks unsigned executables; use the `.cmd`/`.lnk` launcher
there instead.

---

## Safety model

- **Only** command `0x88` (live lighting) is implemented. It is built by a
  function that hard-codes the byte and asserts it on every chunk.
- The config command `0x04` — documented to write non-volatile storage and to
  have stopped a keyboard from typing — **does not exist in this codebase**.
- The 7-byte feature report `0x06` on usage page `0xFF04` is never opened.
- No firmware, EEPROM, driver, or persistent keyboard setting is touched.
- The controller refuses to open a collection that does not advertise a
  **19-byte output report `0x13`** on usage page `0xFF02`.
- Streaming is opt-in: GUI confirmation dialog, or CLI `--allow-write`.

---

## Usage

### 1. Identify (read-only, safe)

```powershell
python -m backend.rgb_controller --info
```

Expected:

```
product      : Hydra  10
manufacturer : Compx
VID:PID      : 3554:FA09
interface    : 1
usage page   : 0xFF02 / 0x02
report 0x13  : {'input': 19, 'output': 19, 'feature': 0}
RGB channel  : OK (19-byte output)
```

### 2. Preview packets without sending

```powershell
python -m backend.rgb_controller --dry-run --solid 22d3ee
```

This prints the 6 chunk(s) as hex and sends nothing.

### 3. GUI

```powershell
python gui_qt.py
```

The Qt shell has a top bar with the receiver status dot, three pills
(**Lighting Settings** active; **Key Bindings** and **Trigger Settings** disabled
because the hardware cannot remap keys or change actuation), a theme toggle and
a settings gear.

**Lighting Settings**

1. The board previews the current effect live at about 60 ms.
2. Pick a mode from the backlight grid, then set brightness, speed and colour.
3. Use the HSV wheel, the preset swatches, or the R/G/B fields for an exact colour.
4. **Per-Key**, **Screen Sync** and **Music Sync** are sub-tabs under the board.
5. **Start software control** asks for confirmation; **Stop** and **Return to
   stock lighting** restore the firmware effect.

**Settings**

- **Keyboard & Connection** shows the receiver, report `0x13`, reconnect, and
  frames/chunks/FPS/last-error diagnostics.
- **Configuration Files** saves, loads, renames, deletes, imports and exports
  the existing JSON profiles.
- **Safety & About** repeats the `0x88`-only model and the rollback steps.

The old Tkinter interface is still available as `python legacy/gui.py`.

### 4. First controlled test (only after approval)

```powershell
python -m backend.rgb_controller --allow-write --solid 22d3ee --seconds 3
```

Sends a single solid cyan frame for 3 seconds, then stops. The keyboard's own
lighting should resume within ~1 second.

Animated effects and pacing can be tested without the GUI:

```powershell
python -m backend.rgb_controller --allow-write --effect rainbow --rate fast --seconds 10
```

`--rate` is `safe` (60 chunks/s) or `fast` (64 chunks/s). Both use only command
`0x88`; only the timing between chunks changes.

---

## Effects

| Effect | Streamed? | Notes |
|---|---|---|
| Off | black frame | board dark while streaming; Stop restores firmware |
| Solid | 1 colour, 6 chunks | ~1 Hz refresh |
| Breathing | 1 colour, 6 chunks | software sine |
| Spectrum | 1 colour, 6 chunks | hue cycles |
| Rainbow | up to 7 colours | 7 chunks, ~8.5 FPS |
| Rainbow wave | up to 7 colours | 7 chunks, ~8.5 FPS |
| Pulse wave | up to 7 colours | 7 chunks, ~8.5 FPS |
| Per-key | distinct colours | click-to-paint, merged to the chunk budget |
| Screen | sampled display | optional, ~7.7 FPS; verified |
| Music | system loopback | optional, ~9.9 FPS; verified |

### Honest limitations

- **No hardware brightness.** The protocol has no brightness byte; brightness
  is applied in software by scaling RGB.
- **No hardware effect selection.** Firmware effects are chosen by a config
  write (`0x04`), which is forbidden here. All effects are host-streamed.
- **2.4 GHz is slow.** A full-board frame is 72–96 bytes and must be chunked;
  expect **~8–10 FPS** for animations. Static colours look best. The receiver
  accepts about 64 chunks/s, so this is a radio limit, not host CPU.
- **Frame-rate setting.** Settings → Keyboard & Connection offers **Safe**
  (60 chunks/s, default) and **Fast** (64 chunks/s, the measured ceiling).
  Fast is worth roughly +1 FPS; pushing past it drops chunks. The on-screen
  preview is separate and runs at 30 FPS.
- **Music/screen sync is host-side and limited to ~8-10 FPS.** Both were
  verified on hardware, but they are sampled/analysed on the PC and streamed;
  they are not firmware features and can look steppy on fast material.
- **Wired mode is not implemented/tested.** The wired board is reported as
  `258A:010C` with a different, 520-byte protocol. Ask before switching.
- **Bluetooth** is not supported by this receiver.

---

## Verification procedure

All steps below were completed on 2026-11-30 (see `docs/verification.md`):

1. Receiver detected (`--info`) — **pass**
2. Typing works — **pass**
3. One solid frame sent — **pass**
4. Lighting responds, RGB order correct — **pass**
5. Stop — **pass**
6. Replug / re-enumerate — **pass**
7. Fn lighting keys still work — **pass**
8. Animation + per-key + typing during stream — **pass**

Never run unverified write commands. Do not add new command bytes to
`backend/rgb_controller.py` without a capture and a rollback test.

---

## Troubleshooting

| Symptom | Fix |
|---|---|
| `No Hydra 10 receiver ... found` | replug dongle; switch board to 2.4 GHz; close vendor software |
| `RGB channel: NOT FOUND` | wrong device/collection; check `--info` |
| Lighting doesn't change | board may be in a firmware effect; try a static colour; confirm `Hydra  10` not `2.4G Mouse` |
| Colours flicker | reduce `max_chunks` / use a solid colour; the radio is saturated |
| Typing glitches | press Stop immediately, replug the receiver |
| GUI won't start | `pip install hidapi PySide6`; run `python -m backend.rgb_controller --info` first |
| Qt GUI blocked by Windows | Smart App Control blocks unsigned exes; use the `.cmd`/`.lnk` launcher |
| Screen/music mode greyed out | `pip install Pillow numpy soundcard` |

---

## Notes

- The frame format and checksum were confirmed against this unit's descriptor
  and on-hardware behaviour; see `docs/protocol_analysis.md` and
  `docs/verification.md`.
- The LED map is documented in `docs/protocol_analysis.md`; LED `0x37` (the `9` key)
  was verified individually.
- No firmware was read or written.
- `tools/snapshot.ps1` writes a local Windows configuration record. It is not a
  firmware backup and the generated folder is excluded from version control.
