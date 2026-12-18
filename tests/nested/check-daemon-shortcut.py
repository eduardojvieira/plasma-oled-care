#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later

"""RF7: the global shortcut pauses protection until resumed, and resumes it. It comes with no key; a key given in System
Settings stays after the daemon restarts. With PLASMA=1, KWin handles keys, and the key itself is pressed.
"""
import os

import harness
from daemon import Daemon, connect_monitor, get, has_owner
from harness import GLib, check

harness.sandbox()
connect_monitor("Virtual-0", "oled-declared-atna60hu02")
SERVICE = "org.kde.kglobalaccel"
ACTION = ["plasma-oled-care", "toggle-pause", "Plasma OLED Care", "Pause or Resume Protection"]
META, CTRL, KEY_P = 0x10000000, 0x04000000, 0x50  # Qt::META | Qt::CTRL | Qt::Key_P
NO_AUTOLOADING = 4  # As System Settings saves a key.

if not has_owner(SERVICE):
    harness.skip("kglobalaccel is not running inside KWin")


def accel(method, signature="", *args):
    return harness.call(SERVICE, "/kglobalaccel", "org.kde.KGlobalAccel", method, signature, *args)


def component(method, signature="", *args):
    path = accel("getComponent", "s", ACTION[0])[0]
    return harness.call(SERVICE, path, "org.kde.kglobalaccel.Component", method, signature, *args)


def actions():
    try:
        return component("shortcutNames")[0]
    except GLib.Error:
        return []


def press():
    """What KWin does when the key is pressed."""
    component("invokeShortcut", "s", ACTION[1])


with Daemon():
    check("the daemon offers the action to System Settings", actions, [ACTION[1]])
    check("with no key", lambda: accel("shortcut", "as", ACTION)[0], [])
    press()
    check("the shortcut pauses until resumed", lambda: get("PausedUntil"), -1)
    press()
    check("and resumes", lambda: get("PausedUntil"), 0)
    accel("setShortcut", "asaiu", ACTION, [META | CTRL | KEY_P], NO_AUTOLOADING)

with Daemon():
    check("a key given in System Settings stays after a restart", lambda: accel("shortcut", "as", ACTION)[0],
          [META | CTRL | KEY_P], hold=1)
    if os.environ.get("PLASMA"):
        from fake_input import KEY_LEFTCTRL, KEY_LEFTMETA, KEY_P, FakeInput
        keyboard = FakeInput()
        keyboard.keys(KEY_LEFTMETA, KEY_LEFTCTRL, KEY_P)
        check("pressing it pauses", lambda: get("PausedUntil"), -1)
        keyboard.keys(KEY_LEFTMETA, KEY_LEFTCTRL, KEY_P)
        check("and pressing it again resumes", lambda: get("PausedUntil"), 0)
    else:
        print("info: KWin runs with --no-global-shortcuts: the key itself is pressed with PLASMA=1", flush=True)
harness.finish()
