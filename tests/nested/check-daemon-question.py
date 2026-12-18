#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later

"""A display that only looks OLED by its model name (layer 4) is protected, and the user is asked once whether it is,
with a notification: once per monitor, whether they answer or not, also after the daemon restarts. With two outputs.

Somebody who has just installed it has to learn that there are settings: the question has a button that opens them, and
without a question a notification says so, once. systemd-run, which opens them out of the unit, is a fake that takes note.
"""
import os
import time

import harness
import ui
from daemon import Daemon, connect_monitor, get
from harness import check

harness.sandbox()
connect_monitor("Virtual-0", "oled-undeclared-atna60yv02")  # Its model name matches data/panels.json.
connect_monitor("Virtual-1", "oled-undeclared-aw3423dw")
YES, NO, CONFIGURE = "Yes, it is OLED", "No, it is not", "Configure…"
MODULE = "/somewhere/kcm_oledcare.so"
fake, RAN = os.path.join(harness.sandbox(), "fake"), os.path.join(harness.sandbox(), "systemd-run.log")
os.makedirs(fake)
with open(os.path.join(fake, "systemd-run"), "w") as file:
    file.write(f'#!/bin/sh\necho "$@" >> {RAN}\n')
os.chmod(os.path.join(fake, "systemd-run"), 0o755)
OPENS = {"PATH": f"{fake}:{os.environ['PATH']}", "OLEDCARE_KCM": MODULE}


def ran():
    try:
        with open(RAN) as file:
            return file.read().splitlines()
    except FileNotFoundError:
        return []


def output(connector):
    return next(entry for entry in get("Outputs") if entry["connector"] == connector)


def kind(connector):
    entry = output(connector)
    return entry["type"], entry["source"]


def asked(notifications):
    """The connectors asked about, from the titles."""
    return sorted(note["summary"].rsplit("(", 1)[-1].rstrip(")") for note in notifications.calls())


def press(notifications, connector, label):
    note = next(note for note in notifications.calls() if note["summary"].endswith(connector and f"({connector})"))
    key = next(key for key, text in note["actions"].items() if text == label)
    notifications.set(invoke=[note["id"], key])


STATE = os.path.join(os.environ["XDG_STATE_HOME"], "oledcaredstaterc")

with Daemon():
    check("both look OLED by their model name, and are protected", lambda: [kind("Virtual-0"), kind("Virtual-1")],
          [("oled", "database")] * 2, timeout=20)
    # Plasma's activation file holds a call until the server appears, but a D-Bus call only waits 25 s. A slow login
    # would lose the question.
    time.sleep(27)
    with ui.FakeNotifications() as notifications:
        check("with no notification server yet, the question waits for one", lambda: asked(notifications),
              ["Virtual-0", "Virtual-1"])
        first = notifications.calls()[0]
        check("it says what it asks", lambda: first["body"],
              "This display seems to be OLED, so it is being protected. Is that right?", hold=0)
        check("with a yes, a no and a way to the settings", lambda: sorted(first["actions"].values()), sorted([YES, NO, CONFIGURE]),
              hold=0)
        check("from the daemon", lambda: first["app"] in ("oledcared", "Plasma OLED Care"), True, hold=0)

with ui.FakeNotifications() as notifications, Daemon():
    check("unanswered, after a restart, the daemon still protects them",
          lambda: [kind("Virtual-0"), kind("Virtual-1")], [("oled", "database")] * 2, timeout=20)
    check("and asks nothing", lambda: notifications.calls(), [], hold=2)

os.remove(STATE)  # As on a machine where it never asked.
with ui.FakeNotifications() as notifications, Daemon(**OPENS):
    check("on a new machine it asks again", lambda: asked(notifications), ["Virtual-0", "Virtual-1"], timeout=20)
    check("the questions already lead to the settings: nothing else is said", lambda: len(notifications.calls()), 2, hold=1)
    press(notifications, "Virtual-0", CONFIGURE)
    check("Configure… opens the installed module, out of the unit of the daemon", ran,
          [f"--user --collect --quiet kcmshell6 {MODULE}"])
    check("and answers nothing", lambda: kind("Virtual-0"), ("oled", "database"))

os.remove(STATE)
with ui.FakeNotifications() as notifications, Daemon(**OPENS):
    check("asked once more", lambda: asked(notifications), ["Virtual-0", "Virtual-1"], timeout=20)
    press(notifications, "Virtual-0", YES)
    check("yes makes it OLED for sure", lambda: kind("Virtual-0"), ("oled", "user"))
    check("and confirmed", lambda: output("Virtual-0")["confirmed"], True)
    press(notifications, "Virtual-1", NO)
    check("no makes it LCD", lambda: kind("Virtual-1"), ("lcd", "user"))
    harness.call("org.plasmaoledcare.Daemon", "/Daemon", "org.plasmaoledcare.Daemon1", "SetOutputType", "ss",
                 output("Virtual-0")["uuid"], "auto")
    check("back to automatic, it is probable again", lambda: kind("Virtual-0"), ("oled", "database"))
    check("and it is not asked again", lambda: len(notifications.calls()), 2, hold=1)

# Without a question: a display that says it is OLED, and one that is not.
for edids, words in ((("oled-declared-atna60hu02", "lcd-undeclared-dell"), "Your OLED display is now protected"),
                     (("lcd-undeclared-dell", "lcd-undeclared-dell"), "None of your displays looks OLED")):
    os.remove(STATE)
    os.remove(RAN)
    for connector, edid in zip(("Virtual-0", "Virtual-1"), edids):
        connect_monitor(connector, edid)
    with ui.FakeNotifications() as notifications, Daemon(**OPENS):
        check(f"{edids[0]}: on a new machine, one notification tells what it does", lambda: [note["body"].split(":")[0].split(",")[0]
                                                                                           for note in notifications.calls()],
              [words], timeout=20, hold=1)
        check("whose only button leads to the settings", lambda: list(notifications.calls()[0]["actions"].values()), [CONFIGURE],
              hold=0)
        press(notifications, "", CONFIGURE)
        check("and opens them", ran, [f"--user --collect --quiet kcmshell6 {MODULE}"])
    with ui.FakeNotifications() as notifications, Daemon(**OPENS):
        check("it is said once: not after a restart", lambda: notifications.calls(), [], hold=3)
harness.finish()
