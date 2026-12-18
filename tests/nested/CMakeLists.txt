# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later

# Tests in a virtual KWin, through run-nested.sh. Each run has its own sandbox, session bus and Wayland socket,
# so they are safe with ctest -j. They report "Skipped" (exit 77) when a tool they need is missing.
# Run only these with: ctest -L nested

# Groups this build tree's sandboxes, so that the cleanup below never touches other runs.
string(SHA1 _hash "${CMAKE_BINARY_DIR}")
string(SUBSTRING "${_hash}" 0 10 _hash)
set(OLEDCARE_NESTED_TAG "ctest-${_hash}")

# Only the Qt 6 tool: a qml found elsewhere in PATH may belong to Qt 5.
find_program(OLEDCARE_QML_RUNTIME qml HINTS "${QT6_INSTALL_PREFIX}/${QT6_INSTALL_BINS}" NO_DEFAULT_PATH)
set(_environment "OLEDCARE_NESTED_TAG=${OLEDCARE_NESTED_TAG}")
if(OLEDCARE_QML_RUNTIME)
    list(APPEND _environment "QML_RUNTIME=${OLEDCARE_QML_RUNTIME}")
endif()

# oledcare_add_nested_test(<name> COMMAND <command> [args...] [ENVIRONMENT <VAR=value>...])
function(oledcare_add_nested_test name)
    cmake_parse_arguments(PARSE_ARGV 1 arg "" "" "COMMAND;ENVIRONMENT")
    add_test(NAME nested.${name} COMMAND ${CMAKE_CURRENT_SOURCE_DIR}/run-nested.sh ${arg_COMMAND})
    list(APPEND _environment ${arg_ENVIRONMENT})
    set_tests_properties(nested.${name} PROPERTIES
        ENVIRONMENT "${_environment}"
        SKIP_RETURN_CODE 77
        TIMEOUT 180
        LABELS nested
        FIXTURES_REQUIRED nested
    )
endfunction()

# A C++ effect for the tests, loaded with PLUGINS=${OLEDCARE_TEST_PLUGINS}.
set(OLEDCARE_TEST_PLUGINS ${CMAKE_CURRENT_BINARY_DIR}/plugins)
add_subdirectory(framecounter)

oledcare_add_nested_test(isolation COMMAND ${CMAKE_CURRENT_SOURCE_DIR}/check-isolation.py)

# oledcare_add_effect_test(<name> [ENVIRONMENT <VAR=value>...]): runs check-<name>.py with the JS effect loaded.
# A suffix after a dot only tells apart several runs of the same script.
function(oledcare_add_effect_test name)
    cmake_parse_arguments(PARSE_ARGV 1 arg "" "" "ENVIRONMENT")
    string(REGEX REPLACE "[.].*" "" script "${name}")
    oledcare_add_nested_test(effect.${name}
        COMMAND ${CMAKE_CURRENT_SOURCE_DIR}/check-${script}.py
        ENVIRONMENT "EFFECT=${PROJECT_SOURCE_DIR}/src/effect" ${arg_ENVIRONMENT}
    )
endfunction()

foreach(scale 1 1.25 1.5 2)
    oledcare_add_effect_test(panel.scale-${scale} ENVIRONMENT SCALE=${scale})
endforeach()
oledcare_add_effect_test(shift)
oledcare_add_effect_test(rescale)
oledcare_add_effect_test(hover)
oledcare_add_effect_test(outputs ENVIRONMENT OUTPUTS=2)
oledcare_add_effect_test(target ENVIRONMENT OUTPUTS=2)
oledcare_add_effect_test(fullscreen ENVIRONMENT OUTPUTS=2)
oledcare_add_effect_test(guard ENVIRONMENT OUTPUTS=2)
oledcare_add_effect_test(lifecycle)
oledcare_add_effect_test(activities ENVIRONMENT PLASMA=1)
if(TARGET framecounter)
    oledcare_add_effect_test(idle ENVIRONMENT PLUGINS=${OLEDCARE_TEST_PLUGINS})
else()
    oledcare_add_effect_test(idle)
