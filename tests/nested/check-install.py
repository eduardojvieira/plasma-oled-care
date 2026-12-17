#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later

"""Installs the effect as a user would, with KWin already running, loads it, and then undoes everything.

Usage: check-install.py <cmake> <build dir> <data dir relative to the prefix>
"""
import os
import shutil
import subprocess
import sys

import harness
from harness import check, configure, gray
from screenshot import Shot

box = harness.sandbox()
harness.require_tools("kwriteconfig6")
harness.require_opengl()
CMAKE, BUILD, DATADIR = sys.argv[1:]
EFFECT = "oledcare"
# Not the prefix of the machine: KWin of this sandbox searches its own XDG_DATA_HOME.
prefix = os.path.join(box, "prefix")
shutil.rmtree(os.environ["XDG_DATA_HOME"])
os.symlink(os.path.join(prefix, DATADIR), os.environ["XDG_DATA_HOME"])


def effects(method):
    return harness.kwin("/Effects", "org.kde.kwin.Effects", method, "s", EFFECT)


def loaded():
    return EFFECT in harness.effects_property("loadedEffects")


def panel_red():
    return Shot().rgb(600, 780)[0]


with harness.Panel("panel") as panel:
    panel.wait_until(lambda: panel_red() == 255, "the panel to appear")
    check("not installed yet", loaded, False)
    subprocess.run([CMAKE, "--install", BUILD, "--prefix", prefix, "--component", "effect"], check=True)
    configure(EFFECT, Outputs="Virtual-0")
    # KWin remembers the list of packages for some 20 s, so just after it started it needs several attempts.
    check("KWin loads the installed effect", lambda: effects("loadEffect")[0] or loaded(), True, timeout=40)
    check("and it dims the panel", panel_red, gray(0.6), tolerance=2)

    effects("unloadEffect")
    shutil.rmtree(os.path.join(prefix, DATADIR, "kwin/effects", EFFECT))
    subprocess.run(["kwriteconfig6", "--file", "kwinrc", "--group", f"Effect-{EFFECT}", "--key", "Outputs", "--delete"],
                   check=True)
    check("it unloads", loaded, False)
    check("the panel is back to normal", panel_red, 255)
    with open(os.path.join(os.environ["XDG_CONFIG_HOME"], "kwinrc")) as kwinrc:
        check("kwinrc keeps nothing of it", lambda: EFFECT in kwinrc.read(), False, hold=0)
harness.finish()
