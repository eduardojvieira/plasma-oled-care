#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later

"""The four visibility modes of a real Plasma panel. One that hides must leave the screen, keep no animations, and be
protected again when it comes back, without showing itself at full brightness on the way out or in.

"control" means Outputs is empty: if one of those fails, the problem is in Plasma or in this test, not in the effect.
"""
import math
import time

import harness
from fake_input import FakeInput
from harness import check, configure, gray
from plasma import AWAY, Plasma, band, column, device, displaced, push_edge, run_script_on, slow_animations
from screenshot import Shot

harness.sandbox()
harness.require_tools("kwriteconfig6")
harness.require_opengl()
EFFECT = harness.effect_id()
COUNTER = "oledcare-framecounter"
SLIDE = 0.2  # Seconds that KWin takes to slide a panel in or out.


def visible_rows(values):
    return sum(value > 50 for value in values)  # The background is black.


def rows():
    return visible_rows(column(Shot()))


def brightest():
    return max(column(Shot()))


def active():
    return harness.is_active(EFFECT)


def slow_down():
    """Makes the slide last for 10 screenshots, and at least 1 s: without a GPU each one can take half a second."""
    start = time.monotonic()
    for _ in range(5):
        Shot()
    factor = max(5, math.ceil(10 * (time.monotonic() - start) / 5 / SLIDE))
    print(f"info: animations {factor} times slower", flush=True)
    slow_animations(factor)
    return factor * SLIDE


def slide(act):
    """Runs act and watches the panel move. Returns the brightest value, how many positions there were on the way, and
    how many times it appeared or disappeared."""
    act()
    seen = []
    end = time.monotonic() + slide_time + 1.5
    while time.monotonic() < end:
        seen.append(column(Shot()))
    heights = [visible_rows(values) for values in seen]
    jumps = sum((before == 0) != (after == 0) for before, after in zip(heights, heights[1:]))
    return max(map(max, seen)), len(set(heights) - {heights[0], heights[-1]}), jumps


def no_flash(name, act, limit):
    """limit None: only checks that the slide can be seen, for the control."""
    peak, positions, jumps = slide(act)
    check(f"{name}: positions seen on the way", lambda: positions, lambda got: got >= 3, describe="at least 3", hold=0,
          timeout=0)
    check(f"{name}: times it appeared or disappeared", lambda: jumps, 1, hold=0, timeout=0)
    if limit is not None:
        check(f"{name}: it never gets brighter", lambda: peak, lambda got: got <= limit + 2, describe=f"{limit} at most",
              hold=0, timeout=0)


def place(y):
    """The window is beside the column that is measured, over the panel or far from it."""
    run_script_on("window", f"w.frameGeometry = {{x: 200, y: {y}, width: 300, height: 150}};")


def over():
    place(650)


def away():
    place(100)


pointer = FakeInput()
pointer.move(*AWAY)
configure(EFFECT, Outputs="")
with Plasma() as plasma, harness.AppWindow("window", height=150) as window:
    window.wait_until(lambda: Shot().rgb(device(640), device(400))[0] == 255, "the window to appear")
    slide_time = slow_down()
    away()
    for who, outputs in (("control, ", ""), ("", "Virtual-0")):
        plasma.panel(hiding="none")
        pointer.move(*AWAY)
        configure(EFFECT, Outputs="", ShiftStepOverride=44)
        check(f"{who}none: the panel is on screen", rows, lambda got: got > 20, describe="more than 20 rows")
        full = brightest()
        configure(EFFECT, Outputs=outputs)
        usual = round(full * gray(0.6) / 255) if outputs else full
        limit = usual if outputs else None
        check(f"{who}none: the panel", brightest, usual, tolerance=2)
        check(f"{who}none: the effect is active", active, bool(outputs))
        time.sleep(1)
        reference = band(Shot())

        plasma.panel(hiding="windowsgobelow")
        over()
        check(f"{who}windowsgobelow: the panel stays over the window", brightest, usual, tolerance=2, hold=1)
        check(f"{who}windowsgobelow: the effect is active", active, bool(outputs))
        away()

        no_flash(f"{who}autohide, going out", lambda: plasma.panel(hiding="autohide"), limit)
        check(f"{who}autohide: rows of panel left on screen", rows, 0)
        check(f"{who}autohide: nothing animated while it is hidden", active, False)
        push_edge(pointer)
        check(f"{who}autohide: the pointer at the edge brings it back, at full brightness", brightest, full, tolerance=2)
        pointer.move(*AWAY)
        check(f"{who}autohide: it hides when the pointer leaves", rows, 0, hold=2)
        check(f"{who}autohide: and nothing is animated", active, False)

        no_flash(f"{who}dodgewindows, coming in", lambda: plasma.panel(hiding="dodgewindows"), limit)
        check(f"{who}dodgewindows: the panel", brightest, usual, tolerance=2)
        check(f"{who}dodgewindows: the effect is active", active, bool(outputs))
        for turn in ("first", "second"):
            no_flash(f"{who}dodgewindows, {turn} time out", over, limit)
            check(f"{who}dodgewindows: rows of panel under the window", rows, 0)
            check(f"{who}dodgewindows: nothing animated while it is hidden", active, False)
            no_flash(f"{who}dodgewindows, {turn} time in", away, limit)
            check(f"{who}dodgewindows: back as it was, dimmed and shifted", lambda: displaced(reference, band(Shot())), 0)
            check(f"{who}dodgewindows: and active", active, bool(outputs))
        over()
        check(f"{who}dodgewindows: hidden again", rows, 0)
        push_edge(pointer)
        check(f"{who}dodgewindows: the pointer at the edge brings it back over the window", brightest, full, tolerance=2)
        pointer.move(*AWAY)
        check(f"{who}dodgewindows: and it hides when the pointer leaves", rows, 0, hold=2)
        check(f"{who}dodgewindows: with nothing animated", active, False)
        away()

    # Without the effect of KWin that slides it out, nothing tells when the panel is gone.
    # Once it is still: unloaded halfway, slidingpopups would leave its own blur role behind.
    check("the panel is back in its place", lambda: displaced(reference, band(Shot())), 0)
    harness.kwin("/Effects", "org.kde.kwin.Effects", "unloadEffect", "s", "slidingpopups")
    over()
    check("without slidingpopups: the panel hides too", rows, 0)
    check("without slidingpopups: nothing is animated", active, False)
    if COUNTER in harness.effects_property("loadedEffects"):
        check("without slidingpopups: the blur role is not left behind",
              lambda: harness.kwin("/Effects", "org.kde.kwin.Effects", "debug", "ss", COUNTER, "forced-blur")[0], "0")
    away()
    check("without slidingpopups: and comes back dimmed and shifted", lambda: displaced(reference, band(Shot())), 0)
harness.finish()
