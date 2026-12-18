#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later

"""A brightness is not chosen blind: moving it in the module shows it on the screen at once, with the real daemon and
effect. Without Apply it goes back to the saved value, also when the module is closed or killed; with Apply it stays.
"""
import os
import signal
import subprocess

import harness
import ui
from daemon import Daemon, connect_monitor, get
from harness import check, gray
from screenshot import Shot

harness.sandbox()
harness.require_tools("kcmshell6")
import accessibility as a11y  # noqa: E402  After sandbox(): it pins the accessibility bus.
from fake_input import KEY_ESC, KEY_LEFT, KEY_RIGHT, KEY_SPACE, FakeInput  # noqa: E402

connect_monitor("Virtual-0", "oled-declared-atna60hu02")
keyboard = FakeInput()
SLIDER = "Brightness of the panels"


def panel():
    """The panel at the bottom, white when not dimmed. The module's window stays above it."""
    return Shot().rgb(600, 780)[0]


def saved():
    return subprocess.run(["kreadconfig6", "--file", "plasmaoledcarerc", "--group", "Effect", "--key", "PanelDim",
                           "--default", "0.6"], text=True, stdout=subprocess.PIPE, check=True).stdout.strip()


class Module(harness.Client):
    def __init__(self):
        super().__init__("kcmshell6", "kcmshell6", ui.kcm_path(), **ui.DESKTOP, **a11y.ENVIRONMENT)
        self.wait_until(ui.window_exists, "the module's window")
        ui.place(900, 700)
        self.app = a11y.application("kcmshell6")

    def slide(self, key, times):
        check(f"the focus reaches “{SLIDER}”", lambda: a11y.tab_to(self.app, keyboard, SLIDER), True, hold=0)
        for _ in range(times):
            a11y.press(keyboard, key)


with a11y.Registry(), Daemon(), harness.Panel("panel"):
    check("the effect is loaded", lambda: get("EffectState"), "loaded", timeout=20)
    check("the panel is at its saved brightness", panel, gray(0.6), tolerance=2)

    with Module() as module:
        module.slide(KEY_RIGHT, 2)
        check("moving the slider shows it on the panel at once", panel, gray(0.7), tolerance=2)
        check("without saving it", saved, "0.6", hold=0)
        a11y.press(keyboard, KEY_ESC)
        module.wait_until(lambda: module.process.poll() is not None, "Escape to close the module")
    check("closed without Apply, the panel goes back", panel, gray(0.6), tolerance=2)

    with Module() as module:
        module.slide(KEY_LEFT, 3)
        check("a preview again", panel, gray(0.45), tolerance=2)
        os.kill(module.process.pid, signal.SIGKILL)
        module.process.wait()
    check("killed, the module leaves the panel as it was", panel, gray(0.6), tolerance=2)

    with Module() as module:
        module.slide(KEY_LEFT, 2)
        check("the panel follows the slider", panel, gray(0.5), tolerance=2)
        check("Apply is reached with Tab", lambda: a11y.tab_to(module.app, keyboard, "Apply"), True, hold=0)
        a11y.press(keyboard, KEY_SPACE)
        check("Apply saves it", saved, "0.5")
        a11y.press(keyboard, KEY_ESC)
        module.wait_until(lambda: module.process.poll() is not None, "Escape to close the module")
    check("and the panel keeps it after closing", panel, gray(0.5), tolerance=2, hold=2)
harness.finish()
