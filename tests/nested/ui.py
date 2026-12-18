# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later

"""The module of System Settings and the applet inside the nested KWin, with the real daemon or a fake one.

OLEDCARE_KCM is the built kcm_oledcare.so and OLEDCARE_APPLET the built applet package; ctest sets both.
"""
import json
import os
import shutil
import subprocess
import sys
import time

import harness

HERE = os.path.dirname(os.path.abspath(__file__))
SERVICE, PATH = "org.plasmaoledcare.Daemon", "/Daemon"
APPLET_ID = "org.plasmaoledcare.applet"
# What Plasma sets for its programs: without it Qt does not load KDE's platform theme, and ignores colors and fonts.
DESKTOP = {"XDG_CURRENT_DESKTOP": "KDE", "KDE_FULL_SESSION": "true", "KDE_SESSION_VERSION": "6"}
CAPTIONS = ("OLED Care", "Protección OLED")  # Its name, in English and in Spanish.


def data_home():
    return os.environ["XDG_DATA_HOME"]


def kwriteconfig(file, group, key, value):
    groups = [arg for name in (group if isinstance(group, (list, tuple)) else [group]) for arg in ("--group", name)]
    subprocess.run(["kwriteconfig6", "--file", file, *groups, "--key", key, "--", str(value)], check=True)


def apply_theme(name):
    """breeze-light, breeze-dark or ryoku. Ryoku Neon is copied from OLEDCARE_THEME_SOURCE, a data directory such as
    ~/.local/share of someone who has it: it is not part of this repository."""
    harness.sandbox()
    fonts = ("Noto Sans,10,-1,5,400,0,0,0,0,0,0,0,0,0,0,1", "Hack,10,-1,5,400,0,0,0,0,0,0,0,0,0,0,1")
    if name == "ryoku":
        source = os.environ.get("OLEDCARE_THEME_SOURCE")
        if not source or not os.path.exists(os.path.join(source, "color-schemes", "RyokuNeon.colors")):
            harness.skip("OLEDCARE_THEME_SOURCE has no color-schemes/RyokuNeon.colors")
        for part in ("color-schemes/RyokuNeon.colors", "fonts/ryoku-neon", "aurorae/themes/RyokuNeon"):
            target = os.path.join(data_home(), part)
            os.makedirs(os.path.dirname(target), exist_ok=True)
            copy = shutil.copytree if os.path.isdir(os.path.join(source, part)) else shutil.copy
            copy(os.path.join(source, part), target)
        scheme = "RyokuNeon"
        fonts = ("Space Grotesk,11,-1,5,400,0,0,0,0,0,0,0,0,0,0,1", "JetBrainsMono Nerd Font,10,-1,5,400,0,0,0,0,0,0,0,0,0,0,1")
        kwriteconfig("kwinrc", "org.kde.kdecoration2", "library", "org.kde.kwin.aurorae.v2")
        kwriteconfig("kwinrc", "org.kde.kdecoration2", "theme", "__aurorae__svg__RyokuNeon")
    else:
        scheme = {"breeze-light": "BreezeLight", "breeze-dark": "BreezeDark"}[name]
    subprocess.run(["plasma-apply-colorscheme", scheme], check=True, stdout=subprocess.DEVNULL)
    kwriteconfig("kdeglobals", "General", "font", fonts[0])
    kwriteconfig("kdeglobals", "General", "fixed", fonts[1])
    harness.kwin("/KWin", "org.kde.KWin", "reconfigure")


class Fake(harness.Client):
    """A fake service with this state; set() changes it, calls() tells what the interface asked for."""

    script, service, path = None, None, None

    def __init__(self, **state):
        name = self.script.removesuffix(".py")
        super().__init__(name, sys.executable, os.path.join(HERE, self.script), json.dumps(state))
        self.wait_until(lambda: harness.call("org.freedesktop.DBus", "/", "org.freedesktop.DBus", "NameHasOwner", "s", self.service)[0],
                        f"{name} to appear on the bus")

    def set(self, **state):
        harness.call(self.service, self.path, "org.plasmaoledcare.Test", "Set", "s", json.dumps(state))

    def calls(self):
        return json.loads(harness.call(self.service, self.path, "org.plasmaoledcare.Test", "Calls")[0])


