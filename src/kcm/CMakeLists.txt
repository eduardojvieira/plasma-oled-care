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

# Optional, for a prefix where Qt does not look for plugins, such as ~/.local: System Settings then lists the module
# and opens it in a window of its own, and the application launcher finds it, which only reads modules from the plugin
# paths of Qt. Install it with: cmake --install <build> --component externalmodule
# Written at install time, so that the path follows --prefix.
install(CODE "
    set(plugin \"${KDE_INSTALL_PLUGINDIR}/plasma/kcms/systemsettings/kcm_oledcare.so\")
    set(module \"${KDE_INSTALL_DATADIR}/plasma/systemsettings/externalmodules/kcm_oledcare.desktop\")
    set(launcher \"${KDE_INSTALL_APPDIR}/org.plasmaoledcare.kcm.desktop\")
    foreach(path plugin module launcher)
        if(NOT IS_ABSOLUTE \"\${\${path}}\")
            set(\${path} \"\${CMAKE_INSTALL_PREFIX}/\${\${path}}\")
        endif()
    endforeach()
    foreach(file \"\$ENV{DESTDIR}\${module}\" \"\$ENV{DESTDIR}\${launcher}\")
        message(STATUS \"Installing: \${file}\")
        # KService only launches a desktop file out of the usual places if it is executable.
        configure_file(\"${CMAKE_CURRENT_SOURCE_DIR}/kcm_oledcare.desktop.in\" \"\${file}\" @ONLY
            FILE_PERMISSIONS OWNER_READ OWNER_WRITE OWNER_EXECUTE GROUP_READ GROUP_EXECUTE WORLD_READ WORLD_EXECUTE)
        list(APPEND CMAKE_INSTALL_MANIFEST_FILES \"\${file}\")
    endforeach()
" COMPONENT externalmodule EXCLUDE_FROM_ALL)
