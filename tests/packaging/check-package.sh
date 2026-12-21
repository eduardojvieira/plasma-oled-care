#!/bin/bash
# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later
#
# Builds the package of one distribution from this checkout with the tools of that distribution, installs it,
# checks what it installed, removes it, and fails if anything is left. The package ends up in packages/.
#
# Usage: tests/packaging/check-package.sh <arch|fedora|ubuntu>
#
# It installs and removes packages, so it only runs as root in a container that is thrown away: the CI does that.
set -euo pipefail

if [ "$(id -u)" != 0 ] || [ -z "${CI:-}" ]; then
    echo "This installs and removes packages: it only runs as root in the container of the CI." >&2
    exit 2
fi

distro=${1:?Usage: check-package.sh <arch|fedora|ubuntu>}
name=plasma-oled-care
source=$(cd "$(dirname "$0")/../.." && pwd)
cd "$source"
git config --global --add safe.directory "$source"
version=$(sed -n 's/^project(plasma-oled-care VERSION \([0-9.]*\) .*/\1/p' CMakeLists.txt)
[ -n "$version" ] || { echo "FAIL: no version in CMakeLists.txt" >&2; exit 1; }
work=$(mktemp -d)

fail() {
    echo "FAIL: $*" >&2
    exit 1
}

# Each distribution builds from the tarball of this checkout, named as the one of the release.
tarball() {
    git archive --prefix="$name-$version/" -o "$1/$name-$version.tar.gz" HEAD
}

case $distro in
arch)
    pacman -Syu --noconfirm --needed base-devel git appstream desktop-file-utils kiconthemes
    # makepkg refuses to run as root, and installs what the PKGBUILD asks for with sudo.
    useradd --create-home builder
    echo 'builder ALL=(ALL) NOPASSWD: ALL' > /etc/sudoers.d/builder
    cp packaging/arch/PKGBUILD "$work"
    tarball "$work"
    chown -R builder "$work"
    (cd "$work" && runuser -u builder -- makepkg --syncdeps --noconfirm)
    package=$(echo "$work/$name-$version"-*.pkg.tar.zst)
    install_package() { pacman -U --noconfirm "$package"; }
    remove_package() { pacman -R --noconfirm "$name"; }
    ;;
