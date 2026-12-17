#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later

"""RF4: any input ends the static guard in less than 200 ms. Must run alone: a loaded machine is slower."""
import statistics
import time

import harness
from daemon import Daemon, connect_monitor, settings, wait_for_guard
from fake_input import FakeInput
from harness import check, configure, gray
from screenshot import Shot

harness.sandbox()
harness.require_tools("kwriteconfig6")
harness.require_opengl()
EFFECT = harness.effect_id()


def brightness():
    return Shot().rgb(640, 400)[0]


def measure(name, begin, act, attempts=7):
    """The time from the input to the moment when the effect has no animations left: full brightness again."""
    times = []
    for attempt in range(attempts):
        begin()
        harness.settle(brightness, gray(0.7), tolerance=2)
        start = time.monotonic()
        act(attempt)
        while harness.is_active(EFFECT) and time.monotonic() < start + 2:
            time.sleep(0.002)
        times.append(round((time.monotonic() - start) * 1000))
    check(f"{name}: ms to full brightness", lambda: statistics.median(times), lambda got: got < 200,
          describe=f"less than 200 (all: {times})", hold=0, timeout=0)
    check(f"{name}: and it is", brightness, 255)


def step():
    configure(EFFECT, Stage=0)
    configure(EFFECT, Stage=1)


pointer = FakeInput()
pointer.move(1000, 600)
# Only the window has animations, and only during the guard. A slow fade must not make the guard slower.
configure(EFFECT, Outputs="Virtual-0", PanelDim="1.0", ShiftEnabled="false", FadeMs=1000)
with harness.AppWindow("A") as window:
    window.wait_until(lambda: brightness() == 255, "the window to appear")
    measure("the pointer, with the effect alone", step, lambda attempt: pointer.move(900 + attempt, 600))

    configure(EFFECT, Outputs="")
    connect_monitor("Virtual-0", "oled-declared-atna60hu02")
    settings("Guard", GuardTimeoutSec=1)
    settings("Effect", PanelDim="1.0", ShiftEnabled="false", FadeMs=1000)
    settings("General", EffectKeysImported="true")
    with Daemon():
        measure("the pointer, with the daemon", wait_for_guard, lambda attempt: pointer.move(800 + attempt, 600))
        # Last, because nobody but the daemon notices a key.
        measure("a key", wait_for_guard, lambda attempt: pointer.key())
harness.finish()
