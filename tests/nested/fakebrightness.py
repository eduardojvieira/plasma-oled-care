#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later

"""Plays the part of PowerDevil that tells the brightness of the screen: org.kde.ScreenBrightness, with one display, which
it lists in DisplaysDBusNames and says is built in.

Like PowerDevil 6.8, it announces each change with PropertiesChanged on the object of the display. It counts how many
times it is asked, so that a test can tell whether someone polls. Run it through daemon.FakeBrightness.
"""
import os
import sys

import gi

gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib

NAME = "org.kde.ScreenBrightness"
ROOT = "/org/kde/ScreenBrightness"
PATH = ROOT + "/display0"
DISPLAY = "org.kde.ScreenBrightness.Display"
ROOT_XML = f"""<node>
  <interface name="{NAME}">
    <property name="DisplaysDBusNames" type="as" access="read"/>
  </interface>
</node>"""
XML = f"""<node>
  <interface name="{DISPLAY}">
    <property name="Label" type="s" access="read"/>
    <property name="IsInternal" type="b" access="read"/>
    <property name="MaxBrightness" type="i" access="read"/>
    <property name="Brightness" type="i" access="read"/>
  </interface>
  <interface name="org.plasmaoledcare.Test">
    <method name="Set"><arg name="brightness" type="i" direction="in"/><arg name="max" type="i" direction="in"/></method>
    <method name="Questions"><arg name="count" type="u" direction="out"/></method>
  </interface>
</node>"""

if not os.environ.get("OLEDCARE_NESTED_BOX"):
    sys.exit("Refusing to run outside run-nested.sh: it would replace PowerDevil.")
brightness, maximum = (int(value) for value in sys.argv[1:3])
questions = 0


def value(name):
    return {"DisplaysDBusNames": GLib.Variant("as", ["display0"]),
            "Label": GLib.Variant("s", "Built-in Screen"), "IsInternal": GLib.Variant("b", True),
            "MaxBrightness": GLib.Variant("i", maximum), "Brightness": GLib.Variant("i", brightness)}[name]


def call(connection, _sender, _path, _interface, method, parameters, invocation):
    global brightness, maximum
    if method == "Questions":
        invocation.return_value(GLib.Variant("(u)", (questions,)))
        return
    brightness, maximum = parameters.unpack()
    changed = {name: value(name) for name in ("Brightness", "MaxBrightness")}
    connection.emit_signal(None, PATH, "org.freedesktop.DBus.Properties", "PropertiesChanged",
                           GLib.Variant("(sa{sv}as)", (DISPLAY, changed, [])))
    invocation.return_value(None)  # After the signal: whatever the test asks next comes after it.


def get(_connection, _sender, _path, _interface, name):
    global questions
    questions += 1  # GetAll asks for each one: it counts as many.
    return value(name)


def acquired(connection, _name):
    for interface in Gio.DBusNodeInfo.new_for_xml(XML).interfaces:
        connection.register_object(PATH, interface, call, get, None)
    connection.register_object(ROOT, Gio.DBusNodeInfo.new_for_xml(ROOT_XML).interfaces[0], None, get, None)


Gio.bus_own_name(Gio.BusType.SESSION, NAME, Gio.BusNameOwnerFlags.NONE, acquired, None, lambda *_: sys.exit("No name"))
GLib.MainLoop().run()
