#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later

"""The module, its audit page and the applet speak Spanish when the session does, against a fake daemon.

The English tests cannot tell a wrong translation domain: i18nd() falls back to the source string. OLEDCARE_CATALOG is
the compiled Spanish catalog, installed here where KLocalizedString finds it. Without a Spanish locale on the machine
(locale -a) the test is skipped: Qt would then leave our strings in English, while KDE's are translated.
"""
import os
import shutil
import subprocess
import sys
import time

import harness
import ui
from harness import check

harness.sandbox()
harness.require_tools("kcmshell6", "plasmawindowed")
locales = [name for name in subprocess.run(["locale", "-a"], text=True, stdout=subprocess.PIPE).stdout.split()
           if name.startswith("es_") and name.lower().endswith((".utf8", ".utf-8"))]
if not locales:
    print("SKIP: no Spanish UTF-8 locale on this machine (locale -a)", flush=True)
    sys.exit(77)
catalog = os.environ.get("OLEDCARE_CATALOG")
if not catalog or not os.path.isfile(catalog):
    sys.exit("OLEDCARE_CATALOG must be the compiled Spanish catalog")
messages = os.path.join(os.environ["XDG_DATA_HOME"], "locale", "es", "LC_MESSAGES")
os.makedirs(messages, exist_ok=True)
shutil.copy(catalog, messages)
SPANISH = {"LANGUAGE": "es", "LANG": locales[0], "LC_ALL": locales[0]}

import accessibility as a11y  # noqa: E402  Only now: it pins the accessibility bus.
from fake_input import KEY_ESC, KEY_SPACE, FakeInput  # noqa: E402

keyboard = FakeInput()
LAPTOP = {"uuid": "samsung", "connector": "eDP-1", "label": "Samsung ATNA60YV02-0", "type": "oled", "source": "database",
          "confirmed": False, "autoType": "oled", "autoSource": "database"}
AUDIT = [{"id": "screen-off/AC", "check": "screen-off", "target": "AC", "ok": False, "current": 0, "proposed": 300}]
STATE = {"Outputs": [LAPTOP], "EffectState": "loaded", "Enabled": True, "PausedUntil": -1, "Audit": AUDIT}


def shown(app, text):
    return any(text in (node.get_name() or "") for node in a11y.walk(app))


with a11y.Registry(), ui.FakeDaemon(**STATE):
    with harness.Client("kcmshell6", "kcmshell6", ui.kcm_path(), **ui.DESKTOP, **a11y.ENVIRONMENT, **SPANISH) as kcm:
        kcm.wait_until(ui.window_exists, "the module's window")
        app = a11y.application("kcmshell6")
        check("the module is in Spanish", lambda: shown(app, "Proteger las pantallas OLED"), True)
        check("and so are the messages it shares with the applet",
              lambda: shown(app, "La protección está en pausa hasta que la reanudes."), True)
        reached = a11y.tab_to(app, keyboard, "Revisar la configuración del sistema…")
        check("the audit is reached with Tab", lambda: reached, True, timeout=0, hold=0)
        if reached:  # Else Space would press another control, and change what the applet shows.
            a11y.press(keyboard, KEY_SPACE)
            check("and is in Spanish too", lambda: shown(app, "Nada cambia hasta que pulses su botón"), True)
            check("with its values", lambda: shown(app, "Apagar la pantalla, con corriente") and shown(app, "nunca"), True)
        for _ in range(3):  # Back to the main page, then closed.
            if kcm.process.poll() is None:
                a11y.press(keyboard, KEY_ESC)
                time.sleep(0.5)
        kcm.wait_until(lambda: kcm.process.poll() is not None, "Escape to close the module")

    ui.install_applet()
    with harness.Client("plasmawindowed", "plasmawindowed", ui.APPLET_ID, **ui.DESKTOP, **a11y.ENVIRONMENT,
                        **SPANISH) as applet:
        applet.wait_until(ui.window_exists, "the applet's window")
        app = a11y.application("plasmawindowed")
        check("the applet is in Spanish", lambda: shown(app, "Protección en pausa"), True)
harness.finish()
