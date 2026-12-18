#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later

"""What System Settings asks of the daemon: other effects that dim, turning the effect on, the preview of a brightness,
and what a display would be without the choice of the user."""
import subprocess
import sys
import time

import harness
from daemon import Daemon, connect_monitor, get, kwinrc, method
from harness import GLib, check

harness.sandbox()
connect_monitor("Virtual-0", "oled-declared-atna60hu02")
EFFECT = harness.effect_id()


def plugins(enabled):
    """What Desktop Effects writes when the user ticks or unticks the effect."""
    subprocess.run(["kwriteconfig6", "--file", "kwinrc", "--group", "Plugins", "--key", f"{EFFECT}Enabled", "--notify", "--",
                    "true" if enabled else "false"], check=True)


def enabled_in_kwinrc():
    return subprocess.run(["kreadconfig6", "--file", "kwinrc", "--group", "Plugins", "--key", f"{EFFECT}Enabled"],
                          text=True, stdout=subprocess.PIPE, check=True).stdout.strip()


def preview(**values):
    method("Preview", "a{sv}", {key: GLib.Variant("d", value) for key, value in values.items()})


def refused(name, signature, *args):
    try:
        method(name, signature, *args)
    except GLib.Error as error:
        return error.message
    return None


def parameter(key):
    return lambda: kwinrc().get(key)


with Daemon():
    check("the effect is loaded", lambda: get("EffectState"), "loaded", timeout=20)

    # dimscreen is loaded by default, and only dims behind the password dialogs.
    print(f"info: loaded effects: {harness.effects_property('loadedEffects')}", flush=True)
    check("no other effect dims", lambda: get("OtherDimmingEffects"), [])
    harness.kwin("/Effects", "org.kde.kwin.Effects", "loadEffect", "s", "diminactive")
    check("diminactive also dims", lambda: get("OtherDimmingEffects"), ["diminactive"])
    harness.kwin("/Effects", "org.kde.kwin.Effects", "unloadEffect", "s", "diminactive")
    check("and stops counting when it is unloaded", lambda: get("OtherDimmingEffects"), [])

    plugins(False)
    check("unticked in Desktop Effects, the effect is not loaded", lambda: get("EffectState"), "not-loaded")
    method("EnableEffect")
    check("EnableEffect loads it", lambda: get("EffectState"), "loaded", timeout=10)
    check("and leaves it on for the next login", enabled_in_kwinrc, "true")

    check("the saved brightness of the panels", parameter("PanelDim"), "0.6")
    guard_screen = kwinrc().get("GuardScreenDim")  # 1 while something keeps the screen on.
    preview(PanelDim=0.3)
    check("a preview shows another one", parameter("PanelDim"), "0.3")
    check("outside the guard", parameter("Stage"), "0")
    method("StopPreview")
    check("StopPreview puts back the saved one", parameter("PanelDim"), "0.6")

    preview(GuardPanelDim=0.1, GuardScreenDim=0.4)
    check("a preview of the guard shows the guard", parameter("Stage"), "1")
    check("with the brightness of the whole screen", parameter("GuardScreenDim"), "0.4")
    method("StopPreview")
    check("and goes back to the protection", parameter("Stage"), "0")
    check("with the brightness of the guard as before", parameter("GuardScreenDim"), guard_screen)

    check("a preview takes no other parameter", lambda: refused("Preview", "a{sv}", {"Outputs": GLib.Variant("s", "x")}),
          lambda got: got is not None, describe="an error")
    check("nor a brightness above 1", lambda: refused("Preview", "a{sv}", {"PanelDim": GLib.Variant("d", 1.5)}),
          lambda got: got is not None, describe="an error")
    check("and a refused one shows nothing", parameter("PanelDim"), "0.6")

    caller = subprocess.Popen([sys.executable, "-c", """
import time
from gi.repository import Gio, GLib
bus = Gio.bus_get_sync(Gio.BusType.SESSION)
bus.call_sync("org.plasmaoledcare.Daemon", "/Daemon", "org.plasmaoledcare.Daemon1", "Preview",
              GLib.Variant("(a{sv})", ({"PanelDim": GLib.Variant("d", 0.25)},)), None, Gio.DBusCallFlags.NONE, 5000, None)
time.sleep(3)
"""])
    check("a preview from another program", parameter("PanelDim"), "0.25")
    caller.wait()
    check("ends when that program leaves the bus", parameter("PanelDim"), "0.6")

    # As if System Settings hung: nobody calls StopPreview, nor leaves the bus.
    start = time.monotonic()
    preview(PanelDim=0.35)
    time.sleep(10)
    preview(PanelDim=0.35)
    time.sleep(20 - (time.monotonic() - start))
    check("a preview that is renewed goes on", parameter("PanelDim"), "0.35", hold=0)
    check("and ends 15 s after the last call", parameter("PanelDim"), "0.6", timeout=8, hold=0)
    print(f"info: it ended {time.monotonic() - start - 10:.1f} s after the last call", flush=True)

    uuid = get("Outputs")[0]["uuid"]
    method("SetOutputType", "ss", uuid, "lcd")
    check("the choice of the user", lambda: {key: get("Outputs")[0][key] for key in ("type", "source")},
          {"type": "lcd", "source": "user"})
    check("and what it would be without it", lambda: {key: get("Outputs")[0][key] for key in ("autoType", "autoSource")},
          {"autoType": "oled", "autoSource": "displayid"})
    method("SetOutputType", "ss", uuid, "auto")
    check("back to automatic", lambda: {key: get("Outputs")[0][key] for key in ("type", "source", "autoType")},
          {"type": "oled", "source": "displayid", "autoType": "oled"})
harness.finish()
