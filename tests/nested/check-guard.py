#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later

"""RF4, the part of the effect: Stage 1 dims the whole output, and the pointer restores it. Needs OUTPUTS=2."""
import subprocess
import time

import harness
from fake_input import FakeInput
from harness import check, configure, gray
from screenshot import Shot

harness.sandbox()
harness.require_tools("kwriteconfig6", "kscreen-doctor")
harness.require_opengl()
EFFECT = harness.effect_id()
LEVELS = {gray(0.2): "panel guard", gray(0.6): "dimmed", gray(0.7): "screen guard", 255: "full"}
# Each window covers its point. The panels are at the bottom of their outputs.
POINTS = {"panel": (0, 600, 780), "A": (0, 100, 250), "second panel": (1, 600, 780), "far": (1, 100, 250)}
NORMAL = {"panel": "dimmed", "A": "full", "second panel": "full", "far": "full"}
GUARD = {**NORMAL, "panel": "panel guard", "A": "screen guard"}


def level(value):
    return next((name for exact, name in LEVELS.items() if abs(value - exact) <= 2), value)


def look(*names):
    def measure():
        shots = {POINTS[name][0]: None for name in names}
        shots = {output: Shot(f"Virtual-{output}") for output in shots}
        return {name: level(shots[POINTS[name][0]].rgb(*POINTS[name][1:])[0]) for name in names}
    return measure


def place():
    """KWin opens windows where it likes."""
    harness.run_script("""
        for (const window of workspace.windowList()) {
            const x = { A: 50, video: 0, far: 1330 }[window.caption];
            if (x !== undefined && !window.fullScreen) {
                const now = window.frameGeometry;
                window.frameGeometry = { x: x, y: 200, width: now.width, height: now.height };
            }
        }""")


def step():
    """What the daemon does when nobody has touched anything for a while."""
    configure(EFFECT, Stage=0)
    configure(EFFECT, Stage=1)


everything = look(*POINTS)
pointer = FakeInput()
pointer.move(1000, 600)
configure(EFFECT, Outputs="Virtual-0", ShiftEnabled="false", Stage=0)
with harness.Panel("panel") as panel, harness.Panel("second", output=1), \
        harness.AppWindow("A") as a, harness.AppWindow("far", output=1) as far:
    far.wait_until(lambda: (place(), time.sleep(0.5), everything() == NORMAL)[2], "the windows to appear")
    configure(EFFECT, Stage=1)
    check("the guard dims the output of the list, and the panel more", everything, GUARD)
    configure(EFFECT)
    check("a tick changes nothing", everything, GUARD, hold=1)

    pointer.move(1010, 600)
    check("the pointer restores it without the daemon", everything, NORMAL)
    configure(EFFECT)
    check("a tick with the stage still at 1 does not dim it again", everything, NORMAL, hold=1)
    step()
    check("a new step does", everything, GUARD)
    pointer.click()
    check("a click restores it", everything, NORMAL)
    step()
    check("the guard again", everything, GUARD)
    configure(EFFECT, Stage=0)
    check("the daemon restores it, e.g. when a key is pressed", everything, NORMAL)

    step()
    check("without inhibitors", everything, GUARD)
    configure(EFFECT, GuardScreenDim="1.0")
    check("an inhibitor appears: only the panel is dimmed", everything, {**GUARD, "A": "full"})
    configure(EFFECT, GuardScreenDim="0.7")
    check("and it goes away", everything, GUARD)
    configure(EFFECT, GuardPanelDim="0.6", GuardScreenDim="0.2")
    check("the panel is never brighter than the rest", everything, {**GUARD, "A": "panel guard"})
    configure(EFFECT, GuardPanelDim="0.2", GuardScreenDim="0.7")
    check("the factors are read again", everything, GUARD)

    # A window that appears must not show itself at full brightness.
    brightest = 0
    a.update(tooltip=True)
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline:
        brightest = max(brightest, Shot().rgb(90, 500)[0])
    check("a tooltip that opens during the guard is dimmed at once", lambda: level(brightest), "screen guard", hold=0)
    pointer.move(1000, 600)
    check("and is restored with the rest", lambda: level(Shot().rgb(90, 500)[0]), "full")
    a.update(tooltip=False)

    pointer.move(600, 780)
    check("the pointer is over the panel", everything, {**NORMAL, "panel": "full"})
    step()
    check("and the guard dims it all the same", everything, GUARD)
    pointer.move(610, 780)
    check("until the pointer moves", everything, {**NORMAL, "panel": "full"})
    pointer.move(1000, 600)

    step()
    check("before the fullscreen window", everything, GUARD)
    with harness.AppWindow("video", state="fullscreen") as video:
        video.wait_until(lambda: Shot().rgb(700, 500)[0] > 100, "the fullscreen window to appear")
        check("the guard does not touch an output with a fullscreen window", lambda: Shot().rgb(700, 500)[0], 255, hold=1)
        check("and has no animations there", lambda: harness.is_active(EFFECT), False)
    check("after it closes, the guard is still on", everything, GUARD)
    with harness.AppWindow("video", state="fullscreen", output=1) as video:
        video.wait_until(lambda: Shot("Virtual-1").rgb(700, 500)[0] > 100, "the other fullscreen window to appear")
        check("a fullscreen window on another output does not matter", look("panel", "A"),
              {"panel": "panel guard", "A": "screen guard"})

    configure(EFFECT, Stage=2)
    check("the pause restores everything", everything, {**NORMAL, "panel": "full"})
    check("and leaves no animations", lambda: harness.is_active(EFFECT), False)
    configure(EFFECT, Stage=0)
    check("until it ends", everything, NORMAL)

    configure(EFFECT, Stage=1)
    check("before loading the effect again", everything, GUARD)
    for method in ("unloadEffect", "loadEffect"):
        harness.kwin("/Effects", "org.kde.kwin.Effects", method, "s", EFFECT)
    check("a guard found when loading may be an old one: it is ignored", everything, NORMAL, hold=1)

