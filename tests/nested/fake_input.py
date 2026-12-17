# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later

"""Moves the pointer of the nested KWin through org_kde_kwin_fake_input, and never that of the live session.

Speaks the Wayland wire protocol directly: the bench then needs neither a compiler nor the protocol's XML.
"""
import os
import socket
import struct

import harness

DISPLAY, REGISTRY, FIRST_FREE = 1, 2, 3
INTERFACE = "org_kde_kwin_fake_input"
VERSION = 4  # The last one that adds something used here.
AUTHENTICATE, POINTER_MOTION, BUTTON, POINTER_MOTION_ABSOLUTE = 0, 1, 2, 9
BTN_LEFT = 0x110


def _string(text):
    data = text.encode() + b"\0"
    return struct.pack("=I", len(data)) + data + b"\0" * (-len(data) % 4)


def _fixed(value):
    return struct.pack("=i", round(value * 256))


class FakeInput:
    def __init__(self):
        box = harness.sandbox()
        path = os.path.realpath(os.path.join(os.environ["XDG_RUNTIME_DIR"], os.environ["WAYLAND_DISPLAY"]))
        if not path.startswith(os.path.realpath(box) + "/"):
            raise SystemExit(f"Refusing to send input to {path}: it is not the sandbox's compositor.")
        self._socket = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self._socket.settimeout(5)
        self._socket.connect(path)
        self._next = FIRST_FREE
        self._buffer = b""
        self._globals = {}
        self._send(DISPLAY, 1, struct.pack("=I", REGISTRY))
        self._roundtrip()
        if INTERFACE not in self._globals:
            harness.skip(f"KWin does not offer {INTERFACE}")
        name, version = self._globals[INTERFACE]
        self._device = self._new_id()
        self._send(REGISTRY, 0, struct.pack("=I", name) + _string(INTERFACE)
                   + struct.pack("=II", min(version, VERSION), self._device))
        self._send(self._device, AUTHENTICATE, _string("oledcare tests") + _string("nested KWin only"))
        self._roundtrip()

    def move(self, x, y):
        """Moves the pointer to logical workspace coordinates, and returns once KWin has processed it."""
        self._send(self._device, POINTER_MOTION_ABSOLUTE, _fixed(x) + _fixed(y))
        self._roundtrip()

    def click(self, button=BTN_LEFT):
        for pressed in (1, 0):
            self._send(self._device, BUTTON, struct.pack("=II", button, pressed))
        self._roundtrip()

    def _new_id(self):
        self._next += 1
        return self._next - 1

    def _send(self, target, opcode, payload=b""):
        self._socket.sendall(struct.pack("=II", target, (8 + len(payload)) << 16 | opcode) + payload)

    def _roundtrip(self):
        callback = self._new_id()
        self._send(DISPLAY, 0, struct.pack("=I", callback))
        while True:
            target, opcode, payload = self._receive()
            if target == callback:
                return
            if target == DISPLAY and opcode == 0:
                raise RuntimeError(f"Wayland protocol error: {payload[12:].rstrip(bytes(1)).decode(errors='replace')}")
            if target == REGISTRY and opcode == 0:
                name, length = struct.unpack_from("=II", payload)
                interface = payload[8:8 + length - 1].decode()
                version = struct.unpack_from("=I", payload, 8 + length + -length % 4)[0]
                self._globals[interface] = (name, version)

    def _receive(self):
        while len(self._buffer) < 8 or len(self._buffer) < struct.unpack_from("=I", self._buffer, 4)[0] >> 16:
            data = self._socket.recv(65536)
            if not data:
                raise RuntimeError("KWin closed the connection")
            self._buffer += data
        target, word = struct.unpack_from("=II", self._buffer)
        payload = self._buffer[8:word >> 16]
        self._buffer = self._buffer[word >> 16:]
        return target, word & 0xffff, payload
