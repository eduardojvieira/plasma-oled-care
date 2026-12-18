#!/bin/sh
# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later
#
# Extracts the messages to translate, as KDE's scripts expect. By hand, from the root of the repository:
#   XGETTEXT="xgettext --from-code=UTF-8 -C --kde -ci18n -ki18n:1 -ki18nc:1c,2 -ki18np:1,2 -ki18nd:2 -ki18ndc:2c,3 -ki18ndp:2,3" podir=po sh Messages.sh
#   msgmerge --update --backup=none po/es/plasma_oled_care.po po/plasma_oled_care.pot
# The QML and JavaScript of the module and the applet use i18nd("plasma_oled_care", ...): one catalog for everything.
$XGETTEXT $(find src -name '*.cpp' -o -name '*.qml' -o -name '*.js' | sort) --package-name=plasma-oled-care -o "$podir/plasma_oled_care.pot"
