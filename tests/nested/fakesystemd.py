#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later

"""Plays the part of systemd --user for System Settings: only what ServiceControl (src/kcm/service.cpp) uses.

Its state is a JSON object with the LoadState, ActiveState and Result of oledcared.service, and "Start": how a start
ends, "active", "failed" or "start-limit-hit". The test interface replaces it (Set) and tells which methods were called,
with their arguments (Calls). As systemd does, it refuses to work on a unit that is not found, keeps a unit that hit
the start limit failed until ResetFailedUnit, and sends the changes of the unit only while some client is subscribed.
"""
import json
import os
import sys

import gi

gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib

NAME, PATH, MANAGER = "org.freedesktop.systemd1", "/org/freedesktop/systemd1", "org.freedesktop.systemd1.Manager"
UNIT, UNIT_PATH = "oledcared.service", "/org/freedesktop/systemd1/unit/oledcared_2eservice"
PROPERTIES = "org.freedesktop.DBus.Properties"

if not os.environ.get("OLEDCARE_NESTED_BOX"):
    sys.exit("Refusing to run outside run-nested.sh: it would take the place of the real systemd.")

XML = """<node>
<interface name="org.freedesktop.systemd1.Manager">
  <method name="LoadUnit"><arg type="s" direction="in"/><arg type="o" direction="out"/></method>
  <method name="StartUnit"><arg type="s" direction="in"/><arg type="s" direction="in"/><arg type="o" direction="out"/></method>
  <method name="ResetFailedUnit"><arg type="s" direction="in"/></method>
  <method name="EnableUnitFiles">
    <arg type="as" direction="in"/><arg type="b" direction="in"/><arg type="b" direction="in"/>
    <arg type="b" direction="out"/><arg type="a(sss)" direction="out"/>
  </method>
  <method name="Subscribe"/>
  <method name="Unsubscribe"/>
</interface>
<interface name="org.freedesktop.DBus.Properties">
  <method name="Get"><arg type="s" direction="in"/><arg type="s" direction="in"/><arg type="v" direction="out"/></method>
  <method name="GetAll"><arg type="s" direction="in"/><arg type="a{sv}" direction="out"/></method>
  <signal name="PropertiesChanged"><arg type="s"/><arg type="a{sv}"/><arg type="as"/></signal>
</interface>
<interface name="org.plasmaoledcare.Test">
  <method name="Set"><arg name="state" type="s" direction="in"/></method>
  <method name="Calls"><arg name="calls" type="s" direction="out"/></method>
</interface>
</node>"""
INTERFACES = {interface.name: interface for interface in Gio.DBusNodeInfo.new_for_xml(XML).interfaces}

# Where systemd keeps each property: GetAll("") returns them all.
OWNERS = {"LoadState": "org.freedesktop.systemd1.Unit", "ActiveState": "org.freedesktop.systemd1.Unit",
          "SubState": "org.freedesktop.systemd1.Unit", "Result": "org.freedesktop.systemd1.Service"}
SUBSTATES = {"inactive": "dead", "activating": "start", "active": "running", "failed": "failed"}

state = {"LoadState": "loaded", "ActiveState": "inactive", "Result": "success", "Start": "active"}
state.update(json.loads(sys.argv[1]) if len(sys.argv) > 1 else {})
calls = []
subscribers = set()
jobs = 0
bus = None


def unit_properties(interface=""):
    values = {**state, "SubState": SUBSTATES.get(state["ActiveState"], "dead")}
    return {name: GLib.Variant("s", values[name]) for name, owner in OWNERS.items() if interface in ("", owner)}


def change(**values):
    """Like systemd, which tells only its subscribers. ServiceControl rereads everything on any change."""
    state.update(values)
    if subscribers:
        for interface in sorted(set(OWNERS.values())):
            bus.emit_signal(None, UNIT_PATH, PROPERTIES, "PropertiesChanged",
                            GLib.Variant("(sa{sv}as)", (interface, unit_properties(interface), [])))


def error(invocation, name, message):
    invocation.return_dbus_error(name, message)


def no_unit(invocation):
    error(invocation, "org.freedesktop.systemd1.NoSuchUnit", f"Unit {UNIT} not found.")


def finish_start():
    ending = state["Start"]
    if ending == "active":
        change(ActiveState="active", Result="success")
    else:
        change(ActiveState="failed", Result="exit-code" if ending == "failed" else ending)
    return GLib.SOURCE_REMOVE


def manager_call(_connection, sender, _path, _interface, method, parameters, invocation):
    global jobs
    arguments = parameters.unpack()
    calls.append([method, *arguments])
    if method == "Subscribe":
        if sender in subscribers:
            return error(invocation, "org.freedesktop.systemd1.AlreadySubscribed", "Client is already subscribed.")
        subscribers.add(sender)
        return invocation.return_value(None)
    if method == "Unsubscribe":
        if sender not in subscribers:
            return error(invocation, "org.freedesktop.systemd1.NotSubscribed", "Client is not subscribed.")
        subscribers.discard(sender)
        return invocation.return_value(None)
    if method == "EnableUnitFiles":
        if UNIT not in arguments[0] or state["LoadState"] == "not-found":
            return error(invocation, "org.freedesktop.DBus.Error.FileNotFound", f"Unit file {arguments[0][0]} does not exist.")
        return invocation.return_value(GLib.Variant("(ba(sss))", (True, [])))
    if arguments[0] != UNIT:
        return no_unit(invocation)  # The only unit here.
    if method == "LoadUnit":
        return invocation.return_value(GLib.Variant("(o)", (UNIT_PATH,)))
    if state["LoadState"] == "not-found":
        return no_unit(invocation)
    if method == "ResetFailedUnit":
        invocation.return_value(None)
        if state["ActiveState"] == "failed":
            change(ActiveState="inactive", Result="success")
        return
    # StartUnit. A unit that hit the start limit refuses until it is reset: its job fails at once.
    jobs += 1
    invocation.return_value(GLib.Variant("(o)", (f"{PATH}/job/{jobs}",)))
    if state["Result"] == "start-limit-hit":
        change()
    elif state["ActiveState"] != "active":
        change(ActiveState="activating")
        GLib.timeout_add(200, finish_start)


def properties_call(_connection, _sender, _path, _interface, method, parameters, invocation):
    arguments = parameters.unpack()
    calls.append([method, *arguments])
    properties = unit_properties(arguments[0])
    if method == "GetAll":
        return invocation.return_value(GLib.Variant("(a{sv})", (properties,)))
    if arguments[1] not in properties:
        return error(invocation, "org.freedesktop.DBus.Error.UnknownProperty", f"Unknown property {arguments[1]}.")
    invocation.return_value(GLib.Variant("(v)", (properties[arguments[1]],)))


def test_call(_connection, _sender, _path, _interface, method, parameters, invocation):
    if method == "Calls":
        return invocation.return_value(GLib.Variant("(s)", (json.dumps(calls),)))
    invocation.return_value(None)
    change(**json.loads(parameters.unpack()[0]))


def connected(connection, _name):
    """Before asking for the name: whoever sees the name finds the objects."""
    global bus
    bus = connection
    connection.register_object(PATH, INTERFACES[MANAGER], manager_call, None, None)
    connection.register_object(PATH, INTERFACES["org.plasmaoledcare.Test"], test_call, None, None)
    connection.register_object(UNIT_PATH, INTERFACES[PROPERTIES], properties_call, None, None)


Gio.bus_own_name(Gio.BusType.SESSION, NAME, Gio.BusNameOwnerFlags.NONE, connected, None, lambda *_: sys.exit("No name"))
GLib.MainLoop().run()
