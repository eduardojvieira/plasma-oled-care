#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later

"""RF2: the whole path of the shift, where its step comes from, and the limits of its parameters."""
import time

import harness
from harness import check, configure
from screenshot import Shot, cross

harness.sandbox()
harness.require_tools("kwriteconfig6")
harness.require_opengl()
EFFECT = harness.effect_id()
AMPLITUDE = 4
PERIOD = 88  # There and back over 9 x 5 positions.


def line():
    shot = Shot()
    now = cross(shot, shot.width // 2, shot.height - 20)
    return now["line_x"], now["line_y"]


def offset():
    x, y = line()
    return (x - base[0], y - base[1]) if isinstance(x, int) and isinstance(y, int) else f"no sharp line: {x}, {y}"


configure(EFFECT, Outputs="Virtual-0", HoverRestore="false", PanelDim=1.0, ShiftEnabled="false")
with harness.Panel("panel") as panel:
    panel.wait_until(lambda: isinstance(line()[0], int), "the panel to appear")
    base = line()

    configure(EFFECT, ShiftEnabled="true")
    path = []
    for step in range(PERIOD + 1):
        configure(EFFECT, ShiftStepOverride=step)
        path.append(harness.settle(offset, lambda got: not path or got != path[-1], timeout=1, hold=0))
    moves = [abs(x2 - x1) + abs(y2 - y1) for (x1, y1), (x2, y2) in zip(path, path[1:])]
    everywhere = {(x, y) for x in range(-AMPLITUDE, AMPLITUDE + 1) for y in range(AMPLITUDE + 1)}
    check("every step moves one pixel on one axis", lambda: set(moves), {1}, hold=0)
    check("visits every position, and never goes inwards", lambda: set(path), everywhere, hold=0,
          describe=f"the {len(everywhere)} positions of the grid")
    check("comes back the same way", lambda: path, path[::-1], hold=0, describe="its own reverse")

    def expected(interval):
        return path[int(time.time()) // interval % PERIOD]

    configure(EFFECT, ShiftStepOverride=-1)
    check("the step follows the clock, every 180 s by default",
          lambda: (configure(EFFECT), offset() == expected(180))[1], True, hold=0)
    configure(EFFECT, ShiftIntervalSec=1)
    check("with a 1 s interval, the next tick moves it", lambda: (configure(EFFECT), offset())[1],
          lambda got, before=offset(): got != before, describe="another offset", hold=0)
    for interval in (7, 100000):
        configure(EFFECT, ShiftIntervalSec=interval)
        check(f"the step follows ShiftIntervalSec={interval}",
              lambda: (configure(EFFECT), offset() == expected(interval))[1], True, hold=0)

    configure(EFFECT, ShiftStepOverride=0, ShiftAmplitude=8)
    check("amplitude 8", offset, (-8, 0))
    configure(EFFECT, ShiftAmplitude=50)
    check("8 is the maximum amplitude", offset, (-8, 0))
    configure(EFFECT, ShiftAmplitude=0)
    check("amplitude 0 does not move it", offset, (0, 0))
    configure(EFFECT, ShiftAmplitude=-3)
    check("a negative amplitude does not move it", offset, (0, 0))
    check("and then there is nothing to animate", lambda: harness.is_active(EFFECT), False)
harness.finish()
