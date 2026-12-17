# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later

# Optional: without KWin's headers the idle test is skipped.
# KWin's own CMake package also requires the Vulkan headers, which this effect does not use, so it is found by hand.
find_package(Qt6 ${QT_MIN_VERSION} CONFIG QUIET OPTIONAL_COMPONENTS Gui Quick DBus)
find_package(KF6 ${KF_MIN_VERSION} QUIET OPTIONAL_COMPONENTS Config CoreAddons WindowSystem)
find_package(PkgConfig QUIET)
if(PkgConfig_FOUND)
    pkg_check_modules(KWIN_DEPS QUIET IMPORTED_TARGET epoxy libdrm wayland-server)
endif()
find_path(KWIN_INCLUDE_DIR effect/effecthandler.h PATH_SUFFIXES kwin)
find_library(KWIN_LIBRARY kwin)

set(_missing)
foreach(_target Qt6::Gui Qt6::Quick Qt6::DBus KF6::ConfigGui KF6::CoreAddons KF6::WindowSystem PkgConfig::KWIN_DEPS)
    if(NOT TARGET ${_target})
        list(APPEND _missing ${_target})
    endif()
endforeach()
if(NOT KWIN_INCLUDE_DIR OR NOT KWIN_LIBRARY)
    list(APPEND _missing "KWin development files")
endif()
if(_missing)
    message(STATUS "No frame counter, the idle test will be skipped. Missing: ${_missing}")
    return()
endif()

add_library(framecounter MODULE framecounter.cpp)
target_include_directories(framecounter SYSTEM PRIVATE ${KWIN_INCLUDE_DIR})
target_link_libraries(framecounter PRIVATE
    ${KWIN_LIBRARY} Qt6::Gui Qt6::Quick Qt6::DBus KF6::ConfigGui KF6::CoreAddons KF6::WindowSystem PkgConfig::KWIN_DEPS
)
set_target_properties(framecounter PROPERTIES
    OUTPUT_NAME oledcare-framecounter
    LIBRARY_OUTPUT_DIRECTORY ${OLEDCARE_TEST_PLUGINS}/kwin/effects/plugins
)
