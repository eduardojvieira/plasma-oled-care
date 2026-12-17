#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later
#
# Runs a command inside an isolated virtual KWin. Never touches the live session.
#   SCALE=1.5 OUTPUTS=2 EFFECT=dir PLUGINS=dir ./run-nested.sh <command> [args...]
# EFFECT:  KWin/Effect package to install and load (its metadata Id must be "oledcare-spike").
# PLUGINS: extra QT_PLUGIN_PATH, for C++ effects in kwin/effects/plugins/.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
if [[ "${1:-}" != "--inside" ]]; then
    box="$(mktemp -d)"; trap 'rm -rf "$box"' EXIT
    mkdir -p "$box"/{rt,cfg,cache,data/kwin/effects}; chmod 700 "$box/rt"
    [[ -n "${EFFECT:-}" ]] && cp -r "$EFFECT" "$box/data/kwin/effects/oledcare-spike"
    # The environment must be isolated BEFORE dbus-run-session, or activated services join the real session.
    env -u WAYLAND_DISPLAY -u DISPLAY -u DBUS_SESSION_BUS_ADDRESS \
        XDG_RUNTIME_DIR="$box/rt" XDG_CONFIG_HOME="$box/cfg" XDG_CACHE_HOME="$box/cache" XDG_DATA_HOME="$box/data" \
        QT_PLUGIN_PATH="${PLUGINS:-}" QT_NO_XDG_DESKTOP_PORTAL=1 QT_FORCE_STDERR_LOGGING=1 \
        KWIN_SCREENSHOT_NO_PERMISSION_CHECKS=1 KWIN_LOG="${KWIN_LOG:-$box/kwin.log}" \
        dbus-run-session -- "$here/run-nested.sh" --inside "$@"
    exit
fi
shift
kwin_wayland --virtual --width "${WIDTH:-1280}" --height "${HEIGHT:-800}" --scale "${SCALE:-1}" \
    --output-count "${OUTPUTS:-1}" --no-lockscreen --no-global-shortcuts --no-kactivities \
    --socket nested >"$KWIN_LOG" 2>&1 &
kwin=$!; trap 'kill $kwin 2>/dev/null || true; wait $kwin 2>/dev/null || true' EXIT
for _ in $(seq 50); do qdbus6 org.kde.KWin /Effects loadedEffects >/dev/null 2>&1 && break; sleep 0.1; done
export WAYLAND_DISPLAY=nested QT_QPA_PLATFORM=wayland
"$@"
