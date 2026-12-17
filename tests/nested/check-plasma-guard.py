#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later

"""RF4 with the desktop and the panel of a real plasmashell, always visible and hidden. Needs PLASMA=1."""
import time

import harness
from fake_input import FakeInput
from harness import check, configure, gray
from plasma import AWAY, Plasma, column, device, push_edge
from screenshot import Shot

harness.sandbox()
harness.require_tools("kwriteconfig6")
harness.require_opengl()
EFFECT = harness.effect_id()
COUNTER = "oledcare-framecounter"
BACKGROUND = 0x80
DIM_BACKGROUND = round(BACKGROUND * gray(0.7) / 255)


def desktop():
    return Shot().rgb(device(AWAY[0]), device(AWAY[1]))[0]


def strip():
    """The darkest and the brightest pixel where the panel goes. Its shadow is also there while it is on the screen."""
    values = column(Shot())
    return min(values), max(values)


def only(color):
    return lambda got: abs(got[0] - color) <= 2 and abs(got[1] - color) <= 2


def watch(seconds):
    """Every different strip seen in that time."""
    seen = set()
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        seen.add(strip())
    return min(low for low, _ in seen), max(high for _, high in seen)


def blur_left():
    if COUNTER not in harness.effects_property("loadedEffects"):
        return 0
    return int(harness.kwin("/Effects", "org.kde.kwin.Effects", "debug", "ss", COUNTER, "forced-blur")[0])


def active():
    return harness.is_active(EFFECT)


pointer = FakeInput()
pointer.move(*AWAY)
configure(EFFECT, Outputs="", ShiftStepOverride=44)
with Plasma(color="#808080") as plasma:
    plasma.panel(hiding="none")
    check("control: the desktop", desktop, BACKGROUND)
    full = strip()[1]
    check("control: the panel is brighter than it", lambda: full, lambda got: got > BACKGROUND + 50,
          describe=f"more than {BACKGROUND + 50}", hold=0)
    configure(EFFECT, Outputs="Virtual-0")
    usual = round(full * gray(0.6) / 255)
    check("none: the panel as usual", lambda: strip()[1], usual, tolerance=2)

    configure(EFFECT, Stage=1)
    check("none: the guard dims the desktop", desktop, DIM_BACKGROUND, tolerance=2)
    check("none: and the panel more", lambda: max(column(Shot())[device(30):device(50)]), round(full * gray(0.2) / 255),
          tolerance=2)
    pointer.move(AWAY[0] + 5, AWAY[1])
    check("none: the pointer restores the desktop", desktop, BACKGROUND)
    check("none: and the panel", lambda: strip()[1], usual, tolerance=2)
    configure(EFFECT, Stage=0)

    plasma.panel(hiding="autohide")
    check("autohide: the panel hides", strip, only(BACKGROUND), describe="only the desktop", hold=1)
    check("autohide: and has no animations", active, False)
    configure(EFFECT, GuardScreenDim="1.0", Stage=1)
    check("autohide, with an inhibitor: the guard has nothing to animate", active, False, hold=1)
    check("autohide, with an inhibitor: the panel does not come back", lambda: watch(1), only(BACKGROUND),
          describe="only the desktop", hold=0, timeout=0)
    configure(EFFECT, GuardScreenDim="0.7")
    check("autohide: the guard dims the desktop", desktop, DIM_BACKGROUND, tolerance=2)
    check("autohide: and the panel does not come back", lambda: watch(2), only(DIM_BACKGROUND),
          describe="only the dimmed desktop", hold=0, timeout=0)
    check("autohide: nothing of it is left", blur_left, 0)
    pointer.move(*AWAY)
    check("autohide: the pointer restores the desktop", strip, only(BACKGROUND), describe="only the desktop")
    check("autohide: and nothing is animated", active, False)

    configure(EFFECT, Stage=0)
    push_edge(pointer)
    check("autohide: the edge brings the panel back", lambda: strip()[1], full, tolerance=2)
    configure(EFFECT, Stage=1)
    check("autohide: the guard also dims a panel that is out", lambda: max(column(Shot())[device(30):device(50)]),
          round(full * gray(0.2) / 255), tolerance=2)
    configure(EFFECT, Stage=0)
    pointer.move(*AWAY)
    check("autohide: it hides again", strip, only(BACKGROUND), describe="only the desktop", hold=1)
    check("autohide: without animations", active, False)
harness.finish()
