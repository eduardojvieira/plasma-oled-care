#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later

"""The blur behind a translucent Plasma panel goes with the panel when it is shifted, and lasts. KWin drops it from a
window that is being moved, unless WindowForceBlurRole is set, and several of its effects clear that role.

The stripes behind the panel repeat every 4 pixels, like the shift: the whole picture has to be the same, moved.
"""
import time

import harness
from fake_input import FakeInput
from harness import check, configure
from plasma import AWAY, BLANK, HEIGHT, Plasma, band, device, displaced, push_edge
from screenshot import Shot

harness.sandbox()
harness.require_tools("kwriteconfig6")
harness.require_opengl()
EFFECT = harness.effect_id()
COUNTER = "oledcare-framecounter"
BLURRED = 12  # What is left of the stripes, out of 255. Without blur it is about 40, because the panel covers them.


def contrast(y=HEIGHT - 28):
    """How much the stripes show in a row, by default through the middle of the panel."""
    shot = Shot()
    values = [shot.rgb(x, device(y))[0] for x in range(device(BLANK - 40), device(BLANK + 40))]
    return max(values) - min(values)


def is_blurred(name, **options):
    check(f"{name}: contrast of the stripes through the panel", contrast, lambda got: got <= BLURRED,
          describe=f"{BLURRED} at most", **options)


def effects(method, name=EFFECT):
    return harness.kwin("/Effects", "org.kde.kwin.Effects", method, "s", name)


def forced():
    return int(harness.kwin("/Effects", "org.kde.kwin.Effects", "debug", "ss", COUNTER, "forced-blur")[0])


def switch_desktop(number):
    manager = ("/VirtualDesktopManager", "org.freedesktop.DBus.Properties")
    desktops = harness.kwin(*manager, "Get", "ss", "org.kde.KWin.VirtualDesktopManager", "desktops")[0]
    harness.kwin(*manager, "Set", "ssv", "org.kde.KWin.VirtualDesktopManager", "current",
                 harness.GLib.Variant("s", desktops[number][1]))


if "blur" not in harness.effects_property("loadedEffects"):
    effects("loadEffect", "blur")  # Without a GPU, KWin only blurs if it is asked to.
pointer = FakeInput()
pointer.move(*AWAY)
configure(EFFECT, Outputs="", PanelDim=1, ShiftStepOverride=44)
harness.kwin("/VirtualDesktopManager", "org.kde.KWin.VirtualDesktopManager", "createDesktop", "us", 1, "second")
with Plasma(opacity="translucent") as plasma:
    plasma.stripes(4)
    check("control: the stripes are sharp above the panel", lambda: contrast(HEIGHT - 150), 255)
    for name, floating in (("floating", True), ("docked", False)):
        plasma.panel(floating=floating)
        configure(EFFECT, Outputs="")
        is_blurred(f"control, {name}", hold=1)
        still = band(Shot())
        check(f"control, {name}: the panel is translucent", lambda: len({row[device(BLANK - 10) * 4] for row in still}) > 1, True)
        configure(EFFECT, Outputs="Virtual-0")
        is_blurred(f"{name}, shifted", hold=1)
        # KWin rounds the edges of the blur to logical pixels. And past the end of the screen it finds black, which
        # changes the blur of a docked panel by up to 7 levels. Without blur, all its rows differ, by 20.
        rounded = 0 if harness.scale().is_integer() else 2
        check(f"{name}, shifted: rows that are not the panel and its blur, moved by (4, 4)",
              lambda: displaced(still, band(Shot()), 4, 4, levels=10, share=0.1), lambda got: got <= rounded,
              describe=f"{rounded} at most")
        configure(EFFECT, PanelDim=0.6)
        is_blurred(f"{name}, dimmed and shifted", hold=1)
        configure(EFFECT, PanelDim=1)
    plasma.panel(floating=True)

    # KWin's slidingpopups and slide clear the role of the windows they have moved.
    for who, outputs in (("control, ", ""), ("", "Virtual-0")):
        configure(EFFECT, Outputs=outputs)
        plasma.panel(hiding="autohide")
        check(f"{who}autohide: the panel hides", contrast, 255)
        push_edge(pointer)
        is_blurred(f"{who}after hiding and coming back", hold=1)
        plasma.panel(hiding="none")
        pointer.move(*AWAY)
        for number in (1, 0):
            switch_desktop(number)
            time.sleep(1)
            is_blurred(f"{who}after switching to desktop {number + 1}", hold=1)

    configure(EFFECT, Outputs="")
    is_blurred("with Outputs empty again")
    if COUNTER in harness.effects_property("loadedEffects"):
        check("and no window keeps the role", forced, 0)
        configure(EFFECT, Outputs="Virtual-0")
        check("shifted, only the panel has it", forced, 1)
        effects("unloadEffect")
        is_blurred("with the effect unloaded")
        # Nothing tells a script that it is being unloaded. This documents what is left, and that loading it cleans up.
        check("unloading it while it shifts leaves the role on the panel", forced, 1)
        configure(EFFECT, ShiftEnabled="false")
        effects("loadEffect")
        check("loading it again without a shift clears it", forced, 0)
        configure(EFFECT, ShiftEnabled="true")
        check("shifted again", forced, 1)
        configure(EFFECT, Outputs="")
        effects("unloadEffect")
        check("emptying Outputs before unloading leaves nothing behind", forced, 0)
    else:
        print("info: the frame counter is not built: what the effect leaves behind was not checked", flush=True)
harness.finish()