fedora)
    dnf -y install rpm-build 'dnf-command(builddep)' git-core appstream desktop-file-utils kf6-kiconthemes
    # The container image carries systemd-standalone-tmpfiles in place of systemd, and the two conflict. A real Fedora has
    # systemd, which Plasma needs.
    dnf -y install --allowerasing systemd
    dnf -y builddep packaging/rpm/$name.spec
    tarball "$work"
    rpmbuild -bb --define "_sourcedir $work" --define "_rpmdir $work/rpms" packaging/rpm/$name.spec
    package=$(echo "$work/rpms"/*/"$name-$version"-*.rpm)
    install_package() { dnf -y install "$package"; }
    remove_package() { rpm --erase "$name"; }
    ;;
ubuntu)
    export DEBIAN_FRONTEND=noninteractive
    apt-get update
    apt-get install -y --no-install-recommends build-essential devscripts equivs git appstream desktop-file-utils \
        libkf6iconthemes-bin
    # dpkg-buildpackage wants debian/ at the root and leaves the package in the directory above.
    git archive --prefix="$name/" HEAD | tar -x -C "$work"
    cp -r packaging/deb/debian "$work/$name/"
    (
        cd "$work/$name"
        mk-build-deps --install --remove --tool 'apt-get -y --no-install-recommends' debian/control
        dpkg-buildpackage --build=binary --no-sign
    )
    package=$(echo "$work/${name}_$version"-*.deb)
    install_package() { apt-get install -y --no-install-recommends "$package"; }
    remove_package() { dpkg --purge "$name"; }
    ;;
*)
    fail "unknown distribution: $distro"
    ;;
esac
[ -f "$package" ] || fail "no package was built: $package"

# The rpm database lives under /usr and changes with every transaction.
snapshot() {
    find /usr /etc -xdev -not -path '/usr/lib/sysimage/*' | sort
}

check_installed() {
    [ "$(oledcarectl --version)" = "oledcarectl $version" ] || fail "oledcarectl --version says: $(oledcarectl --version)"

    # What systemd would run has to exist where the unit says, with all its libraries.
    unit=/usr/lib/systemd/user/oledcared.service
    [ -f "$unit" ] || fail "the unit is not in $unit"
    value() { # <start of a line of the unit>: what follows it, up to the closing quote
        sed -n "s|^$1\\([^\"]*\\)\".*|\\1|p" "$unit"
    }
    daemon=$(value 'ExecStart="')
    control=$(value 'ExecStopPost="')
    module=$(value 'Environment="OLEDCARE_KCM=')
    for program in "$daemon" "$control"; do
        [ -x "$program" ] || fail "the unit runs $program, which is not there"
    done
    [ -f "$module" ] || fail "the unit opens the module $module, which is not there"
    case $module in
    */qt6/plugins/plasma/kcms/systemsettings/kcm_oledcare.so) ;;
    *) fail "System Settings does not look for modules in $module" ;;
    esac
    for binary in "$daemon" "$control" "$module"; do
        if ldd "$binary" | grep 'not found'; then
            fail "$binary lacks a library: a dependency of the package is missing"
        fi
    done

    # The programs the daemon starts.
    for program in kcmshell6 systemd-run plasma-apply-colorscheme kwin_wayland; do
        command -v "$program" > /dev/null || fail "$program is not installed: a dependency of the package is missing"
    done

    # Every QML module that the interface imports.
    for module in $(grep -rhoE '^import [A-Za-z][A-Za-z0-9.]*' src/kcm/ui src/applet/package | sort -u | cut -d' ' -f2 | tr . /); do
        [ -n "$(find /usr/lib /usr/lib64 -path "*/qt6/qml/$module/qmldir" 2> /dev/null || true)" ] ||
            fail "the QML module $module is not installed: a dependency of the package is missing"
    done

    for file in /usr/share/kwin/effects/oledcare/metadata.json /usr/share/kwin/effects/oledcare/contents/code/main.js \
        /usr/share/plasma/plasmoids/org.plasmaoledcare.applet/metadata.json /usr/share/knotifications6/oledcared.notifyrc; do
        [ -f "$file" ] || fail "$file is not installed"
    done

    # The launcher and the notifications show our icon. KDE looks for a name in the icon theme in use first, also
    # without its last words: "plasma-oled-care" showed the logo of Plasma, because Breeze has a "plasma" icon.
    icon=org.plasmaoledcare.oledcare
    found=$(QT_QPA_PLATFORM=offscreen kiconfinder6 "$icon") || fail "KDE finds no icon called $icon"
    [ "$found" = "/usr/share/icons/hicolor/scalable/apps/$icon.svg" ] || fail "the icon $icon is $found, not ours"
    grep -qx "Icon=$icon" /usr/share/applications/kcm_oledcare.desktop || fail "the launcher entry does not use the icon $icon"
    grep -qx "IconName=$icon" /usr/share/knotifications6/oledcared.notifyrc || fail "the notifications do not use the icon $icon"
    desktop-file-validate /usr/share/applications/kcm_oledcare.desktop || fail "the desktop file is not valid"
    appstreamcli validate --no-net /usr/share/metainfo/org.plasmaoledcare.oledcare.metainfo.xml || fail "the metainfo is not valid"

    # Each user starts it: no package enables it for everybody.
    enabled=$(find /etc/systemd/user /usr/lib/systemd/user -path '*.wants/oledcared.service' 2> /dev/null || true)
    [ -z "$enabled" ] || fail "the package enables the service for every user: $enabled"
}

# The first installation brings the dependencies, and its removal leaves the system as it is without the package.
install_package
remove_package
snapshot > "$work/before"
install_package
check_installed
remove_package
snapshot > "$work/after"
if ! diff "$work/before" "$work/after"; then
    fail "removing the package does not leave the system as it was: see the differences above"
fi

mkdir -p packages
cp "$package" packages/
echo "PASS: $(basename "$package") builds, installs and is removed without leaving anything"
