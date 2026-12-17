#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later

"""RF3: target mode dims the normal windows without focus, only on the listed outputs. Needs OUTPUTS=2."""
import json
import time

import harness
from fake_input import FakeInput
from harness import check, configure, gray
from screenshot import Shot

harness.sandbox()
harness.require_tools("kwriteconfig6")
harness.require_opengl()
EFFECT = harness.effect_id()
DIMMED, FULL = gray(0.5), 255
# Global position of each window, which never overlap. The second output starts at x=1280.
PLACES = {"A": (50, 50), "B": (450, 50), "A dialog": (50, 400), "B dialog": (450, 400), "far": (1400, 50)}


def place(**places):
    """Puts the named windows in their places, or in the given ones."""
    harness.run_script(f"""
        const places = {json.dumps({**PLACES, **places})};
        for (const window of workspace.windowList()) {{
            const place = places[window.caption];
            if (place) {{
                const now = window.frameGeometry;
                window.frameGeometry = {{ x: place[0], y: place[1], width: now.width, height: now.height }};
            }}
        }}""")


def activate(name):
    harness.run_script(f"""
        workspace.activeWindow = workspace.windowList().find(window => window.caption === {json.dumps(name)});""")


def red(name, places=PLACES):
    x, y = places[name]
    return Shot(f"Virtual-{x // 1280}").rgb(x % 1280 + 70, y + 80)[0]


def in_place(*names):
    """Whether all the windows are in their places, and stay there. If not, it puts them there for the next attempt.

    All at once, because KWin may open a window where another one goes. And twice, because a client that answers late to
    an earlier configure event takes its window back to where it was.
    """
    def there():
        return all(red(name) > 100 for name in names)

    if there():
        time.sleep(0.5)
        if there():
            return True
    place()
    return False


def state(*names):
    """Each window as dimmed or full, or its pixel value if it is neither."""
    return lambda: {name: {DIMMED: "dimmed", FULL: "full"}.get(value := red(name), value) for name in names}


FakeInput().move(1000, 600)
configure(EFFECT, Outputs="Virtual-0", ShiftEnabled="false")
with harness.AppWindow("A") as a, harness.AppWindow("B") as b, harness.AppWindow("far") as far:
    far.wait_until(lambda: in_place("A", "B", "far"), "the windows to appear")
    activate("B")
    check("off by default", state("A", "B", "far"), {"A": "full", "B": "full", "far": "full"}, hold=1)
    check("and without animations", lambda: harness.is_active(EFFECT), False)

    configure(EFFECT, TargetMode="true")
    check("the window without focus is dimmed", state("A", "B", "far"), {"A": "dimmed", "B": "full", "far": "full"})
    FakeInput().move(PLACES["A"][0] + 70, PLACES["A"][1] + 80)
    FakeInput().click()
    check("a click swaps them", state("A", "B", "far"), {"A": "full", "B": "dimmed", "far": "full"})

    a.update(dialog=True)
    b.update(dialog=True)
    names = ("A", "A dialog", "B", "B dialog")
    a.wait_until(lambda: in_place("A", "B", "far", *names), "both dialogs to appear")
    activate("A")
    check("the dialog of the active window is not dimmed", state(*names),
          {"A": "full", "A dialog": "full", "B": "dimmed", "B dialog": "dimmed"})
    activate("B")
    check("it follows the focus", state(*names),
          {"A": "dimmed", "A dialog": "dimmed", "B": "full", "B dialog": "full"})

    configure(EFFECT, TargetDim=0.2)
    check("TargetDim is used", lambda: red("A"), gray(0.2), tolerance=2)
    configure(EFFECT, TargetDim=0.5)

    place(far=(700, 400))
    moved = {**PLACES, "far": (700, 400)}
    check("a window that comes to a listed output is dimmed", lambda: red("far", moved), DIMMED, tolerance=2)
    place()
    check("and restored when it leaves", lambda: red("far"), FULL)

    activate("far")
    check("with the focus on another output, all are dimmed", state("A", "B", "far"),
          {"A": "dimmed", "B": "dimmed", "far": "full"})

    configure(EFFECT, TargetMode="false")
    check("turning it off restores them", state("A", "B", "far"), {"A": "full", "B": "full", "far": "full"})
    check("and leaves no animations", lambda: harness.is_active(EFFECT), False)
harness.finish()
