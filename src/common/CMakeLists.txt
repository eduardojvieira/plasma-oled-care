# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later

# Shared by the daemon, the command line tool and the tests. Static: there is no public library.
add_library(oledcare_common STATIC)
target_sources(oledcare_common PRIVATE
    display.cpp display.h
    drmpaneltype.cpp drmpaneltype.h
    edid.cpp edid.h
    effect.cpp effect.h
    settings.cpp settings.h
)
kconfig_add_kcfg_files(oledcare_common settingsbase.kcfgc)
qt_add_resources(oledcare_common panels PREFIX /oledcare BASE ${PROJECT_SOURCE_DIR}/data FILES ${PROJECT_SOURCE_DIR}/data/panels.json)
ecm_qt_declare_logging_category(oledcare_common
    HEADER logging.h
    IDENTIFIER OLEDCARE
    CATEGORY_NAME org.plasmaoledcare
    DESCRIPTION "Plasma OLED Care"
    EXPORT OLEDCARE
)
target_include_directories(oledcare_common PUBLIC ${CMAKE_CURRENT_SOURCE_DIR} ${CMAKE_CURRENT_BINARY_DIR})
target_link_libraries(oledcare_common PUBLIC KF6::ConfigCore Qt6::Core Qt6::DBus PRIVATE PkgConfig::Libdrm)
