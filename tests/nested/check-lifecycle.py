#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later

"""Panels that appear late or change size, odd values, and loading and unloading the effect."""
import harness
from fake_input import FakeInput
from harness import check, configure, gray
from screenshot import Shot, cross

harness.sandbox()
harness.require_tools("kwriteconfig6")
harness.require_opengl()
EFFECT = harness.effect_id()
DIMMED = gray(0.6)


def panel_red(y=780):
    return Shot().rgb(600, y)[0]


def line():
    """The panel's black lines, which dimming does not change."""
    shot = Shot()
    xs = [x for x in range(1, 40) if shot.rgb(x, 790)[0] == 0 and shot.rgb(x - 1, 790)[0] > 0]
    ys = [y for y in range(730, 800) if shot.rgb(600, y)[0] == 0 and shot.rgb(600, y - 1)[0] > 0]
    return xs, ys[-1:]


def active():
    return harness.is_active(EFFECT)


def loaded():
    return EFFECT in harness.effects_property("loadedEffects")


def effects(method):
    return harness.kwin("/Effects", "org.kde.kwin.Effects", method, "s", EFFECT)


pointer = FakeInput()
pointer.move(900, 300)
check("no windows, no animations", active, False)
configure(EFFECT, Outputs="Virtual-0", ShiftStepOverride=12)  # One pixel along and one outwards.
check("with Outputs but no panel, no animations either", active, False)
with harness.Panel("panel") as panel:
    panel.wait_until(lambda: panel_red() > 100, "the panel to appear")
    check("a panel created after the effect is dimmed", panel_red, DIMMED, tolerance=2)
    check("and shifted", line, ([13], [773]))

    panel.update(thickness=80)
    check("a panel that grows is still dimmed", lambda: panel_red(740), DIMMED, tolerance=2)
    check("and shifted from its new place", line, ([13], [733]))
    pointer.move(900, 730)
    check("the part that grew answers to the pointer", panel_red, 255)
    panel.update(thickness=40)
    check("when it shrinks, the pointer is outside", panel_red, DIMMED, tolerance=2)
    pointer.move(900, 300)
    panel.update(edge="top")
    check("a panel that moves to another edge shifts towards it",
          lambda: [y for y in range(40) if Shot().rgb(600, y)[0] == 0][:1], [11])
    panel.update(edge="bottom")
    check("and back", line, ([13], [773]))

    effects("unloadEffect")
    check("the effect unloads", loaded, False)
    check("unloading restores the brightness", panel_red, 255)
    check("and the position", line, ([12], [772]))
    effects("loadEffect")
    check("the effect loads again", loaded, True)
    check("and dims the panel that was already there", panel_red, DIMMED, tolerance=2)
    check("and shifts it", line, ([13], [773]))

    for value, want in ((7, 1.0), (-1, 0.0), ("nonsense", 0.6)):
        configure(EFFECT, PanelDim=value)
        check(f"PanelDim={value} acts as {want}", panel_red, gray(want), tolerance=2)
    panel.update(color="#808080")
    configure(EFFECT, PanelDim=7)
    check("and never makes the panel brighter", panel_red, 0x80, tolerance=2)
    panel.update(color="#ffffff")
    configure(EFFECT, PanelDim=1.0)
    check("with only the shift, it stays active", active, True)
    configure(EFFECT, ShiftEnabled="false")
    check("with nothing to change, no animations are kept", active, False)
    check("and the panel is in its place", line, ([12], [772]))
    configure(EFFECT, PanelDim=0.6, FadeMs=0)
    check("FadeMs=0 dims without a fade", panel_red, DIMMED, tolerance=2)
    panel.update(shown=False)
    check("a closed panel leaves no animations", active, False)
harness.finish()
