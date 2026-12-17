# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later

add_executable(oledcarectl main.cpp)
set_source_files_properties(../common/org.plasmaoledcare.Daemon1.xml PROPERTIES INCLUDE QDBusMetaType)
qt_add_dbus_interface(_interface ../common/org.plasmaoledcare.Daemon1.xml daemoninterface)
target_sources(oledcarectl PRIVATE ${_interface})
target_compile_definitions(oledcarectl PRIVATE OLEDCARE_VERSION="${PROJECT_VERSION}")
target_link_libraries(oledcarectl PRIVATE oledcare_common KF6::I18n)
install(TARGETS oledcarectl DESTINATION ${KDE_INSTALL_BINDIR} COMPONENT daemon)
