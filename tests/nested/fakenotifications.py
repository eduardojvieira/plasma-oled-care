#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later

"""Plays the notification server of Plasma, as the freedesktop.org specification describes it.

Calls tells each Notify, with its app, summary, body and actions as a {key: label} map. The test answers through Set:
{"invoke": [id, key]} presses a button of a notification, and {"dismiss": id} closes it as the user would.
"""
import json
import os
import sys

import gi

gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib

NAME = PATH_INTERFACE = "org.freedesktop.Notifications"
PATH = "/org/freedesktop/Notifications"

if not os.environ.get("OLEDCARE_NESTED_BOX"):
    sys.exit("Refusing to run outside run-nested.sh: it would take the place of the real notification server.")

XML = """<node>
<interface name="org.freedesktop.Notifications">
  <method name="GetCapabilities"><arg type="as" direction="out"/></method>
  <method name="GetServerInformation">
    <arg type="s" direction="out"/><arg type="s" direction="out"/><arg type="s" direction="out"/><arg type="s" direction="out"/>
  </method>
  <method name="Notify">
    <arg type="s" direction="in"/><arg type="u" direction="in"/><arg type="s" direction="in"/><arg type="s" direction="in"/>
    <arg type="s" direction="in"/><arg type="as" direction="in"/><arg type="a{sv}" direction="in"/><arg type="i" direction="in"/>
    <arg type="u" direction="out"/>
  </method>
  <method name="CloseNotification"><arg type="u" direction="in"/></method>
  <signal name="ActionInvoked"><arg type="u"/><arg type="s"/></signal>
  <signal name="NotificationClosed"><arg type="u"/><arg type="u"/></signal>
</interface>
<interface name="org.plasmaoledcare.Test">
  <method name="Set"><arg name="state" type="s" direction="in"/></method>
  <method name="Calls"><arg name="calls" type="s" direction="out"/></method>
</interface>
</node>"""
INTERFACES = {interface.name: interface for interface in Gio.DBusNodeInfo.new_for_xml(XML).interfaces}
DISMISSED, CLOSED_BY_CALL = 2, 3
notifications = []


def closed(number, reason):
    bus.emit_signal(None, PATH, PATH_INTERFACE, "NotificationClosed", GLib.Variant("(uu)", (number, reason)))


def server_call(_connection, _sender, _path, _interface, method, parameters, invocation):
    arguments = parameters.unpack()
    if method == "GetCapabilities":
        return invocation.return_value(GLib.Variant("(as)", (["actions", "body", "persistence"],)))
    if method == "GetServerInformation":
        return invocation.return_value(GLib.Variant("(ssss)", ("fakenotifications", "KDE", "1", "1.2")))
    if method == "CloseNotification":
        invocation.return_value(None)
        return closed(arguments[0], CLOSED_BY_CALL)
    app, replaces, _icon, summary, body, actions, _hints, _timeout = arguments
    number = replaces or len(notifications) + 1
    notifications.append({"id": number, "app": app, "summary": summary, "body": body,
                          "actions": dict(zip(actions[::2], actions[1::2]))})
    invocation.return_value(GLib.Variant("(u)", (number,)))


def test_call(_connection, _sender, _path, _interface, method, parameters, invocation):
    if method == "Calls":
        return invocation.return_value(GLib.Variant("(s)", (json.dumps(notifications),)))
    invocation.return_value(None)
    request = json.loads(parameters.unpack()[0])
    if "invoke" in request:
        number, key = request["invoke"]
        bus.emit_signal(None, PATH, PATH_INTERFACE, "ActionInvoked", GLib.Variant("(us)", (number, key)))
        closed(number, DISMISSED)  # As Plasma does after a button.
    if "dismiss" in request:
        closed(request["dismiss"], DISMISSED)


def connected(connection, _name):
    """Before asking for the name: whoever sees the name finds the object."""
    global bus
    bus = connection
    connection.register_object(PATH, INTERFACES[PATH_INTERFACE], server_call, None, None)
    connection.register_object(PATH, INTERFACES["org.plasmaoledcare.Test"], test_call, None, None)


Gio.bus_own_name(Gio.BusType.SESSION, NAME, Gio.BusNameOwnerFlags.NONE, connected, None, lambda *_: sys.exit("No name"))
GLib.MainLoop().run()
