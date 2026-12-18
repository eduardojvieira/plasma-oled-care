# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later

"""Pixel access to a KWin output through org.kde.KWin.ScreenShot2 (stdlib + PyGObject only)."""
import os
import struct
import threading
import zlib

import gi

gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib

BGR_FORMATS = {4, 5, 6}     # QImage RGB32, ARGB32, ARGB32_Premultiplied on little endian
RGB_FORMATS = {16, 17, 18}  # QImage RGBX8888, RGBA8888, RGBA8888_Premultiplied


class Shot:
    def __init__(self, output="Virtual-0", window=False):
        """The output, or with window=True the active window with its decoration."""
        bus = Gio.bus_get_sync(Gio.BusType.SESSION)
        r, w = os.pipe()
        fds = Gio.UnixFDList.new()
        idx = fds.append(w)
        chunks = []

        def drain():
            while chunk := os.read(r, 1 << 20):
                chunks.append(chunk)

        reader = threading.Thread(target=drain)
        reader.start()
        options = {"native-resolution": GLib.Variant("b", True)}
        if window:
            options["include-decoration"] = GLib.Variant("b", True)
            method, args = "CaptureActiveWindow", GLib.Variant("(a{sv}h)", (options, idx))
        else:
            method, args = "CaptureScreen", GLib.Variant("(sa{sv}h)", (output, options, idx))
        ret, _ = bus.call_with_unix_fd_list_sync(
            "org.kde.KWin", "/org/kde/KWin/ScreenShot2", "org.kde.KWin.ScreenShot2",
            method, args, None, 0, 5000, fds, None)
        del fds
        os.close(w)
        reader.join(5)
        os.close(r)
        meta = ret.unpack()[0]
        self.width, self.height = meta["width"], meta["height"]
        self._stride, self._data = meta["stride"], b"".join(chunks)
        if meta["format"] not in BGR_FORMATS | RGB_FORMATS:
            raise ValueError(f"unhandled QImage format {meta['format']}")
        self._bgr = meta["format"] in BGR_FORMATS

    def save(self, path):
        """Writes it as an RGB PNG."""
        rows = []
        for y in range(self.height):
            line = self._data[y * self._stride:y * self._stride + self.width * 4]
            rgb = bytearray(self.width * 3)
            order = (2, 1, 0) if self._bgr else (0, 1, 2)
            for channel, source in enumerate(order):
                rgb[channel::3] = line[source::4]
            rows.append(b"\0" + bytes(rgb))
        with open(path, "wb") as file:
            file.write(b"\x89PNG\r\n\x1a\n")
            for kind, data in ((b"IHDR", struct.pack(">IIBBBBB", self.width, self.height, 8, 2, 0, 0, 0)),
                               (b"IDAT", zlib.compress(b"".join(rows), 9)), (b"IEND", b"")):
                file.write(struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data)))

    def row(self, y, left, right):
        """The raw pixels from left to right, 4 bytes each, to compare whole areas at once."""
        return self._data[y * self._stride + left * 4:y * self._stride + right * 4]

    def rgb(self, x, y):
        o = y * self._stride + x * 4
        px = self._data[o:o + 3]
        return tuple(reversed(px)) if self._bgr else tuple(px)


def cross(shot, x, y):
    """The white panel under (x, y), from the row and the column through that point.

    Returns its first and last pixel and the position of its black line on each axis, plus the pixels that are
    neither black nor white. There are none when the panel sits exactly on the device pixel grid.
    """
    row = [shot.rgb(i, y)[0] for i in range(shot.width)]
    column = [shot.rgb(x, i)[0] for i in range(shot.height)]
    ends, lines, blurred = [], [], []
    for line in (row, column):
        white = [i for i, value in enumerate(line) if value == 255]
        first, last = (white[0], white[-1]) if white else (None, None)
        ends += [first, last]
        dark = [i for i in range(first, last) if line[i] == 0] if white else []
        lines.append(dark[0] if len(dark) == 1 else tuple(dark))
        blurred += [(i, value) for i, value in enumerate(line) if 0 < value < 255]
    return {"left": ends[0], "right": ends[1], "top": ends[2], "bottom": ends[3],
            "line_x": lines[0], "line_y": lines[1], "blurred": blurred}
