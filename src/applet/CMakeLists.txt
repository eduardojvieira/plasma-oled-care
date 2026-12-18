# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later

# A QML-only applet: it needs no plugin path, so it also works from ~/.local. The tests load the copy in the build tree.
set(OLEDCARE_APPLET_ID org.plasmaoledcare.applet)
file(GLOB_RECURSE _files CONFIGURE_DEPENDS ${CMAKE_CURRENT_SOURCE_DIR}/package/*)
set(_shared ${PROJECT_SOURCE_DIR}/src/common/qml/status.js)
add_custom_command(OUTPUT ${CMAKE_CURRENT_BINARY_DIR}/${OLEDCARE_APPLET_ID}.stamp
    COMMAND ${CMAKE_COMMAND} -E rm -rf ${CMAKE_CURRENT_BINARY_DIR}/${OLEDCARE_APPLET_ID}
    COMMAND ${CMAKE_COMMAND} -E copy_directory ${CMAKE_CURRENT_SOURCE_DIR}/package ${CMAKE_CURRENT_BINARY_DIR}/${OLEDCARE_APPLET_ID}
    COMMAND ${CMAKE_COMMAND} -E copy ${_shared} ${CMAKE_CURRENT_BINARY_DIR}/${OLEDCARE_APPLET_ID}/contents/ui/
    COMMAND ${CMAKE_COMMAND} -E touch ${CMAKE_CURRENT_BINARY_DIR}/${OLEDCARE_APPLET_ID}.stamp
    DEPENDS ${_files} ${_shared}
)
add_custom_target(applet ALL DEPENDS ${CMAKE_CURRENT_BINARY_DIR}/${OLEDCARE_APPLET_ID}.stamp)
# For the tests: $<TARGET_PROPERTY:applet,PACKAGE_DIR>.
set_target_properties(applet PROPERTIES PACKAGE_DIR ${CMAKE_CURRENT_BINARY_DIR}/${OLEDCARE_APPLET_ID})
install(DIRECTORY ${CMAKE_CURRENT_BINARY_DIR}/${OLEDCARE_APPLET_ID} DESTINATION ${KDE_INSTALL_DATADIR}/plasma/plasmoids COMPONENT applet)
