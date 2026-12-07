"""Host-side key remapping for Windows.

The Hydra 10 does not store remaps or macros in firmware, and its verified
receiver protocol is lighting-only. This module therefore implements a
*host-side* remapper: a low-level Windows keyboard hook that runs only while
Hydra 10 RGB is open. Nothing is written to the keyboard.

Only Windows is supported. The hook is disabled by default and is stopped when
the app closes.
"""

from __future__ import annotations

import ctypes
import json
import os
import queue
import subprocess
import threading
import time
from ctypes import wintypes
from pathlib import Path
from typing import Callable

from backend import rgb_controller as core
from hydra_ui.profiles import app_dir

# --------------------------------------------------------------------------
# Windows constants
# --------------------------------------------------------------------------
WH_KEYBOARD_LL = 13
HC_ACTION = 0
LLKHF_INJECTED = 0x10
WM_KEYDOWN = 0x0100
WM_KEYUP = 0x0101
WM_SYSKEYDOWN = 0x0104
WM_SYSKEYUP = 0x0105
WM_QUIT = 0x0012

INPUT_KEYBOARD = 1
KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004
VK_NONAME = 0xFC

ULONG_PTR = ctypes.c_void_p


class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [
        ("vkCode", wintypes.DWORD),
        ("scanCode", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [
        ("uMsg", wintypes.DWORD),
        ("wParamL", wintypes.WORD),
        ("wParamH", wintypes.WORD),
    ]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("type", wintypes.DWORD), ("u", _INPUTUNION)]


user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

HOOKPROC = ctypes.WINFUNCTYPE(wintypes.LPARAM, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)

user32.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, wintypes.HINSTANCE, wintypes.DWORD]
user32.SetWindowsHookExW.restype = wintypes.HHOOK
user32.CallNextHookEx.argtypes = [wintypes.HHOOK, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM]
user32.CallNextHookEx.restype = wintypes.LPARAM
user32.UnhookWindowsHookEx.argtypes = [wintypes.HHOOK]
user32.UnhookWindowsHookEx.restype = wintypes.BOOL
user32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
user32.GetMessageW.restype = wintypes.BOOL
user32.PeekMessageW.argtypes = [
    ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT, wintypes.UINT
]
user32.PeekMessageW.restype = wintypes.BOOL
user32.TranslateMessage.argtypes = [ctypes.POINTER(wintypes.MSG)]
user32.DispatchMessageW.argtypes = [ctypes.POINTER(wintypes.MSG)]
user32.DispatchMessageW.restype = wintypes.LPARAM
user32.PostThreadMessageW.argtypes = [wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
user32.SendInput.restype = wintypes.UINT
user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
user32.GetAsyncKeyState.restype = wintypes.SHORT
user32.MapVirtualKeyW.argtypes = [wintypes.UINT, wintypes.UINT]
user32.MapVirtualKeyW.restype = wintypes.UINT
kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
kernel32.GetModuleHandleW.restype = wintypes.HMODULE
kernel32.GetCurrentThreadId.restype = wintypes.DWORD


# --------------------------------------------------------------------------
# Physical keys -> Windows virtual-key codes
# --------------------------------------------------------------------------
_PUNCT = {
    "'": 0xDE,
    ",": 0xBC,
    "-": 0xBD,
    ".": 0xBE,
    "/": 0xBF,
    ";": 0xBA,
    "=": 0xBB,
    "[": 0xDB,
    "\\": 0xDC,
    "]": 0xDD,
}

_SPECIAL = {
    "Esc": 0x1B,
    "Tab": 0x09,
    "Caps": 0x14,
    "Space": 0x20,
    "Backspace": 0x08,
    "Enter": 0x0D,
    "Up": 0x26,
    "Down": 0x28,
    "Left": 0x25,
    "Right": 0x27,
    "Home": 0x24,
    "Del": 0x2E,
    "PgUp": 0x21,
    "PgDn": 0x22,
    "Win": 0x5B,
}

_EXTENDED = {
    0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28, 0x2D, 0x2E,  # nav/edit
    0x5B, 0x5C, 0x5D,  # Windows/menu
    0xA3, 0xA5,        # Right Ctrl, Right Alt
    0xAD, 0xAE, 0xAF, 0xB0, 0xB1, 0xB2, 0xB3,  # media/volume
}

MEDIA_VK = {
    "play_pause": 0xB3,
    "next": 0xB0,
    "previous": 0xB1,
    "stop": 0xB2,
    "mute": 0xAD,
    "volume_up": 0xAF,
    "volume_down": 0xAE,
}

MEDIA_LABELS = {
    "play_pause": "Play / Pause",
    "next": "Next track",
    "previous": "Previous track",
    "stop": "Stop",
    "mute": "Mute",
    "volume_up": "Volume up",
    "volume_down": "Volume down",
}

_SHORTCUT_MODIFIERS = {
    "ctrl": 0xA2,
    "control": 0xA2,
    "shift": 0xA0,
    "alt": 0xA4,
    "win": 0x5B,
    "windows": 0x5B,
}

MODIFIER_CHOICES: list[tuple[str, str]] = [
    ("", "Single press"),
    ("ctrl", "Ctrl + Key"),
    ("shift", "Shift + Key"),
    ("alt", "Alt + Key"),
    ("win", "Win + Key"),
]
_VALID_MODS = {m for m, _ in MODIFIER_CHOICES if m}
_MOD_LABELS = {m: lbl.split(" + ")[0] for m, lbl in MODIFIER_CHOICES if m}
_MOD_RELEASE_VKS: dict[str, tuple[int, ...]] = {
    "ctrl": (0xA2, 0xA3),
    "shift": (0xA0, 0xA1),
    "alt": (0xA4, 0xA5),
    "win": (0x5B, 0x5C),
}
_MOD_VK_TO_NAME: dict[int, str] = {
    0x11: "ctrl", 0xA2: "ctrl", 0xA3: "ctrl",
    0x10: "shift", 0xA0: "shift", 0xA1: "shift",
    0x12: "alt", 0xA4: "alt", 0xA5: "alt",
    0x5B: "win", 0x5C: "win",
}


def key_display(key: core.Key) -> str:
    if key.label in ("Shift", "Ctrl", "Alt"):
        side = "Left" if key.x < 6 else "Right"
        return f"{side} {key.label}"
    return key.label


def _vk_for_key(key: core.Key) -> int | None:
    label = key.label
    if len(label) == 1 and label.isalpha():
        return ord(label.upper())
    if len(label) == 1 and label.isdigit():
        return ord(label)
    if label in _PUNCT:
        return _PUNCT[label]
    if label in _SPECIAL:
        return _SPECIAL[label]
    if label == "Shift":
        return 0xA0 if key.x < 6 else 0xA1
    if label == "Ctrl":
        return 0xA2 if key.x < 6 else 0xA3
    if label == "Alt":
        return 0xA4 if key.x < 6 else 0xA5
    return None  # Fn is handled by the keyboard firmware


# LED -> virtual key (None for Fn)
KEY_VK: dict[int, int | None] = {key.led: _vk_for_key(key) for key in core.KEYS}
KEY_BY_LED: dict[int, core.Key] = {key.led: key for key in core.KEYS}
VK_TO_LED: dict[int, int] = {
    vk: led for led, vk in KEY_VK.items() if vk is not None
}
VK_TO_LED.update({0x10: 0x04, 0x11: 0x05, 0x12: 0x11, 0x5C: 0x0B})

# Friendly target names for "remap to key" actions.
TARGET_VK: dict[str, int] = {}
for _c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789":
    TARGET_VK[_c] = ord(_c)
for _c, _vk in _PUNCT.items():
    TARGET_VK[_c] = _vk
for _name, _vk in _SPECIAL.items():
    TARGET_VK[_name] = _vk
TARGET_VK.update(
    {
        "Left Shift": 0xA0,
        "Right Shift": 0xA1,
        "Left Ctrl": 0xA2,
        "Right Ctrl": 0xA3,
        "Left Alt": 0xA4,
        "Right Alt": 0xA5,
        "F1": 0x70,
        "F2": 0x71,
        "F3": 0x72,
        "F4": 0x73,
        "F5": 0x74,
        "F6": 0x75,
        "F7": 0x76,
        "F8": 0x77,
        "F9": 0x78,
        "F10": 0x79,
        "F11": 0x7A,
        "F12": 0x7B,
    }
)

TARGET_NAMES = sorted(TARGET_VK, key=lambda n: (len(n) > 1, n))

_TARGET_VK_LOWER: dict[str, int] = {k.lower(): v for k, v in TARGET_VK.items()}
_KEY_ALIASES: dict[str, str] = {
    "delete": "del",
    "escape": "esc",
    "return": "enter",
    "bksp": "backspace",
    "capslock": "caps",
    "pageup": "pgup",
    "pagedown": "pgdn",
}


def parse_shortcut(text: str) -> list[int] | None:
    """Parse "Ctrl+Shift+Esc" into virtual-key codes, or None if invalid."""
    parts = [p.strip() for p in str(text).split("+") if p.strip()]
    if not parts:
        return None
    codes: list[int] = []
    for part in parts:
        low = part.lower()
        if low in _SHORTCUT_MODIFIERS:
            codes.append(_SHORTCUT_MODIFIERS[low])
            continue
        canonical = _KEY_ALIASES.get(low, low)
        vk = _TARGET_VK_LOWER.get(canonical)
        if vk is None:
            return None
        codes.append(vk)
    if all(code in _SHORTCUT_MODIFIERS.values() for code in codes):
        return None
    return codes


def parse_binding_key(key: str) -> tuple[int, str] | None:
    """Parse '0x09' or '0x09+ctrl' into (led, modifier)."""
    raw = str(key).strip().lower()
    if "+" in raw:
        led_part, mod = raw.split("+", 1)
        mod = mod.strip()
        if mod not in _VALID_MODS:
            return None
    else:
        led_part, mod = raw, ""
    try:
        led = int(led_part.strip(), 0)
    except ValueError:
        return None
    return led, mod


def format_binding_key(led: int, mod: str = "") -> str:
    base = f"0x{led:02x}"
    return f"{base}+{mod}" if mod in _VALID_MODS else base


def binding_key_display(key: str) -> str:
    parsed = parse_binding_key(key)
    if parsed is None:
        return key
    led, mod = parsed
    physical = KEY_BY_LED.get(led)
    name = key_display(physical) if physical else f"LED 0x{led:02X}"
    return f"{_MOD_LABELS[mod]} + {name}" if mod else name


# --------------------------------------------------------------------------
# Binding storage
# --------------------------------------------------------------------------
BINDINGS_PATH = app_dir() / "bindings.json"


def load_bindings() -> dict[str, dict]:
    try:
        data = json.loads(BINDINGS_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}
    raw = data.get("bindings", data) if isinstance(data, dict) else {}
    out: dict[str, dict] = {}
    if isinstance(raw, dict):
        for key, action in raw.items():
            parsed = parse_binding_key(str(key))
            if parsed is None:
                continue
            if isinstance(action, dict) and action.get("type"):
                out[format_binding_key(*parsed)] = action
    return out


def save_bindings(bindings: dict[str, dict]):
    BINDINGS_PATH.write_text(
        json.dumps({"bindings": bindings}, indent=2), encoding="utf-8"
    )


def describe_action(action: dict) -> str:
    kind = action.get("type", "")
    value = str(action.get("value", ""))
    if kind == "key":
        return f"Key → {value}"
    if kind == "text":
        short = value if len(value) <= 24 else value[:21] + "…"
        return f"Text → {short}"
    if kind == "shortcut":
        return f"Shortcut → {value}"
    if kind == "launch":
        return f"Open → {Path(value.strip('\"')).name or value}"
    if kind == "media":
        return f"Media → {MEDIA_LABELS.get(value, value)}"
    if kind == "disable":
        return "Disabled"
    if kind == "combo":
        steps = action.get("steps") or []
        parts = [describe_action(step) for step in steps[:2] if isinstance(step, dict)]
        return "2-Step: " + ("  +  ".join(parts) if parts else "—")
    return kind or "—"


# --------------------------------------------------------------------------
# Hook engine
# --------------------------------------------------------------------------
class RemapEngine:
    """Global low-level keyboard hook. Off by default."""

    def __init__(self, on_key_hit: Callable[[int], None] | None = None):
        self._enabled = False
        self._remap_enabled = True
        self._on_key_hit = on_key_hit
        self._actions: dict[tuple[int, str], dict] = {}
        self._pressed: dict[int, bool] = {}
        self._swallow_up: set[int] = set()
        self._held_key_remaps: dict[int, int] = {}
        self._phys_mods: set[int] = set()
        self._thread: threading.Thread | None = None
        self._thread_id: int | None = None
        self._worker: threading.Thread | None = None
        self._work_q: queue.SimpleQueue[tuple | None] = queue.SimpleQueue()
        self._hook = None
        self._stop = threading.Event()
        self._ready = threading.Event()
        self._callback_ref = HOOKPROC(self._callback)
        self.error: str | None = None

    # -- public -----------------------------------------------------------
    @property
    def active(self) -> bool:
        return bool(self._enabled and self._thread and self._thread.is_alive())

    def set_remap_enabled(self, enabled: bool):
        self._remap_enabled = enabled

    def set_key_hit_callback(self, cb: Callable[[int], None] | None):
        self._on_key_hit = cb

    def set_bindings(self, bindings: dict[str, dict]):
        actions: dict[tuple[int, str], dict] = {}
        for key, action in bindings.items():
            parsed = parse_binding_key(str(key))
            if parsed is None:
                continue
            led, mod = parsed
            vk = KEY_VK.get(led)
            if vk:
                actions[(vk, mod)] = action
        self._actions = actions

    def start(self) -> bool:
        if self.active:
            return True
        self.error = None
        self._stop.clear()
        self._ready.clear()
        self._phys_mods.clear()
        self._work_q = queue.SimpleQueue()
        self._worker = threading.Thread(target=self._worker_loop, daemon=True, name="hydra-inject")
        self._worker.start()
        self._thread = threading.Thread(target=self._run, daemon=True, name="hydra-remap")
        self._thread.start()
        self._ready.wait(2.0)
        if self.error or not self._hook:
            self._enabled = False
            self._work_q.put(None)
            return False
        self._enabled = True
        return True

    def stop(self):
        self._enabled = False
        self._pressed.clear()
        self._swallow_up.clear()
        self._phys_mods.clear()
        for target_vk in self._held_key_remaps.values():
            flags = (KEYEVENTF_EXTENDEDKEY if target_vk in _EXTENDED else 0) | KEYEVENTF_KEYUP
            self._send(vk=target_vk, flags=flags)
        self._held_key_remaps.clear()
        self._stop.set()
        self._work_q.put(None)
        if self._thread and self._thread.is_alive():
            if self._thread_id:
                user32.PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0)
            self._thread.join(2.0)
            if self._thread.is_alive() and self._thread_id:
                user32.PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0)
                self._thread.join(1.0)
        if self._worker and self._worker.is_alive():
            self._worker.join(1.0)
        self._thread = None
        self._thread_id = None
        self._worker = None
        self._hook = None

    # -- worker thread (never blocks WH_KEYBOARD_LL) ----------------------
    def _worker_loop(self):
        while not self._stop.is_set():
            item = self._work_q.get()
            if item is None:
                break
            kind = item[0]
            try:
                if kind == "key_down":
                    _, target_vk, trigger_mod = item
                    if trigger_mod:
                        self._release_trigger_mods(trigger_mod)
                    flags = KEYEVENTF_EXTENDEDKEY if target_vk in _EXTENDED else 0
                    self._send(vk=target_vk, flags=flags)
                elif kind == "key_up":
                    _, target_vk = item
                    flags = (KEYEVENTF_EXTENDEDKEY if target_vk in _EXTENDED else 0) | KEYEVENTF_KEYUP
                    self._send(vk=target_vk, flags=flags)
                elif kind == "action":
                    _, action, trigger_mod = item
                    self._perform(action, trigger_mod=trigger_mod)
            except Exception as exc:  # never crash worker thread
                self.error = str(exc)

    # -- hook thread ------------------------------------------------------
    def _run(self):
        try:
            self._thread_id = int(kernel32.GetCurrentThreadId())
            msg = wintypes.MSG()
            # Create this thread's message queue before stop() can post to it.
            user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0)
            self._hook = user32.SetWindowsHookExW(
                WH_KEYBOARD_LL, self._callback_ref, kernel32.GetModuleHandleW(None), 0
            )
            if not self._hook:
                self.error = f"SetWindowsHookEx failed (error {ctypes.get_last_error()})"
                return
            self._ready.set()
            while not self._stop.is_set():
                ret = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
                if ret <= 0:
                    break
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))
        finally:
            if self._hook:
                user32.UnhookWindowsHookEx(self._hook)
                self._hook = None
            self._ready.set()

    @staticmethod
    def _is_down(vk: int) -> bool:
        return bool(user32.GetAsyncKeyState(vk) & 0x8000)

    def _active_modifier(self) -> str:
        held_names = {_MOD_VK_TO_NAME[v] for v in self._phys_mods if v in _MOD_VK_TO_NAME}
        if self._is_down(0x11):
            held_names.add("ctrl")
        if self._is_down(0x10):
            held_names.add("shift")
        if self._is_down(0x12):
            held_names.add("alt")
        if self._is_down(0x5B) or self._is_down(0x5C):
            held_names.add("win")
        return next(iter(held_names)) if len(held_names) == 1 else ""

    def _lookup_action(self, vk: int) -> tuple[dict | None, str]:
        mod = self._active_modifier()
        if mod:
            action = self._actions.get((vk, mod))
            if action is not None:
                return action, mod
            # Let plain key/disable remaps still work with modifiers (e.g. Ctrl+A -> Ctrl+B),
            # while avoiding firing single-key macros/apps on Ctrl+A.
            plain = self._actions.get((vk, ""))
            if plain is not None and plain.get("type") in ("key", "disable"):
                return plain, ""
            return None, ""
        return self._actions.get((vk, "")), ""

    def _callback(self, n_code, w_param, l_param):
        if n_code == HC_ACTION and self._enabled:
            info = ctypes.cast(l_param, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
            if not (info.flags & LLKHF_INJECTED):
                vk = int(info.vkCode)
                is_down = w_param in (WM_KEYDOWN, WM_SYSKEYDOWN)
                is_up = w_param in (WM_KEYUP, WM_SYSKEYUP)

                if vk in _MOD_VK_TO_NAME:
                    if is_down:
                        self._phys_mods.add(vk)
                    elif is_up:
                        self._phys_mods.discard(vk)

                if is_down and self._on_key_hit is not None:
                    led = VK_TO_LED.get(vk)
                    if led is not None:
                        try:
                            self._on_key_hit(led)
                        except Exception:
                            pass

                if self._remap_enabled:
                    if is_down:
                        if vk in self._held_key_remaps:
                            self._work_q.put(("key_down", self._held_key_remaps[vk], ""))
                            return 1

                        action, trigger_mod = self._lookup_action(vk)
                        if action is not None:
                            self._swallow_up.add(vk)
                            if action.get("type") == "key":
                                target_vk = TARGET_VK.get(str(action.get("value", "")))
                                if target_vk:
                                    self._held_key_remaps[vk] = target_vk
                                    self._work_q.put(("key_down", target_vk, trigger_mod))
                            elif not self._pressed.get(vk):
                                self._pressed[vk] = True
                                self._work_q.put(("action", action, trigger_mod))
                            return 1
                    elif is_up:
                        self._pressed.pop(vk, None)
                        if vk in self._held_key_remaps:
                            target_vk = self._held_key_remaps.pop(vk)
                            self._swallow_up.discard(vk)
                            self._work_q.put(("key_up", target_vk))
                            return 1
                        if vk in self._swallow_up:
                            self._swallow_up.discard(vk)
                            return 1
        return user32.CallNextHookEx(None, n_code, w_param, l_param)

    # -- injection --------------------------------------------------------
    def _send(self, vk: int = 0, scan: int = 0, flags: int = 0):
        if vk and not scan and not (flags & KEYEVENTF_UNICODE):
            scan = int(user32.MapVirtualKeyW(vk, 0))
        inp = INPUT(
            type=INPUT_KEYBOARD,
            u=_INPUTUNION(ki=KEYBDINPUT(wVk=vk, wScan=scan, dwFlags=flags)),
        )
        sent = user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))
        if sent == 0:
            err = ctypes.get_last_error()
            if err == 5:
                self.error = "Blocked by an elevated (Administrator) window"
            elif err:
                self.error = f"SendInput failed (error {err})"

    def _release_trigger_mods(self, trigger_mod: str):
        if trigger_mod in ("alt", "win"):
            # Suppress Windows menu-bar / Start-menu activation when releasing Alt or Win
            self._send(vk=VK_NONAME, flags=0)
            self._send(vk=VK_NONAME, flags=KEYEVENTF_KEYUP)
        for mod_vk in _MOD_RELEASE_VKS.get(trigger_mod, ()):
            if mod_vk in self._phys_mods or self._is_down(mod_vk):
                flags = (KEYEVENTF_EXTENDEDKEY if mod_vk in _EXTENDED else 0) | KEYEVENTF_KEYUP
                self._send(vk=mod_vk, flags=flags)

    def _tap(self, vk: int):
        flags = KEYEVENTF_EXTENDEDKEY if vk in _EXTENDED else 0
        self._send(vk=vk, flags=flags)
        self._send(vk=vk, flags=flags | KEYEVENTF_KEYUP)

    def _type_text(self, text: str):
        units = text.encode("utf-16-le")
        for i in range(0, len(units) - 1, 2):
            code = units[i] | (units[i + 1] << 8)
            self._send(scan=code, flags=KEYEVENTF_UNICODE)
            self._send(scan=code, flags=KEYEVENTF_UNICODE | KEYEVENTF_KEYUP)

    def _perform_single(self, action: dict):
        kind = action.get("type")
        value = str(action.get("value", ""))
        if kind == "key":
            vk = TARGET_VK.get(value)
            if vk:
                self._tap(vk)
        elif kind == "text":
            if value:
                self._type_text(value)
        elif kind == "shortcut":
            codes = parse_shortcut(value)
            if codes:
                mods, main = codes[:-1], codes[-1]
                for mod in mods:
                    self._send(
                        vk=mod,
                        flags=KEYEVENTF_EXTENDEDKEY if mod in _EXTENDED else 0,
                    )
                self._tap(main)
                for mod in reversed(mods):
                    self._send(
                        vk=mod,
                        flags=(KEYEVENTF_EXTENDEDKEY if mod in _EXTENDED else 0)
                        | KEYEVENTF_KEYUP,
                    )
        elif kind == "media":
            vk = MEDIA_VK.get(value)
            if vk:
                self._tap(vk)
        elif kind == "launch":
            target = value.strip().strip('"')
            if target:
                if os.path.exists(target):
                    os.startfile(target)  # noqa: S606 - user-selected path
                else:
                    subprocess.Popen(target, shell=True)

    def _perform(self, action: dict, trigger_mod: str = ""):
        try:
            kind = action.get("type")
            if trigger_mod and kind in ("shortcut", "key", "text", "combo"):
                self._release_trigger_mods(trigger_mod)
            if kind == "combo":
                steps = [s for s in (action.get("steps") or []) if isinstance(s, dict)]
                delay_ms = max(0, min(2000, int(action.get("delay_ms", 50))))
                for idx, step in enumerate(steps):
                    if idx > 0 and delay_ms > 0:
                        time.sleep(delay_ms / 1000.0)
                    self._perform_single(step)
            else:
                self._perform_single(action)
        except Exception as exc:  # never crash worker thread
            self.error = str(exc)
