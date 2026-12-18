#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later

"""RF6: the audit of other settings, except the panels (check-plasma-audit.py). Audit() changes nothing; a fix changes only
what ApplyFix says, and UndoFix puts back exactly what there was, also after a restart, unless someone changed it since.

PowerDevil and its brightness are fakes: the real one needs the system bus. The daemon runs without memory that is writable
and executable, as under its unit, and with clocks that the test moves forward: see fixtures/movedclock.c.
"""
import atexit
import os
import shutil
import struct
import subprocess
import sys
import time

import harness
from daemon import (POWER, Daemon, FakeBrightness, FakePowerDevil, audit, connect_monitor, ctl, method, program, settings)
from fake_input import FakeInput
from harness import GLib, check
from wayland_client import WaylandClient, uint

harness.sandbox()
harness.require_tools("kwriteconfig6", "kreadconfig6", "plasma-apply-colorscheme")
HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG, STATE = os.environ["XDG_CONFIG_HOME"], os.path.join(os.environ["XDG_STATE_HOME"], "oledcaredstaterc")
CLOCK = os.path.join(harness.sandbox(), "clock")
MOVED_CLOCK = os.environ.get("OLEDCARE_MOVED_CLOCK_LIBRARY") or sys.exit("OLEDCARE_MOVED_CLOCK_LIBRARY must be movedclock.so")
HOUR, MINUTE = 3600, 60

# What MemoryDenyWriteExecute does to the daemon and to every program that it runs: PR_SET_MDWE with
# PR_MDWE_REFUSE_EXEC_GAIN, which children inherit.
WITHOUT_WX = [sys.executable, "-c", """
import ctypes, os, sys
if ctypes.CDLL(None, use_errno=True).prctl(65, 1, 0, 0, 0):
    sys.exit(f"PR_SET_MDWE: {os.strerror(ctypes.get_errno())}")
os.execv(sys.argv[1], sys.argv[1:])
"""]
WX = "import mmap; mmap.mmap(-1, 4096, prot=mmap.PROT_READ | mmap.PROT_WRITE | mmap.PROT_EXEC)"


def start():
    daemon = Daemon(*WITHOUT_WX, program("oledcared"), LD_PRELOAD=MOVED_CLOCK, OLEDCARE_MOVED_CLOCK=CLOCK)
    atexit.register(daemon.__exit__)  # Also when a check raises.
    return daemon


def move_clock(awake=0, asleep=0):
    """As if the machine had been on, or suspended, that many more seconds. Only the daemon sees it."""
    with open(CLOCK, "r+b") as file:
        before = struct.unpack("=qq", file.read(16))
        file.seek(0)
        file.write(struct.pack("=qq", before[0] + awake, before[1] + asleep))


def read(name):
    try:
        with open(os.path.join(CONFIG, name)) as file:
            return file.read()
    except FileNotFoundError:
        return ""


def group(name, *path):
    """The keys of a group of a file, as written: [AC][Display] is ("AC", "Display")."""
    header, inside, found = "".join(f"[{part}]" for part in path), False, {}
    for line in read(name).splitlines():
        if line.startswith("["):
            inside = line == header
        elif inside and "=" in line:
            key, value = line.split("=", 1)
            found[key] = value
    return found


def write(name, path, **keys):
    """As another program would: kwriteconfig6, which does not tell the daemon."""
    groups = [argument for part in path for argument in ("--group", part)]
    for key, value in keys.items():
        subprocess.run(["kwriteconfig6", "--file", name, *groups, "--key", key, "--", value], check=True)


def scheme():
    return group("kdeglobals", "General").get("ColorScheme"), group("kdeglobals", "Colors:Window").get("BackgroundNormal")


def refused(name, signature, *args):
    try:
        method(name, signature, *args)
    except GLib.Error as error:
        return error.message
    return None


def entry(id, *keys):
    """The entry with that id, or some of its keys, or one."""
    found = audit().get(id, {})
    return found if not keys else found.get(keys[0]) if len(keys) == 1 else {key: found.get(key) for key in keys}


def between(low, high):
    return lambda got: low <= got < high


