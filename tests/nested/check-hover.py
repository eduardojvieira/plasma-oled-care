#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later

"""RF1: the pointer restores the panel under it, and 1500 ms after it leaves the panel dims again. Menus never dim."""
import time

import harness
from fake_input import FakeInput
from harness import check, configure, gray
from screenshot import Shot

harness.sandbox()
harness.require_tools("kwriteconfig6")
harness.require_opengl()
EFFECT = harness.effect_id()
DIMMED, FULL = gray(0.6), 255
INSIDE, OUTSIDE = (900, 780), (900, 300)


def panel_red():
    return Shot().rgb(600, 780)[0]


def popup_red():
    return Shot().rgb(300, 650)[0]


def leave():
    """Moves the pointer out and returns how long the panel stayed at full brightness."""
    start = time.monotonic()
    pointer.move(*OUTSIDE)
    while panel_red() == FULL:
        if time.monotonic() - start > 10:
            return float("inf")
    return round(time.monotonic() - start, 2)


pointer = FakeInput()
pointer.move(*OUTSIDE)
configure(EFFECT, Outputs="Virtual-0", ShiftEnabled="false")
with harness.Panel("panel") as panel:
    panel.wait_until(lambda: panel_red() > 100, "the panel to appear")
    check("dimmed before the pointer arrives", panel_red, DIMMED, tolerance=2)
    pointer.move(*INSIDE)
    check("the pointer restores it", panel_red, FULL, timeout=1, hold=2)
    delay = leave()
    check("leaving dims it, but not before 1500 ms", lambda: delay, lambda got: 1.5 <= got < 3,
          describe="from 1.5 to 3 s", hold=0)
    check("then it is dimmed again", panel_red, DIMMED, tolerance=2)

    pointer.move(*INSIDE)
    check("the pointer restores it every time", panel_red, FULL, timeout=1, hold=0.2)
    pointer.move(*OUTSIDE)
    time.sleep(0.7)
    pointer.move(*INSIDE)
    check("coming back before 1500 ms cancels the dimming", panel_red, FULL, timeout=0, hold=2)
    for _ in range(5):
        pointer.move(*OUTSIDE)
        pointer.move(*INSIDE)
    check("crossing the border repeatedly leaves it restored", panel_red, FULL, hold=2)
    pointer.move(*OUTSIDE)
    check("and still dims it on leaving", panel_red, DIMMED, tolerance=2)

    panel.update(shown=False)
    check("the panel closes", panel_red, 0)
    pointer.move(*INSIDE)
    panel.update(shown=True)
    check("a panel that appears under the pointer is not dimmed", panel_red, FULL, hold=1)

    configure(EFFECT, HoverRestore="false")
    check("HoverRestore=false dims it under the pointer too", panel_red, DIMMED, tolerance=2, timeout=1.3)
    pointer.move(*OUTSIDE)
    pointer.move(*INSIDE)
    check("and the pointer does not restore it", panel_red, DIMMED, tolerance=2, timeout=0)
    configure(EFFECT, HoverRestore="true")
    check("HoverRestore=true restores it at once", panel_red, FULL, timeout=1)

    configure(EFFECT, HoverLeaveDelayMs=0, FadeMs=2000)
    pointer.move(*OUTSIDE)
    check("HoverLeaveDelayMs and FadeMs are used", panel_red, lambda got: DIMMED + 5 < got < FULL - 5,
          describe="halfway through a slow fade", hold=0, timeout=1.5)
    check("the slow fade ends at the same value", panel_red, DIMMED, tolerance=2)
    configure(EFFECT, HoverLeaveDelayMs=1500, FadeMs=150)

    pointer.move(*INSIDE)
    pointer.click()
    check("the panel menu opens at full brightness", popup_red, FULL)
    pointer.move(300, 650)
    check("with the pointer in its menu, the panel dims", panel_red, DIMMED, tolerance=2)
    check("and the menu does not", popup_red, FULL)
harness.finish()
