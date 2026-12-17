#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later

"""Drives a JS effect from outside, as the daemon will, and checks the resulting pixels.

Run inside run-nested.sh with EFFECT=spikes/effect-js, which reads PanelDim, ShiftX and ShiftY.
"""
import os
import sys

import harness
from screenshot import Shot

harness.sandbox()
harness.require_tools("kwriteconfig6")
harness.require_opengl()
EFFECT = harness.effect_id()
HERE = os.path.dirname(os.path.abspath(__file__))
failures = 0


def panel_red(shot):
    return shot.rgb(shot.width // 2, shot.height - 20)[0]


def dark_pixels(shot):
    """The black line of dock.qml, one device pixel wide at x=100. Sharp means one pixel, fully black."""
    y = shot.height - 20
    return [(x, red) for x in range(90, 110) if (red := shot.rgb(x, y)[0]) < 250]


def check(name, measure, want):
    global failures
    got = harness.settle(lambda: measure(Shot()), want)
    ok = got == want
    failures += not ok
    print(f"{'ok  ' if ok else 'FAIL'} {name}: got {got}, want {want}", flush=True)


with harness.Client("dock", harness.qml_runtime(), os.path.join(HERE, "dock.qml")) as dock:
    dock.wait_until(lambda: panel_red(Shot()) > 200, "the dock to appear")
    for dim, want in ((1.0, 255), (0.5, 186), (0.2, 122)):
        harness.configure(EFFECT, PanelDim=dim, ShiftX=0, ShiftY=0)
        check(f"dim {dim} is applied in linear light", panel_red, want)
    for dx in (0, 1, 2, -3):
        harness.configure(EFFECT, PanelDim=1.0, ShiftX=dx, ShiftY=0)
        check(f"shift {dx} device px stays sharp", dark_pixels, [(100 + dx, 0)])
sys.exit(1 if failures else 0)
