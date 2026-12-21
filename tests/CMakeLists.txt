# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later

add_subdirectory(unit)
add_subdirectory(nested)
add_subdirectory(kcm)

# The version is also written by hand in the packaging and in two metadata files.
add_test(NAME versions COMMAND ${CMAKE_CURRENT_SOURCE_DIR}/check-versions.sh ${PROJECT_VERSION} ${PROJECT_SOURCE_DIR})
