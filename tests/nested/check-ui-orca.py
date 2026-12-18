#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later

"""The module, its audit and the applet as Orca reads them: it has to say the name of every control that Tab reaches.

Orca runs in this box, on its accessibility bus only (see accessibility.py), and without a voice: what it would say is
taken from its debug log. speech-dispatcher is told not to start, so that nothing here can reach the sound of the machine.
Skipped where Orca is not installed.
"""
import os
import re
import subprocess
import time

import harness
import ui
from harness import check

harness.sandbox()
harness.require_tools("kcmshell6", "plasmawindowed", "orca")

import accessibility as a11y  # noqa: E402  It pins the accessibility bus, which Orca inherits.
from fake_input import KEY_ESC, KEY_SPACE, KEY_TAB, FakeInput  # noqa: E402

keyboard = FakeInput()
LOG = os.path.join(harness.sandbox(), "orca.log")
SPEECH_SOCKET = os.path.join(os.environ["XDG_RUNTIME_DIR"], "speech-dispatcher", "speechd.sock")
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


def spoken():
    """Everything Orca has said until now, as one text."""
    try:
        with open(LOG, errors="replace") as log:
            return "\n".join(re.findall(r"SPEECH OUTPUT: '(.*?)'\{", log.read()))
    except FileNotFoundError:
        return ""


def tour(app, limit=80):
    """The names of the controls that Tab visits, once round."""
    seen = []
    for _ in range(limit):
        a11y.press(keyboard, KEY_TAB)
        time.sleep(0.2)  # Orca reads each one when the focus gets there.
        node = a11y.focused(app)
        name = node.get_name() if node is not None else ""
        if seen and name == seen[0]:
            break
        seen.append(name)
    return seen


# How the sentence under each section starts: what it does and what for.
HINTS = {
    "Displays": "Only OLED displays are protected.",
    "Taskbar and Panels": "The taskbar and the other panels of the desktop show the same thing",
    "Windows": "A window that stays open for hours wears the display too.",
    "When Nobody Is Using the Computer": "A picture that does not change for a long time",
    "Pause": "Turns protection off for a while",
    "Other Settings": "Other settings of the system matter as much",
}


# Names that only mean something to somebody who read the spec.
JARGON = ("guard", "Guard", "fades", "Fades", "nfocused", "KWin", "PowerDevil", "EDID")


def jargon(app):
    return [text for text in texts(app) if any(word in text for word in JARGON)]


def texts(app):
    return [node.get_name() or "" for node in a11y.walk(app)]


def read_aloud(what, app):
    names = tour(app)
    print(f"info: Tab goes through {names}", flush=True)
    check(f"{what}: Tab reaches controls, all with a name", lambda: len(names) > 1 and all(name.strip() for name in names), True,
          timeout=0, hold=0)
    check(f"{what}: Orca says the name of each one", lambda: [name for name in names if name not in spoken()], [], hold=0)


# speech-dispatcher starts when a program asks, unless its configuration says not to.
os.makedirs(os.path.join(os.environ["XDG_CONFIG_HOME"], "speech-dispatcher"))
with open(os.path.join(os.environ["XDG_CONFIG_HOME"], "speech-dispatcher", "speechd.conf"), "w") as file:
    file.write("DisableAutoSpawn\n")

with a11y.Registry(), ui.FakeDaemon(**STATE), harness.Client("orca", "orca", "--debug-file", LOG, **ui.DESKTOP) as orca:
    orca.wait_until(lambda: "Screen reader on" in spoken(), "Orca to start", timeout=60)
    with harness.Client("kcmshell6", "kcmshell6", ui.kcm_path(), **ui.DESKTOP, **a11y.ENVIRONMENT) as kcm:
        kcm.wait_until(ui.window_exists, "the module's window")
        app = a11y.application("kcmshell6")
        check("Orca announces the module", lambda: "OLED Care" in spoken(), True)
        check("every section of the module has a title", lambda: [title for title in HINTS if title not in texts(app)], [], hold=0)
        check("and under it a sentence that says what it does", lambda: [title for title, hint in HINTS.items()
                                                                          if not any(text.startswith(hint) for text in texts(app))], [],
              hold=0)
        check("it uses no internal names", lambda: jargon(app), [], hold=0)
        check("and has no Help button, as there is no handbook behind it", lambda: a11y.find(app, "Help"), None, hold=0)
        read_aloud("the module", app)
        check("Orca reads the sentence of each section on the way", lambda: [title for title, hint in HINTS.items()
                                                                             if hint not in spoken()], [], hold=0)
        check("the audit is reached with Tab", lambda: a11y.tab_to(app, keyboard, "Check Other Settings…"), True, hold=0)
        a11y.press(keyboard, KEY_SPACE)
        check("and opens", lambda: any("Nothing changes until you press its button" in (node.get_name() or "")
                                       for node in a11y.walk(app)), True)
        read_aloud("the audit", app)
        check("the audit uses no internal names either", lambda: jargon(app), [], hold=0)
        check("with what each button would do", lambda: [name for name in ("Turn off the screen, on AC power: Apply",
                                                                           "Dark color scheme: Undo") if name not in spoken()], [])
        for _ in range(3):  # Back to the main page, then closed.
            if kcm.process.poll() is None:
                a11y.press(keyboard, KEY_ESC)
                time.sleep(0.5)
        kcm.wait_until(lambda: kcm.process.poll() is not None, "Escape to close the module")

    ui.install_applet()
    with harness.Client("plasmawindowed", "plasmawindowed", ui.APPLET_ID, **ui.DESKTOP, **a11y.ENVIRONMENT) as applet:
        applet.wait_until(ui.window_exists, "the applet's window")
        read_aloud("the applet", a11y.application("plasmawindowed"))
        check("nor does the applet", lambda: jargon(a11y.application("plasmawindowed")), [], hold=0)

    check("Orca is still running", lambda: orca.process.poll(), None, timeout=0, hold=0)
    check("and speech-dispatcher did not stay: nothing was said aloud",
          lambda: (os.path.exists(SPEECH_SOCKET),
                   subprocess.run(["pgrep", "-f", f"speech-dispatcher.*{re.escape(SPEECH_SOCKET)}"], stdout=subprocess.DEVNULL).returncode),
          (False, 1), timeout=0, hold=0)
harness.finish()
