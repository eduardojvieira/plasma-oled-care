#!/bin/sh
# SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
# SPDX-License-Identifier: GPL-2.0-or-later
#
# Extracts the messages to translate, as KDE's scripts expect. By hand, from the root of the repository:
#   XGETTEXT="xgettext --from-code=UTF-8 -C --kde -ci18n -ki18n:1 -ki18nc:1c,2 -ki18np:1,2" podir=po sh Messages.sh
#   msgmerge --update --backup=none po/es/plasma_oled_care.po po/plasma_oled_care.pot
$XGETTEXT $(find src -name '*.cpp' | sort) --package-name=plasma-oled-care -o "$podir/plasma_oled_care.pot"