def without_tiling(text):
    """KWin writes its [Tiling] groups whenever it likes, whatever the daemon does."""
    kept, tiling = [], False
    for line in (text or "").splitlines(keepends=True):
        if line.startswith("["):
            tiling = line.startswith("[Tiling]")
        if not tiling:
            kept.append(line)
    return "".join(kept)


def snapshot(powerdevil, brightness, dpms):
    """Everything that Audit() could change."""
    files = {name: read(name) for name in ("powerdevilrc", "kdeglobals", "kwinrc", "plasmaoledcarerc")}
    files["kwinrc"] = without_tiling(files["kwinrc"])
    try:
        with open(STATE) as file:
            files["state"] = file.read()
    except FileNotFoundError:
        files["state"] = None
    return files, powerdevil.calls(), brightness.questions(), dpms.mode()


def wakeups(pid):
    total = 0
    for thread in os.listdir(f"/proc/{pid}/task"):
        with open(f"/proc/{pid}/task/{thread}/status") as file:
            total += int(next(line for line in file if line.startswith("voluntary_ctxt_switches")).split()[1])
    return total


class Dpms(WaylandClient):
    """What KWin says of the power of its output, through org_kde_kwin_dpms."""

    def __init__(self):
        super().__init__()
        output, manager = self.bind("wl_output", 1), self.bind("org_kde_kwin_dpms_manager", 1)
        self._dpms, self._mode = self.new_id(), None
        self.send(manager, 0, uint(self._dpms, output))
        self.mode()

    def mode(self):
        """0 on, 3 off."""
        for target, opcode, payload in self.roundtrip():
            if target == self._dpms and opcode == 1:
                self._mode = struct.unpack("=I", payload)[0]
        return self._mode


connect_monitor("Virtual-0", "oled-declared-atna60hu02")
settings("Guard", GuardEnabled="false")  # Its timers would fire each time the clock moves.
settings("Effect", ShiftEnabled="false")  # Nor wake the daemon while it is measured.
os.makedirs(os.path.join(os.environ["XDG_DATA_HOME"], "color-schemes"))
for name in os.listdir(os.path.join(HERE, "fixtures", "color-schemes")):
    shutil.copy(os.path.join(HERE, "fixtures", "color-schemes", name), os.path.join(os.environ["XDG_DATA_HOME"], "color-schemes"))
with open(CLOCK, "wb") as file:
    file.write(bytes(16))

check("without the restriction, memory can be writable and executable",
      lambda: subprocess.run([sys.executable, "-c", WX]).returncode, 0, timeout=0, hold=0)
check("with it, it cannot", lambda: subprocess.run([*WITHOUT_WX, sys.executable, "-c", WX], stderr=subprocess.DEVNULL).returncode,
      lambda got: got != 0, describe="a failure", timeout=0, hold=0)

