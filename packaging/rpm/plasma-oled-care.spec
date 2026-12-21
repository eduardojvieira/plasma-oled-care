# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later

Name:           plasma-oled-care
Version:        0.9.0
Release:        1%{?dist}
Summary:        Burn-in protection for OLED displays on KDE Plasma 6
License:        GPL-2.0-or-later
URL:            https://github.com/eduardojvieira/plasma-oled-care
Source0:        %{url}/archive/v%{version}/%{name}-%{version}.tar.gz

BuildRequires:  cmake >= 3.25
BuildRequires:  ninja-build
BuildRequires:  gcc-c++
BuildRequires:  extra-cmake-modules
BuildRequires:  gettext
BuildRequires:  systemd-rpm-macros
BuildRequires:  cmake(Qt6Core) >= 6.8
BuildRequires:  cmake(Qt6DBus)
BuildRequires:  cmake(Qt6Gui)
BuildRequires:  cmake(Qt6Quick)
BuildRequires:  cmake(KF6Config)
BuildRequires:  cmake(KF6CoreAddons)
BuildRequires:  cmake(KF6GlobalAccel)
BuildRequires:  cmake(KF6I18n)
BuildRequires:  cmake(KF6KCMUtils)
BuildRequires:  cmake(KF6Notifications)
BuildRequires:  cmake(PlasmaWaylandProtocols)
BuildRequires:  pkgconfig(wayland-client) >= 1.18
BuildRequires:  pkgconfig(wayland-protocols) >= 1.43
BuildRequires:  pkgconfig(libdrm)

# The libraries are found by rpm. These bring the compositor, the QML modules of the interface, kcmshell6 and
# the plasma-apply-colorscheme that the review of settings runs.
Requires:       kwin
Requires:       plasma-workspace
Requires:       plasma-systemsettings
Requires:       kf6-kcmutils
Requires:       kf6-kdeclarative
Requires:       kf6-kirigami
Requires:       hicolor-icon-theme

%description
Delays burn-in on OLED displays: it dims and slightly moves the taskbar and
the other panels of KDE Plasma 6 on Wayland, which show the same picture all
day, and dims the screen further when nobody is using the computer. It only
protects the displays that are OLED, needs no root and uses no network.

After installing it, each user starts it with:
systemctl --user enable --now oledcared

%prep
%autosetup

%build
%cmake -G Ninja -DBUILD_TESTING=OFF -DKDE_INSTALL_LIBEXECDIR=%{_libexecdir}
%cmake_build

%install
%cmake_install
%find_lang plasma_oled_care

%post
%systemd_user_post oledcared.service

%preun
%systemd_user_preun oledcared.service

%postun
%systemd_user_postun_with_restart oledcared.service

%files -f plasma_oled_care.lang
%license LICENSE
%doc README.md
%{_bindir}/oledcarectl
%{_libexecdir}/oledcared
%{_userunitdir}/oledcared.service
%{_qt6_plugindir}/plasma/kcms/systemsettings/kcm_oledcare.so
%{_datadir}/applications/kcm_oledcare.desktop
%{_datadir}/icons/hicolor/scalable/apps/org.plasmaoledcare.oledcare.svg
%{_datadir}/knotifications6/oledcared.notifyrc
%{_datadir}/kwin/effects/oledcare/
%{_datadir}/plasma/plasmoids/org.plasmaoledcare.applet/
%{_metainfodir}/org.plasmaoledcare.oledcare.metainfo.xml

%changelog
* Mon Dec 21 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com> - 0.9.0-1
- First public release
