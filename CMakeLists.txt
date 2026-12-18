# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later

cmake_minimum_required(VERSION 3.25)

project(plasma-oled-care VERSION 0.0.1 LANGUAGES C CXX)

# Provisional floors. Only Qt 6.12, KF 6.33 and Plasma 6.8.4 are verified; CI must confirm Plasma 6.6 (SPEC D8).
set(QT_MIN_VERSION "6.8.0")
set(KF_MIN_VERSION "6.0.0")

find_package(ECM ${KF_MIN_VERSION} REQUIRED NO_MODULE)
set(CMAKE_MODULE_PATH ${ECM_MODULE_PATH})

# Set before KDECompilerSettings, which otherwise chooses an older standard.
set(CMAKE_CXX_STANDARD 23)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

include(KDEInstallDirs)
include(KDECMakeSettings)
include(KDECompilerSettings NO_POLICY_SCOPE)
include(KDEClangFormat)
include(KDEGitCommitHooks)
include(FeatureSummary)

if(NOT cxx_std_23 IN_LIST CMAKE_CXX_COMPILE_FEATURES)
    message(FATAL_ERROR "${CMAKE_CXX_COMPILER_ID} ${CMAKE_CXX_COMPILER_VERSION} does not support C++23")
endif()

include(ECMQtDeclareLoggingCategory)
find_package(Qt6 ${QT_MIN_VERSION} CONFIG REQUIRED COMPONENTS Core DBus Gui Quick)
find_package(KF6 ${KF_MIN_VERSION} REQUIRED COMPONENTS Config CoreAddons GlobalAccel I18n KCMUtils Notifications)
find_package(Wayland 1.18 REQUIRED COMPONENTS Client)
find_package(WaylandScanner REQUIRED)
find_package(WaylandProtocols 1.43 REQUIRED) # The first one with version 2 of ext-idle-notify-v1.
find_package(PkgConfig REQUIRED)
pkg_check_modules(Libdrm REQUIRED IMPORTED_TARGET libdrm)

# Warn only about what was already deprecated in the oldest supported version.
add_compile_definitions(KF_DEPRECATED_WARNINGS_SINCE=0x060000)

add_subdirectory(data)
add_subdirectory(src)
ki18n_install(po)

if(BUILD_TESTING)
    # ECM's appstreamtest validates installed metainfo files. Before installing it checks nothing, so say so.
    if(TEST appstreamtest)
        set_tests_properties(appstreamtest PROPERTIES SKIP_REGULAR_EXPRESSION "Not installed yet, skipping")
    endif()
    add_subdirectory(tests)
endif()

# Product code only: spikes/ is a throwaway proof of concept for phase 5 and keeps its original formatting.
file(GLOB_RECURSE ALL_CLANG_FORMAT_SOURCE_FILES CONFIGURE_DEPENDS
    ${PROJECT_SOURCE_DIR}/src/*.cpp ${PROJECT_SOURCE_DIR}/src/*.h
    ${PROJECT_SOURCE_DIR}/tests/*.cpp ${PROJECT_SOURCE_DIR}/tests/*.h
)
kde_clang_format(${ALL_CLANG_FORMAT_SOURCE_FILES})
kde_configure_git_pre_commit_hook(CHECKS CLANG_FORMAT)

feature_summary(WHAT ALL INCLUDE_QUIET_PACKAGES FATAL_ON_MISSING_REQUIRED_PACKAGES)
