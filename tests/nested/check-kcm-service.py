#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later

"""System Settings asks systemd about the daemon only while it knows that the daemon is not running.

Before the daemon's first answer it does not know yet. Asking then is needless, and on a bus without systemd, such as
this one, it has dbus-daemon try to start it. The tests of ServiceControl itself are in tests/kcm.
"""
import harness
import ui
from harness import check

harness.sandbox()
harness.require_tools("kcmshell6")
WATCH = [["Subscribe"], ["LoadUnit", "oledcared.service"], ["GetAll", ""]]

with ui.FakeSystemd() as systemd:
    with ui.Kcm():
        check("without the daemon, it looks at its unit", systemd.calls, WATCH)
    asked = len(systemd.calls())

    with ui.FakeDaemon() as daemon:
        with ui.Kcm():
            check("with the daemon running, systemd is asked nothing", lambda: systemd.calls()[asked:], [], hold=1)
            daemon.__exit__()
            check("when the daemon stops, it looks at its unit", lambda: systemd.calls()[asked:], WATCH)
            with ui.FakeDaemon():
                check("when the daemon is back, it stops listening", lambda: systemd.calls()[asked:], [*WATCH, ["Unsubscribe"]])

harness.finish()
