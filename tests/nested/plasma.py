# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later

"""The real plasmashell and its panel, inside the nested KWin. Needs PLASMA=1 in run-nested.sh."""
import os
import struct
import subprocess
import time
import zlib

import harness
from screenshot import Shot

WIDTH, HEIGHT = int(os.environ.get("WIDTH", 1280)), int(os.environ.get("HEIGHT", 800))  # Logical.
BLANK = 760          # A column where the default panel has nothing but its background.
AWAY = (BLANK, 300)  # Far from the panel.
EDGE = HEIGHT - 1


def device(logical):
    return round(logical * harness.scale())


def run_script_on(title, code):
    """Runs KWin script code on the window w with that title."""
    harness.run_script(f"for (const w of workspace.windowList()) if (w.caption === '{title}') {{ {code} }}")


def slow_animations(factor):
    """Plasma's animation speed. KWin slides panels in and out in 200 ms, too fast to look at."""
    subprocess.run(["kwriteconfig6", "--notify", "--file", "kdeglobals", "--group", "KDE",
                    "--key", "AnimationDurationFactor", str(factor)], check=True)


class Plasma(harness.Client):
    """plasmashell with its default layout: a floating panel at the bottom. Opaque, so that its colors are known."""

    def __init__(self, color="#000000", **panel):
        if not os.environ.get("PLASMA"):
            raise SystemExit("run-nested.sh needs PLASMA=1 to run plasmashell.")
        super().__init__("plasmashell", "plasmashell", "--no-respawn")
        try:
            self.wait_until(lambda: self._panels() == 1, "plasmashell to create its panel", timeout=60)
            self.panel(**{"opacity": "opaque", **panel})
            self.wallpaper("org.kde.color", Color=color)
            self.wait_until(self._settled, "the panel to appear", timeout=60)
        except BaseException:
            self.__exit__()
            raise

    def _panels(self):
        try:
            return int(self.script("print(panels().length)"))
        except harness.GLib.Error:  # Not on the bus yet.
            return 0

    def _settled(self):
        """The panel is there, and its applets have stopped loading."""
        before = band(Shot())
        time.sleep(1)
        return column(Shot())[-device(20)] > 100 and band(Shot()) == before

    def script(self, source):
        return harness.call("org.kde.plasmashell", "/PlasmaShell", "org.kde.PlasmaShell", "evaluateScript", "s", source)[0]

    def panel(self, **props):
        """hiding: none, autohide, dodgewindows or windowsgobelow; opacity: adaptive, opaque or translucent; floating."""
        self.script("".join(f"panels()[0].{key} = {str(value).lower() if isinstance(value, bool) else repr(value)};"
                            for key, value in props.items()))

    def wallpaper(self, plugin, **keys):
        writes = "".join(f"desktop.writeConfig({key!r}, {value!r});" for key, value in keys.items())
        self.script(f"const desktop = desktops()[0]; desktop.wallpaperPlugin = {plugin!r};"
                    f"desktop.currentConfigGroup = ['Wallpaper', {plugin!r}, 'General']; {writes}")

    def stripes(self, period):
        """Vertical black and white stripes, period device pixels apart, behind everything."""
        width, height = device(WIDTH), device(HEIGHT)
        row = b"\0" + b"".join((b"\xff" if x % period < period // 2 else b"\0") for x in range(width))
        path = os.path.join(harness.sandbox(), "stripes.png")
        with open(path, "wb") as file:
            file.write(b"\x89PNG\r\n\x1a\n")
            for kind, data in ((b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0)),
                               (b"IDAT", zlib.compress(row * height)), (b"IEND", b"")):
                file.write(struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data)))
        self.wallpaper("org.kde.image", Image="file://" + path, FillMode=0)


def column(shot):
    """The red values of the strip of screen with the panel, from top to bottom, where the panel is blank."""
    return [shot.rgb(device(BLANK), y)[0] for y in range(device(HEIGHT - 70), shot.height)]


def band(shot, right=BLANK):
    """The rows of pixels of that strip, from the left end to right. The clock and the tray are further on."""
    return [shot.row(y, 0, device(right)) for y in range(device(HEIGHT - 90), shot.height)]


def displaced(before, after, x, y, levels=0, share=0.0, rows=None):
    """How many rows of after are not those of before moved x and y pixels: 0 means the same picture, as sharp.

    A row counts when more than that share of its pixels differs by more than those levels. rows limits it to some of before.
    """
    left, right = (0, -x * 4 or None) if x >= 0 else (-x * 4, None)
    moved = slice(x * 4, None) if x >= 0 else slice(None, x * 4)
    wrong = 0
    for row in range(y, len(after)):
        old, new = before[row - y][left:right], after[row][moved]
        if (rows is None or row - y in rows) and old != new:
            # One channel is enough: what is compared here is gray, or is expected to be identical.
            wrong += sum(abs(a - b) > levels for a, b in zip(old[::4], new[::4])) > share * len(old) / 4 or levels == 0
    return wrong


def push_edge(pointer):
    """Pushes the pointer against the bottom edge, as one does to bring a hidden panel back."""
    for step in range(8):  # KWin wants the pointer to insist for 75 ms, and pushes it back meanwhile.
        pointer.move(BLANK + step % 2, EDGE)
        time.sleep(0.03)
