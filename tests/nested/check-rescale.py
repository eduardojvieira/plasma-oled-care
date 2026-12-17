#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later

"""RN6: the shift stays sharp when the scale of the output changes while the effect runs."""
import subprocess

import harness
from fake_input import FakeInput
from harness import check, configure
from screenshot import Shot, cross

harness.sandbox()
harness.require_tools("kwriteconfig6", "kscreen-doctor")
harness.require_opengl()
EFFECT = harness.effect_id()


def rescale(scale):
    subprocess.run(["kscreen-doctor", f"output.Virtual-0.scale.{scale}"], check=True, stdout=subprocess.DEVNULL)
    panel.update(scale=scale)


def line():
    """Where the black lines of the panel are, from its top left corner without shift, and whether they are sharp."""
    shot = Shot()
    now = cross(shot, shot.width // 2, shot.height - round(20 * panel.props["scale"]))
    corner = shot.height - round(40 * panel.props["scale"])
    ok = isinstance(now["line_x"], int) and isinstance(now["line_y"], int) and not now["blurred"]
    return (now["line_x"], now["line_y"] - corner) if ok else f"not sharp: {now}"


FakeInput().move(600, 100)
configure(EFFECT, Outputs="Virtual-0", PanelDim=1.0, ShiftStepOverride=12)  # One pixel along and one outwards.
with harness.Panel("panel") as panel:
    panel.wait_until(lambda: Shot().rgb(600, 780)[0] == 255, "the panel to appear")
    for scale in (1, 1.5, 2, 1.25, 1):
        rescale(scale)
        check(f"one pixel on each axis at scale {scale}", line, (13, 13))
harness.finish()
