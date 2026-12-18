# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later

"""The accessibility tree of the programs in this box, through AT-SPI, and never that of the live session.

libatspi takes its bus from AT_SPI_BUS_ADDRESS, else from the X11 root window of DISPLAY, else from org.a11y.Bus on the
session bus. The first two may belong to the user's session, where acting would drive their real programs. So this
module asks the session bus of the box, checks that the bus it gets lives in the box, and pins that address in
AT_SPI_BUS_ADDRESS before libatspi starts. It refuses to run otherwise.
"""
import os
import re
import sys
import time
import urllib.parse

import harness

# Qt programs publish their tree only when a screen reader asks, or with this.
ENVIRONMENT = {"QT_LINUX_ACCESSIBILITY_ALWAYS_ON": "1"}


def _pin_bus():
    box = os.path.realpath(harness.sandbox())
    if os.environ.get("DISPLAY"):
        sys.exit("Refusing to run with DISPLAY set: libatspi could take the accessibility bus of that X server.")
    try:
        address = harness.call("org.a11y.Bus", "/org/a11y/bus", "org.a11y.Bus", "GetAddress")[0]
    except harness.GLib.Error as error:
        harness.skip(f"there is no accessibility bus: install at-spi2-core ({error.message})")
    path = re.match(r"unix:path=([^,;]+)", address)
    if not path or not os.path.realpath(urllib.parse.unquote(path.group(1))).startswith(box + os.sep):
        sys.exit(f"Refusing to run: the accessibility bus {address} is not a socket of this box.")
    if os.environ.get("AT_SPI_BUS_ADDRESS", address) != address:
        sys.exit("Refusing to run: AT_SPI_BUS_ADDRESS names another accessibility bus.")
    os.environ["AT_SPI_BUS_ADDRESS"] = address
    return address


ADDRESS = _pin_bus()

import gi  # noqa: E402  After the address is pinned: libatspi reads it once.

try:
    gi.require_version("Atspi", "2.0")
    from gi.repository import Atspi  # noqa: E402
except (ImportError, ValueError) as error:
    harness.skip(f"the Atspi typelib of at-spi2-core is not installed ({error})")

Atspi.init()
Role, State = Atspi.Role, Atspi.StateType
CONTROLS = {Role.PUSH_BUTTON, Role.TOGGLE_BUTTON, Role.CHECK_BOX, Role.RADIO_BUTTON, Role.COMBO_BOX, Role.SLIDER,
            Role.SPIN_BUTTON, Role.LINK, Role.ENTRY, Role.TEXT}


class Registry(harness.Client):
    """at-spi2-registryd, which the accessibility bus would start through systemd. There is none in the box."""

    def __init__(self):
        found = [path for path in ("/usr/lib/at-spi2-registryd", "/usr/libexec/at-spi2-registryd",
                                   "/usr/lib/at-spi2-core/at-spi2-registryd") if os.access(path, os.X_OK)]
        if not found:
            harness.skip("at-spi2-registryd is not installed")
        super().__init__("at-spi2-registryd", found[0])
        time.sleep(1)


def application(name, timeout=20):
    """The accessible root of the program with that name, such as kcmshell6, once it has published its tree."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        desktop = Atspi.get_desktop(0)
        for index in range(desktop.get_child_count()):
            child = desktop.get_child_at_index(index)
            if child is not None and child.get_name() == name and child.get_child_count() > 0:
                return child
        time.sleep(0.2)
    sys.exit(f"{name} did not appear on the accessibility bus")


def walk(node):
    yield node
    for index in range(node.get_child_count()):
        child = node.get_child_at_index(index)
        if child is not None:
            yield from walk(child)


def has(node, state):
    return node.get_state_set().contains(state)


def controls(root):
    """What can be operated: visible and enabled controls."""
    return [node for node in walk(root)
            if node.get_role() in CONTROLS and has(node, State.VISIBLE) and has(node, State.ENABLED)]


def focused(root):
    """The control with the focus: the window and the views that hold it have it too, and come before it."""
    return next(reversed([node for node in walk(root) if has(node, State.FOCUSED)]), None)


def describe(node):
    return f"{node.get_role_name()} “{node.get_name()}”" if node is not None else "nothing"


def find(root, name, role=None):
    return next((node for node in controls(root) if node.get_name() == name and role in (None, node.get_role())), None)


def press(keyboard, *keys):
    """Presses the keys together on that FakeInput, as in Shift+Tab."""
    keyboard.keys(*keys)
    time.sleep(0.15)  # The focus reaches the accessibility bus a moment later.


def tab_to(app, keyboard, name, limit=80):
    """Moves the focus with Tab to the control with that name. Whether it got there."""
    from fake_input import KEY_TAB
    for _ in range(limit):
        node = focused(app)
        if node is not None and node.get_name() == name:
            return True
        press(keyboard, KEY_TAB)
    return False
