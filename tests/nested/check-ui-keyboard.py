#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later

"""The module and the applet with the keyboard alone, as a screen reader finds them, against a fake daemon.

Tab has to reach every control, each one with a name that says what it does, and each action has to reach the daemon
and show on the screen. The accessibility tree is read through AT-SPI, on the bus of this box only: see accessibility.py.
"""
import os
import subprocess
import sys
import time

import harness
import ui
from harness import check

harness.sandbox()
harness.require_tools("kcmshell6", "plasmawindowed")
HERE = os.path.dirname(os.path.abspath(__file__))


def refused(**environment):
    """Whether accessibility.py refuses to start with that environment."""
    run = subprocess.run([sys.executable, "-c", "import accessibility"], cwd=HERE, text=True, stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, env={**os.environ, **environment}, timeout=30)
    return run.returncode != 0 and "Refusing" in run.stdout


check("the accessibility checks refuse a DISPLAY", lambda: refused(DISPLAY=":0"), True, hold=0)
check("and an accessibility bus out of the box", lambda: refused(AT_SPI_BUS_ADDRESS="unix:path=/run/user/1000/at-spi/bus"),
      True, hold=0)

import accessibility as a11y  # noqa: E402  Only now: it pins the accessibility bus.
from fake_input import KEY_DOWN, KEY_ESC, KEY_RIGHT, KEY_SPACE, KEY_TAB, FakeInput  # noqa: E402

keyboard = FakeInput()
MONITOR = {"uuid": "dell", "connector": "DP-2", "label": "Dell U2720Q", "type": "unknown", "source": "none",
           "confirmed": False, "autoType": "unknown", "autoSource": "none"}
LAPTOP = {"uuid": "samsung", "connector": "eDP-1", "label": "Samsung ATNA60YV02-0", "type": "oled", "source": "database",
          "confirmed": False, "autoType": "oled", "autoSource": "database"}
AUDIT = [
    {"id": "screen-off/AC", "check": "screen-off", "target": "AC", "ok": False, "current": 0, "proposed": 300},
    {"id": "panel-autohide/2", "check": "panel-autohide", "target": "eDP-1", "ok": False, "current": "none"},
    {"id": "dark-theme", "check": "dark-theme", "target": "", "ok": True, "current": "BreezeDark", "currentName": "Breeze Dark",
     "proposed": "", "undoable": True, "previous": "BreezeLight", "previousName": "Breeze Light"},
    {"id": "panel-rest", "check": "panel-rest", "target": "", "ok": False, "current": 9 * 3600},
]
STATE = {"Outputs": [LAPTOP, MONITOR], "EffectState": "loaded", "Enabled": True, "PausedUntil": 0, "Audit": AUDIT}
CHANGES = ("ApplyFix", "UndoFix", "Pause", "Resume", "SetOutputType", "Preview", "EnableEffect", "Reset")


def press(key):
    a11y.press(keyboard, key)


def tour(app, limit=80):
    """The controls that Tab visits, once round: (role, name)."""
    seen = []
    for _ in range(limit):
        press(KEY_TAB)
        node = a11y.focused(app)
        stop = (node.get_role_name(), node.get_name()) if node is not None else None
        if seen and stop == seen[0]:
            break
        seen.append(stop)
    return seen


def tab_to(app, name):
    return a11y.tab_to(app, keyboard, name)


def shown(app, text):
    """Whether some text on the screen says that, as a screen reader would read it."""
    return any(text in (node.get_name() or "") for node in a11y.walk(app))


def unnamed(stops):
    return [stop for stop in stops if stop is None or not stop[1].strip()]


def called(daemon, method):
    return [call[1:] for call in daemon.calls() if call[0] == method]


def module():
    return harness.Client("kcmshell6", "kcmshell6", ui.kcm_path(), **ui.DESKTOP, **a11y.ENVIRONMENT)


UNIT = ("ResetFailedUnit", "EnableUnitFiles", "StartUnit")

with a11y.Registry(), ui.FakeSystemd() as systemd, module() as kcm:
    kcm.wait_until(ui.window_exists, "the module's window")
    app = a11y.application("kcmshell6")
    check("without the daemon, the module says so", lambda: shown(app, "The protection service is not running"), True)
    check("Start is reached with Tab", lambda: tab_to(app, "Start"), True, hold=0)
    press(KEY_SPACE)
    check("and asks systemd to enable and start it", lambda: [call[0] for call in systemd.calls() if call[0] in UNIT],
          ["EnableUnitFiles", "StartUnit"])
    systemd.set(ActiveState="failed", Result="start-limit-hit")
    check("after failing too often, the module says so", lambda: shown(app, "stopped after failing"), True)
    check("Try Again is reached with Tab", lambda: tab_to(app, "Try Again"), True, hold=0)
    press(KEY_SPACE)
    check("and resets the unit before starting it", lambda: [call[0] for call in systemd.calls() if call[0] in UNIT][2:],
          ["ResetFailedUnit", "EnableUnitFiles", "StartUnit"])

