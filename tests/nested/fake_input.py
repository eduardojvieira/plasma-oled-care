# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later

"""Moves the pointer and presses the keys of the nested KWin through org_kde_kwin_fake_input, and never of the live session."""
import time

from wayland_client import WaylandClient, fixed, string, uint

VERSION = 4  # The last one that adds something used here.
AUTHENTICATE, BUTTON, POINTER_MOTION_ABSOLUTE, KEYBOARD_KEY = 0, 2, 9, 10
BTN_LEFT = 0x110
KEY_ESC, KEY_TAB, KEY_ENTER, KEY_LEFTCTRL, KEY_A, KEY_LEFTSHIFT, KEY_SPACE = 1, 15, 28, 29, 30, 42, 57
KEY_P, KEY_UP, KEY_LEFT, KEY_RIGHT, KEY_DOWN, KEY_LEFTMETA = 25, 103, 105, 106, 108, 125


class FakeInput(WaylandClient):
    def __init__(self):
        super().__init__()
        self._device = self.bind("org_kde_kwin_fake_input", VERSION)
        self.send(self._device, AUTHENTICATE, string("oledcare tests") + string("nested KWin only"))
        self.roundtrip()

    def move(self, x, y):
        """Moves the pointer to logical workspace coordinates, and returns once KWin has processed it."""
        self.send(self._device, POINTER_MOTION_ABSOLUTE, fixed(x) + fixed(y))
        self.roundtrip()

    def shake(self, seconds):
        """Moves the pointer without pause, but one movement at a time: KWin would treat several together as one."""
        deadline = time.monotonic() + seconds
        x = 1000
        while time.monotonic() < deadline:
            x = 1000 + (x + 1) % 50
            self.move(x, 300)

    def click(self, button=BTN_LEFT):
        self._press(BUTTON, button)

    def key(self, key=KEY_A):
        self._press(KEYBOARD_KEY, key)

    def keys(self, *keys):
        """Presses the keys in that order, as in Shift+Tab, and lets them go in reverse."""
        for key in keys:
            self.send(self._device, KEYBOARD_KEY, uint(key, 1))
        for key in reversed(keys):
            self.send(self._device, KEYBOARD_KEY, uint(key, 0))
        self.roundtrip()

    def _press(self, opcode, code):
        for pressed in (1, 0):
            self.send(self._device, opcode, uint(code, pressed))
        self.roundtrip()
