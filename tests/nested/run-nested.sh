#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later
#
# Runs a command inside an isolated virtual KWin. Never touches the live session.
#   SCALE=1.5 OUTPUTS=2 EFFECT=dir PLUGINS=dir ./run-nested.sh <command> [args...]
#
# EFFECT     KWin/Effect package to install and load.
# EFFECT_ID  Its plugin id. Defaults to KPlugin.Id in $EFFECT/metadata.json.
# PLUGINS    Extra QT_PLUGIN_PATH, for C++ effects in kwin/effects/plugins/.
# SCALE, WIDTH, HEIGHT, OUTPUTS  The virtual outputs (1, 1280, 800, 1). The size is logical, before scaling.
# PLASMA     1 to let a test run the real plasmashell: see plasma.py. KWin gets its screen edges and activities, as
#            in a Plasma session, and bwrap hides the system bus and the network from everything in the sandbox.
# NO_GPU     1 to hide the GPU, as in a machine without one. KWin then refuses to load the effect, so nothing waits for it.
# KWIN_LOG   KWin's output. Defaults to a file in the sandbox; its tail is printed when something fails.
#
# OLEDCARE_NESTED_TAG  Groups sandboxes for leftovers.sh (default "manual"); ctest sets one per build tree.
#
# The command gets OLEDCARE_NESTED_BOX (the sandbox), OLEDCARE_EFFECT_ID and OLEDCARE_KWIN_PID.
# Exit status: the command's; 77 (ctest SKIP_RETURN_CODE) if this machine cannot run nested tests;
# 1 if a process outlived the session.
#
# Only an allowlist of variables reaches the sandbox, which has its own HOME, XDG directories and session bus.
# Each run is independent, so several can run in parallel. Every process started in the sandbox inherits
# OLEDCARE_NESTED_BOX, and KWin's socket is named after it: that is how leftovers.sh finds survivors.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"

skip() {
    echo "SKIP: $*" >&2
    exit 77
}

