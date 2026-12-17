# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later

"""Helpers for test scripts that run inside run-nested.sh."""
import os
import re
import shutil
import subprocess
import sys
import time

SKIP = 77  # ctest SKIP_RETURN_CODE


def skip(reason):
    print(f"SKIP: {reason}", file=sys.stderr, flush=True)
    sys.exit(SKIP)


try:
    import gi

    gi.require_version("Gio", "2.0")
    from gi.repository import Gio, GLib
except (ImportError, ValueError) as error:
    skip(f"PyGObject with Gio 2.0 is not installed ({error})")


def sandbox():
    """Returns the sandbox directory. Refuses to run anywhere else, where configure() would change the live KWin."""
    box = os.environ.get("OLEDCARE_NESTED_BOX", "")
    if not box or not os.environ.get("XDG_CONFIG_HOME", "").startswith(box + "/"):
        sys.exit("Refusing to run outside run-nested.sh: it would change the live session's KWin.")
    return box


def require_tools(*tools):
    for tool in tools:
        if not shutil.which(tool):
            skip(f"{tool} is not installed")


def call(destination, path, interface, method, signature="", *args):
    """Calls a method on the sandbox session bus and returns the unpacked reply tuple."""
    params = GLib.Variant(f"({signature})", args) if signature else None
    reply = Gio.bus_get_sync(Gio.BusType.SESSION).call_sync(
        destination, path, interface, method, params, None, Gio.DBusCallFlags.NONE, 5000, None)
    return reply.unpack() if reply else ()


def kwin(path, interface, method, signature="", *args):
    return call("org.kde.KWin", path, interface, method, signature, *args)


def require_opengl():
    """Skips unless KWin composites with OpenGL, and says which renderer: llvmpipe means no GPU was used."""
    kind = kwin("/Compositor", "org.freedesktop.DBus.Properties", "Get", "ss",
                "org.kde.kwin.Compositing", "compositingType")[0]
    if not kind.startswith("gl"):
        skip(f"KWin composites with {kind}, not OpenGL; pixel checks need OpenGL")
    info = kwin("/KWin", "org.kde.KWin", "supportInformation")[0]
    renderer = re.search(r"^OpenGL renderer string: (.*)$", info, re.MULTILINE)
    print(f"info: KWin composites with OpenGL on {renderer[1] if renderer else 'an unknown renderer'}", flush=True)


def effect_id():
    effect = os.environ.get("OLEDCARE_EFFECT_ID")
    if not effect:
        sys.exit("No effect loaded: run-nested.sh needs EFFECT=<package dir>.")
    return effect


def configure(effect, **keys):
    """Writes keys to the sandbox kwinrc and makes the effect reread them, as the daemon will."""
    for key, value in keys.items():
        subprocess.run(["kwriteconfig6", "--file", "kwinrc", "--group", f"Effect-{effect}",
                        "--key", key, "--", str(value)], check=True)
    kwin("/Effects", "org.kde.kwin.Effects", "reconfigureEffect", "s", effect)


def settle(measure, want, timeout=5.0):
    """Returns measure() once it equals want and still does 0.3 s later, or its last value after timeout.

    Polling instead of a fixed sleep keeps the checks reliable when several nested sessions share the machine.
    """
    deadline = time.monotonic() + timeout
    while True:
        got = measure()
        if got == want:
            time.sleep(0.3)
            got = measure()
            if got == want:
                return got
        if time.monotonic() > deadline:
            return got
        time.sleep(0.1)


def qml_runtime():
    """The Qt 6 qml tool. CMake passes its path; standalone runs look in the usual places."""
    candidates = [os.environ.get("QML_RUNTIME"), "/usr/lib/qt6/bin/qml", "/usr/lib64/qt6/bin/qml", shutil.which("qml6")]
    for candidate in candidates:
        if candidate and os.access(candidate, os.X_OK):
            return candidate
    skip("the Qt 6 qml tool is not installed (set QML_RUNTIME if it is somewhere else)")


class Client:
    """A Wayland client of the nested KWin. Its output goes to a log in the sandbox."""

    def __init__(self, name, *args):
        self.name = name
        self.log = os.path.join(sandbox(), f"{name}.log")
        with open(self.log, "w") as log:
            self.process = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.process.terminate()
        try:
            self.process.wait(5)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait()

    def output(self):
        with open(self.log, errors="replace") as log:
            return log.read()

    def wait_until(self, condition, what, timeout=20):
        deadline = time.monotonic() + timeout
        while not condition():
            if self.process.poll() is not None:
                output = self.output()
                missing = re.search(r'module "([^"]+)" is not installed', output)
                if missing:
                    skip(f"the QML module {missing[1]} is not installed")
                sys.exit(f"{self.name} exited with {self.process.returncode} before {what}:\n{output}")
            if time.monotonic() > deadline:
                sys.exit(f"Timed out after {timeout} s waiting for {what}. {self.name} output:\n{self.output()}")
            time.sleep(0.1)
