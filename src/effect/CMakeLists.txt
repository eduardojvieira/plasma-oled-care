# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later

# A scripted effect: nothing to build. Its own component lets the tests and users install only the effect.
install(FILES metadata.json DESTINATION ${KDE_INSTALL_DATADIR}/kwin/effects/oledcare COMPONENT effect)
install(DIRECTORY contents DESTINATION ${KDE_INSTALL_DATADIR}/kwin/effects/oledcare COMPONENT effect)
