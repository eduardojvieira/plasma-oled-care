#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later

"""RF1, RF2 and RN6: exact dimming, and sharp shifts that uncover no strip, on every edge and at the given SCALE."""
import os

import harness
from harness import check, configure, gray
from screenshot import Shot, cross

harness.sandbox()
harness.require_tools("kwriteconfig6")
harness.require_opengl()
EFFECT = harness.effect_id()
SCALE = float(os.environ["SCALE"])
THICKNESS = 40

# Offsets along the edge and outwards at some steps of the path that SPEC.md defines for amplitude 4.
STEPS = {0: (-4, 0), 8: (4, 0), 12: (1, 1), 22: (0, 2), 44: (4, 4)}
# What along and outwards are on screen.
AXES = {"bottom": ((1, 0), (0, 1)), "top": ((1, 0), (0, -1)), "left": ((0, 1), (-1, 0)), "right": ((0, 1), (1, 0))}


def center(shot, edge, margin):
    inset = round((margin + THICKNESS / 2) * SCALE)
    return {"bottom": (shot.width // 2, shot.height - inset), "top": (shot.width // 2, inset),
            "left": (inset, shot.height // 2), "right": (shot.width - inset, shot.height // 2)}[edge]


def moved(base, shot, edge, margin):
    """How far the panel went from base, and anything that should not be there: blur, or a strip at its edge."""
    now = cross(shot, *center(shot, edge, margin))
    problems = [f"blurred {now['blurred']}"] if now["blurred"] else []
    if None in now.values() or not all(isinstance(now[line], int) for line in ("line_x", "line_y")):
        return f"not sharp: {now}"
    dx, dy = now["line_x"] - base["line_x"], now["line_y"] - base["line_y"]
    border = {"bottom": shot.height - 1, "top": 0, "left": 0, "right": shot.width - 1}[edge]
    if not margin and now[edge] != border:
        problems.append(f"strip at the {edge} edge: the panel ends at {now[edge]}, not {border}")
    inner = {"bottom": "top", "top": "bottom", "left": "right", "right": "left"}[edge]
    if now[inner] - base[inner] != (dy if edge in ("bottom", "top") else dx):
        problems.append(f"its {inner} side went from {base[inner]} to {now[inner]}")
    return (dx, dy, *problems)


def center_red():
    shot = Shot()
    return shot.rgb(*center(shot, "bottom", 0))[0]


configure(EFFECT, Outputs="Virtual-0", HoverRestore="false", ShiftEnabled="false")
with harness.Panel("panel", thickness=THICKNESS) as panel:
    panel.wait_until(lambda: center_red() > 100, "the panel to appear")
    check("default dim", center_red, gray(0.6), tolerance=2)
    for dim in (1.0, 0.8, 0.5, 0.35, 0.2):
        configure(EFFECT, PanelDim=dim)
        check(f"dim {dim} in linear light", center_red, gray(dim), tolerance=2)

configure(EFFECT, PanelDim=1.0)
for edge, margin, length in (("bottom", 0, 0), ("top", 0, 0), ("left", 0, 0), ("right", 0, 0), ("bottom", 10, 300)):
    name = f"{edge}{' floating' if margin else ''}"
    configure(EFFECT, ShiftEnabled="false")
    with harness.Panel("panel", edge=edge, margin=margin, length=length, thickness=THICKNESS) as panel:

        def look():
            shot = Shot()
            return cross(shot, *center(shot, edge, margin))

        panel.wait_until(lambda: look()["left"] is not None, "the panel to appear")
        base = harness.settle(look, lambda got: isinstance(got["line_x"], int) and isinstance(got["line_y"], int))
        (ax, ay), (ox, oy) = AXES[edge]
        for step, (along, out) in STEPS.items():
            configure(EFFECT, ShiftEnabled="true", ShiftStepOverride=step)
            check(f"{name}, step {step}", lambda: moved(base, Shot(), edge, margin),
                  (along * ax + out * ox, along * ay + out * oy), hold=0.1)
harness.finish()