endif()

# The same with the panel of a real plasmashell, which can hide, float and be translucent. Skipped without plasmashell
# or without a bwrap that works.
foreach(name panel hiding blur guard idle)
    foreach(scale 1 1.5)
        set(_plugins "")
        if(TARGET framecounter)
            set(_plugins PLUGINS=${OLEDCARE_TEST_PLUGINS})
        endif()
        oledcare_add_nested_test(plasma.${name}.scale-${scale}
            COMMAND ${CMAKE_CURRENT_SOURCE_DIR}/check-plasma-${name}.py
            ENVIRONMENT PLASMA=1 SCALE=${scale} "EFFECT=${PROJECT_SOURCE_DIR}/src/effect" ${_plugins}
        )
        set_tests_properties(nested.plasma.${name}.scale-${scale} PROPERTIES TIMEOUT 600)
    endforeach()
endforeach()

# oledcare_add_daemon_test(<suffix> [ARGUMENTS <args>...] [ENVIRONMENT <VAR=value>...]): runs check-daemon<suffix>.py with
# the daemon, oledcarectl and the JS effect. A suffix after a dot only tells apart several runs of the same script.
function(oledcare_add_daemon_test name)
    cmake_parse_arguments(PARSE_ARGV 1 arg "" "" "ARGUMENTS;ENVIRONMENT")
    string(REGEX REPLACE "[.].*" "" script "${name}")
    oledcare_add_nested_test(daemon${name}
        COMMAND ${CMAKE_CURRENT_SOURCE_DIR}/check-daemon${script}.py ${arg_ARGUMENTS}
        ENVIRONMENT "EFFECT=${PROJECT_SOURCE_DIR}/src/effect" "OLEDCARE_BIN=$<TARGET_FILE_DIR:oledcared>" ${arg_ENVIRONMENT}
    )
endfunction()

set(_plugins "")
if(TARGET framecounter)
    set(_plugins PLUGINS=${OLEDCARE_TEST_PLUGINS})
endif()
add_library(suspendedclock MODULE suspendedclock.c)
oledcare_add_daemon_test("" ENVIRONMENT OUTPUTS=2 "OLEDCARE_SUSPENDED_CLOCK=$<TARGET_FILE:suspendedclock>")
oledcare_add_daemon_test(-guard ENVIRONMENT ${_plugins})
oledcare_add_daemon_test(-api)
oledcare_add_daemon_test(-recovery ARGUMENTS ${CMAKE_COMMAND} ${CMAKE_BINARY_DIR} ${KDE_INSTALL_SYSTEMDUSERUNITDIR})
oledcare_add_daemon_test(-effect.unsupported ARGUMENTS unsupported ENVIRONMENT NO_GPU=1)
oledcare_add_daemon_test(-effect.not-installed ARGUMENTS not-installed ENVIRONMENT EFFECT=)
oledcare_add_daemon_test(-wakeups)
# RF7. KWin only handles keys without --no-global-shortcuts, as with PLASMA=1.
oledcare_add_daemon_test(-shortcut)
oledcare_add_daemon_test(-shortcut.keys ENVIRONMENT PLASMA=1)
oledcare_add_daemon_test(-question ENVIRONMENT OUTPUTS=2)
oledcare_add_daemon_test(-latency)
set_tests_properties(nested.daemon-latency PROPERTIES RUN_SERIAL TRUE)
# The audit (RF6) moves the clocks of the daemon forward, to see a day go by.
add_library(movedclock MODULE fixtures/movedclock.c)
oledcare_add_daemon_test(-audit ENVIRONMENT "OLEDCARE_MOVED_CLOCK_LIBRARY=$<TARGET_FILE:movedclock>")
oledcare_add_daemon_test(-audit.displays ARGUMENTS displays
    ENVIRONMENT OUTPUTS=2 "OLEDCARE_MOVED_CLOCK_LIBRARY=$<TARGET_FILE:movedclock>")
