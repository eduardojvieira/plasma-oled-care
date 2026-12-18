#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later

"""Whether the applet shows up in the system tray by itself once installed, or the user has to add it.

cmake --install copies the package; kpackagetool6 installs it and tells Plasma. Both are tried, each with Plasma
running and at the next login, which here is the next plasmashell.
"""
import configparser
import os
import shutil
import subprocess
import time

import harness
import ui
from harness import check
from plasma import Plasma

harness.sandbox()
harness.require_tools("kpackagetool6")
APPLETS = os.path.join(os.environ["XDG_CONFIG_HOME"], "plasma-org.kde.plasma.desktop-appletsrc")
TARGET = os.path.join(ui.data_home(), "plasma", "plasmoids", ui.APPLET_ID)


def in_tray():
    """Whether the tray holds the applet, as Plasma saved it. Plasma saves when it quits, if not before."""
    config = configparser.RawConfigParser(strict=False, interpolation=None)
    try:
        config.read(APPLETS)
    except configparser.Error:
        return False
    return any(config.get(section, "plugin", fallback="") == ui.APPLET_ID for section in config.sections())


def remove():
    shutil.rmtree(TARGET, ignore_errors=True)
    if os.path.exists(APPLETS):
        os.remove(APPLETS)  # A new login, with the default layout and a tray that knows nothing yet.


def session(install=None):
    """A login: plasmashell from start to end. install runs once the panel is there."""
    with Plasma():
        if install:
            time.sleep(25)  # KPackage answers with the list it read at startup for 20 s: a session is older.
            install()
            harness.settle(lambda: None, None, timeout=0, hold=5)  # Time for Plasma to notice, if it does.
    return in_tray()


def copy():
    shutil.copytree(os.environ["OLEDCARE_APPLET"], TARGET)


def kpackagetool():
    subprocess.run(["kpackagetool6", "--type", "Plasma/Applet", "--install", os.environ["OLEDCARE_APPLET"]], check=True,
                   stdout=subprocess.DEVNULL)


# check() measures more than once, and each session is a login: the results are taken first.
with ui.FakeDaemon():
    default = session()
    remove()
    copied, next_login = session(copy), session()
    remove()
    packaged = session(kpackagetool)
check("the default tray has no applet of ours", lambda: default, False, hold=0)
check("copied with Plasma running, it does not appear", lambda: copied, False, hold=0)
check("at the next login it does, without adding it", lambda: next_login, True, hold=0)
check("installed with kpackagetool6, it appears at once", lambda: packaged, True, hold=0)
harness.finish()
