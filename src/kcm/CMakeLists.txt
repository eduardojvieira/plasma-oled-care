# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later

# The module of System Settings: ui/ holds its QML, compiled into the plugin.
kcmutils_add_qml_kcm(kcm_oledcare SOURCES
    daemonclient.cpp daemonclient.h
    kcm.cpp kcm.h
    service.cpp service.h
)
# The same settings.kcfg as the daemon, with properties for QML.
configure_file(${PROJECT_SOURCE_DIR}/src/common/settings.kcfg ${CMAKE_CURRENT_BINARY_DIR}/settings.kcfg COPYONLY)
kconfig_add_kcfg_files(kcm_oledcare kcmsettings.kcfgc GENERATE_MOC)
# Shared with the applet: what each state of the daemon means for the user.
qt_add_resources(kcm_oledcare shared PREFIX /kcm/kcm_oledcare BASE ${PROJECT_SOURCE_DIR}/src/common/qml
    FILES ${PROJECT_SOURCE_DIR}/src/common/qml/status.js)
target_link_libraries(kcm_oledcare PRIVATE
    Qt6::DBus Qt6::Gui
    KF6::ConfigCore KF6::CoreAddons KF6::GlobalAccel KF6::I18n KF6::KCMUtilsQuick
)
