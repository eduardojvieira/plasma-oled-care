#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later
#
# Stops and reports the processes that nested sessions left behind.
#   leftovers.sh <tag> [<id>]
# run-nested.sh names each sandbox oledcare-nested.<tag>.<id>. Without <id>, every sandbox of <tag> counts.
#
# A process belongs to a sandbox if OLEDCARE_NESTED_BOX in its environment points there, which everything
# started in the sandbox inherits, or if one of its arguments starts with the sandbox name. The second case is
# for KWin: it has file capabilities, so the kernel hides its environment, and run-nested.sh names KWin's
# Wayland socket after the sandbox. Processes of other users are never read.
#
# Waits 2 s for processes that are already exiting, then sends SIGTERM and, 3 s later, SIGKILL.
# Exit status: 0 if nothing was left behind, 1 if something had to be stopped.
set -euo pipefail
tag="${1:?usage: leftovers.sh <tag> [<id>]}"
id="${2:-}"
if [[ ! "$tag" =~ ^[A-Za-z0-9_-]+$ || ! "$id" =~ ^[A-Za-z0-9]*$ ]]; then
    echo "leftovers.sh: invalid tag or id" >&2
    exit 2
fi
name="oledcare-nested\\.$tag\\.$id"

matching() {
    # Environments and argument lists are NUL-separated: grep -z reads each entry as a line.
    {
        grep -lzE -e "^OLEDCARE_NESTED_BOX=.*/$name" /proc/[0-9]*/environ 2>/dev/null || true
        grep -lzE -e "^$name" /proc/[0-9]*/cmdline 2>/dev/null || true
    } | cut -d/ -f3 | sort -un
}
# Waits up to $1 tenths of a second for every matching process to exit.
wait_gone() {
    local tries=$1
    while ((tries-- > 0)); do
        [[ -z "$(matching)" ]] && return 0
        sleep 0.1
    done
    [[ -z "$(matching)" ]]
}

wait_gone 20 && exit 0
mapfile -t pids < <(matching)
echo "Processes left behind by oledcare-nested.$tag.${id:-*}, stopping them:" >&2
ps -o pid=,comm=,args= -p "$(IFS=,; echo "${pids[*]}")" >&2 || true
kill -TERM "${pids[@]}" 2>/dev/null || true
if ! wait_gone 30; then
    mapfile -t pids < <(matching)
    kill -KILL "${pids[@]}" 2>/dev/null || true
fi
exit 1
