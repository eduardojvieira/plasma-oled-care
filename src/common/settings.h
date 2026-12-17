/*
    SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
    SPDX-License-Identifier: GPL-2.0-or-later
*/

#pragma once

#include "display.h"
#include "settingsbase.h"

namespace OledCare
{

/** plasmaoledcarerc: what the user wants. The parameters of the effect, in kwinrc, are derived from it. */
class Settings : public SettingsBase
{
public:
    Settings();

    /** What the user said about a display, or Unknown. @p id is Display::id. */
    PanelType displayType(const QString &id) const;
    void setDisplayType(const QString &id, PanelType type, const QString &label);

    /** The parameters of the effect that come straight from here, by name. */
    QVariantMap effectParameters() const;

    /**
     * Before the daemon, the effect was configured by hand in kwinrc. Takes those values the first time, as if the user had
     * chosen them here, and never again: from then on, the daemon is the only one that writes that group.
     */
    void importEffectKeys();
};

}
