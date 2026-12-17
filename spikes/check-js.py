# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later

"""Run inside run-nested.sh: drives the JS effect from outside and checks the resulting pixels."""
import os
import subprocess
import sys
import time

from screenshot import Shot

HERE = os.path.dirname(os.path.abspath(__file__))
failures = 0


def configure(**keys):
    for key, value in keys.items():
        subprocess.run(["kwriteconfig6", "--file", "kwinrc", "--group", "Effect-oledcare-spike",
                        "--key", key, "--", str(value)], check=True)
    subprocess.run(["qdbus6", "org.kde.KWin", "/Effects", "reconfigureEffect", "oledcare-spike"],
                   check=True, stdout=subprocess.DEVNULL)
    time.sleep(0.8)


def check(name, got, want):
    global failures
    ok = got == want
    failures += not ok
    print(f"{'ok  ' if ok else 'FAIL'} {name}: got {got}, want {want}")


dock = subprocess.Popen(["/usr/lib/qt6/bin/qml", os.path.join(HERE, "dock.qml")], stderr=subprocess.DEVNULL)
try:
    time.sleep(2.5)
    for dim, want in ((1.0, 255), (0.5, 186), (0.2, 122)):
        configure(PanelDim=dim, ShiftX=0, ShiftY=0)
        s = Shot()
        check(f"dim {dim} is applied in linear light", s.rgb(s.width // 2, s.height - 20)[0], want)
    for dx in (0, 1, 2, -3):
        configure(PanelDim=1.0, ShiftX=dx, ShiftY=0)
        s = Shot()
        line = [(x, s.rgb(x, s.height - 20)[0]) for x in range(90, 110) if s.rgb(x, s.height - 20)[0] < 250]
        check(f"shift {dx} device px stays sharp", line, [(100 + dx, 0)])
finally:
    dock.terminate()
    dock.wait()
sys.exit(1 if failures else 0)
