#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later

"""The daemon: detection, configuration, D-Bus, oledcarectl and the pause. Needs OUTPUTS=2."""
import os
import re
import signal
import subprocess
import time

import harness
from daemon import (EFFECT, INTERFACE, PATH, SERVICE, Daemon, connect_monitor, ctl, get, has_owner, kwinrc, method, program,
                    settings)
from fake_input import FakeInput
from harness import check, gray
from screenshot import Shot

harness.sandbox()
harness.require_tools("kwriteconfig6", "kscreen-doctor", "gdbus")
harness.require_opengl()


def panel(output=0):
    return Shot(f"Virtual-{output}").rgb(600, 780)[0]


def types():
    return {output["connector"]: (output["type"], output["source"], output["confirmed"]) for output in get("Outputs")}


def refused(name, signature, *args):
    try:
        method(name, signature, *args)
    except harness.GLib.Error as error:
        return "InvalidArgs" in error.message
    return False


def pid():
    return harness.call("org.freedesktop.DBus", "/", "org.freedesktop.DBus", "GetConnectionUnixProcessID", "s", SERVICE)[0]


FakeInput().move(1000, 300)
connect_monitor("Virtual-0", "lcd-undeclared-dell")
connect_monitor("Virtual-1", "oled-undeclared-atna60yv02")
# What somebody who tried the effect before the daemon may have: this is an OLED, whatever its EDID says.
harness.configure(EFFECT, Outputs="Virtual-0, HDMI-A-7", PanelDim=0.5, ShiftStepOverride=3, ShiftIntervalSec=10000000)
with harness.Panel("panel") as first, harness.Panel("second", output=1) as second:
    second.wait_until(lambda: min(panel(0), panel(1)) > 100, "the panels to appear")
    check("without the daemon, oledcarectl says so", lambda: ctl("status")[0], 1)
    check("and does not start it", lambda: has_owner(SERVICE), False)
    before = kwinrc()

    def started_with(argument):
        try:
            return subprocess.run([program("oledcared"), argument], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                  timeout=5).returncode
        except subprocess.TimeoutExpired:
            return "it runs"

    check("the daemon does not start by asking for its help, nor with what it does not understand",
          lambda: [started_with(argument) for argument in ("--help", "--version", "--nonsense", "status")], [0, 0, 2, 2], hold=0)
    check("nor does it write anything", kwinrc, before)
    with Daemon():
        check("the effect is loaded", lambda: get("EffectState"), "loaded")
        check("the types come from the keys in kwinrc and from the database", types,
              {"Virtual-0": ("oled", "user", True), "Virtual-1": ("oled", "database", False)})
        check("both are protected", lambda: kwinrc().get("Outputs"), "Virtual-0,Virtual-1")
        check("the values written by hand are kept, within their limits",
              lambda: (kwinrc().get("PanelDim"), kwinrc().get("ShiftIntervalSec")), ("0.5", "86400"))
        check("and the others have their default ones", lambda: kwinrc().get("GuardPanelDim"), "0.2")
        check("both panels are dimmed", lambda: (panel(0), panel(1)), (gray(0.5), gray(0.5)))
        again = subprocess.run([program("oledcared")], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=20)
        check("a second daemon refuses to run", lambda: again.returncode, 1)
        check("and changes nothing", lambda: panel(0), gray(0.5))

        status = ctl("status")
        check("oledcarectl status works", lambda: status[0], 0)
        print(status[1])
        check("and describes both displays", lambda: "Dell" in status[1] or "DELL" in status[1], True)
        check("oledcarectl corrects the type", lambda: ctl("set-type", "Virtual-0", "lcd")[0], 0)
        check("that one is no longer protected", lambda: (panel(0), panel(1)), (255, gray(0.5)))
        check("D-Bus says it too", types, {"Virtual-0": ("lcd", "user", True), "Virtual-1": ("oled", "database", False)})
        ctl("set-type", "Virtual-1", "lcd")
        check("without OLED displays, it does not say that it protects", lambda: "no display is OLED" in ctl("status")[1], True)
        ctl("set-type", "Virtual-1", "auto")
        uuid = next(output["uuid"] for output in get("Outputs") if output["connector"] == "Virtual-0")
        method("SetOutputType", "ss", uuid, "auto")
        check("auto forgets what the user said", types,
              {"Virtual-0": ("unknown", "none", False), "Virtual-1": ("oled", "database", False)})
        check("an unknown type is refused", lambda: refused("SetOutputType", "ss", uuid, "plasma"), True)
        check("an unknown display is refused", lambda: refused("SetOutputType", "ss", "nothing", "oled"), True)
        check("oledcarectl refuses them too",
              lambda: (ctl("set-type", "Virtual-0", "plasma")[0], ctl("set-type", "DP-9", "oled")[0]), (2, 1))
        check("and what it does not understand",
              lambda: [ctl(*args)[0] for args in ((), ("dance",), ("pause", "soon"), ("pause", "0m"), ("pause", "-5m"),
                                                  ("status", "now"), ("--nonsense",))], [2] * 7)
        ctl("set-type", uuid, "oled")
        check("the uuid is also accepted", lambda: panel(0), gray(0.5))

        # Another program changes the policy, as System Settings will.
        settings("Effect", PanelDim="0.4")
        check("a change in plasmaoledcarerc is applied", lambda: panel(0), gray(0.4), tolerance=1)
        settings("General", Enabled="false")
        check("disabled: nothing is protected", lambda: (panel(0), panel(1), get("Enabled")), (255, 255, False))
        settings("General", Enabled="true")
        settings("Effect", PanelDim="0.5")
        check("enabled again", lambda: (panel(0), panel(1), get("Enabled")), (gray(0.5), gray(0.5), True))

        monitor = subprocess.Popen(["gdbus", "monitor", "--session", "--dest", SERVICE, "--object-path", PATH], text=True,
                                   stdout=subprocess.PIPE)
        time.sleep(1)
        check("oledcarectl pause", lambda: ctl("pause")[0], 0)
        check("paused: everything is restored", lambda: (panel(0), get("Stage"), get("PausedUntil")), (255, 2, -1))
        check("and nothing is animated", lambda: harness.is_active(EFFECT), False)
        check("oledcarectl resume", lambda: ctl("resume")[0], 0)
        check("resumed", lambda: (panel(0), get("Stage"), get("PausedUntil")), (gray(0.5), 0, 0))
        monitor.terminate()
        signals = monitor.communicate()[0]
        check("the changes are announced", lambda: [word in signals for word in ("'Stage': <2>", "'PausedUntil': <int64 -1>",
                                                                                 "'Stage': <0>", INTERFACE)], [True] * 4)
        ctl("pause", "1h")
        check("a pause of one hour", lambda: round(get("PausedUntil") - time.time(), -2), 3600, hold=0)
        ctl("pause", "3s")
        check("one of three seconds", panel, 255, hold=0, timeout=2)
        check("ends by itself", lambda: (panel(0), get("Stage"), get("PausedUntil")), (gray(0.5), 0, 0))

        # Monitors that come and go.
        subprocess.run(["kscreen-doctor", "output.Virtual-1.disable"], check=True, stdout=subprocess.DEVNULL)
        check("a monitor that is disconnected", lambda: (list(types()), kwinrc()["Outputs"]), (["Virtual-0"], "Virtual-0"))
        subprocess.run(["kscreen-doctor", "output.Virtual-1.enable"], check=True, stdout=subprocess.DEVNULL)
        check("and connected again", lambda: (list(types()), kwinrc()["Outputs"]),
              (["Virtual-0", "Virtual-1"], "Virtual-0,Virtual-1"))

        harness.kwin("/Effects", "org.kde.kwin.Effects", "unloadEffect", "s", EFFECT)
        check("an effect that is not enabled", lambda: get("EffectState"), "not-loaded")
        status = ctl("status")
        check("oledcarectl status explains it and fails", lambda: (status[0], "not enabled" in status[1]), (1, True), hold=0)
        settings("Effect", PanelDim="0.3")
        harness.kwin("/Effects", "org.kde.kwin.Effects", "loadEffect", "s", EFFECT)
        check("enabled later", lambda: get("EffectState"), "loaded")
        check("it gets what changed meanwhile", panel, gray(0.3), tolerance=1)

        check("oledcarectl reset", lambda: ctl("reset")[0], 0)
        check("nothing is left of it, with the daemon running", lambda: (panel(0), kwinrc(), get("Stage")), (255, {}, 2))
        settings("Effect", PanelDim="0.6")
        check("nor does it come back by itself", lambda: (panel(0), kwinrc()), (255, {}), hold=1)
        ctl("resume")
        check("until it is resumed", panel, gray(0.6))

        config = os.path.join(os.environ["XDG_CONFIG_HOME"], "kwinrc")
        os.chmod(config, 0o444)
        failed = ctl("reset")
        os.chmod(config, 0o600)
        check("a reset that cannot write says so", lambda: (failed[0], "Could not write kwinrc" in failed[1]), (1, True), hold=0)
        ctl("resume")
        owner = pid()
        os.kill(owner, signal.SIGSTOP)
        silent = ctl("status")
        os.kill(owner, signal.SIGCONT)
        check("a daemon that hangs is not blamed on KWin", lambda: (silent[0], "service does not answer" in silent[1]),
              (1, True), hold=0)
        check("it is always the same daemon", pid, owner)
    check("it stops without leaving anything", lambda: (panel(0), kwinrc()), (255, {}))

    # The keys are only imported once: now they are the daemon's.
    harness.configure(EFFECT, Outputs="Virtual-0", PanelDim=0.9)
    with Daemon():
        check("what is written later in kwinrc does not count", panel, gray(0.6))
        check("and what the user said is remembered", lambda: types()["Virtual-0"], ("oled", "user", True))

    with Daemon("env", f"LD_PRELOAD={os.environ['OLEDCARE_SUSPENDED_CLOCK']}", program("oledcared")):
        check("before a pause on a machine that sleeps", panel, gray(0.6))
        ctl("pause", "5s")
        start = time.monotonic()
        check("the pause", lambda: get("Stage"), 2, hold=0)
        check("ends on time", lambda: get("Stage"), 0, timeout=15, hold=0)
        check("also if the machine sleeps meanwhile", lambda: time.monotonic() - start, lambda got: 3 < got < 8,
              describe="about 5 s", timeout=0, hold=0)
harness.finish()
