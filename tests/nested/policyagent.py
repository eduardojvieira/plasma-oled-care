#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later

"""Plays the part of PowerDevil that tells who keeps the screen on. Run it through daemon.PolicyAgent."""
import os
import sys

import gi

gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib

NAME = "org.kde.Solid.PowerManagement.PolicyAgent"
PATH = "/org/kde/Solid/PowerManagement/PolicyAgent"
XML = f"""<node>
  <interface name="{NAME}">
    <property name="ActiveInhibitions" type="a(ssssu)" access="read"/>
    <property name="RequestedInhibitions" type="a(ssssu)" access="read"/>
  </interface>
  <interface name="org.plasmaoledcare.Test">
    <method name="Set"><arg name="active" type="a(ssssu)" direction="in"/><arg name="blocked" type="a(ssssu)" direction="in"/></method>
  </interface>
</node>"""

if not os.environ.get("OLEDCARE_NESTED_BOX"):
    sys.exit("Refusing to run outside run-nested.sh: it would replace PowerDevil.")
state = {"ActiveInhibitions": [], "RequestedInhibitions": []}


def call(connection, _sender, _path, _interface, _method, parameters, invocation):
    active, blocked = parameters.unpack()
    state.update(ActiveInhibitions=active, RequestedInhibitions=active + blocked)
    invocation.return_value(None)
    changed = {name: GLib.Variant("a(ssssu)", value) for name, value in state.items()}
    connection.emit_signal(None, PATH, "org.freedesktop.DBus.Properties", "PropertiesChanged",
                           GLib.Variant("(sa{sv}as)", (NAME, changed, [])))


def acquired(connection, _name):
    for interface in Gio.DBusNodeInfo.new_for_xml(XML).interfaces:
        connection.register_object(PATH, interface, call,
                                   lambda *arguments: GLib.Variant("a(ssssu)", state[arguments[4]]), None)


Gio.bus_own_name(Gio.BusType.SESSION, NAME, Gio.BusNameOwnerFlags.NONE, acquired, None, lambda *_: sys.exit("No name"))
GLib.MainLoop().run()
