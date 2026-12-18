/*
    SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
    SPDX-License-Identifier: GPL-2.0-or-later
*/

#pragma once

#include "edid.h"

#include <QByteArray>
#include <QList>

namespace OledCare
{

/** Where the type of a display comes from: the layers of docs/SPEC.md, section 5, in order. */
enum class Source {
    User,
    Drm,
    DisplayId,
    Database,
    None,
};

/** The patterns of data/panels.json, which tell known models from the text in their EDID. */
class PanelDatabase
{
public:
    static PanelDatabase builtIn();
    static PanelDatabase fromJson(const QByteArray &json, QString *error = nullptr);

    PanelType lookup(const Edid &edid) const;
    qsizetype size() const;

private:
    struct Entry {
        QString pattern;
        PanelType type;
    };
    QList<Entry> m_entries;
};

/** What the kernel knows about a connector. */
struct Connector {
    QString name; ///< As KWin calls it, e.g. eDP-1.
    QByteArray edid = {};
    PanelType drmType = PanelType::Unknown;

    /**
     * Reads it from sysfs and DRM, as a normal user. A connector that is not there has no EDID and no type.
     * The tests replace the directories with OLEDCARE_SYSFS_DRM and OLEDCARE_DEV_DRI.
     */
    static Connector read(const QString &name);

    /** Identifies the monitor, not the connector: connectors get renumbered. Without an EDID there is nothing better. */
    QString displayId() const;
};

struct Display {
    QString id;
    QString connector;
    QString label = {};
    PanelType type = PanelType::Unknown;
    Source source = Source::None;
    PanelType autoType = PanelType::Unknown; ///< What it would be without the choice of the user.
    Source autoSource = Source::None;

    /** Whether nobody needs to ask the user. */
    bool isConfirmed() const;

    /** @p choice is what the user said about this display, or Unknown. */
    static Display detect(const Connector &connector, PanelType choice, const PanelDatabase &database);
};

QString nameOf(PanelType type);
QString nameOf(Source source);
/** Understands "oled" and "lcd"; anything else is Unknown. */
PanelType panelTypeFromString(const QString &text);

}