with a11y.Registry(), ui.FakeDaemon(**STATE) as daemon:
    with module() as kcm:
        kcm.wait_until(ui.window_exists, "the module's window")
        app = a11y.application("kcmshell6")
        stops = tour(app)
        print(f"info: Tab goes through {[name for _, name in filter(None, stops)]}", flush=True)
        check("every control Tab reaches in the module has a name", lambda: unnamed(stops), [], hold=0)
        names = {name for _, name in filter(None, stops)}
        expected = {"Protect OLED displays", "Type of the display on eDP-1", "Type of the display on DP-2",
                    "Brightness of the panels", "Brightness of the whole screen when nobody uses the computer", "Pause for 15 minutes",
                    "Pause until resumed", "Shortcut to pause or resume protection: None", "Check Other Settings…"}
        check("and Tab reaches all of them", lambda: sorted(expected - names), [], hold=0)

        check("the brightness is chosen with the arrows", lambda: tab_to(app, "Brightness of the panels"), True, hold=0)
        press(KEY_RIGHT)
        check("and shown at once", lambda: [round(call[0].get("PanelDim", 0), 2) for call in called(daemon, "Preview")],
              lambda got: 0.65 in got, describe="a preview at 65 %")

        check("a display gets its type with the arrows", lambda: tab_to(app, "Type of the display on DP-2"), True, hold=0)
        press(KEY_DOWN)
        check("which waits for Apply", lambda: called(daemon, "SetOutputType"), [], hold=0)
        check("Apply is reached with Tab", lambda: tab_to(app, "Apply"), True, hold=0)
        press(KEY_SPACE)
        check("and tells the daemon", lambda: called(daemon, "SetOutputType"), [["dell", "oled"]])
        check("which also ends the preview", lambda: len(called(daemon, "StopPreview")) > 0, True)

        check("pausing", lambda: tab_to(app, "Pause for 15 minutes"), True, hold=0)
        press(KEY_SPACE)
        check("reaches the daemon", lambda: called(daemon, "Pause"), [[900]])
        check("and the module says so", lambda: shown(app, "Protection is paused until"), True)
        check("Resume is there", lambda: tab_to(app, "Resume"), True, hold=0)
        press(KEY_SPACE)
        check("and resumes", lambda: called(daemon, "Resume"), [[]])
        check("the module says it no more", lambda: shown(app, "Protection is paused until"), False)

        daemon.set(EffectState="unsupported")
        check("without graphics acceleration, the module says protection cannot act",
              lambda: shown(app, "without graphics acceleration") and shown(app, "Protection cannot act"), True)
        daemon.set(EffectState="loaded")
        check("and stops saying it when it can", lambda: shown(app, "without graphics acceleration"), False)

        before = daemon.calls()
        check("the audit is reached with Tab", lambda: tab_to(app, "Check Other Settings…"), True, hold=0)
        press(KEY_SPACE)
        check("and opens", lambda: shown(app, "Nothing changes until you press its button"), True)
        check("opening it only reads", lambda: [call[0] for call in daemon.calls()[len(before):] if call[0] in CHANGES], [],
              hold=1)
        check("each fix says what there is and what there would be",
              lambda: [text for text in ("Now:", "never", "Proposed:", "5 min") if not shown(app, text)], [])
        for button, call in (("Turn off the screen, on AC power: Apply", ["ApplyFix", "screen-off/AC", ""]),
                             ("Taskbar or panel on eDP-1: Dodge Windows", ["ApplyFix", "panel-autohide/2", "dodgewindows"]),
                             ("Dark color scheme: Undo", ["UndoFix", "dark-theme"]),
                             ("Rest of the display: Turn Off Screen", ["ApplyFix", "panel-rest", ""])):
            check(f"“{button}” is reached with Tab", lambda: tab_to(app, button), True, hold=0)
            press(KEY_SPACE)
            check("and reaches the daemon", lambda: call in daemon.calls(), True)

        for _ in range(3):  # Back to the main page, then closed.
            if kcm.process.poll() is None:
                press(KEY_ESC)
                time.sleep(0.5)
        kcm.wait_until(lambda: kcm.process.poll() is not None, "Escape to close the module")

    ui.install_applet()
    with harness.Client("plasmawindowed", "plasmawindowed", ui.APPLET_ID, **ui.DESKTOP, **a11y.ENVIRONMENT) as applet:
        applet.wait_until(ui.window_exists, "the applet's window")
        app = a11y.application("plasmawindowed")
        stops = tour(app)
        print(f"info: Tab goes through {[name for _, name in filter(None, stops)]}", flush=True)
        check("every control Tab reaches in the applet has a name", lambda: unnamed(stops), [], hold=0)
        check("pausing from the applet", lambda: tab_to(app, "Pause for 1 hour"), True, hold=0)
        press(KEY_SPACE)
        check("reaches the daemon", lambda: called(daemon, "Pause")[-1], [3600])
        check("and the applet says so", lambda: shown(app, "Protection paused"), True)
        check("Resume is there", lambda: tab_to(app, "Resume"), True, hold=0)
        press(KEY_SPACE)
        check("and resumes", lambda: len(called(daemon, "Resume")), 2)
harness.finish()
