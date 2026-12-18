# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later

find_package(PlasmaWaylandProtocols REQUIRED)

add_executable(oledcared)
target_sources(oledcared PRIVATE
    audit.cpp audit.h
    daemon.cpp daemon.h
    guard.cpp guard.h
    inhibitions.cpp inhibitions.h
    main.cpp
    walltimer.cpp walltimer.h
    waylandsession.cpp waylandsession.h
)
qt_add_dbus_adaptor(_adaptor ../common/org.plasmaoledcare.Daemon1.xml daemon.h Daemon daemon1adaptor Daemon1Adaptor)
target_sources(oledcared PRIVATE ${_adaptor})
ecm_add_wayland_client_protocol(oledcared
    PROTOCOL ${WaylandProtocols_DATADIR}/staging/ext-idle-notify/ext-idle-notify-v1.xml
    BASENAME ext-idle-notify-v1
)
ecm_add_wayland_client_protocol(oledcared PROTOCOL ${PLASMA_WAYLAND_PROTOCOLS_DIR}/dpms.xml BASENAME dpms)
target_compile_definitions(oledcared PRIVATE OLEDCARE_VERSION="${PROJECT_VERSION}")
target_link_libraries(oledcared PRIVATE oledcare_common KF6::CoreAddons KF6::I18n Wayland::Client)
install(TARGETS oledcared DESTINATION ${KDE_INSTALL_LIBEXECDIR} COMPONENT daemon)
