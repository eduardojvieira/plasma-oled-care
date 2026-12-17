#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later

"""RN4 and RN5: nothing stays dimmed when the daemon dies, and everything comes back when KWin restarts.

Usage: check-daemon-recovery.py <cmake> <build dir> <unit dir relative to the prefix>
systemd does not take part: this does what the installed unit says, in the order in which systemd would.
"""
import os
import re
import shlex
import signal
import socket
import subprocess
import sys
import time

import harness
from daemon import EFFECT, SERVICE, Daemon, connect_monitor, get, has_owner, kwinrc, settings
from fake_input import FakeInput
from harness import check, gray
from screenshot import Shot

box = harness.sandbox()
harness.require_tools("kwriteconfig6", "systemd-analyze", "gdbus")
harness.require_opengl()
CMAKE, BUILD, UNITDIR = sys.argv[1:]
prefix = os.path.join(box, "a prefix")  # With a space, which the unit has to quote.
subprocess.run([CMAKE, "--install", BUILD, "--prefix", prefix, "--component", "daemon"], check=True, stdout=subprocess.DEVNULL)
unit = os.path.join(prefix, UNITDIR, "oledcared.service")


def from_unit(key):
    with open(unit) as file:
        return shlex.split(next(line.split("=", 1)[1] for line in file if line.startswith(key + "=")))


def look():
    shot = Shot()
    return shot.rgb(600, 780)[0], shot.rgb(640, 400)[0]


def stop_post():
    return subprocess.run(from_unit("ExecStopPost"), timeout=30, stdout=subprocess.DEVNULL).returncode


NORMAL, USUAL, GUARD = (255, 255), (gray(0.6), 255), (gray(0.2), gray(0.7))


def close(want):
    return lambda got: all(abs(a - b) <= 2 for a, b in zip(got, want))


def expect(name, want, **options):
    check(name, look, close(want), describe=str(want), **options)


class KWin(harness.Client):
    """Another KWin in the place of the one that run-nested.sh started."""

    def __init__(self, arguments, **popen):
        environment = {key: value for key, value in os.environ.items() if key not in ("QT_QPA_PLATFORM", "WAYLAND_DISPLAY")}
        self.name, self.log = "kwin", os.path.join(box, "kwin-2.log")
        with open(self.log, "a") as log:
            self.process = subprocess.Popen(arguments, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                                            env=environment, **popen)

    def wait_for_effect(self):
        self.wait_until(lambda: has_owner("org.kde.KWin"), "KWin to appear on the bus", timeout=30)
        self.wait_until(lambda: EFFECT in harness.effects_property("loadedEffects"), "the effect to load", timeout=30)


def verify():
    """What systemd has to say about the unit. An empty HOME and runtime directory: only this unit and those of the system."""
    run = subprocess.run(["systemd-analyze", "--user", "verify", unit], text=True, stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT)
    return run.returncode, [line for line in run.stdout.splitlines() if "oledcare" in line]


check("systemd-analyze verify accepts the unit", verify, (0, []), timeout=0, hold=0)
check("the unit restarts it after a failure", lambda: from_unit("Restart"), ["on-failure"], hold=0)
pointer = FakeInput()
pointer.move(1000, 300)
connect_monitor("Virtual-0", "oled-declared-atna60hu02")
settings("Guard", GuardTimeoutSec=2)
settings("Effect", ShiftStepOverride=10)

