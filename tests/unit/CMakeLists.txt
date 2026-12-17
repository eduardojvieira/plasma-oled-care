# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later

find_package(Qt6 ${QT_MIN_VERSION} CONFIG REQUIRED COMPONENTS Test)
include(ECMAddTests)

ecm_add_test(settingstest.cpp TEST_NAME unit.settings LINK_LIBRARIES oledcare_common Qt6::Test)
ecm_add_test(displaytest.cpp TEST_NAME unit.display LINK_LIBRARIES oledcare_common Qt6::Test)

# An EDID comes from the display: a corrupt one must not make anything read where it should not. The sanitizers only see
# what is built with them, so this has its own copy of the sources, whatever the build type is.
set(_common ${PROJECT_SOURCE_DIR}/src/common)
ecm_add_test(displaytest.cpp ${_common}/display.cpp ${_common}/drmpaneltype.cpp ${_common}/edid.cpp
    TEST_NAME unit.display.sanitized
    LINK_LIBRARIES oledcare_common Qt6::Test PkgConfig::Libdrm
)
target_compile_options(unit.display.sanitized PRIVATE -fsanitize=address,undefined -fno-sanitize-recover=all -fno-omit-frame-pointer)
target_link_options(unit.display.sanitized PRIVATE -fsanitize=address,undefined)
