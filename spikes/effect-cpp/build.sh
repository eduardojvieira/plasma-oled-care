#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later
#
# Builds the spike without CMake/ECM. The product must use CMake; this only keeps the spike self-contained.
# The result goes to $1/kwin/effects/plugins, ready for PLUGINS=$1 tests/nested/run-nested.sh ...
set -euo pipefail
out="$(mkdir -p "${1:?output dir}/kwin/effects/plugins" && cd "$1" && pwd)"
cd "$(dirname "$0")"
gen="$(mktemp -d)"; trap 'rm -rf "$gen"' EXIT
read -ra flags <<<"-I. -I$gen -I/usr/include/kwin -I/usr/include/KF6 $(printf -- '-I/usr/include/KF6/%s ' KCoreAddons KConfig KConfigCore KConfigGui KWindowSystem) $(pkgconf --cflags Qt6Core Qt6Gui Qt6Quick Qt6DBus epoxy libdrm wayland-server)"
/usr/lib/qt6/moc "${flags[@]}" sense.h -o "$gen/moc_sense.cpp"
/usr/lib/qt6/moc "${flags[@]}" sense.cpp -o "$gen/sense.moc"
g++ -std=c++23 -O2 -fPIC -shared "${flags[@]}" sense.cpp "$gen/moc_sense.cpp" \
    -o "$out/kwin/effects/plugins/oledcare-sense-spike.so" \
    -lkwin -lKF6CoreAddons -lKF6ConfigCore -lQt6Core -lQt6Gui -lepoxy
