#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later

"""RF6, panel-autohide, with a real plasmashell: the daemon reads how the panel of an OLED output hides and changes it
through evaluateScript, only with ApplyFix, and UndoFix puts back exactly what there was, also "windowsgobelow", which the
scripting of Plasma 6.8 reports as "none".

The control is what the test reads from plasmashell itself, and the same display taken for an LCD, which has no entry.
"""
import os

import harness
from daemon import Daemon, audit, connect_monitor, ctl, get, method
from harness import GLib, check
from plasma import Plasma

harness.sandbox()
harness.require_tools("kwriteconfig6")
connect_monitor("Virtual-0", "oled-declared-atna60hu02")
PLASMASHELLRC = os.path.join(os.environ["XDG_CONFIG_HOME"], "plasmashellrc")


def refused(name, signature, *args):
    try:
        method(name, signature, *args)
    except GLib.Error as error:
        return error.message
    return None


def plasmashellrc():
    try:
        with open(PLASMASHELLRC) as file:
            return file.read()
    except FileNotFoundError:
        return ""


with Plasma() as plasma, Daemon():
    panel = int(plasma.script("print(panels()[0].id)"))
    ID = f"panel-autohide/{panel}"

    def getter():
        return plasma.script(f"print(panelById({panel}).hiding)")

    def hiding():
        """What plasmashell keeps, which also tells windowsgobelow apart."""
        mode = plasma.script(f"print(ConfigFile(ConfigFile('plasmashellrc', 'PlasmaViews'), 'Panel {panel}')"
                             ".readEntry('panelVisibility'))")
        return {"": "none", "0": "none", "1": "autohide", "2": "dodgewindows", "3": "windowsgobelow"}.get(mode, mode)

    def entry(*keys):
        found = audit().get(ID, {})
        return {key: found.get(key) for key in keys}

    check("control: the panel is always visible", lambda: (getter(), hiding()), ("none", "none"))
    check("one entry for the panel on the OLED display", lambda: entry("check", "target", "ok", "current", "undoable"),
          {"check": "panel-autohide", "target": "Virtual-0", "ok": False, "current": "none", "undoable": False})
    before = (hiding(), plasmashellrc())
    audit()
    code, output = ctl("audit")
    check("oledcarectl audit lists it", lambda: (code, ID in output), (0, True), timeout=0)
    check("Audit() changes nothing in plasmashell", lambda: (hiding(), plasmashellrc()), before)

    check("a panel is not left always visible", lambda: refused("ApplyFix", "ss", ID, "none"), lambda got: got is not None,
          describe="an error")
    check("the fix needs a choice", lambda: refused("ApplyFix", "ss", ID, ""), lambda got: got is not None, describe="an error")
    # plasmashell only tells the mode it replaces while it changes it: without a place to keep it, the panel is put back.
    state = os.environ["XDG_STATE_HOME"]
    os.makedirs(state, exist_ok=True)
    os.chmod(state, 0o500)
    check("a fix that nothing could undo is refused", lambda: refused("ApplyFix", "ss", ID, "autohide"), lambda got: got is not None,
          describe="an error", timeout=0, hold=0)
    os.chmod(state, 0o700)
    check("and the panel stays always visible, with nothing to undo", lambda: (hiding(), entry("ok", "undoable")),
          ("none", {"ok": False, "undoable": False}))
    method("ApplyFix", "ss", ID, "autohide")
    check("the fix hides it automatically", hiding, "autohide")
    check("the entry shows the new mode and the one before", lambda: entry("ok", "current", "undoable", "previous"),
          {"ok": True, "current": "autohide", "undoable": True, "previous": "none"})
    method("UndoFix", "s", ID)
    check("undo makes it always visible again", hiding, "none")
    check("then there is nothing to undo", lambda: entry("ok", "undoable", "undoBlocked"),
          {"ok": False, "undoable": False, "undoBlocked": False})

    plasma.panel(hiding="windowsgobelow")
    check("control: windowsgobelow is kept", hiding, "windowsgobelow")
    print(f"info: the scripting of Plasma says that it is {getter()!r}", flush=True)
    check("windowsgobelow leaves it always visible too", lambda: entry("ok", "current"), {"ok": False, "current": "windowsgobelow"})
    code, _ = ctl("fix", ID, "dodgewindows")
    check("oledcarectl fix makes it dodge windows", lambda: (code, hiding()), (0, "dodgewindows"))
    check("and remembers windowsgobelow", lambda: entry("undoable", "previous"), {"undoable": True, "previous": "windowsgobelow"})

with Plasma() as plasma, Daemon():
    check("after a restart of both, it can still be undone", lambda: audit().get(ID, {}).get("undoable"), True, timeout=20)
    code, _ = ctl("undo", ID)
    check("oledcarectl undo puts back windowsgobelow, not none", lambda: (code, hiding()), (0, "windowsgobelow"))

    method("ApplyFix", "ss", ID, "autohide")
    plasma.panel(hiding="dodgewindows")
    check("changed by the user since, it cannot be undone", lambda: entry("current", "undoable", "undoBlocked"),
          {"current": "dodgewindows", "undoable": False, "undoBlocked": True})
    check("UndoFix refuses", lambda: refused("UndoFix", "s", ID), lambda got: got is not None, describe="an error")
    check("and leaves it", hiding, "dodgewindows")

    plasma.panel(hiding="none")
    uuid = get("Outputs")[0]["uuid"]
    method("SetOutputType", "ss", uuid, "lcd")
    check("control: on an LCD the panel has no entry", lambda: [id for id in audit() if id.startswith("panel-autohide/")], [])
    error = refused("ApplyFix", "ss", ID, "autohide")
    check("and no fix for it", lambda: error and error.split(": ", 1)[-1], "There is no such panel on an OLED display", hold=0)
    check("so it stays always visible", hiding, "none")
    method("SetOutputType", "ss", uuid, "auto")
    check("back to OLED, it has one again", lambda: entry("current"), {"current": "none"})
harness.finish()