set_tests_properties(nested.daemon-audit nested.daemon-audit.displays PROPERTIES TIMEOUT 300)
# Its panels, with a real plasmashell.
oledcare_add_nested_test(plasma.audit
    COMMAND ${CMAKE_CURRENT_SOURCE_DIR}/check-plasma-audit.py
    ENVIRONMENT PLASMA=1 "EFFECT=${PROJECT_SOURCE_DIR}/src/effect" "OLEDCARE_BIN=$<TARGET_FILE_DIR:oledcared>"
)
set_tests_properties(nested.plasma.audit PROPERTIES TIMEOUT 600)

# The module and the applet, used with the keyboard and read through AT-SPI. In English: the tests look for its strings.
set(_ui "OLEDCARE_KCM=$<TARGET_FILE:kcm_oledcare>" "OLEDCARE_APPLET=$<TARGET_PROPERTY:applet,PACKAGE_DIR>" LANGUAGE=en
    LC_ALL=C.UTF-8)
oledcare_add_nested_test(ui.keyboard COMMAND ${CMAKE_CURRENT_SOURCE_DIR}/check-ui-keyboard.py ENVIRONMENT ${_ui})
# With a real screen reader, where there is one.
oledcare_add_nested_test(ui.orca COMMAND ${CMAKE_CURRENT_SOURCE_DIR}/check-ui-orca.py ENVIRONMENT ${_ui})
oledcare_add_nested_test(ui.spanish COMMAND ${CMAKE_CURRENT_SOURCE_DIR}/check-ui-spanish.py ENVIRONMENT ${_ui}
    "OLEDCARE_CATALOG=${CMAKE_BINARY_DIR}/locale/es/LC_MESSAGES/plasma_oled_care.mo")
oledcare_add_nested_test(ui.preview
    COMMAND ${CMAKE_CURRENT_SOURCE_DIR}/check-kcm-preview.py
    ENVIRONMENT ${_ui} "EFFECT=${PROJECT_SOURCE_DIR}/src/effect" "OLEDCARE_BIN=$<TARGET_FILE_DIR:oledcared>"
)
oledcare_add_nested_test(plasma.applet COMMAND ${CMAKE_CURRENT_SOURCE_DIR}/check-plasma-applet.py ENVIRONMENT PLASMA=1 ${_ui})
# Waits twice for the cache of KPackage, 20 s.
oledcare_add_nested_test(plasma.tray COMMAND ${CMAKE_CURRENT_SOURCE_DIR}/check-plasma-tray.py ENVIRONMENT PLASMA=1 ${_ui})
set_tests_properties(nested.plasma.tray PROPERTIES TIMEOUT 300)

# Installs everything into a temporary prefix and uses it from there.
oledcare_add_nested_test(install
    COMMAND ${CMAKE_CURRENT_SOURCE_DIR}/check-install.py
        ${CMAKE_COMMAND} ${CMAKE_BINARY_DIR} ${KDE_INSTALL_DATADIR} ${KDE_INSTALL_SYSTEMDUSERUNITDIR}
)

# Typing OLED in the application launcher of a real plasmashell finds the module: under a prefix of the user, with the
# component externalmodule, and as a package installs it.
foreach(layout user package)
    oledcare_add_nested_test(plasma.launcher.${layout}
        COMMAND ${CMAKE_CURRENT_SOURCE_DIR}/check-plasma-launcher.py ${layout}
            ${CMAKE_COMMAND} ${CMAKE_BINARY_DIR} ${KDE_INSTALL_DATADIR} ${KDE_INSTALL_PLUGINDIR}
        ENVIRONMENT PLASMA=1 LANGUAGE=en LC_ALL=C.UTF-8
    )
    set_tests_properties(nested.plasma.launcher.${layout} PROPERTIES TIMEOUT 300)
endforeach()

# Runs after every nested test, even when only some were selected, and fails if any of their processes survived.
add_test(NAME nested.leftovers COMMAND ${CMAKE_CURRENT_SOURCE_DIR}/leftovers.sh ${OLEDCARE_NESTED_TAG})
set_tests_properties(nested.leftovers PROPERTIES
    FIXTURES_CLEANUP nested
    TIMEOUT 30
    LABELS nested
)
