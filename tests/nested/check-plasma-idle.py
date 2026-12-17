#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later

"""RN1 with a real plasmashell: the effect adds no frames at rest to those that Plasma needs, for its clock among others.

Needs the framecounter test effect in PLUGINS.
"""
import os
import time

import harness
from fake_input import FakeInput
from harness import check, configure
from plasma import AWAY, Plasma, column
from screenshot import Shot

harness.sandbox()
harness.require_tools("kwriteconfig6")
harness.require_opengl()
EFFECT = harness.effect_id()
COUNTER = "oledcare-framecounter"
SECONDS = 10
if COUNTER not in harness.effects_property("loadedEffects"):
    if os.environ.get("PLUGINS"):
        raise SystemExit(f"{COUNTER} was built but KWin did not load it")
    harness.skip("the frame counter was not built: KWin's development files are missing")


def frames():
    return int(harness.kwin("/Effects", "org.kde.kwin.Effects", "debug", "ss", COUNTER, "")[0])


def quiet():
    """Waits until KWin stops composing. Screenshots also cost frames."""
    harness.settle(lambda: (before := frames(), time.sleep(0.5), frames() - before)[2], 0, timeout=15, hold=0)


def at_rest():
    """The frames in some seconds without a change of minute: the clock repaints then."""
    quiet()
    if time.time() % 60 > 59 - SECONDS:
        time.sleep(61 - time.time() % 60)
    start = frames()
    time.sleep(SECONDS)
    return frames() - start


pointer = FakeInput()
pointer.move(*AWAY)
configure(EFFECT, Outputs="", ShiftIntervalSec=10000000)
with Plasma() as plasma:
    for name, hiding, opacity, shown in (("opaque", "none", "opaque", True), ("translucent", "none", "translucent", True),
                                         ("hidden", "autohide", "opaque", False)):
        configure(EFFECT, Outputs="")
        plasma.panel(hiding=hiding, opacity=opacity)
        check(f"{name}: the panel is {'on' if shown else 'off'} the screen", lambda: max(column(Shot())) > 100, shown, hold=1)
        control = at_rest()
        configure(EFFECT, Outputs="Virtual-0")
        check(f"{name}: the effect is {'' if shown else 'not '}active", lambda: harness.is_active(EFFECT), shown)
        got = at_rest()
        check(f"{name}: frames in {SECONDS} s of rest", lambda: got, lambda got: got <= control,
              describe=f"no more than the {control} of Plasma alone", hold=0, timeout=0)
        configure(EFFECT, Stage=1)
        check(f"{name}: the guard dims the screen", lambda: harness.is_active(EFFECT), True)
        got = at_rest()
        check(f"{name}: frames in {SECONDS} s of the guard", lambda: got, lambda got: got <= control,
              describe=f"no more than the {control} of Plasma alone", hold=0, timeout=0)
        configure(EFFECT, Stage=0)
harness.finish()
