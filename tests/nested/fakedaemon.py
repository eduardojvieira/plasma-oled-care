#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later

"""Plays the part of oledcared for the interface: any state, on demand. Run it through ui.FakeDaemon.

Its state is a JSON object with the properties of Daemon1.xml and "Audit", the list that Audit() returns. The test
interface replaces it (Set) and tells which methods were called, with their arguments (Calls).
"""
import json
import os
import sys
import time

import gi

gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib

NAME, PATH, INTERFACE = "org.plasmaoledcare.Daemon", "/Daemon", "org.plasmaoledcare.Daemon1"
HERE = os.path.dirname(os.path.abspath(__file__))
TYPES = {"Stage": "i", "Enabled": "b", "PausedUntil": "x", "Outputs": "aa{sv}", "EffectState": "s",
         "SenseAvailable": "b", "OtherDimmingEffects": "as"}

if not os.environ.get("OLEDCARE_NESTED_BOX"):
    sys.exit("Refusing to run outside run-nested.sh: it would take the place of the real daemon.")

with open(os.path.join(HERE, "..", "..", "src", "common", "org.plasmaoledcare.Daemon1.xml")) as file:
    daemon_xml = file.read()
TEST_XML = """<node><interface name="org.plasmaoledcare.Test">
  <method name="Set"><arg name="state" type="s" direction="in"/></method>
  <method name="Calls"><arg name="calls" type="s" direction="out"/></method>
</interface></node>"""

state = {"Stage": 0, "Enabled": True, "PausedUntil": 0, "Outputs": [], "EffectState": "loaded", "SenseAvailable": False,
         "OtherDimmingEffects": [], "Audit": []}
state.update(json.loads(sys.argv[1]) if len(sys.argv) > 1 else {})
calls = []


def variant(value):
    """The D-Bus type that the daemon uses for a value inside a{sv}."""
    if isinstance(value, bool):
        return GLib.Variant("b", value)
    if isinstance(value, int):
        return GLib.Variant("x", value)
    if isinstance(value, float):
        return GLib.Variant("d", value)
    if isinstance(value, list):
        return GLib.Variant("as", value)
    return GLib.Variant("s", str(value))


def maps(entries):
    return GLib.Variant("aa{sv}", [{key: variant(value) for key, value in entry.items()} for entry in entries])


def prop(name):
    return maps(state[name]) if TYPES[name] == "aa{sv}" else GLib.Variant(TYPES[name], state[name])


def change(connection, new):
    changed = {name: value for name, value in new.items() if name in TYPES and state.get(name) != value}
    state.update(new)
    if changed:
        connection.emit_signal(None, PATH, "org.freedesktop.DBus.Properties", "PropertiesChanged",
                               GLib.Variant("(sa{sv}as)", (INTERFACE, {name: prop(name) for name in changed}, [])))


def daemon_call(connection, _sender, _path, _interface, method, parameters, invocation):
    arguments = parameters.unpack()
    calls.append([method, *arguments])
    if method == "Audit":
        invocation.return_value(GLib.Variant.new_tuple(maps(state["Audit"])))
        return
    invocation.return_value(None)
    # Only what the screen has to follow; the tests look at the calls for the rest.
    if method == "Pause":
        change(connection, {"PausedUntil": int(time.time()) + arguments[0] if arguments[0] else -1, "Stage": 2})
    elif method == "Resume":
        change(connection, {"PausedUntil": 0, "Stage": 0})


def test_call(connection, _sender, _path, _interface, method, parameters, invocation):
    if method == "Calls":
        invocation.return_value(GLib.Variant("(s)", (json.dumps(calls),)))
        return
    invocation.return_value(None)
    change(connection, json.loads(parameters.unpack()[0]))


def connected(connection, _name):
    """Before asking for the name, as the real daemon does: whoever sees the name finds the object."""
    daemon = Gio.DBusNodeInfo.new_for_xml(daemon_xml).lookup_interface(INTERFACE)
    connection.register_object(PATH, daemon, daemon_call, lambda *arguments: prop(arguments[4]), None)
    test = Gio.DBusNodeInfo.new_for_xml(TEST_XML).interfaces[0]
    connection.register_object(PATH, test, test_call, None, None)


Gio.bus_own_name(Gio.BusType.SESSION, NAME, Gio.BusNameOwnerFlags.NONE, connected, None, lambda *_: sys.exit("No name"))
GLib.MainLoop().run()
