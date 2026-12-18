# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later

# The module of System Settings with a fake systemd, inside run-nested.sh: its session bus is the only place where the
# fake may take the name of systemd. Run them with the other nested tests: ctest -L nested

find_package(Qt6 ${QT_MIN_VERSION} CONFIG REQUIRED COMPONENTS Test)

# oledcare_add_nested_test() takes run-nested.sh from the directory that calls it: these take its settings instead.
set(_nested ${PROJECT_SOURCE_DIR}/tests/nested)
get_directory_property(_environment DIRECTORY ${_nested} DEFINITION _environment)

# oledcare_add_kcm_test(<name> <command> [args...])
function(oledcare_add_kcm_test name)
    add_test(NAME nested.kcm.${name} COMMAND ${_nested}/run-nested.sh ${ARGN})
    set_tests_properties(nested.kcm.${name} PROPERTIES
        ENVIRONMENT "${_environment};OLEDCARE_KCM=$<TARGET_FILE:kcm_oledcare>"
        SKIP_RETURN_CODE 77
        TIMEOUT 180
        LABELS nested
        FIXTURES_REQUIRED nested
    )
endfunction()

add_executable(servicetest servicetest.cpp ${PROJECT_SOURCE_DIR}/src/kcm/service.cpp)
target_include_directories(servicetest PRIVATE ${PROJECT_SOURCE_DIR}/src/kcm)
target_compile_definitions(servicetest PRIVATE FAKESYSTEMD="${_nested}/fakesystemd.py")
target_link_libraries(servicetest Qt6::DBus Qt6::Test KF6::I18n)
oledcare_add_kcm_test(service-control $<TARGET_FILE:servicetest>)
oledcare_add_kcm_test(service ${_nested}/check-kcm-service.py)