write("powerdevilrc", ["AC", "Display"], TurnOffDisplayWhenIdle="false")
write("kdeglobals", ["General"], ColorScheme="OledTestPaper")
dpms = Dpms()
with FakePowerDevil() as powerdevil, FakeBrightness(90) as brightness:
    daemon = start()
    check("the daemon runs without writable and executable memory", lambda: daemon.process.poll(), None, timeout=0)

    # ---- Audit() changes nothing ----
    check("one entry per check, without panels nor battery", lambda: sorted(audit()),
          ["brightness", "dark-theme", "panel-rest", "screen-off/AC"])
    before = snapshot(powerdevil, brightness, dpms)
    audit()
    code, output = ctl("audit")
    print(output, flush=True)
    check("oledcarectl audit works", lambda: code, 0, timeout=0, hold=0)
    check("and lists each entry", lambda: [id for id in ("screen-off/AC", "dark-theme", "brightness", "panel-rest") if id not in output],
          [], timeout=0, hold=0)
    check("Audit() changes no file nor asks PowerDevil for anything", lambda: snapshot(powerdevil, brightness, dpms), before)

    # ---- a refused fix or undo changes nothing ----
    REFUSED = [("ApplyFix", "ss", "nope", ""), ("ApplyFix", "ss", "screen-off", ""), ("ApplyFix", "ss", "screen-off/", ""),
               ("ApplyFix", "ss", "screen-off/Battery", ""), ("ApplyFix", "ss", "screen-off/AC", "autohide"),
               ("ApplyFix", "ss", "dark-theme", "x"), ("ApplyFix", "ss", "panel-autohide/abc", "autohide"),
               ("ApplyFix", "ss", "panel-autohide/7", "autohide"), ("ApplyFix", "ss", "panel-rest", "x"),
               ("UndoFix", "s", "nope"), ("UndoFix", "s", "screen-off/AC"), ("UndoFix", "s", "dark-theme"),
               ("UndoFix", "s", "panel-autohide/7"), ("UndoFix", "s", "screen-off/../x")]
    accepted = [case[2:] for case in REFUSED if refused(*case) is None]
    check("each wrong fix or undo is refused", lambda: accepted, [], timeout=0, hold=0)
    check("and changes no file nor asks PowerDevil for anything", lambda: snapshot(powerdevil, brightness, dpms), before)

    time.sleep(2)
    pid, start_wakeups = daemon.process.pid, wakeups(daemon.process.pid)
    time.sleep(10)
    check("after the audit, the daemon sleeps for 10 s", lambda: wakeups(pid) - start_wakeups, 0, timeout=0, hold=0)

    # ---- screen-off ----
    check("turning off disabled on AC is not ok", lambda: entry("screen-off/AC", "check", "target", "ok", "current", "proposed",
                                                                "undoable", "undoBlocked"),
          {"check": "screen-off", "target": "AC", "ok": False, "current": 0, "proposed": 300, "undoable": False,
           "undoBlocked": False})
    method("ApplyFix", "ss", "screen-off/AC", "")
    check("the fix turns it on after 5 min", lambda: group("powerdevilrc", "AC", "Display"),
          {"TurnOffDisplayWhenIdle": "true", "TurnOffDisplayIdleTimeoutSec": "300"})
    check("and then asks PowerDevil to reread it", lambda: [(call, "TurnOffDisplayIdleTimeoutSec=300" in text)
                                                            for call, text in powerdevil.calls()], [("refreshStatus", True)])
    check("the entry shows the new value and the one before",
          lambda: entry("screen-off/AC", "ok", "current", "undoable", "undoBlocked", "previous"),
          {"ok": True, "current": 300, "undoable": True, "undoBlocked": False, "previous": 0})
    method("UndoFix", "s", "screen-off/AC")
    check("undo puts back exactly what there was, without the key that was missing",
          lambda: group("powerdevilrc", "AC", "Display"), {"TurnOffDisplayWhenIdle": "false"})
    check("and tells PowerDevil", lambda: [call for call, _ in powerdevil.calls()], ["refreshStatus", "refreshStatus"])
    check("then there is nothing to undo", lambda: entry("screen-off/AC", "ok", "undoable", "undoBlocked"),
          {"ok": False, "undoable": False, "undoBlocked": False})
    check("UndoFix refuses", lambda: refused("UndoFix", "s", "screen-off/AC"), lambda got: got is not None,
          describe="an error")

    write("powerdevilrc", ["AC", "Display"], TurnOffDisplayWhenIdle="true", TurnOffDisplayIdleTimeoutSec="1200")
    check("20 min is too long", lambda: entry("screen-off/AC", "ok", "current"), {"ok": False, "current": 1200})
    code, output = ctl("fix", "screen-off/AC")
    check("oledcarectl fix applies it", lambda: (code, group("powerdevilrc", "AC", "Display")["TurnOffDisplayIdleTimeoutSec"]),
          (0, "300"), timeout=0)
    daemon.__exit__()
    daemon = start()
    check("after a restart, it can still be undone", lambda: entry("screen-off/AC", "undoable", "previous"),
          {"undoable": True, "previous": 1200})
    code, output = ctl("undo", "screen-off/AC")
    check("oledcarectl undo puts it back", lambda: (code, group("powerdevilrc", "AC", "Display")),
          (0, {"TurnOffDisplayWhenIdle": "true", "TurnOffDisplayIdleTimeoutSec": "1200"}), timeout=0)

    method("ApplyFix", "ss", "screen-off/AC", "")
    write("powerdevilrc", ["AC", "Display"], TurnOffDisplayIdleTimeoutSec="900")
    check("changed by someone else since, it cannot be undone", lambda: entry("screen-off/AC", "current", "undoable", "undoBlocked"),
          {"current": 900, "undoable": False, "undoBlocked": True})
    check("UndoFix refuses", lambda: refused("UndoFix", "s", "screen-off/AC"), lambda got: got is not None,
          describe="an error")
    check("and leaves it as it is", lambda: group("powerdevilrc", "AC", "Display")["TurnOffDisplayIdleTimeoutSec"], "900")

    write("powerdevilrc", ["AC", "Display"], TurnOffDisplayIdleTimeoutSec="300")
    check("nothing to fix when it is ok", lambda: refused("ApplyFix", "ss", "screen-off/AC", ""), lambda got: got is not None,
          describe="an error")
    check("a fix takes no choice", lambda: refused("ApplyFix", "ss", "screen-off/AC", "autohide"), lambda got: got is not None,
          describe="an error")
    check("nor an unknown id", lambda: refused("ApplyFix", "ss", "screen-off/Mains", ""), lambda got: got is not None,
          describe="an error")

    os.makedirs(os.path.join(POWER, "hidpp_battery_0"))
    for name, value in (("type", "Battery"), ("scope", "Device")):
        with open(os.path.join(POWER, "hidpp_battery_0", name), "w") as file:
            file.write(value + "\n")
    check("the battery of a mouse brings no profiles", lambda: sorted(id for id in audit() if id.startswith("screen-off/")),
          ["screen-off/AC"])
    os.makedirs(os.path.join(POWER, "BAT0"))
    with open(os.path.join(POWER, "BAT0", "type"), "w") as file:
        file.write("Battery\n")
    check("with a battery, the profiles on battery too, with the times of PowerDevil",
          lambda: {id: (found["current"], found["ok"]) for id, found in audit().items() if id.startswith("screen-off/")},
          {"screen-off/AC": (300, True), "screen-off/Battery": (300, True), "screen-off/LowBattery": (120, True)})

    # ---- dark-theme ----
    write("kdeglobals", ["General"], ColorScheme="OledTestLightNeon")
    check("a black scheme is dark, whatever its name", lambda: entry("dark-theme", "ok", "current", "currentName"),
          {"ok": True, "current": "OledTestLightNeon", "currentName": "Oled Test Light Neon"})
    write("kdeglobals", ["General"], ColorScheme="OledTestHexNight")
    check("also with its colors written as #rrggbb", lambda: entry("dark-theme", "ok", "current"),
          {"ok": True, "current": "OledTestHexNight"})
    write("kdeglobals", ["General"], ColorScheme="1985Paper")
    check("for a light one without a dark relative, Breeze Dark", lambda: entry("dark-theme", "ok", "proposed"),
          {"ok": False, "proposed": "BreezeDark"})
    write("kdeglobals", ["General"], ColorScheme="OledTestPaper")
    check("a light scheme is not ok, and the proposal is its closest dark relative",
          lambda: entry("dark-theme", "ok", "current", "currentName", "proposed", "proposedName", "undoable"),
          {"ok": False, "current": "OledTestPaper", "currentName": "Oled Test Paper", "proposed": "OledTestPaperNight",
           "proposedName": "Oled Test Paper Night", "undoable": False})
    method("ApplyFix", "ss", "dark-theme", "")
    check("the fix applies it, also without writable and executable memory", scheme, ("OledTestPaperNight", "0,0,0"))
    check("the entry shows the one before", lambda: entry("dark-theme", "ok", "undoable", "previous", "previousName"),
          {"ok": True, "undoable": True, "previous": "OledTestPaper", "previousName": "Oled Test Paper"})
    daemon.__exit__()
    daemon = start()
    check("after a restart, it can still be undone", lambda: entry("dark-theme", "undoable", "previous"),
          {"undoable": True, "previous": "OledTestPaper"})
    method("UndoFix", "s", "dark-theme")
    check("undo goes back to it by its name", scheme, ("OledTestPaper", "250,250,250"))
    method("ApplyFix", "ss", "dark-theme", "")
    write("kdeglobals", ["General"], ColorScheme="BreezeDark")
    check("chosen by the user since, it cannot be undone", lambda: entry("dark-theme", "ok", "undoable", "undoBlocked"),
          {"ok": True, "undoable": False, "undoBlocked": True})
    check("UndoFix refuses", lambda: refused("UndoFix", "s", "dark-theme"), lambda got: got is not None, describe="an error")
    check("and leaves it", lambda: scheme()[0], "BreezeDark")

    # ---- brightness and panel-rest, with the clock moved forward ----
    first = entry("brightness")
    check("the brightness of the last day, with data since the start",
          lambda: {key: first.get(key) for key in ("available", "current", "complete", "ok")},
          {"available": True, "current": 90, "complete": False, "ok": False}, timeout=0, hold=0)
    check("brightness is advice only", lambda: refused("ApplyFix", "ss", "brightness", ""), lambda got: got is not None,
          describe="an error")
    check("the screen has just been turned on", lambda: entry("panel-rest", "current", "ok"),
          lambda got: got["ok"] and 0 <= got["current"] < 5 * MINUTE, describe="less than 5 min, ok")
    questions = brightness.questions()
    move_clock(awake=6 * HOUR)
    brightness.set(30)
    audit()  # The daemon got the change before this call: only then may the clock move.
    move_clock(awake=6 * HOUR)
    check("the average weighs each brightness by its time", lambda: entry("brightness", "current", "since", "ok"),
          {"current": 60, "since": first["since"], "ok": True})
    check("12 h without rest are too many", lambda: entry("panel-rest", "current", "ok"),
          lambda got: not got["ok"] and 12 * HOUR <= got["current"] < 12 * HOUR + 5 * MINUTE, describe="12 h, not ok")

    method("ApplyFix", "ss", "panel-rest", "")
    check("Turn Off Screen turns it off", dpms.mode, 3)
    move_clock(awake=6 * HOUR)
    FakeInput().move(500, 300)
    check("until the pointer moves", dpms.mode, 0)
    check("6 h off are a rest", lambda: entry("panel-rest", "current", "ok"),
          lambda got: got["ok"] and 0 <= got["current"] < 5 * MINUTE, describe="less than 5 min, ok")
    check("and do not count in the brightness", lambda: entry("brightness", "current"), 60)
    move_clock(awake=13 * HOUR)
    check("only the last day counts, and then it is complete", lambda: entry("brightness", "current", "complete"),
          {"current": 30, "complete": True})
    check("and the time on since the rest", lambda: entry("panel-rest", "current"), between(13 * HOUR, 13 * HOUR + 5 * MINUTE))
    check("without asking the brightness again", brightness.questions, questions)

    code, output = ctl("fix", "panel-rest")
    check("oledcarectl fix panel-rest turns it off", lambda: (code, dpms.mode()), (0, 3))
    move_clock(awake=5 * MINUTE)
    FakeInput().move(600, 300)
    check("back on", dpms.mode, 0)
    check("5 min off are not a rest, nor time on", lambda: entry("panel-rest", "current"),
          between(13 * HOUR, 13 * HOUR + 5 * MINUTE))
    move_clock(asleep=5 * MINUTE)
    check("nor is a short suspension", lambda: entry("panel-rest", "current"), between(13 * HOUR, 13 * HOUR + 5 * MINUTE))
    move_clock(asleep=11 * MINUTE)
    check("a suspension of 11 min is a rest", lambda: entry("panel-rest", "current"), between(0, 5 * MINUTE))
    check("panel-rest cannot be undone", lambda: refused("UndoFix", "s", "panel-rest"), lambda got: got is not None,
          describe="an error")
    brightness.set(90)
    audit()  # The daemon got the change before this call: only then may the clock move.
    move_clock(awake=HOUR)
    mixed = entry("brightness", "current", "complete")
    check("an hour at 90 % weighs in the day", lambda: 30 < mixed["current"] < 90 and mixed["complete"], True, timeout=0,
          hold=0)

    daemon.__exit__()
    daemon = start()
    check("after a restart the time on goes on", lambda: entry("panel-rest", "current"), between(HOUR, HOUR + 5 * MINUTE))
    check("and so does the brightness of the day", lambda: entry("brightness", "current", "complete"), mixed)
    daemon.__exit__()
    move_clock(asleep=11 * MINUTE)
    daemon = start()
    check("11 min without the daemon are a rest", lambda: entry("panel-rest", "current"), between(0, 5 * MINUTE))

    brightness.__exit__()
    check("without PowerDevil the brightness is not available", lambda: entry("brightness", "available"), False)
    daemon.__exit__()
dpms.close()
harness.finish()
