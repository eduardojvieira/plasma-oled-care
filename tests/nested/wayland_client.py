# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later

"""A small Wayland client for the nested KWin, and never for the live session.

Speaks the wire protocol directly: the bench then needs neither a compiler nor the XML of the protocols.
"""
import mmap
import os
import socket
import struct
import time

import harness

DISPLAY, REGISTRY, FIRST_FREE = 1, 2, 3


def uint(*values):
    return struct.pack(f"={len(values)}I", *values)


def string(text):
    data = text.encode() + b"\0"
    return uint(len(data)) + data + b"\0" * (-len(data) % 4)


def fixed(value):
    return struct.pack("=i", round(value * 256))


class WaylandClient:
    """The connection. It only attends KWin during roundtrip()."""

    def __init__(self):
        box = harness.sandbox()
        path = os.path.realpath(os.path.join(os.environ["XDG_RUNTIME_DIR"], os.environ["WAYLAND_DISPLAY"]))
        if not path.startswith(os.path.realpath(box) + "/"):
            raise SystemExit(f"Refusing to connect to {path}: it is not the sandbox's compositor.")
        self._socket = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self._socket.settimeout(5)
        self._socket.connect(path)
        self._next = FIRST_FREE
        self._buffer = b""
        self._globals = {}
        self._names = {}  # Every global of each interface, in the order KWin announced them.
        self.send(DISPLAY, 1, uint(REGISTRY))
        self.roundtrip()

    def close(self):
        self._socket.close()

    def bind(self, interface, version, name=None):
        """Returns the object, or skips the test if KWin does not have that interface. name chooses among several globals."""
        if interface not in self._globals:
            harness.skip(f"KWin does not offer {interface}")
        last, offered = self._globals[interface]
        name = last if name is None else name
        new = self.new_id()
        self.send(REGISTRY, 0, uint(name) + string(interface) + uint(min(offered, version), new))
        return new

    def new_id(self):
        self._next += 1
        return self._next - 1

    def send(self, target, opcode, payload=b"", fds=()):
        socket.send_fds(self._socket, [uint(target, (8 + len(payload)) << 16 | opcode) + payload], fds)

    def roundtrip(self):
        """Returns once KWin has processed everything, with the events that came meanwhile: (object, opcode, payload)."""
        callback = self.new_id()
        self.send(DISPLAY, 0, uint(callback))
        events = []
        while True:
            target, opcode, payload = self._receive()
            if target == callback:
                return events
            if target == DISPLAY and opcode == 0:
                raise RuntimeError(f"Wayland protocol error: {payload[12:].rstrip(bytes(1)).decode(errors='replace')}")
            if target == REGISTRY and opcode == 0:
                name, length = struct.unpack_from("=II", payload)
                interface = payload[8:8 + length - 1].decode()
                version = struct.unpack_from("=I", payload, 8 + length + -length % 4)[0]
                self._globals[interface] = (name, version)
                self._names.setdefault(interface, []).append(name)
            events.append((target, opcode, payload))

    def _wait_for(self, target, opcode):
        """The payload of the first event of that kind."""
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            for event in self.roundtrip():
                if event[:2] == (target, opcode):
                    return event[2]
            time.sleep(0.02)
        raise RuntimeError(f"KWin did not send event {opcode} of object {target}")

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


class Inhibitor(WaylandClient):
    """A small window that keeps the screen on, like a video player. KWin ignores the inhibitors of a hidden window."""

    SIZE = 64

    def __init__(self):
        super().__init__()
        compositor = self.bind("wl_compositor", 1)
        shm = self.bind("wl_shm", 1)
        shell = self.bind("xdg_wm_base", 1)
        manager = self.bind("zwp_idle_inhibit_manager_v1", 1)
        self._surface, xdg_surface, toplevel = self.new_id(), self.new_id(), self.new_id()
        self.send(compositor, 0, uint(self._surface))
        self.send(shell, 2, uint(xdg_surface, self._surface))
        self.send(xdg_surface, 1, uint(toplevel))
        self.send(toplevel, 2, string("inhibitor"))
        self.send(self._surface, 6)  # Without a buffer, to ask for the first configure event.
        self.send(xdg_surface, 4, self._wait_for(xdg_surface, 0))

        stride = self.SIZE * 4
        memory = os.memfd_create("inhibitor")
        os.ftruncate(memory, stride * self.SIZE)
        with mmap.mmap(memory, 0) as pixels:
            pixels.write(b"\xff" * len(pixels))
        pool, buffer = self.new_id(), self.new_id()
        self.send(shm, 0, uint(pool, stride * self.SIZE), [memory])
        os.close(memory)
        self.send(pool, 0, uint(buffer, 0, self.SIZE, self.SIZE, stride, 1))  # XRGB8888
        self.send(self._surface, 1, uint(buffer, 0, 0))
        self.send(self._surface, 2, uint(0, 0, self.SIZE, self.SIZE))
        self.send(self._surface, 6)
        self.roundtrip()
        self._inhibitor = self.new_id()
        self.send(manager, 1, uint(self._inhibitor, self._surface))
        self.roundtrip()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()


class Dpms(WaylandClient):
    """What KWin says of the power of each output, through org_kde_kwin_dpms: 0 on, 3 off."""

    def __init__(self):
        super().__init__()
        manager = self.bind("org_kde_kwin_dpms_manager", 1)
        self._connector, self._output, self._modes = {}, {}, {}
        for name in self._names["wl_output"]:
            output, dpms = self.bind("wl_output", 4, name), self.new_id()
            self.send(manager, 0, uint(dpms, output))
            self._output[dpms] = output
        self.modes()

    def modes(self):
        """By connector."""
        for target, opcode, payload in self.roundtrip():
            if target in self._output and opcode == 1:
                self._modes[self._output[target]] = struct.unpack("=I", payload)[0]
            elif target in self._output.values() and opcode == 4:  # wl_output.name
                self._connector[target] = payload[4:4 + struct.unpack_from("=I", payload)[0] - 1].decode()
        return {self._connector[output]: mode for output, mode in self._modes.items()}

    def mode(self):
        """Of the only output."""
        return next(iter(self.modes().values()), None)

    def turn_off(self, connector):
        dpms = next(dpms for dpms, output in self._output.items() if self._connector[output] == connector)
        self.send(dpms, 0, uint(3))
        self.roundtrip()
