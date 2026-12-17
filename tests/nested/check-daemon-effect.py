#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later

"""What the daemon says when the effect cannot act. Takes the state that it has to be in."""
import sys

import harness
from daemon import Daemon, connect_monitor, ctl, get, kwinrc
from harness import check

harness.sandbox()
EXPECTED = sys.argv[1]
WORDS = {"unsupported": "graphics acceleration", "not-installed": "not installed"}

connect_monitor("Virtual-0", "oled-declared-atna60hu02")
compositing = harness.kwin("/Compositor", "org.freedesktop.DBus.Properties", "Get", "ss",
                           "org.kde.kwin.Compositing", "compositingType")[0]
print(f"info: KWin composites with {compositing}; its effects: {harness.effects_property('loadedEffects')}", flush=True)
with Daemon():
    check("the state of the effect on D-Bus", lambda: get("EffectState"), EXPECTED, hold=2)
    status, text = ctl("status")
    check("oledcarectl status fails", lambda: status, 1)
    check("and explains it", lambda: WORDS[EXPECTED] in text, True)
    check("without saying that there is protection", lambda: "Protection: none" in text, True)
    check("the display is known all the same", lambda: "ATNA60HU02" in text, True)
    check("and the parameters are ready for the effect", lambda: kwinrc().get("Outputs"), "Virtual-0")
    print(text)
harness.finish()
