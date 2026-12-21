# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later

# The unit needs absolute paths, and "cmake --install --prefix" can still change them, so it is written while installing.
# Directly in its place: several installations can run at the same time from this build tree. The manifest is for "uninstall".
install(CODE "
    set(prefix \"\${CMAKE_INSTALL_PREFIX}\")
    cmake_path(ABSOLUTE_PATH prefix)
    set(OLEDCARE_DAEMON \"${KDE_INSTALL_LIBEXECDIR}/oledcared\")
    cmake_path(ABSOLUTE_PATH OLEDCARE_DAEMON BASE_DIRECTORY \"\${prefix}\" NORMALIZE)
    set(OLEDCARE_CTL \"${KDE_INSTALL_BINDIR}/oledcarectl\")
    cmake_path(ABSOLUTE_PATH OLEDCARE_CTL BASE_DIRECTORY \"\${prefix}\" NORMALIZE)
    set(OLEDCARE_KCM \"${KDE_INSTALL_PLUGINDIR}/plasma/kcms/systemsettings/kcm_oledcare.so\")
    cmake_path(ABSOLUTE_PATH OLEDCARE_KCM BASE_DIRECTORY \"\${prefix}\" NORMALIZE)
    set(unit \"${KDE_INSTALL_SYSTEMDUSERUNITDIR}/oledcared.service\")
    cmake_path(ABSOLUTE_PATH unit BASE_DIRECTORY \"\${prefix}\" NORMALIZE)
    message(STATUS \"Installing: \$ENV{DESTDIR}\${unit}\")
    configure_file(\"${CMAKE_CURRENT_SOURCE_DIR}/oledcared.service.in\" \"\$ENV{DESTDIR}\${unit}\" @ONLY)
    list(APPEND CMAKE_INSTALL_MANIFEST_FILES \"\${unit}\")
" COMPONENT daemon)

# The icon of the settings module and of the notifications, and what software centers show about the program.
# Named as the component, not as the project: for "plasma-oled-care", KDE first tries "plasma-oled" and "plasma" in the
# icon theme in use, and Breeze has a "plasma" icon, so its logo would show instead of this one.
install(FILES org.plasmaoledcare.oledcare.svg DESTINATION ${KDE_INSTALL_ICONDIR}/hicolor/scalable/apps COMPONENT daemon)
install(FILES org.plasmaoledcare.oledcare.metainfo.xml DESTINATION ${KDE_INSTALL_METAINFODIR} COMPONENT daemon)
