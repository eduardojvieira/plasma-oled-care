#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later

"""RF4 with the daemon: who keeps the screen on, and what brings it back. Needs the framecounter test effect in PLUGINS."""
import os
import time

import harness
from daemon import EFFECT, Daemon, PolicyAgent, connect_monitor, get, kwinrc, settings
from fake_input import FakeInput
from harness import check, gray
from screenshot import Shot
from wayland_client import Inhibitor

harness.sandbox()
harness.require_tools("kwriteconfig6")
harness.require_opengl()
COUNTER = "oledcare-framecounter"
TIMEOUT = 2  # Seconds without input. The inhibitors also have to be gone for that long.
NORMAL, PANELS, SCREEN = "normal", "only the panels", "the whole screen"
LOOKS = {(gray(0.6), 255): NORMAL, (gray(0.2), 255): PANELS, (gray(0.2), gray(0.7)): SCREEN}


def look():
    shot = Shot()
    panel, window = shot.rgb(600, 780)[0], shot.rgb(640, 400)[0]
    return next((name for (a, b), name in LOOKS.items() if abs(a - panel) <= 2 and abs(b - window) <= 2), (panel, window))


def frames():
    return int(harness.kwin("/Effects", "org.kde.kwin.Effects", "debug", "ss", COUNTER, "")[0])


pointer = FakeInput()
pointer.move(1000, 300)
connect_monitor("Virtual-0", "oled-declared-atna60hu02")
settings("Guard", GuardTimeoutSec=TIMEOUT)
settings("Effect", ShiftEnabled="false")
with harness.Panel("panel") as panel, harness.AppWindow("A") as window, Daemon():
    window.wait_until(lambda: look() == SCREEN, "the guard to dim the panel and the window")
    check("without inhibitors, the whole screen is dimmed", look, SCREEN, hold=1)
    check("D-Bus says it", lambda: get("Stage"), 1)
    pointer.move(1010, 300)
    check("the pointer brings it back", look, NORMAL, timeout=1, hold=0)
    check("D-Bus says it too", lambda: get("Stage"), 0, timeout=1, hold=0)
    check("and later it is dimmed again", look, SCREEN)
    pointer.key()
    check("a key brings it back", look, NORMAL, timeout=1, hold=0)
    check("and later it is dimmed once more", look, SCREEN)

    # One movement is not like those of a hand: KWin may tell of the next one while the daemon deals with the first.
    slowest = 0
    for _ in range(6):
        harness.settle(look, SCREEN, timeout=10, hold=0)
        pointer.shake(0.3)
        start = time.monotonic()
        get("Stage")
        slowest = max(slowest, time.monotonic() - start)
    check("the daemon answers while the pointer moves", lambda: slowest, lambda got: got < 0.5,
          describe="less than 0.5 s", timeout=0, hold=0)
    check("and the guard works afterwards", look, SCREEN, timeout=10)

    if COUNTER in harness.effects_property("loadedEffects"):
        harness.settle(lambda: (before := frames(), time.sleep(1), frames() - before)[2], 0, timeout=15, hold=0)
        start = frames()
        time.sleep(12)  # The daemon looks for new inhibitors every 10 s.
        check("frames in 12 s of the guard", lambda: frames() - start, 0, timeout=0, hold=0)
    elif os.environ.get("PLUGINS"):
        raise SystemExit(f"{COUNTER} was built but KWin did not load it")

    with Inhibitor():
        check("a Wayland inhibitor appears during the guard: only the panels", look, PANELS, timeout=15, hold=TIMEOUT + 1)
        pointer.key()
        check("a key brings the panels back", look, NORMAL, timeout=1, hold=0)
        check("and later they are dimmed, but not the screen", look, PANELS, hold=TIMEOUT + 2)
        gone = time.monotonic()
    check("the inhibitor goes away: the whole screen", look, SCREEN, timeout=TIMEOUT + 3)
    check("but not at once", lambda: time.monotonic() - gone, lambda got: got >= TIMEOUT - 0.2,
          describe=f"at least {TIMEOUT} s", timeout=0, hold=0)

    with PolicyAgent("idle") as agent:
        check("PowerDevil appears, and something keeps the screen on: only the panels", look, PANELS, timeout=2)
        pointer.move(1000, 300)
        check("the pointer brings the panels back", look, NORMAL, timeout=1, hold=0)
        check("and later they are dimmed, but not the screen", look, PANELS, hold=TIMEOUT + 2)
        agent.set()
        check("nothing keeps it on: the whole screen", look, SCREEN, timeout=TIMEOUT + 3)
        agent.set("sleep")
        check("what only prevents sleeping does not count", look, SCREEN, hold=2)
        agent.set("sleep:idle")
        check("but both at the same time do, and at once", look, PANELS, timeout=2)
        agent.set("sleep", blocked=["idle"])
        check("what the user has blocked does not count", look, SCREEN, timeout=TIMEOUT + 3, hold=2)
        pointer.move(1010, 300)
        check("everything back", look, NORMAL, timeout=1, hold=0)
        check("and the next time it does not count either", look, SCREEN, hold=2)
        agent.set("idle")
        with Inhibitor():
            check("with one of each", look, PANELS, timeout=15)
            agent.set()
            check("the one of Wayland is enough", look, PANELS, hold=TIMEOUT + 2)
    check("without any, and without PowerDevil", look, SCREEN, timeout=TIMEOUT + 3)

    # The stage is still 1 when the pointer ends the guard, so a tick must not start it again.
    settings("Guard", GuardTimeoutSec=3600)
    check("a longer timeout ends the guard", look, NORMAL)
    settings("Guard", GuardTimeoutSec=TIMEOUT)
    check("and a short one starts it", look, SCREEN)
    settings("Guard", GuardEnabled="false")
    check("without the guard", look, NORMAL, hold=TIMEOUT + 1)
    settings("Guard", GuardEnabled="true")
    with harness.AppWindow("video", state="fullscreen"):
        check("a fullscreen window is not dimmed", lambda: (get("Stage"), Shot().rgb(640, 400)[0], Shot().rgb(600, 780)[0]),
              (1, 255, 255), hold=TIMEOUT + 1)
        check("and nothing is animated", lambda: harness.is_active(EFFECT), False)
harness.finish()
