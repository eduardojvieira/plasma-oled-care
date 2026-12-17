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

# RN6: sharp text at every supported scale. Uses the spike effect until phase 1 brings src/effect.
foreach(scale 1 1.25 1.5 2)
    oledcare_add_nested_test(spike-js.scale-${scale}
        COMMAND ${CMAKE_CURRENT_SOURCE_DIR}/check-js.py
        ENVIRONMENT "EFFECT=${PROJECT_SOURCE_DIR}/spikes/effect-js;SCALE=${scale}"
    )
endforeach()

# Runs after every nested test, even when only some were selected, and fails if any of their processes survived.
add_test(NAME nested.leftovers COMMAND ${CMAKE_CURRENT_SOURCE_DIR}/leftovers.sh ${OLEDCARE_NESTED_TAG})
set_tests_properties(nested.leftovers PROPERTIES
    FIXTURES_CLEANUP nested
    TIMEOUT 30
    LABELS nested
)