# Drops entries under $HOME, such as ~/.config/kdedefaults, from a colon-separated search path.
without_home() {
    local dir kept=()
    local IFS=:
    for dir in $1; do
        if [[ -n "$dir" && "$dir" != "$HOME" && "$dir" != "$HOME"/* ]]; then
            kept+=("$dir")
        fi
    done
    echo "${kept[*]}"
}

if [[ "${1:-}" != --inside ]]; then
    SCALE="$(LC_ALL=C printf '%g' "${SCALE:-1}")" # As KWin prints it.
    if (($# == 0)); then
        echo "usage: $0 <command> [args...]" >&2
        exit 2
    fi
    seal=()
    tools=(kwin_wayland dbus-run-session dbus-send python3 "$1")
    if [[ -n "${PLASMA:-}" ]]; then
        # plasmashell talks to NetworkManager, UDisks and BlueZ, and starts KDE Connect, which announces itself on the LAN.
        seal=(bwrap --dev-bind / / --tmpfs /run/dbus --unshare-net)
        tools+=(bwrap plasmashell dbus-update-activation-environment)
    elif [[ -n "${NO_GPU:-}" && -e /dev/dri ]]; then
        seal=(bwrap --dev-bind / / --tmpfs /dev/dri)
        tools+=(bwrap)
    fi
    for tool in "${tools[@]}"; do
        command -v "$tool" >/dev/null || skip "$tool is not installed"
    done
    if ((${#seal[@]})); then
        reason="$("${seal[@]}" true 2>&1)" || skip "bwrap does not work on this machine: $reason"
    fi

    effect_id="${EFFECT_ID:-}"
    if [[ -n "${EFFECT:-}" && -z "$effect_id" ]]; then
        effect_id="$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["KPlugin"]["Id"])' "$EFFECT/metadata.json")"
    fi

    # The tag groups sandboxes, so that ctest can look for leftovers of its own runs only.
    tag="${OLEDCARE_NESTED_TAG:-manual}"
    if [[ ! "$tag" =~ ^[A-Za-z0-9_-]+$ ]]; then
        echo "OLEDCARE_NESTED_TAG may only contain letters, digits, '_' and '-'" >&2
        exit 2
    fi
    box="$(mktemp -d "${TMPDIR:-/tmp}/oledcare-nested.$tag.XXXXXX")"
    finish() {
        local status=$?
        # dbus-run-session stops its bus and KWin's clients die with KWin: anything still running escaped.
        if ! "$here/leftovers.sh" "$tag" "${box##*.}"; then
            if ((status == 0 || status == 77)); then
                status=1
            fi
        fi
        rm -rf "$box"
        exit "$status"
    }
    trap finish EXIT
    trap 'exit 129' HUP
    trap 'exit 130' INT
    trap 'exit 143' TERM

    mkdir -p "$box"/{home,rt,cfg,cache,state,data/kwin/effects}
    chmod 700 "$box/rt"
    if [[ -n "${EFFECT:-}" ]]; then
        cp -r "$EFFECT" "$box/data/kwin/effects/$effect_id"
    fi

    if [[ -n "${PLASMA:-}" ]]; then
        # Services that plasmashell asks for and must not start here. The one for KSplash only waits for a splash screen
        # that never comes, and outlives the bus. KDE Connect talks to the network. The modules of kded deal with the
        # hardware, and without a system bus they can keep plasmashell waiting for 20 s.
        mkdir -p "$box/data/dbus-1/services"
        for name in org.kde.KSplash org.kde.kdeconnect org.kde.kded6; do
            printf '[D-BUS Service]\nName=%s\nExec=/bin/false\n' "$name" >"$box/data/dbus-1/services/$name.service"
        done
    fi

    # Variables such as DBUS_SESSION_BUS_ADDRESS, WAYLAND_DISPLAY or SESSION_MANAGER would tie the sandbox to
    # the live session, and others such as XDG_CURRENT_DESKTOP change how programs behave: only these get through.
    pass=()
    while read -r name; do
        case "$name" in
        PATH | LANG | LANGUAGE | LC_* | TERM | TZ | TMPDIR | USER | LOGNAME | LD_LIBRARY_PATH | GI_TYPELIB_PATH | \
            QML_IMPORT_PATH | QML2_IMPORT_PATH | QML_RUNTIME | PYTHONPATH | __GL* | __EGL* | __NV* | LIBGL_* | \
            MESA_* | GALLIUM_* | VK_* | KWIN_* | *SAN_OPTIONS | OLEDCARE_*)
            pass+=("$name=${!name}")
            ;;
        esac
    done < <(compgen -e)
    if [[ -n "${PLASMA:-}" ]]; then
        # KWin asks for the activity manager before there is a display: offscreen lets it start.
        pass+=(PLASMA=1 XDG_CURRENT_DESKTOP=KDE KDE_FULL_SESSION=true QT_QPA_PLATFORM=offscreen)
    fi
    for name in XDG_DATA_DIRS XDG_CONFIG_DIRS; do
        if [[ -n "${!name:-}" ]]; then
            pass+=("$name=$(without_home "${!name}")")
        fi
    done

    # The environment must be isolated BEFORE dbus-run-session, or activated services join the real session.
    # Without a GPU KWin renders with llvmpipe, and then loads scripted effects only if animations are forced.
    # Forcing them lets the tests run anywhere; with a GPU they are on anyway. Overridable.
    if [[ -z "${NO_GPU:-}" ]]; then
        pass=(KWIN_EFFECTS_FORCE_ANIMATIONS=1 "${pass[@]}")
    fi
    status=0
    env -i "${pass[@]}" NO_GPU="${NO_GPU:-}" \
        HOME="$box/home" XDG_RUNTIME_DIR="$box/rt" XDG_CONFIG_HOME="$box/cfg" XDG_CACHE_HOME="$box/cache" \
        XDG_STATE_HOME="$box/state" XDG_DATA_HOME="$box/data" \
        QT_PLUGIN_PATH="${PLUGINS:-}" QT_NO_XDG_DESKTOP_PORTAL=1 QT_FORCE_STDERR_LOGGING=1 \
        KWIN_SCREENSHOT_NO_PERMISSION_CHECKS=1 KWIN_LOG="${KWIN_LOG:-$box/kwin.log}" PYTHONDONTWRITEBYTECODE=1 \
        WIDTH="${WIDTH:-1280}" HEIGHT="${HEIGHT:-800}" SCALE="$SCALE" OUTPUTS="${OUTPUTS:-1}" \
        OLEDCARE_NESTED_BOX="$box" OLEDCARE_NESTED_TAG="$tag" OLEDCARE_EFFECT_ID="$effect_id" \
        "${seal[@]}" dbus-run-session -- "$here/run-nested.sh" --inside "$@" || status=$?
    exit "$status"
fi
shift

show_kwin_log() {
    echo "--- last lines of $KWIN_LOG" >&2
    tail -n 30 "$KWIN_LOG" >&2 || true
}
fail() {
    echo "FAIL: $*" >&2
    show_kwin_log
    exit 1
}
# kill -0 also succeeds on a zombie, and KWin stays one until it is waited for.
running() {
    grep -qs '^State:[[:space:]]*[^Z]' "/proc/$1/status"
}

# KWin uses --scale only to enlarge the mode, and then picks a scale of its own: 1 for a virtual output. It takes the
# real one from the configuration it keeps for each output.
python3 - "$XDG_CONFIG_HOME/kwinoutputconfig.json" "$SCALE" "$OUTPUTS" <<'PYTHON'
import json, sys
path, scale, count = sys.argv[1:]
outputs = [{"connectorName": f"Virtual-{i}", "scale": float(scale)} for i in range(int(count))]
json.dump([{"name": "outputs", "data": outputs}, {"name": "setups", "data": []}], open(path, "w"))
PYTHON

# Named after the sandbox: KWin's environment is unreadable, so leftovers.sh recognises it by this argument.
socket="${OLEDCARE_NESTED_BOX##*/}"
arguments=(--no-lockscreen)
if [[ -z "${PLASMA:-}" ]]; then
    arguments+=(--no-global-shortcuts --no-kactivities) # Without global shortcuts there are no screen edges either.
fi
env -u QT_QPA_PLATFORM kwin_wayland --virtual --width "$WIDTH" --height "$HEIGHT" --scale "$SCALE" \
    --output-count "$OUTPUTS" "${arguments[@]}" --socket "$socket" >"$KWIN_LOG" 2>&1 &
kwin=$!
stop_kwin() {
    kill "$kwin" 2>/dev/null || true
    for _ in $(seq 50); do
        running "$kwin" || break
        sleep 0.1
    done
    kill -KILL "$kwin" 2>/dev/null || true
    wait "$kwin" 2>/dev/null || true
}
trap stop_kwin EXIT

kwin_call() {
    dbus-send --session --print-reply=literal --dest=org.kde.KWin "$@" 2>/dev/null
}
ready() {
    if [[ -n "$OLEDCARE_EFFECT_ID" && -z "$NO_GPU" ]]; then
        [[ "$(kwin_call /Effects org.kde.kwin.Effects.isEffectLoaded "string:$OLEDCARE_EFFECT_ID")" == *true ]]
    else
        kwin_call /Effects org.freedesktop.DBus.Properties.Get string:org.kde.kwin.Effects string:loadedEffects >/dev/null
    fi
}
deadline=$((SECONDS + 30))
until ready; do
    running "$kwin" || fail "kwin_wayland exited while starting"
    ((SECONDS < deadline)) || fail "KWin not ready after 30 s${OLEDCARE_EFFECT_ID:+: effect $OLEDCARE_EFFECT_ID did not load}"
    sleep 0.1
done

# Without this check, the tests at other scales would pass without testing them.
scales="$(kwin_call /KWin org.kde.KWin.supportInformation | sed -n 's/^ *Scale: //p' | sort -u)"
[[ "$scales" == "$SCALE" ]] || fail "asked for outputs at scale $SCALE but KWin uses ${scales//$'\n'/, }"

export WAYLAND_DISPLAY="$socket" QT_QPA_PLATFORM=wayland OLEDCARE_KWIN_PID="$kwin"
if [[ -n "${PLASMA:-}" ]]; then
    dbus-update-activation-environment WAYLAND_DISPLAY QT_QPA_PLATFORM # plasmashell aborts without its services.
fi
status=0
"$@" || status=$?
if ((status != 0 && status != 77)); then
    show_kwin_log
fi
exit "$status"
