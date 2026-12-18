#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later

"""The applet in the system tray of a real plasmashell, against a fake daemon: it shows itself only when there is
something to say, opens from the tray, and its buttons reach the daemon. Read and used through AT-SPI, as a screen reader
would, on the accessibility bus of this box only.
"""
import os
import time

import harness
import ui
from harness import check

harness.sandbox()
os.environ.update({"QT_LINUX_ACCESSIBILITY_ALWAYS_ON": "1", **ui.DESKTOP})  # For plasmashell, started below.
import accessibility as a11y  # noqa: E402  After sandbox(): it pins the accessibility bus.
from fake_input import KEY_ESC, KEY_SPACE, FakeInput  # noqa: E402
from plasma import Plasma  # noqa: E402

keyboard = FakeInput()
LAPTOP = {"uuid": "samsung", "connector": "eDP-1", "label": "Samsung ATNA60YV02-0", "type": "oled", "source": "database",
          "confirmed": False, "autoType": "oled", "autoSource": "database"}
PAUSED = {"Outputs": [LAPTOP], "EffectState": "loaded", "Enabled": True, "PausedUntil": int(time.time()) + 3600, "Stage": 2}
TITLE = "OLED Care"


def tray_item(app):
    """The applet's button in the panel, if it is on the panel and not among the hidden icons."""
    return next((node for node in a11y.walk(app) if node.get_name() == TITLE and node.get_n_actions() == 3
                 and a11y.has(node, a11y.State.SHOWING)), None)


def says(app, text):
    return any(text in (node.get_name() or "") for node in a11y.walk(app) if a11y.has(node, a11y.State.SHOWING))


def called(daemon, method):
    return [call[1:] for call in daemon.calls() if call[0] == method]


ui.install_applet()  # Before Plasma starts, as after cmake --install and a new login.
with a11y.Registry(), ui.FakeDaemon(**PAUSED) as daemon, Plasma():
    app = a11y.application("plasmashell", timeout=40)
    check("paused, the applet shows itself in the tray", lambda: tray_item(app) is not None, True, timeout=20)
    tray_item(app).do_action(0)
    check("it opens from the tray", lambda: says(app, "Protection is paused until"), True)

    check("Resume is reached with Tab", lambda: a11y.tab_to(app, keyboard, "Resume"), True, hold=0)
    a11y.press(keyboard, KEY_SPACE)
    check("and resumes", lambda: called(daemon, "Resume"), [[]])
    check("the applet offers to pause again", lambda: says(app, "Pause for 15 minutes"), True)

    check("pausing for 15 minutes", lambda: a11y.tab_to(app, keyboard, "Pause for 15 minutes"), True, hold=0)
    a11y.press(keyboard, KEY_SPACE)
    check("reaches the daemon", lambda: called(daemon, "Pause"), [[900]])
    check("and the applet says so", lambda: says(app, "Protection is paused until"), True)

    a11y.press(keyboard, KEY_ESC)
    check("Escape closes it", lambda: says(app, "Protection is paused until"), False)
    daemon.set(PausedUntil=0, Stage=0)
    check("with nothing to say, it leaves the panel for the hidden icons", lambda: tray_item(app) is None, True,
          timeout=10)
    daemon.set(EffectState="not-loaded")
    check("and comes back when there is a problem", lambda: tray_item(app) is not None, True, timeout=10)
harness.finish()
