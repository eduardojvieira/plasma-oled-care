#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later

"""Plays the part of PowerDevil that rereads powerdevilrc when asked. Run it through daemon.FakePowerDevil.

It only remembers each call, with powerdevilrc as it was then: the real one would apply the new times.
"""
import os
import sys

import gi

gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib

NAME = "org.kde.Solid.PowerManagement"
PATH = "/org/kde/Solid/PowerManagement"
XML = f"""<node>
  <interface name="{NAME}">
    <method name="refreshStatus"/>
    <method name="reparseConfiguration"/>
  </interface>
  <interface name="org.plasmaoledcare.Test">
    <method name="Calls"><arg name="calls" type="a(ss)" direction="out"/></method>
  </interface>
</node>"""

if not os.environ.get("OLEDCARE_NESTED_BOX"):
    sys.exit("Refusing to run outside run-nested.sh: it would replace PowerDevil.")
calls = []


def powerdevilrc():
    try:
        with open(os.path.join(os.environ["XDG_CONFIG_HOME"], "powerdevilrc")) as file:
            return file.read()
    except FileNotFoundError:
        return ""


def call(_connection, _sender, _path, _interface, method, _parameters, invocation):
    if method == "Calls":
        invocation.return_value(GLib.Variant("(a(ss))", (calls,)))
        return
    calls.append((method, powerdevilrc()))
    invocation.return_value(None)


def acquired(connection, _name):
    for interface in Gio.DBusNodeInfo.new_for_xml(XML).interfaces:
        connection.register_object(PATH, interface, call, None, None)


Gio.bus_own_name(Gio.BusType.SESSION, NAME, Gio.BusNameOwnerFlags.NONE, acquired, None, lambda *_: sys.exit("No name"))
GLib.MainLoop().run()
