#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later

"""Screenshots of the interface with made-up data, for people to look at. Checks nothing.

    OLEDCARE_THEME=ryoku OLEDCARE_THEME_SOURCE=~/.local/share OLEDCARE_KCM=... OLEDCARE_APPLET=... \\
        WIDTH=1400 HEIGHT=1100 ./run-nested.sh ./capture-ui.py <directory> [state...]

OLEDCARE_THEME is breeze-light, breeze-dark or ryoku. Without states, it takes them all. For another language, set
LANGUAGE and give its compiled catalog in OLEDCARE_CATALOG, such as build/po/es/plasma_oled_care.mo.
"""
import os
import shutil
import sys
import time

import harness
import ui
from screenshot import Shot

harness.sandbox()
harness.require_tools("kcmshell6", "plasmawindowed", "plasma-apply-colorscheme")
directory = os.path.abspath(sys.argv[1])
os.makedirs(directory, exist_ok=True)
theme = os.environ.get("OLEDCARE_THEME", "breeze-light")
ui.apply_theme(theme)
language = os.environ.get("LANGUAGE", "en").split(":")[0]
if os.environ.get("OLEDCARE_CATALOG"):
    # Where KLocalizedString looks for it, as it would once installed.
    messages = os.path.join(os.environ["XDG_DATA_HOME"], "locale", language, "LC_MESSAGES")
    os.makedirs(messages, exist_ok=True)
    shutil.copy(os.environ["OLEDCARE_CATALOG"], os.path.join(messages, "plasma_oled_care.mo"))

now = int(time.time())
LAPTOP = {"uuid": "edid:3f2a", "connector": "eDP-1", "label": "Samsung ATNA60YV02-0", "type": "oled", "source": "database",
          "confirmed": False, "autoType": "oled", "autoSource": "database"}
MONITOR = {"uuid": "edid:9c41", "connector": "DP-2", "label": "Dell U2720Q", "type": "unknown", "source": "none",
           "confirmed": False, "autoType": "unknown", "autoSource": "none"}
AUDIT = [
    {"id": "screen-off/AC", "check": "screen-off", "target": "AC", "ok": False, "current": 0, "proposed": 300},
    {"id": "screen-off/Battery", "check": "screen-off", "target": "Battery", "ok": True, "current": 300, "proposed": 300},
    {"id": "panel-autohide/eDP-1", "check": "panel-autohide", "target": "eDP-1", "ok": False, "current": "none"},
    {"id": "dark-theme", "check": "dark-theme", "target": "", "ok": True, "current": "BreezeDark", "currentName": "Breeze Dark",
     "proposed": "", "undoable": True, "previous": "BreezeLight", "previousName": "Breeze Light"},
    {"id": "brightness", "check": "brightness", "target": "", "ok": False, "current": 92, "since": now - 5 * 3600,
     "complete": False, "available": True},
    {"id": "panel-rest", "check": "panel-rest", "target": "", "ok": False, "current": 9 * 3600 + 20 * 60},
]
NORMAL = {"Outputs": [LAPTOP, MONITOR], "EffectState": "loaded", "Audit": AUDIT}
STATES = {
    "normal": NORMAL,
    "paused": {**NORMAL, "Stage": 2, "PausedUntil": now + 3600},
    "not-loaded": {**NORMAL, "EffectState": "not-loaded", "OtherDimmingEffects": ["diminactive"]},
    "unsupported": {**NORMAL, "EffectState": "unsupported"},
    "no-oled": {**NORMAL, "Outputs": [{**MONITOR, "type": "lcd", "source": "user", "confirmed": True}]},
    "disabled": {**NORMAL, "Enabled": False},
}
wanted = sys.argv[2:] or list(STATES) + ["stopped"]


def capture(name, width, height):
    ui.place(width, height)
    suffix = "" if language == "en" else f"-{language}"
    path = os.path.join(directory, f"{name}-{theme}-scale-{harness.scale():g}{suffix}.png")
    Shot(window=True).save(path)
    print(f"saved {path}", flush=True)


for state in wanted:
    if state == "stopped":
        with ui.Kcm() as kcm:
            capture("kcm-stopped", 900, 700)
        with ui.AppletWindow():
            capture("applet-stopped", 420, 330)
        continue
    with ui.FakeDaemon(**STATES[state]):
        with ui.Kcm() as kcm:
            capture(f"kcm-{state}", 900, 1400)
        if state == "normal":
            with ui.Kcm("audit"):
                capture("audit", 900, 1050)
        with ui.AppletWindow():
            capture(f"applet-{state}", 420, 330)
