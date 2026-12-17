#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later

"""RF1 and RF2 on the panel of a real plasmashell, floating and docked. "control" means Outputs is empty: if one of
those fails, the problem is in Plasma or in this test, not in the effect."""
import harness
from fake_input import FakeInput
from harness import check, configure, gray
from plasma import AWAY, BLANK, HEIGHT, Plasma, band, column, device, displaced
from screenshot import Shot

harness.sandbox()
harness.require_tools("kwriteconfig6")
harness.require_opengl()
EFFECT = harness.effect_id()
BACKGROUND = 0x80


def panel():
    """The color of the panel, in its middle row."""
    return Shot().rgb(device(BLANK), device(HEIGHT - 28))[0]


def is_blank():
    shot = Shot()
    y = device(HEIGHT - 28)
    return len({shot.rgb(x, y) for x in range(device(BLANK - 40), device(BLANK + 40))}) == 1


pointer = FakeInput()
pointer.move(*AWAY)
configure(EFFECT, Outputs="")
with Plasma(color="#808080") as plasma:
    for name, floating in (("floating", True), ("docked", False)):
        plasma.panel(floating=floating)
        check(f"control, {name}: the panel is in its place", lambda: column(Shot())[-2],
              (lambda value: value <= BACKGROUND) if floating else (lambda value: value > BACKGROUND + 50),
              describe="the background under it, in its shadow" if floating else "the panel down to the last row")
        check(f"control, {name}: it is blank where it is measured", is_blank, True)
        full, still = panel(), band(Shot())
        check(f"control, {name}: it has a shadow", lambda: min(min(row[::4]) for row in still), lambda got: got < BACKGROUND,
              describe=f"something darker than the background, {BACKGROUND}")
        dimmed = round(full * gray(0.6) / 255)

        configure(EFFECT, Outputs="Virtual-0", PanelDim=0.6, ShiftEnabled="false")
        check(f"{name}: dimmed", panel, dimmed, tolerance=2)
        pointer.move(BLANK, HEIGHT - 28)
        check(f"{name}: the pointer restores it", panel, full, timeout=1)
        pointer.move(*AWAY)
        check(f"{name}: and it dims again", panel, dimmed, tolerance=2)
        if floating:
            pointer.move(BLANK, HEIGHT - 2)
            check("floating: the gap below it counts as the panel, as it does for clicks", panel, full, timeout=1)
            pointer.move(*AWAY)

        # At full brightness, the shifted panel has to be the same picture a few pixels further, with its shadow.
        body = {row for row, pixels in enumerate(still) if pixels[-4] == full}
        check(f"control, {name}: rows of the panel itself", lambda: len(body), lambda got: got >= device(30),
              describe=f"at least {device(30)}", hold=0)
        for step, x, y in ((44, 4, 4), (0, -4, 0), (22, 0, 2)):
            configure(EFFECT, PanelDim=1, ShiftEnabled="true", ShiftStepOverride=step)
            check(f"{name}: rows of the panel that are not the same, moved by ({x}, {y})",
                  lambda: displaced(still, band(Shot()), x, y, rows=body), 0)
            check(f"{name}: rows around it, with the shadow, that differ by more than 4 levels",
                  lambda: displaced(still, band(Shot()), x, y, levels=4), 0)
        configure(EFFECT, Outputs="")
        check(f"{name}: with Outputs empty it is as before", lambda: displaced(still, band(Shot())), 0)
harness.finish()
