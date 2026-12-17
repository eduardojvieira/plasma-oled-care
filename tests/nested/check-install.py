#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later

"""Installs everything as a user would, with KWin already running, uses it, and then undoes everything.

Usage: check-install.py <cmake> <build dir> <data dir relative to the prefix> <unit dir relative to the prefix>
First the effect alone, configured by hand, and then the daemon on top of it. systemd does not take part.
"""
import os
import shlex
import shutil
import subprocess
import sys

import harness
from daemon import Daemon, connect_monitor, get, kwinrc
from harness import check, configure, gray
from screenshot import Shot

box = harness.sandbox()
harness.require_tools("kwriteconfig6")
harness.require_opengl()
CMAKE, BUILD, DATADIR, UNITDIR = sys.argv[1:]
EFFECT = "oledcare"
# Not the prefix of the machine: the programs of this sandbox search its own XDG_DATA_HOME.
prefix = os.path.join(box, "prefix")
shutil.rmtree(os.environ["XDG_DATA_HOME"])
os.symlink(os.path.join(prefix, DATADIR), os.environ["XDG_DATA_HOME"])


def install(*arguments):
    """Returns the installed files. What cmake leaves in the build tree is of no use: other tests may be installing too."""
    output = subprocess.run([CMAKE, "--install", BUILD, "--prefix", prefix, *arguments], check=True, text=True,
                            stdout=subprocess.PIPE).stdout
    return [line.split(": ", 1)[1] for line in output.splitlines() if line.startswith(("-- Installing: ", "-- Up-to-date: "))]


def effects(method):
    return harness.kwin("/Effects", "org.kde.kwin.Effects", method, "s", EFFECT)


def loaded():
    return EFFECT in harness.effects_property("loadedEffects")


def panel_red():
    return Shot().rgb(600, 780)[0]


def from_unit(key):
    with open(os.path.join(prefix, UNITDIR, "oledcared.service")) as file:
        return shlex.split(next(line.split("=", 1)[1] for line in file if line.startswith(key + "=")))


with harness.Panel("panel") as panel:
    panel.wait_until(lambda: panel_red() == 255, "the panel to appear")
    check("not installed yet", loaded, False)
    install("--component", "effect")
    configure(EFFECT, Outputs="Virtual-0")
    # KWin remembers the list of packages for some 20 s, so just after it started it needs several attempts.
    check("KWin loads the installed effect", lambda: effects("loadEffect")[0] or loaded(), True, timeout=40)
    check("and it dims the panel", panel_red, gray(0.6), tolerance=2)

    files = install()
    check("the daemon is installed on top of it", lambda: [os.path.basename(path) for path in files
                                                          if "oledcare" in os.path.basename(path)],
          lambda got: {"oledcared", "oledcarectl", "oledcared.service"} <= set(got), describe="with its unit", hold=0)
    connect_monitor("Virtual-0", "lcd-undeclared-dell")
    control = from_unit("ExecStopPost")[0]
    with Daemon(*from_unit("ExecStart")):
        check("it goes on with what was written by hand", lambda: get("Outputs")[0]["type"], "oled")
        check("and the panel is still dimmed", panel_red, gray(0.6), tolerance=2)
        # With the C locale there are no translations at all, whatever LANGUAGE says.
        locales = [name for name in subprocess.run(["locale", "-a"], text=True, stdout=subprocess.PIPE).stdout.split()
                   if "utf8" in name.lower() and not name.startswith("C")]
        if locales:
            status = subprocess.run([control, "status"], text=True, stdout=subprocess.PIPE, timeout=20,
                                    env={**os.environ, "LC_ALL": locales[0], "LANGUAGE": "es"})
            check("oledcarectl speaks Spanish", lambda: "Protección: activa" in status.stdout, True, hold=0)
        else:
            print("info: this machine only has the C locale, so the translation is not checked", flush=True)
    subprocess.run(from_unit("ExecStopPost"), check=True, timeout=20, stdout=subprocess.DEVNULL)
    check("without the daemon, the panel is back to normal", panel_red, 255)
    check("kwinrc keeps nothing of it", kwinrc, {})

    effects("unloadEffect")
    check("it unloads", loaded, False)
    for path in files:
        if not os.path.isdir(path):
            os.remove(path)
    left = [os.path.join(directory, name) for directory, _, names in os.walk(prefix) for name in names]
    check("no file is left", lambda: left, [], hold=0)
    check("the panel is as before", panel_red, 255)
harness.finish()
