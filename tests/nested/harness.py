# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later

"""Helpers for test scripts that run inside run-nested.sh."""
import json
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


def session_bus():
    """One connection for the whole test: KWin undoes showDesktop, among others, when its caller goes away."""
    if session_bus.connection is None:
        session_bus.connection = Gio.bus_get_sync(Gio.BusType.SESSION)
    return session_bus.connection


session_bus.connection = None


def call(destination, path, interface, method, signature="", *args):
    """Calls a method on the sandbox session bus and returns the unpacked reply tuple."""
    params = GLib.Variant(f"({signature})", args) if signature else None
    reply = session_bus().call_sync(
        destination, path, interface, method, params, None, Gio.DBusCallFlags.NONE, 5000, None)
    return reply.unpack() if reply else ()


def scale():
    return float(os.environ.get("SCALE", 1))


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


def effects_property(name):
    return kwin("/Effects", "org.freedesktop.DBus.Properties", "Get", "ss", "org.kde.kwin.Effects", name)[0]


def is_active(effect):
    """Whether the effect has live animations, which is also what keeps KWin from using direct scanout."""
    return effect in effects_property("activeEffects")


def run_script(source):
    """Runs a KWin script, the only way to place, move or activate someone else's window on Wayland."""
    run_script.count += 1
    path = os.path.join(sandbox(), f"script-{run_script.count}.js")
    with open(path, "w") as file:
        file.write(source)
    number = kwin("/Scripting", "org.kde.kwin.Scripting", "loadScript", "ss", path, path)[0]
    kwin(f"/Scripting/Script{number}", "org.kde.kwin.Script", "run")
    kwin("/Scripting", "org.kde.kwin.Scripting", "unloadScript", "s", path)


run_script.count = 0


def gray(factor):
    """What white becomes when dimmed by factor in linear light, as the 8-bit value a screenshot shows."""
    return round(255 * factor ** (1 / 2.2))


def matches(got, want, tolerance=0):
    if callable(want):
        return want(got)
    if tolerance and isinstance(got, (int, float)):
        return abs(got - want) <= tolerance
    return got == want


def settle(measure, want, timeout=5.0, hold=0.3, tolerance=0):
    """Returns measure() once it matches want and still does hold seconds later, or its last value after timeout.

    Polling instead of a fixed sleep keeps the checks reliable when several nested sessions share the machine.
    """
    deadline = time.monotonic() + timeout
    while True:
        got = measure()
        if matches(got, want, tolerance):
            time.sleep(hold)
            got = measure()
            if matches(got, want, tolerance):
                return got
        if time.monotonic() > deadline:
            return got
        time.sleep(0.05)


failures = 0


def check(name, measure, want, tolerance=0, describe=None, **settle_options):
    """Reports whether measure() settles on want: a value, or a predicate explained by describe."""
    global failures
    got = settle(measure, want, tolerance=tolerance, **settle_options)
    ok = matches(got, want, tolerance)
    failures += not ok
    expected = describe or f"{want}{f' ±{tolerance}' if tolerance else ''}"
    print(f"{'ok  ' if ok else 'FAIL'} {name}: got {got}, want {expected}", flush=True)
    return got


def finish():
    # After an exception the effect goes on with the next event, so that the checks may not notice.
    with open(os.environ["KWIN_LOG"], errors="replace") as log:
        check("the scripts in KWin raise no errors", lambda: re.findall(r"^.*: [A-Z][A-Za-z]*Error: .*", log.read(), re.M)[:3], [],
              timeout=0, hold=0)
    print(f"{failures} check(s) failed" if failures else "all checks passed", flush=True)
    sys.exit(1 if failures else 0)


def qml_runtime():
    """The Qt 6 qml tool. CMake passes its path; standalone runs look in the usual places."""
    candidates = [os.environ.get("QML_RUNTIME"), "/usr/lib/qt6/bin/qml", "/usr/lib64/qt6/bin/qml", shutil.which("qml6")]
    for candidate in candidates:
        if candidate and os.access(candidate, os.X_OK):
            return candidate
    skip("the Qt 6 qml tool is not installed (set QML_RUNTIME if it is somewhere else)")


class Client:
    """A Wayland client of the nested KWin. Its output goes to a log in the sandbox."""

    def __init__(self, name, *args, **environment):
        self.name = name
        self.log = os.path.join(sandbox(), f"{name}.log")
        with open(self.log, "w") as log:
            self.process = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                                            env={**os.environ, **environment})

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


class RemoteClient(Client):
    """A QML client whose properties can change while it runs: see Remote.qml."""

    qml = None
    defaults = {}

    def __init__(self, name, **props):
        self.path = os.path.join(sandbox(), f"{name}.json")
        self.props = {**self.defaults, **props}
        self._write()
        here = os.path.dirname(os.path.abspath(__file__))
        super().__init__(name, qml_runtime(), os.path.join(here, self.qml), "--", self.path,
                         QML_XHR_ALLOW_FILE_READ="1")

    def update(self, **props):
        self.props.update(props)
        self._write()

    def _write(self):
        with open(self.path + ".new", "w") as file:
            json.dump(self.props, file)
        os.rename(self.path + ".new", self.path)  # Atomic, so that the client never reads half a file.


class Panel(RemoteClient):
    """A fake Plasma panel. length 0 covers the whole edge; margin makes it float."""

    qml = "panel.qml"
    defaults = {"edge": "bottom", "thickness": 40, "length": 0, "margin": 0, "output": 0, "shown": True, "color": "#ffffff",
                "scale": scale()}


class AppWindow(RemoteClient):
    """A white application window. Its name is also its title, so that scripts can find it."""

    qml = "window.qml"
    defaults = {"width": 300, "height": 200, "output": 0, "state": "normal", "dialog": False, "tooltip": False}

    def __init__(self, name, **props):
        super().__init__(name, title=name, **props)