class FakeDaemon(Fake):
    script, service, path = "fakedaemon.py", SERVICE, PATH


class FakeNotifications(Fake):
    """The notification server of Plasma: see fakenotifications.py. set(invoke=[id, key]) presses a button."""

    script, service, path = "fakenotifications.py", "org.freedesktop.Notifications", "/org/freedesktop/Notifications"


class FakeSystemd(Fake):
    """The unit of the daemon, as systemd --user would show it: see fakesystemd.py."""

    script, service, path = "fakesystemd.py", "org.freedesktop.systemd1", "/org/freedesktop/systemd1"


def kcm_path():
    path = os.environ.get("OLEDCARE_KCM")
    if not path or not os.path.exists(path):
        sys.exit("OLEDCARE_KCM must be the built kcm_oledcare.so")
    return path


class Kcm(harness.Client):
    """kcmshell6 with the module as built, at that page."""

    def __init__(self, page=""):
        arguments = ["--args", page] if page else []
        super().__init__("kcmshell6", "kcmshell6", kcm_path(), *arguments, **DESKTOP)
        self.wait_until(window_exists, "the module's window")


def install_applet():
    source = os.environ.get("OLEDCARE_APPLET")
    if not source or not os.path.exists(os.path.join(source, "metadata.json")):
        sys.exit("OLEDCARE_APPLET must be the built applet package")
    target = os.path.join(data_home(), "plasma", "plasmoids", APPLET_ID)
    shutil.rmtree(target, ignore_errors=True)
    shutil.copytree(source, target)


class AppletWindow(harness.Client):
    """The applet's popup in a window of its own, as plasmawindowed shows it."""

    def __init__(self):
        install_applet()
        super().__init__("plasmawindowed", "plasmawindowed", APPLET_ID, **DESKTOP)
        self.wait_until(window_exists, "the applet's window")


def windows():
    """Captions of the normal windows. A KWin script sends them over D-Bus: it has no other way out."""
    got = []
    node = harness.Gio.DBusNodeInfo.new_for_xml(
        '<node><interface name="org.plasmaoledcare.Report"><method name="Windows"><arg type="s" direction="in"/></method></interface></node>')

    def report(_connection, _sender, _path, _interface, _method, parameters, invocation):
        got.append(parameters.unpack()[0])
        invocation.return_value(None)

    bus = harness.session_bus()
    registration = bus.register_object("/report", node.interfaces[0], report, None, None)
    try:
        harness.run_script(f"callDBus('{bus.get_unique_name()}', '/report', 'org.plasmaoledcare.Report', 'Windows', "
                           "workspace.windowList().filter(w => w.normalWindow).map(w => w.caption).join('\\n'));")
        deadline = time.monotonic() + 5
        while not got and time.monotonic() < deadline:
            harness.GLib.MainContext.default().iteration(False)
            time.sleep(0.01)
    finally:
        bus.unregister_object(registration)
    return got[0].split("\n") if got and got[0] else []


def window_exists(captions=CAPTIONS):
    return any(caption in found for found in windows() for caption in captions)


def place(width, height, x=20, y=20, captions=CAPTIONS):
    """Gives the window with one of those captions a size, and makes it the active one."""
    harness.run_script(f"for (const w of workspace.windowList()) if ({list(captions)!r}.some(c => w.caption.indexOf(c) >= 0)) "
                       f"{{ w.frameGeometry = {{x: {x}, y: {y}, width: {width}, height: {height}}}; workspace.activeWindow = w; }}")
    time.sleep(1.5)  # Layout, fonts and the fade of the decoration.
