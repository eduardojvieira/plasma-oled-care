#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later

"""A window of another activity is not on the screen. Switching changes that without changing the active window."""
import harness
from fake_input import FakeInput
from harness import check, configure, gray
from screenshot import Shot

harness.sandbox()
harness.require_tools("kwriteconfig6")
harness.require_opengl()
EFFECT = harness.effect_id()
DIMMED = gray(0.5)


def activities(method, signature="", *args):
    reply = harness.call("org.kde.ActivityManager", "/ActivityManager/Activities", "org.kde.ActivityManager.Activities",
                         method, signature, *args)
    return reply[0] if reply else None


def script(title, code):
    harness.run_script(f"for (const w of workspace.windowList()) if (w.caption === '{title}') {{ {code} }}")


def colors():
    """Of the window that is everywhere and of the one that is only in the first activity."""
    shot = Shot()
    return shot.rgb(100, 100)[0], shot.rgb(700, 100)[0]


def active():
    return harness.is_active(EFFECT)


try:
    harness.call("org.freedesktop.DBus", "/", "org.freedesktop.DBus", "StartServiceByName", "su", "org.kde.ActivityManager", 0)
except harness.GLib.Error as error:
    harness.skip(f"the activity manager does not start: {error.message}")
pointer = FakeInput()
pointer.move(640, 600)
first = activities("CurrentActivity")
second = activities("AddActivity", "s", "second")
configure(EFFECT, Outputs="Virtual-0", TargetMode="true")
with harness.AppWindow("here"), harness.AppWindow("everywhere"):
    check("both windows are open", lambda: min(colors()) >= 0 and Shot().rgb(640, 400)[0] == 255, True, timeout=20)
    script("here", f"w.frameGeometry = {{x: 600, y: 50, width: 300, height: 200}}; w.activities = ['{first}'];")
    script("everywhere", "w.frameGeometry = {x: 50, y: 50, width: 300, height: 200}; w.activities = []; workspace.activeWindow = w;")
    check("the one without focus is dimmed", colors, (255, DIMMED))
    check("and the effect is active", active, True)
    for turn in ("first", "second"):
        activities("SetCurrentActivity", "s", second)
        check(f"{turn} switch: that window is not in this activity", colors, (255, 0), hold=1)
        check(f"{turn} switch: nothing is animated", active, False)
        activities("SetCurrentActivity", "s", first)
        check(f"{turn} switch back: it is dimmed again", colors, (255, DIMMED))
        check(f"{turn} switch back: and active", active, True)

    # RF4: nor does the guard animate the windows of another activity.
    script("everywhere", "w.minimized = true;")
    configure(EFFECT, TargetMode="false")
    check("before the guard", active, False)
    activities("SetCurrentActivity", "s", second)
    configure(EFFECT, Stage=1)
    check("guard: nothing to animate in this activity", active, False, hold=1)
    activities("SetCurrentActivity", "s", first)
    check("guard: the window is dimmed in its own", lambda: colors()[1], gray(0.7), tolerance=2)
    activities("SetCurrentActivity", "s", second)
    check("guard: and released on leaving it", active, False)

# A panel is usually in every activity, but a window rule can change that.
activities("SetCurrentActivity", "s", first)
configure(EFFECT, Stage=0)
with harness.Panel("panel") as panel:
    panel.wait_until(lambda: Shot().rgb(600, 780)[0] > 100, "the panel to appear")
    check("the panel is dimmed", lambda: Shot().rgb(600, 780)[0], gray(0.6), tolerance=2)
    harness.run_script(f"for (const w of workspace.windowList()) if (w.dock) w.activities = ['{first}'];")
    activities("SetCurrentActivity", "s", second)
    check("a panel that is not in this activity", lambda: Shot().rgb(600, 780)[0], 0)
    check("has no animations either", active, False, hold=1)
    activities("SetCurrentActivity", "s", first)
    check("and is dimmed in its own", lambda: Shot().rgb(600, 780)[0], gray(0.6), tolerance=2)
harness.finish()
