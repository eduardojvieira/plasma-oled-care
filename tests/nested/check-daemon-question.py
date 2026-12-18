#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later

"""A display that only looks OLED by its model name (layer 4) is protected, and the user is asked once whether it is,
with a notification: once per monitor, whether they answer or not, also after the daemon restarts. With two outputs.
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
YES, NO = "Yes, it is OLED", "No, it is not"


def output(connector):
    return next(entry for entry in get("Outputs") if entry["connector"] == connector)


def kind(connector):
    entry = output(connector)
    return entry["type"], entry["source"]


def asked(notifications):
    """The connectors asked about, from the titles."""
    return sorted(note["summary"].rsplit("(", 1)[-1].rstrip(")") for note in notifications.calls())


def press(notifications, connector, label):
    note = next(note for note in notifications.calls() if note["summary"].endswith(f"({connector})"))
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
        check("with a yes and a no", lambda: sorted(first["actions"].values()), sorted([YES, NO]), hold=0)
        check("from the daemon", lambda: first["app"] in ("oledcared", "Plasma OLED Care"), True, hold=0)

with ui.FakeNotifications() as notifications, Daemon():
    check("unanswered, after a restart, the daemon still protects them",
          lambda: [kind("Virtual-0"), kind("Virtual-1")], [("oled", "database")] * 2, timeout=20)
    check("and asks nothing", lambda: notifications.calls(), [], hold=2)

os.remove(STATE)  # As on a machine where it never asked.
with ui.FakeNotifications() as notifications, Daemon():
    check("on a new machine it asks again", lambda: asked(notifications), ["Virtual-0", "Virtual-1"], timeout=20)
    press(notifications, "Virtual-0", YES)
    check("yes makes it OLED for sure", lambda: kind("Virtual-0"), ("oled", "user"))
    check("and confirmed", lambda: output("Virtual-0")["confirmed"], True)
    press(notifications, "Virtual-1", NO)
    check("no makes it LCD", lambda: kind("Virtual-1"), ("lcd", "user"))
    harness.call("org.plasmaoledcare.Daemon", "/Daemon", "org.plasmaoledcare.Daemon1", "SetOutputType", "ss",
                 output("Virtual-0")["uuid"], "auto")
    check("back to automatic, it is probable again", lambda: kind("Virtual-0"), ("oled", "database"))
    check("and it is not asked again", lambda: len(notifications.calls()), 2, hold=1)
harness.finish()
