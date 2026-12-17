#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later

"""Checks that run-nested.sh isolates the virtual KWin from the live session.

Run inside run-nested.sh. Needs no GPU: it only looks at environments, sockets and the session bus.
"""
import os
import pwd
import stat
import sys

import harness
from harness import GLib

BOX = harness.sandbox()
KWIN_PID = int(os.environ["OLEDCARE_KWIN_PID"])
REAL_HOME = pwd.getpwuid(os.getuid()).pw_dir
# Set by a Plasma session; each one would tie a process to the live session or change how it behaves.
SESSION_VARIABLES = {
    "DISPLAY", "WAYLAND_SOCKET", "XAUTHORITY", "SESSION_MANAGER", "XDG_SESSION_ID", "XDG_SESSION_TYPE",
    "XDG_CURRENT_DESKTOP", "XDG_SEAT", "XDG_VTNR", "KDE_FULL_SESSION", "KDE_SESSION_UID", "QT_WAYLAND_RECONNECT",
    "XDG_ACTIVATION_TOKEN", "DESKTOP_STARTUP_ID", "SSH_AUTH_SOCK",
}
failures = 0


def check(name, ok, detail):
    global failures
    failures += not ok
    print(f"{'ok  ' if ok else 'FAIL'} {name}: {detail}", flush=True)


def environment(pid):
    with open(f"/proc/{pid}/environ", "rb") as file:
        entries = file.read().decode(errors="replace").split("\0")
    return dict(entry.split("=", 1) for entry in entries if "=" in entry)


def parent(pid):
    with open(f"/proc/{pid}/status") as file:
        return int(next(line.split()[1] for line in file if line.startswith("PPid:")))


def bus(method, signature="", *args):
    return harness.call("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", method, signature, *args)


# KWin has file capabilities, so the kernel hides its environment; its parent's is the one it was started with.
for who, env in (("test", dict(os.environ)), ("KWin launcher", environment(parent(KWIN_PID)))):
    for var in ("HOME", "XDG_RUNTIME_DIR", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME", "XDG_STATE_HOME"):
        check(f"{who}: {var} is inside the sandbox", env.get(var, "").startswith(BOX + "/"), env.get(var))
    leaked = sorted(SESSION_VARIABLES & set(env))
    check(f"{who}: no live session variables", not leaked, ", ".join(leaked) or "none")
    for var in ("XDG_DATA_DIRS", "XDG_CONFIG_DIRS"):
        dirs = [d for d in env.get(var, "").split(":") if d]
        in_home = [d for d in dirs if d == REAL_HOME or d.startswith(REAL_HOME + "/")]
        check(f"{who}: {var} has nothing under the real home", not in_home, ":".join(in_home or dirs) or "unset")

socket = os.path.join(os.environ["XDG_RUNTIME_DIR"], os.environ["WAYLAND_DISPLAY"])
check("KWin's Wayland socket is inside the sandbox",
      socket.startswith(BOX + "/") and stat.S_ISSOCK(os.stat(socket).st_mode), socket)
real_socket = os.path.join(f"/run/user/{os.getuid()}", os.environ["WAYLAND_DISPLAY"])
check("nothing was created in the real runtime directory", not os.path.exists(real_socket), real_socket)

check("org.kde.KWin on this bus is the nested KWin",
      bus("GetConnectionUnixProcessID", "s", "org.kde.KWin")[0] == KWIN_PID, f"pid {KWIN_PID}")
foreign = []
for name in bus("ListNames")[0]:
    if name == "org.freedesktop.DBus":
        continue
    try:
        pid = bus("GetConnectionUnixProcessID", "s", name)[0]
    except GLib.Error:
        continue  # The peer disconnected in the meantime.
    try:
        ours = pid == KWIN_PID or environment(pid).get("OLEDCARE_NESTED_BOX") == BOX
    except OSError:
        ours = False
    if not ours:
        foreign.append(f"{name} (pid {pid})")
check("every peer on the session bus belongs to the sandbox", not foreign, ", ".join(foreign) or "yes")
sys.exit(1 if failures else 0)
