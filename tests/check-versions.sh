#!/bin/sh
# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later
#
# The version of CMakeLists.txt is also written by hand in the packaging and in two metadata files: a release
# that forgets one of them publishes packages that disagree about their own version.
# Usage: check-versions.sh <version> <source directory>
set -eu
version=$1
cd "$2"
status=0
expect() { # <file> <text it must contain> [-x: as a whole line, where a longer version would contain it too]
    grep -qF ${3:-} -- "$2" "$1" || {
        echo "FAIL: $1 does not say: $2"
        status=1
    }
}
expect src/effect/metadata.json "\"Version\": \"$version\""
expect data/org.plasmaoledcare.oledcare.metainfo.xml "<release version=\"$version\""
expect packaging/arch/PKGBUILD "pkgver=$version" -x
expect packaging/rpm/plasma-oled-care.spec "Version:        $version" -x
expect packaging/rpm/plasma-oled-care.spec " - $version-1"
expect packaging/deb/debian/changelog "plasma-oled-care ($version-1)"
exit $status
