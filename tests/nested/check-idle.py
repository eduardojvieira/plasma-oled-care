#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later

"""RN1: no frames at rest. And the opposite: every change reaches the screen by itself.

A screenshot composes the scene, so it would hide a missing repaint: between a change and its check there are none here.
Needs the framecounter test effect in PLUGINS.
"""
import os
import time

import harness
from fake_input import FakeInput
from harness import check, configure, gray
from screenshot import Shot

harness.sandbox()
harness.require_tools("kwriteconfig6")
harness.require_opengl()
EFFECT = harness.effect_id()
COUNTER = "oledcare-framecounter"
if not os.environ.get("PLUGINS") and COUNTER not in harness.effects_property("loadedEffects"):
    harness.skip("the frame counter was not built: KWin's development files are missing")
if COUNTER not in harness.effects_property("loadedEffects"):
    raise SystemExit(f"{COUNTER} was built but KWin did not load it")


def frames():
    return int(harness.kwin("/Effects", "org.kde.kwin.Effects", "debug", "ss", COUNTER, "")[0])


def quiet():
    """Waits until KWin stops composing. Screenshots and clients that appear also cost frames."""
    harness.settle(lambda: (before := frames(), time.sleep(0.5), frames() - before)[2], 0, timeout=15, hold=0)


def reaches_the_screen(name, act, at_least=1, seconds=0.6):
    quiet()
    start = frames()
    act()
    time.sleep(seconds)
    check(f"{name} is painted", lambda: frames() - start, lambda got: got >= at_least,
          describe=f"at least {at_least} frame(s)", timeout=0, hold=0)


def rest(name, seconds, each_second=lambda: None):
    quiet()
    start = frames()
    for _ in range(seconds):
        time.sleep(1)
        each_second()
    check(f"{name}: frames in {seconds} s", lambda: frames() - start, 0, timeout=0, hold=0)


pointer = FakeInput()
pointer.move(900, 300)
# The interval is so long that no step falls inside the test.
configure(EFFECT, Outputs="Virtual-0", TargetMode="true", ShiftIntervalSec=10000000)
with harness.Panel("panel") as panel, harness.AppWindow("A"), harness.AppWindow("B"):
    panel.wait_until(lambda: Shot().rgb(600, 780)[0] > 100, "the panel to appear")
    check("the panel is dimmed", lambda: Shot().rgb(600, 780)[0], gray(0.6), tolerance=2)
    check("the effect is active", lambda: harness.is_active(EFFECT), True)
    rest("at rest, dimmed and shifted", 10)
    rest("with a tick every second that changes no step", 10, lambda: configure(EFFECT))

    configure(EFFECT, Stage=1)
    check("the guard dims the panel", lambda: Shot().rgb(600, 780)[0], gray(0.2), tolerance=2)
    rest("during the guard", 10)
    rest("during the guard, with a tick every second", 10, lambda: configure(EFFECT))
    configure(EFFECT, Stage=0)

    quiet()
    configure(EFFECT, ShiftStepOverride=20)
    quiet()
    start = frames()
    configure(EFFECT, ShiftStepOverride=21)
    quiet()
    check("a step of the shift costs a few frames", lambda: frames() - start, lambda got: 0 < got <= 5,
          describe="from 1 to 5", hold=0, timeout=0)

    quiet()
    start = frames()
    pointer.move(900, 780)
    pointer.move(900, 300)
    time.sleep(0.5)
    quiet_start = frames()
    time.sleep(0.5)
    check("waiting to dim after the pointer leaves costs nothing", lambda: frames() - quiet_start, 0, timeout=0, hold=0)
    time.sleep(1)
    rest("after the pointer came and went", 3)

    # A fade takes several frames, anything else at least one.
    configure(EFFECT, ShiftEnabled="false", TargetMode="false")
    reaches_the_screen("restoring under the pointer", lambda: pointer.move(900, 780), 3)
    check("and its animation is over", lambda: harness.is_active(EFFECT), False)
    reaches_the_screen("dimming after the pointer left", lambda: pointer.move(900, 300), 3, seconds=2.5)
    reaches_the_screen("a new factor", lambda: configure(EFFECT, PanelDim=0.5), 3)
    reaches_the_screen("the guard", lambda: configure(EFFECT, Stage=1), 3)
    reaches_the_screen("the pointer that ends it", lambda: pointer.move(910, 300), 3)
    reaches_the_screen("the guard again", lambda: (configure(EFFECT, Stage=0), configure(EFFECT, Stage=1)), 3)
    reaches_the_screen("the daemon that ends it", lambda: configure(EFFECT, Stage=0), 3)
    reaches_the_screen("a factor of 1.0", lambda: configure(EFFECT, PanelDim=1.0), 3)
    check("and it leaves no animations", lambda: harness.is_active(EFFECT), False)
    reaches_the_screen("a shift", lambda: configure(EFFECT, ShiftEnabled="true"))
    reaches_the_screen("undoing the shift", lambda: configure(EFFECT, ShiftEnabled="false"))
    configure(EFFECT, PanelDim=0.6)
    reaches_the_screen("emptying Outputs", lambda: configure(EFFECT, Outputs=""), 3)
    configure(EFFECT, Outputs="Virtual-0")
    reaches_the_screen("unloading the effect",
                       lambda: harness.kwin("/Effects", "org.kde.kwin.Effects", "unloadEffect", "s", EFFECT))
harness.finish()
