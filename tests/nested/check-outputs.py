#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later

"""Only the outputs listed in Outputs change, also when a panel moves between them. Needs OUTPUTS=2."""
import harness
from fake_input import FakeInput
from harness import check, configure, gray
from screenshot import Shot, cross

harness.sandbox()
harness.require_tools("kwriteconfig6")
harness.require_opengl()
EFFECT = harness.effect_id()
DIMMED = gray(0.6)


def red(output):
    return Shot(f"Virtual-{output}").rgb(600, 780)[0]


def reds():
    return red(0), red(1)


def dimmed(*outputs):
    return lambda got: all(abs(value - (DIMMED if i in outputs else 255)) <= 2 for i, value in enumerate(got))


def pixels(output):
    shot = Shot(f"Virtual-{output}")
    return shot._data


def line(output):
    shot = Shot(f"Virtual-{output}")
    now = cross(shot, 600, 780)
    return now["line_x"], now["line_y"]


FakeInput().move(600, 300)
with harness.Panel("first") as first, harness.Panel("second", output=1) as second:
    first.wait_until(lambda: min(reds()) > 100, "both panels to appear")
    check("without configuration, nothing changes", reds, (255, 255), hold=1)
    check("and there are no animations", lambda: harness.is_active(EFFECT), False)
    base = line(0)
    configure(EFFECT, Outputs="Virtual-0", ShiftStepOverride=0)
    check("only the listed output is dimmed", reds, dimmed(0), describe="(dimmed, 255)")

    # Out of the way: it could cover the pixels of the first panel that show up on its output.
    second.update(edge="top")
    check("the second panel moves to the top", lambda: (red(1), Shot("Virtual-1").rgb(600, 20)[0]), (0, 255))
    before = pixels(1)
    for step in range(0, 48, 4):
        configure(EFFECT, ShiftStepOverride=step)
        check(f"the other output is identical at step {step}", lambda: pixels(1) == before, True, hold=0.05)

    configure(EFFECT, PanelDim=1.0)
    offsets = set()
    for step in range(48):
        configure(EFFECT, ShiftStepOverride=step)
        x, y = harness.settle(lambda: line(0), lambda got: isinstance(got[0], int), hold=0)
        offsets.add((x - base[0], y - base[1]))
    check("next to another output, the shift stays on its side", lambda: offsets,
          {(x, y) for x in range(-4, 1) for y in range(5)}, hold=0, describe="from -4 to 0 along, from 0 to 4 outwards")
    first.update(edge="right")
    check("the panel moves to the edge between the outputs", lambda: Shot("Virtual-0").rgb(1260, 400)[0], 255)
    for step in (0, 5, 12, 44):
        configure(EFFECT, ShiftStepOverride=step)
        check(f"from there, the other output is identical at step {step}", lambda: pixels(1) == before, True, hold=0.05)
    first.update(edge="bottom")
    second.update(edge="bottom")
    configure(EFFECT, PanelDim=0.6, ShiftStepOverride=0)

    configure(EFFECT, Outputs=" Virtual-1 , Nope-7,")
    check("spaces and unknown outputs are ignored", reds, dimmed(1), describe="(255, dimmed)")
    configure(EFFECT, Outputs="Virtual-0,Virtual-1")
    check("both outputs", reds, dimmed(0, 1), describe="(dimmed, dimmed)")
    configure(EFFECT, Outputs="Virtual-")
    check("names match as a whole", reds, (255, 255))

    configure(EFFECT, Outputs="Virtual-1")
    check("one output again", reds, dimmed(1), describe="(255, dimmed)")
    second.update(shown=False)
    check("the second panel closes", lambda: red(1), 0)
    check("no animation outlives it", lambda: harness.is_active(EFFECT), False)
    first.update(output=1)
    check("a panel that moves to a listed output is dimmed", lambda: red(1), DIMMED, tolerance=2)
    first.update(output=0)
    check("and goes back to normal when it leaves", lambda: red(0), 255)
    check("without animations left", lambda: harness.is_active(EFFECT), False)

    configure(EFFECT, Outputs="Virtual-0")
    check("dimmed before emptying Outputs", lambda: red(0), DIMMED, tolerance=2)
    configure(EFFECT, Outputs="")
    check("emptying Outputs restores everything", lambda: red(0), 255)
    check("and leaves no animations", lambda: harness.is_active(EFFECT), False)
    check("the panel is back in its place", lambda: line(0), base)
harness.finish()
