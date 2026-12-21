#!/bin/bash
# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later
#
# Tests the package of one distribution in two steps, which the CI runs in two containers:
#
#   check-package.sh <arch|fedora|ubuntu>            builds it from this checkout with the tools of that distribution
#                                                    and leaves it in packages/
#   check-package.sh <arch|fedora|ubuntu> <package>  installs it, checks what it installed, removes it, and fails if
#                                                    the removal leaves something
#
# The second step wants a container without Plasma and without the tools of the build: there, what the package needs
# is installed only if the package asks for it.
#
# It installs and removes packages, so it only runs as root in a container that is thrown away: the CI does that.
set -euo pipefail

if [ "$(id -u)" != 0 ] || [ -z "${CI:-}" ]; then
    echo "This installs and removes packages: it only runs as root in the container of the CI." >&2
    exit 2
fi

distro=${1:?Usage: check-package.sh <arch|fedora|ubuntu> [package]}
package=${2:+$(realpath "$2")}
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

build() {
    case $distro in
    arch)
        pacman -Syu --noconfirm --needed base-devel git
        # makepkg refuses to run as root, and installs what the PKGBUILD asks for with sudo.
        useradd --create-home builder
        echo 'builder ALL=(ALL) NOPASSWD: ALL' > /etc/sudoers.d/builder
        cp packaging/arch/PKGBUILD "$work"
        tarball "$work"
        chown -R builder "$work"
        (cd "$work" && runuser -u builder -- makepkg --syncdeps --noconfirm)
        package=$(echo "$work/$name-$version"-*.pkg.tar.zst)
        ;;
    fedora)
        dnf -y install rpm-build 'dnf-command(builddep)' git-core
        dnf -y builddep packaging/rpm/$name.spec
        tarball "$work"
        rpmbuild -bb --define "_sourcedir $work" --define "_rpmdir $work/rpms" packaging/rpm/$name.spec
        package=$(echo "$work/rpms"/*/"$name-$version"-*.rpm)
        ;;
    ubuntu)
        export DEBIAN_FRONTEND=noninteractive
        apt-get update
        apt-get install -y --no-install-recommends build-essential devscripts equivs git
        # dpkg-buildpackage wants debian/ at the root and leaves the package in the directory above.
        git archive --prefix="$name/" HEAD | tar -x -C "$work"
        cp -r packaging/deb/debian "$work/$name/"
        (
            cd "$work/$name"
            mk-build-deps --install --remove --tool 'apt-get -y --no-install-recommends' debian/control
            dpkg-buildpackage --build=binary --no-sign
        )
        package=$(echo "$work/${name}_$version"-*.deb)
        ;;
    esac
    [ -f "$package" ] || fail "no package was built: $package"
    mkdir -p packages
    cp "$package" packages/
    echo "BUILT: packages/$(basename "$package")"
}

# prepare: the system as a real installation has it, before the package. tools: what the checks of the metadata run.
case $distro in
arch)
    prepare() { pacman -Syu --noconfirm; }
    tools() { pacman -S --noconfirm --needed appstream desktop-file-utils kiconthemes; }
    install_package() { pacman -U --noconfirm "$package"; }
    remove_package() { pacman -R --noconfirm "$name"; }
    list_package() { pacman -Qlq "$name"; }
    ;;
fedora)
    # The container image carries systemd-standalone-tmpfiles in place of systemd, and the two conflict. A real Fedora
    # has systemd, which Plasma needs. findutils, because this script uses find.
    prepare() { dnf -y install --allowerasing systemd findutils; }
    tools() { dnf -y install appstream desktop-file-utils kf6-kiconthemes; }
    install_package() { dnf -y install "$package"; }
    remove_package() { rpm --erase "$name"; }
    list_package() { rpm -ql "$name"; }
    ;;
ubuntu)
    export DEBIAN_FRONTEND=noninteractive
    prepare() { apt-get update; }
    tools() { apt-get install -y --no-install-recommends appstream desktop-file-utils libkf6iconthemes-bin; }
    install_package() { apt-get install -y --no-install-recommends "$package"; }
    remove_package() { dpkg --purge "$name"; }
    list_package() { dpkg -L "$name"; }
    ;;
*)
    fail "unknown distribution: $distro"
    ;;
esac

if [ -z "$package" ]; then
    build
    exit 0
fi
[ -f "$package" ] || fail "there is no package in $package"

# The rpm database lives under /usr and changes with every transaction.
snapshot() {
    find /usr /etc -xdev -not -path '/usr/lib/sysimage/*' | sort
}

missing=0
lacks() {
    echo "FAIL: $*: a dependency of the package is missing" >&2
    missing=$((missing + 1))
}

# Runs right after the first installation, when the container has nothing but the package and what it asked for:
# whatever is missing here is missing from its dependencies.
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
        libraries=$(ldd "$binary") || fail "ldd cannot read $binary"
        if grep 'not found' <<< "$libraries"; then
            lacks "$binary lacks a library"
        fi
    done

    # The programs that the daemon and the entry of the launcher start.
    for program in kcmshell6 systemsettings systemd-run plasma-apply-colorscheme kwin_wayland; do
        command -v "$program" > /dev/null || lacks "$program is not installed"
    done

    # Every QML module that the interface imports. Without a list, the loop would check nothing and pass.
    imports=$(grep -rhoE '^import [A-Za-z][A-Za-z0-9.]*' src/kcm/ui src/applet/package | sort -u | cut -d' ' -f2 | tr . /) ||
        fail "cannot list the QML modules that src/kcm/ui and src/applet/package import"
    for module in $imports; do
        [ -n "$(find /usr/lib /usr/lib64 -path "*/qt6/qml/$module/qmldir" 2> /dev/null || true)" ] ||
            lacks "the QML module $module is not installed"
    done
    [ "$missing" = 0 ] || fail "$missing things that the package needs did not come with it"

    for file in /usr/share/kwin/effects/oledcare/metadata.json /usr/share/kwin/effects/oledcare/contents/code/main.js \
        /usr/share/plasma/plasmoids/org.plasmaoledcare.applet/metadata.json /usr/share/knotifications6/oledcared.notifyrc; do
        [ -f "$file" ] || fail "$file is not installed"
    done

    # Each user starts it: no package enables it for everybody.
    enabled=$(find /etc/systemd/user /usr/lib/systemd/user -path '*.wants/oledcared.service' 2> /dev/null || true)
    [ -z "$enabled" ] || fail "the package enables the service for every user: $enabled"
}

