# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later

"""Pixel access to a KWin output through org.kde.KWin.ScreenShot2 (stdlib + PyGObject only)."""
import os
import threading

import gi

gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib

BGR_FORMATS = {4, 5, 6}     # QImage RGB32, ARGB32, ARGB32_Premultiplied on little endian
RGB_FORMATS = {16, 17, 18}  # QImage RGBX8888, RGBA8888, RGBA8888_Premultiplied


class Shot:
    def __init__(self, output="Virtual-0"):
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
        args = GLib.Variant("(sa{sv}h)", (output, {"native-resolution": GLib.Variant("b", True)}, idx))
        ret, _ = bus.call_with_unix_fd_list_sync(
            "org.kde.KWin", "/org/kde/KWin/ScreenShot2", "org.kde.KWin.ScreenShot2",
            "CaptureScreen", args, None, 0, 5000, fds, None)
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

    def rgb(self, x, y):
        o = y * self._stride + x * 4
        px = self._data[o:o + 3]
        return tuple(reversed(px)) if self._bgr else tuple(px)