# Only the window is left, so that any animation is its own.
configure(EFFECT, Stage=0, PanelDim="1.0")
with harness.AppWindow("A") as a:
    window = look("A")
    a.wait_until(lambda: (place(), time.sleep(0.5), window() == {"A": "full"})[2], "the window to appear")
    for state in ("minimized", "hidden"):
        step()
        check(f"before the window is {state}", window, {"A": "screen guard"})
        a.update(state=state)
        check(f"a {state} window keeps no animations", lambda: harness.is_active(EFFECT), False)
        check(f"and the {state} window is not on the screen", lambda: Shot().rgb(100, 250)[0], 0)
        a.update(state="normal")
        harness.run_script("workspace.windowList().forEach(window => { window.minimized = false; });")
        a.wait_until(lambda: (place(), time.sleep(0.5), Shot().rgb(100, 250)[0] > 100)[2], "the window to come back")
        check(f"when it comes back from {state} it is dimmed", window, {"A": "screen guard"})
        configure(EFFECT, Stage=0)
        check("and then restored", window, {"A": "full"})


def arrange(**geometries):
    for name, (x, width) in geometries.items():
        harness.run_script(f"""
            for (const window of workspace.windowList().filter(window => window.caption === '{name}')) {{
                window.frameGeometry = {{ x: {x}, y: 0, width: {width}, height: 800 }};
            }}""")


# Without a panel, only the windows say whether the fullscreen one can be seen.
with harness.AppWindow("video", state="fullscreen") as video:
    centre = lambda: level(Shot().rgb(700, 500)[0])
    video.wait_until(lambda: centre() == "full", "the fullscreen window to appear")
    step()
    check("a fullscreen window that is seen", centre, "full", hold=1)
    with harness.AppWindow("left", state="maximized") as left:
        check("is hidden by a maximized window: the guard acts", centre, "screen guard")
        left.update(state="normal")
        check("is seen behind a small one: it does not", centre, "full")
        with harness.AppWindow("right") as right:
            check("is hidden by two windows side by side: it acts",
                  lambda: (arrange(left=(0, 640), right=(640, 640)), time.sleep(0.5), centre())[2], "screen guard", timeout=10)
            arrange(right=(700, 580))
            check("is seen between them: it does not", lambda: level(Shot().rgb(1000, 500)[0]), "full")

pointer.move(1800, 300)
with harness.Panel("panel"), harness.AppWindow("A") as a, harness.Panel("second", output=1) as second:
    second.wait_until(lambda: (place(), time.sleep(0.5), look("panel", "A")() == {"panel": "full", "A": "full"})[2], "everything")
    step()
    dimmed = {"panel": "panel guard", "A": "screen guard"}
    check("the guard, with the pointer on the other output", look("panel", "A"), dimmed)
    subprocess.run(["kscreen-doctor", "output.Virtual-1.disable"], check=True, stdout=subprocess.DEVNULL)
    check("KWin moves the pointer when its monitor goes away, but nobody has touched it", look("panel", "A"), dimmed, hold=2)
    pointer.move(700, 300)
    check("a real movement restores it", look("panel", "A"), {"panel": "full", "A": "full"})
harness.finish()