check_metadata() {
    # The launcher and the notifications show our icon. KDE looks for a name in the icon theme in use first, also
    # without its last words: "plasma-oled-care" showed the logo of Plasma, because Breeze has a "plasma" icon.
    icon=org.plasmaoledcare.oledcare
    found=$(QT_QPA_PLATFORM=offscreen kiconfinder6 "$icon") || fail "KDE finds no icon called $icon"
    [ "$found" = "/usr/share/icons/hicolor/scalable/apps/$icon.svg" ] || fail "the icon $icon is $found, not ours"
    grep -qx "Icon=$icon" /usr/share/applications/kcm_oledcare.desktop || fail "the launcher entry does not use the icon $icon"
    grep -qx "IconName=$icon" /usr/share/knotifications6/oledcared.notifyrc || fail "the notifications do not use the icon $icon"
    desktop-file-validate /usr/share/applications/kcm_oledcare.desktop || fail "the desktop file is not valid"
    appstreamcli validate --no-net /usr/share/metainfo/org.plasmaoledcare.oledcare.metainfo.xml || fail "the metainfo is not valid"
}

prepare
install_package
check_installed
tools
check_metadata
remove_package

# The dependencies stay. From here, installing and removing the package has to leave the same paths in /usr and /etc.
# Only the paths are compared, not what the files contain.
snapshot > "$work/before"
install_package
list_package > "$work/files"
remove_package
snapshot > "$work/after"
# comm and not diff: the containers of Arch and Fedora have no diff.
changed=$(comm -3 "$work/before" "$work/after")
[ -z "$changed" ] || fail "installing and removing the package again changes the system. Gone, and indented, new:
$changed"

# That comparison cannot see what every removal leaves, because the first one left it too. So nothing that the package
# installed may still be there, and nothing with its name.
while read -r path; do
    # A directory such as /usr/bin belongs to other packages too. One of ours has our name: see below.
    if [ ! -d "$path" ] && [ -e "$path" ]; then
        fail "removing the package leaves $path"
    fi
done < "$work/files"
[ -s "$work/files" ] || fail "the package manager lists no file of the package"
left=$(grep -iE 'oled-?care' "$work/after" || true)
[ -z "$left" ] || fail "removing the package leaves: $left"

echo "PASS: $(basename "$package") brings what it needs, and its removal leaves none of its files and the same paths in /usr and /etc"
