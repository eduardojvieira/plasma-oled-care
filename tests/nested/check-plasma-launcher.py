#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later

"""Whether somebody who types "OLED" in the application launcher of a real plasmashell finds the module, and opens it.

Usage: check-plasma-launcher.py user|package <cmake> <build dir> <data dir> <plugin dir>, both relative to the prefix.
  user     as under ~/.local, where Qt does not look for plugins: found only with the component externalmodule
  package  as a package installs it, with the plugin in a plugin path of Qt: found without it
The launcher is read through AT-SPI, on the bus of this box only: see accessibility.py.
"""
import os
import shutil
import subprocess
import sys
import time

import harness
import ui
from harness import check

box = harness.sandbox()
LAYOUT, CMAKE, BUILD, DATADIR, PLUGINDIR = sys.argv[1:]
prefix = os.path.join(box, "prefix")
# The data directory of the box becomes that of the prefix. Moved, never emptied: it holds the D-Bus services that keep
# kded6 and kdeconnectd from starting in this box, and plasmashell would start them.
os.makedirs(prefix)
shutil.move(os.environ["XDG_DATA_HOME"], os.path.join(prefix, DATADIR))
os.symlink(os.path.join(prefix, DATADIR), os.environ["XDG_DATA_HOME"])
for name in ("org.kde.kded6", "org.kde.kdeconnect"):
    with open(os.path.join(os.environ["XDG_DATA_HOME"], "dbus-1", "services", name + ".service")) as file:
        if "Exec=/bin/false" not in file.read():
            sys.exit(f"Refusing to run plasmashell: {name} could start in this box.")

import accessibility as a11y  # noqa: E402  It pins the accessibility bus.
from fake_input import KEY_DOWN, KEY_ENTER, FakeInput  # noqa: E402
from plasma import Plasma  # noqa: E402

KEY_E, KEY_O, KEY_D, KEY_L = 18, 24, 32, 38
os.environ.update(a11y.ENVIRONMENT)  # For plasmashell, and for the module it opens.
os.environ.update(ui.DESKTOP)
keyboard = FakeInput()


def install(*arguments):
    subprocess.run([CMAKE, "--install", BUILD, "--prefix", prefix, *arguments], check=True, stdout=subprocess.DEVNULL)


def close_module():
    """Ends what the launcher started, which outlives plasmashell: only the programs of this box."""
    for pid in filter(str.isdigit, os.listdir("/proc")):
        try:
            with open(f"/proc/{pid}/cmdline", "rb") as file:
                program = os.path.basename(file.read().split(b"\0")[0].decode())
            with open(f"/proc/{pid}/environ", "rb") as file:
                ours = box.encode() in file.read()
        except OSError:
            continue
        if ours and program in ("kcmshell6", "systemsettings"):
            os.kill(int(pid), 15)


def search():
    """A login, and "oled" typed in the launcher: (whether the module is among the results, whether Enter opened it)."""
    with a11y.Registry(), Plasma():
        app = a11y.application("plasmashell")
        harness.call("org.kde.plasmashell", "/PlasmaShell", "org.kde.PlasmaShell", "activateLauncherMenu")
        time.sleep(3)
        for key in (KEY_O, KEY_L, KEY_E, KEY_D):
            keyboard.key(key)
            time.sleep(0.3)

        def results():
            return [node.get_name() for node in a11y.walk(app) if node.get_role() == a11y.Role.LIST_ITEM]

        found = harness.settle(lambda: "OLED Care" in results(), True, timeout=15, hold=1)
        print(f"info: the launcher shows {results()}", flush=True)
        opened = False
        if found:
            # The module is not always the first result: Plasma also finds programs that merely resemble "oled". The
            # first one is chosen without having the focus, so the way there is counted.
            names = [name for name in results() if name not in ("asdf", "Applications")]
            for _ in range(names.index("OLED Care")):
                keyboard.key(KEY_DOWN)
                time.sleep(0.3)
            keyboard.key(KEY_ENTER)
            opened = harness.settle(ui.window_exists, True, timeout=20, hold=0)
            close_module()
    return found, opened


install()
if LAYOUT == "user":
    before = search()
    install("--component", "externalmodule")
    after = search()
    check("under a prefix of the user, the launcher does not find the module by itself", lambda: before[0], False, hold=0)
    check("with the component externalmodule, typing OLED finds it", lambda: after[0], True, hold=0)
    check("and Enter opens the module", lambda: after[1], True, hold=0)
else:
    os.environ["QT_PLUGIN_PATH"] = os.path.join(prefix, PLUGINDIR)
    found = search()
    check("with the plugin where Qt looks, typing OLED in the launcher finds the module", lambda: found[0], True, hold=0)
    check("and Enter opens the module", lambda: found[1], True, hold=0)
harness.finish()