with harness.Panel("panel") as panel, harness.AppWindow("A") as window:
    window.wait_until(lambda: look() == NORMAL, "the panel and the window to appear")
    with Daemon(*from_unit("ExecStart")) as daemon:
        expect("the guard dims the screen", GUARD, timeout=10)
        daemon.kill()
        expect("killed: the screen stays dimmed by itself", GUARD, hold=2)
        check("ExecStopPost works without the daemon", stop_post, 0, timeout=0, hold=0)
        expect("and the screen is back to normal", NORMAL)
        check("with nothing animated", lambda: harness.is_active(EFFECT), False)
        check("nor written", kwinrc, {})
        check("and it did not start the daemon", lambda: has_owner(SERVICE), False)

    with Daemon(*from_unit("ExecStart")) as daemon:
        expect("started again, as systemd would, it protects again", GUARD, timeout=10)
        daemon.process.send_signal(signal.SIGSTOP)
        check("ExecStopPost with a daemon that does not answer", stop_post, 0, timeout=0, hold=0)
        expect("also restores the screen", NORMAL)
        daemon.process.send_signal(signal.SIGCONT)

    with Daemon(*from_unit("ExecStart")) as daemon:
        expect("again", GUARD, timeout=10)
        daemon.process.terminate()
        daemon.process.wait(10)
        expect("when it is asked to stop, it restores the screen by itself", NORMAL)
        check("and leaves nothing written", kwinrc, {})
        check("with a clean exit, which systemd does not take for a failure", lambda: daemon.process.returncode, 0, hold=0)

with open(f"/proc/{os.environ['OLEDCARE_KWIN_PID']}/cmdline") as file:
    arguments = file.read().rstrip("\0").split("\0")
path = os.path.join(os.environ["XDG_RUNTIME_DIR"], os.environ["WAYLAND_DISPLAY"])
first = int(os.environ["OLEDCARE_KWIN_PID"])
with Daemon(*from_unit("ExecStart")) as daemon:
    harness.settle(lambda: get("Stage"), 1, timeout=10)
    check("before KWin dies, the guard is on", lambda: kwinrc().get("Stage"), "1")

    def restarted(name, kwin):
        kwin.wait_for_effect()
        # Without reading the property, which would make the daemon look.
        with open(os.path.join(box, "monitor.log")) as log:
            check(f"{name}: the daemon announces that the effect is back",
                  lambda: (log.seek(0), re.findall("'EffectState': <'([a-z-]+)'>", log.read()))[1][-1:], ["loaded"], timeout=10)
        # A client that was waiting in the socket when KWin started.
        with harness.Panel("panel") as panel, harness.AppWindow("A") as window:
            window.wait_until(lambda: min(look()) > 100, "the panel and the window to appear")
            check(f"{name}: the daemon finds the effect again", lambda: get("EffectState"), "loaded", timeout=15)
            FakeInput().move(1000, 300)
            expect(f"{name}: the panel is dimmed again", USUAL, timeout=2, hold=0)
            expect(f"{name}: the guard works again", GUARD, timeout=15, hold=1)
            FakeInput().key()
            expect(f"{name}: and the keyboard ends it", USUAL, timeout=1, hold=0)
            harness.settle(lambda: get("Stage"), 1, timeout=10)
        check(f"{name}: it is the same daemon", lambda: daemon.process.poll(), None, hold=0)

    monitor = harness.Client("monitor", "gdbus", "monitor", "--session", "--dest", SERVICE)
    time.sleep(1)
    os.kill(first, signal.SIGKILL)
    check("KWin killed: the guard does not wait for the next one in kwinrc", lambda: kwinrc().get("Stage"), "0")
    check("D-Bus says that the effect is not there", lambda: (get("Stage"), get("EffectState")), (0, "unknown"), hold=3)
    with KWin(arguments) as kwin:
        restarted("KWin restarted", kwin)
        kwin.process.kill()
        kwin.process.wait()

    # In a Plasma session kwin_wayland_wrapper keeps the socket: there is something to connect to, but nobody answers.
    if os.path.exists(path):
        os.remove(path)
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
        listener.bind(path)
        listener.listen(128)
        check("with the socket of the wrapper, the daemon still answers on D-Bus", lambda: get("EffectState"), "unknown",
              hold=5, timeout=10)
        with KWin([*arguments, "--wayland-fd", str(listener.fileno())], pass_fds=[listener.fileno()]) as kwin:
            restarted("restarted by the wrapper", kwin)
            kwin.process.kill()
            kwin.process.wait()
    monitor.__exit__()
harness.finish()
