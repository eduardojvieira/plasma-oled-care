# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later

"""The real oledcared and oledcarectl inside the nested KWin. Needs OLEDCARE_BIN, the directory with both."""
import os
import subprocess
import sys
import time

import harness

SERVICE, PATH, INTERFACE = "org.plasmaoledcare.Daemon", "/Daemon", "org.plasmaoledcare.Daemon1"
AGENT, AGENT_PATH = "org.kde.Solid.PowerManagement.PolicyAgent", "/org/kde/Solid/PowerManagement/PolicyAgent"
HERE = os.path.dirname(os.path.abspath(__file__))
SYSFS = os.path.join(harness.sandbox(), "drm")
POWER = os.path.join(harness.sandbox(), "power_supply")  # Without a battery, unless a test adds one.
EFFECT = "oledcare"


def program(name):
    directory = os.environ.get("OLEDCARE_BIN")
    if not directory:
        sys.exit("OLEDCARE_BIN must be the directory of oledcared and oledcarectl")
    return os.path.join(directory, name)


def has_owner(name):
    return harness.call("org.freedesktop.DBus", "/", "org.freedesktop.DBus", "NameHasOwner", "s", name)[0]


def connect_monitor(connector, edid):
    """What the kernel would show in /sys/class/drm. edid is a file of tests/unit/edid, or None without a monitor."""
    path = os.path.join(SYSFS, f"card9-{connector}")
    os.makedirs(path, exist_ok=True)
    data = b""
    if edid:
        with open(os.path.join(HERE, "..", "unit", "edid", f"{edid}.bin"), "rb") as file:
            data = file.read()
    with open(os.path.join(path, "edid"), "wb") as file:
        file.write(data)


def settings(group="General", **keys):
    """Writes plasmaoledcarerc as System Settings would, telling the daemon.

    Not with kwriteconfig6 --notify, which sometimes ends before its signal has left: 3 times out of 4500.
    """
    for key, value in keys.items():
        subprocess.run(["kwriteconfig6", "--file", "plasmaoledcarerc", "--group", group, "--key", key, "--", str(value)], check=True)
    changes = harness.GLib.Variant("(a{saay})", ({group: [key.encode() for key in keys]},))
    harness.session_bus().emit_signal(None, "/plasmaoledcarerc", "org.kde.kconfig.notify", "ConfigChanged", changes)
    harness.session_bus().flush_sync()


def kwinrc():
    """The parameters of the effect."""
    group, found = False, {}
    try:
        with open(os.path.join(os.environ["XDG_CONFIG_HOME"], "kwinrc")) as file:
            lines = file.read().splitlines()
    except FileNotFoundError:
        return {}
    for line in lines:
        if line.startswith("["):
            group = line == f"[Effect-{EFFECT}]"
        elif group and "=" in line:
            key, value = line.split("=", 1)
            found[key] = value
    return found


def get(name):
    return harness.call(SERVICE, PATH, "org.freedesktop.DBus.Properties", "Get", "ss", INTERFACE, name)[0]


def method(name, signature="", *args):
    return harness.call(SERVICE, PATH, INTERFACE, name, signature, *args)


def ctl(*args):
    """Runs oledcarectl, and returns its exit status and everything it printed."""
    run = subprocess.run([program("oledcarectl"), *args], text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         timeout=30, env={**os.environ, "OLEDCARE_SYSFS_DRM": SYSFS, "LANGUAGE": "en"})
    return run.returncode, run.stdout


def wait_for_guard(stage=1):
    """Faster than harness.settle(), to measure from then on."""
    deadline = time.monotonic() + 20
    while get("Stage") != stage:
        if time.monotonic() > deadline:
            sys.exit(f"The stage did not become {stage}")
        time.sleep(0.005)


class Daemon(harness.Client):
    def __init__(self, *command, **environment):
        os.makedirs(SYSFS, exist_ok=True)
        os.makedirs(POWER, exist_ok=True)
        super().__init__("oledcared", *(command or [program("oledcared")]), OLEDCARE_SYSFS_DRM=SYSFS,
                         OLEDCARE_SYSFS_POWER=POWER, QT_LOGGING_RULES="org.plasmaoledcare.debug=true", **environment)
        self.wait_until(lambda: has_owner(SERVICE), "oledcared to appear on the bus")

    def kill(self):
        self.process.kill()
        self.process.wait()


class PolicyAgent(harness.Client):
    """A PowerDevil that knows of these inhibitors, each one what it inhibits: "idle", "sleep" or "sleep:idle"."""

    def __init__(self, *active, blocked=()):
        super().__init__("policyagent", sys.executable, os.path.join(HERE, "policyagent.py"))
        self.wait_until(lambda: has_owner(AGENT), "the fake PowerDevil to appear on the bus")
        self.set(*active, blocked=blocked)

    def set(self, *active, blocked=()):
        entries = [[(what, "player", "Playing", "block", 0) for what in kinds] for kinds in (active, blocked)]
        harness.call(AGENT, AGENT_PATH, "org.plasmaoledcare.Test", "Set", "a(ssssu)a(ssssu)", *entries)


def audit():
    """The entries of Audit(), by id."""
    return {entry["id"]: entry for entry in method("Audit")[0]}


class FakePowerDevil(harness.Client):
    """A PowerDevil that only remembers when it is asked to reread powerdevilrc: see calls()."""

    def __init__(self):
        super().__init__("fakepowerdevil", sys.executable, os.path.join(HERE, "fakepowerdevil.py"))
        self.wait_until(lambda: has_owner("org.kde.Solid.PowerManagement"), "the fake PowerDevil to appear on the bus")

    def calls(self):
        """Each call, with powerdevilrc as it was then."""
        return harness.call("org.kde.Solid.PowerManagement", "/org/kde/Solid/PowerManagement", "org.plasmaoledcare.Test",
                            "Calls")[0]


class FakeBrightness(harness.Client):
    """The brightness of one screen, as PowerDevil tells it: see fakebrightness.py."""

    PATH = "/org/kde/ScreenBrightness/display0"

    def __init__(self, brightness, maximum=100):
        super().__init__("fakebrightness", sys.executable, os.path.join(HERE, "fakebrightness.py"), str(brightness),
                         str(maximum))
        self.wait_until(lambda: has_owner("org.kde.ScreenBrightness"), "the fake brightness to appear on the bus")

    def set(self, brightness, maximum=100):
        harness.call("org.kde.ScreenBrightness", self.PATH, "org.plasmaoledcare.Test", "Set", "ii", brightness, maximum)

    def questions(self):
        return harness.call("org.kde.ScreenBrightness", self.PATH, "org.plasmaoledcare.Test", "Questions")[0]
