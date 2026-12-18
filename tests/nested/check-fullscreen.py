#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later

"""RF5: a fullscreen window cancels every animation on its output, and they come back with the panel. Needs OUTPUTS=2."""
import harness
from fake_input import FakeInput
from harness import check, configure, gray
from screenshot import Shot

harness.sandbox()
harness.require_tools("kwriteconfig6")
harness.require_opengl()
EFFECT = harness.effect_id()
DIMMED = gray(0.6)


def panel_red(output=0):
    return Shot(f"Virtual-{output}").rgb(600, 780)[0]


def active():
    return harness.is_active(EFFECT)


def covered(name):
    check(f"{name}: no longer in activeEffects", active, False)


def protected(name, output=0):
    check(f"{name}: the panel is dimmed", lambda: panel_red(output), DIMMED, tolerance=2)
    check(f"{name}: in activeEffects", active, True)


FakeInput().move(1000, 300)
configure(EFFECT, Outputs="Virtual-0", TargetMode="true")
with harness.Panel("panel") as panel, harness.AppWindow("video") as video:
    panel.wait_until(lambda: panel_red() > 100, "the panel to appear")
    protected("before")
    video.update(state="fullscreen")
    covered("fullscreen")
    check("the fullscreen window covers the panel at full brightness", panel_red, 255)
    check("and the whole output", lambda: Shot().rgb(640, 600)[0], 255)
    video.update(state="normal")
    protected("back to a normal window")
    video.update(state="fullscreen")
    covered("fullscreen again")
    video.update(state="minimized")
    protected("minimized")
    video.update(state="fullscreen")
    covered("restored")
    check("restored: it covers the whole output again", lambda: Shot().rgb(640, 600)[0], 255)

    # Before switching desktops: when that animation ends, KWin also stops showing the desktop.
    harness.kwin("/KWin", "org.kde.KWin", "showDesktop", "b", True)
    protected("showing the desktop")
    harness.kwin("/KWin", "org.kde.KWin", "showDesktop", "b", False)
    covered("hiding the desktop")

    harness.kwin("/VirtualDesktopManager", "org.kde.KWin.VirtualDesktopManager", "createDesktop", "us", 1, "other")
    harness.run_script("workspace.currentDesktop = workspace.desktops[1];")
    protected("on another virtual desktop")
    harness.run_script("workspace.currentDesktop = workspace.desktops[0];")
    covered("back on its desktop")

    with harness.AppWindow("editor") as editor:
        # It takes a while to open on a busy machine, and until then the panel is still covered.
        editor.wait_until(lambda: panel_red() < 255, "the other window to open in front")
        # KWin puts a fullscreen window without focus below the panels, which are then visible again.
        protected("another window in front")
        check("a fullscreen window without focus is not dimmed", lambda: Shot().rgb(40, 400)[0], 255)
        harness.run_script("workspace.activeWindow = workspace.windowList().find(w => w.caption === 'video');")
        covered("the fullscreen window has the focus again")
    covered("the other window closed")
    video.update(state="hidden")
    protected("the fullscreen window closed")

with harness.AppWindow("game", state="fullscreen"), harness.Panel("panel") as panel:
    panel.wait_until(lambda: Shot().rgb(600, 400)[0] == 255, "the fullscreen window to appear")
    covered("a window that opens fullscreen, and a panel created below it")

configure(EFFECT, Outputs="Virtual-0,Virtual-1")
with harness.Panel("first") as first, harness.Panel("second", output=1) as second:
    second.wait_until(lambda: panel_red(1) > 100, "the second panel to appear")
    protected("both outputs", 1)
    with harness.AppWindow("movie", state="fullscreen") as movie:
        movie.wait_until(lambda: Shot().rgb(600, 400)[0] == 255, "the fullscreen window to appear")
        protected("fullscreen on the other output", 1)
        configure(EFFECT, Outputs="Virtual-0")
        covered("its own output")
        configure(EFFECT, Outputs="Virtual-0,Virtual-1")
        protected("both outputs again", 1)
        configure(EFFECT, PrioritizeFullScreen="true")
        covered("PrioritizeFullScreen")
        check("PrioritizeFullScreen restores the other panel", lambda: panel_red(1), 255)
        configure(EFFECT, PrioritizeFullScreen="false")
        protected("PrioritizeFullScreen off again", 1)
    protected("after it closes", 0)
harness.finish()
