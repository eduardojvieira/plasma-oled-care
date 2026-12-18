#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later

"""RF2 and RN2: the daemon moves the panel on time, and wakes up for nothing else.

SECONDS is how long to look and INTERVAL the one of the shift. The short run of ctest only checks that the number follows the
interval; docs/SPEC.md has the result of a long one. GUARD=1 measures with the screen dimmed by the static guard.
"""
import os
import time

import harness
from daemon import Daemon, FakeBrightness, audit, connect_monitor, get, settings
from fake_input import FakeInput
from harness import check
from screenshot import Shot, cross

harness.sandbox()
harness.require_tools("kwriteconfig6")
harness.require_opengl()
SECONDS = int(os.environ.get("OLEDCARE_SECONDS", 20))
INTERVAL = int(os.environ.get("OLEDCARE_INTERVAL", 5))
GUARD = bool(os.environ.get("OLEDCARE_GUARD"))


def wakeups(pid):
    """How many times each thread has stopped to wait, which is how many it has woken up."""
    count = {}
    for thread in os.listdir(f"/proc/{pid}/task"):
        with open(f"/proc/{pid}/task/{thread}/status") as file:
            lines = dict(line.rstrip("\n").split(":", 1) for line in file)
        count[f"{lines['Name'].strip()}{' (main)' if int(thread) == pid else ''}"] = int(lines["voluntary_ctxt_switches"])
    return count


def cpu(pid):
    with open(f"/proc/{pid}/stat") as file:
        fields = file.read().rsplit(")", 1)[1].split()
    return (int(fields[11]) + int(fields[12])) / os.sysconf("SC_CLK_TCK")


def position():
    """How far the panel has been moved. Some steps only move it across its edge."""
    now = cross(Shot(), 600, 780)
    return now["line_x"], now["top"]


FakeInput().move(1000, 300)
connect_monitor("Virtual-0", "oled-declared-atna60hu02")
settings("Guard", GuardTimeoutSec=1 if GUARD else 86400)
settings("Effect", ShiftIntervalSec=INTERVAL, PanelDim="1.0", GuardPanelDim="1.0")
with FakeBrightness(70) as brightness, harness.Panel("panel"), Daemon() as daemon:
    # With the audit active: it follows the brightness, which must not cost wakeups when nothing changes.
    check("the audit has its entries", lambda: "brightness" in audit(), True)
    brightness.set(65)
    check("the effect is loaded", lambda: get("EffectState"), "loaded")
    check("the guard", lambda: get("Stage"), int(GUARD), timeout=10)
    if INTERVAL <= 10:
        # Nothing else happens in this KWin, so without the daemon the panel would stay where it is.
        for turn in ("first", "second"):
            now = position()
            check(f"the panel moves, {turn} time", position, lambda got: got != now, describe=f"not {now}", hold=0,
                  timeout=INTERVAL + 2)
            late = time.time() % INTERVAL
            check("just after the change of step", lambda: late, lambda got: got < 2, describe="less than 2 s", hold=0, timeout=0)
    time.sleep(3)  # Until it has nothing left to do.
    pid = daemon.process.pid
    before, used, start = wakeups(pid), cpu(pid), time.time()
    time.sleep(SECONDS)
    after, end = wakeups(pid), time.time()
    steps = int(end // INTERVAL) - int(start // INTERVAL)
    times = {name: after[name] - before.get(name, 0) for name in after}
    print(f"info: in {end - start:.0f} s, with {steps} steps of the shift, the daemon woke up {times} times and used "
          f"{cpu(pid) - used:.2f} s of CPU", flush=True)
    main = next(number for name, number in times.items() if name.endswith("(main)"))
    if not GUARD:
        check("wakeups of the main thread", lambda: main, lambda got: got <= steps, describe=f"at most {steps}", hold=0, timeout=0)
        check("wakeups of the others", lambda: sum(times.values()) - main, lambda got: got <= steps,
              describe=f"at most {steps}", hold=0, timeout=0)
harness.finish()
