/*
    SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
    SPDX-License-Identifier: GPL-2.0-or-later
*/

#pragma once

#include <QString>
#include <QStringList>

#include <optional>
#include <span>

namespace OledCare
{

enum class PanelType {
    Unknown,
    Lcd,
    Oled,
};

/** What the detection needs from the EDID of a display. The data comes from the display, so none of it is trusted. */
struct Edid {
    QString manufacturer = {}; ///< The three-letter code, e.g. SDC.
    QString name = {}; ///< The display product name descriptor. Laptop panels often have none.
    QStringList texts = {}; ///< The free text descriptors. Laptop panels put their model here.
    PanelType declared = PanelType::Unknown; ///< The technology in a DisplayID 2.x extension.

    /** Returns nothing if the base block is missing or corrupt. Ignores corrupt extensions. */
    static std::optional<Edid> parse(std::span<const quint8> data);
};

}
