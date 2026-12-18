/*
    SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
    SPDX-License-Identifier: GPL-2.0-or-later
*/

#include "display.h"

#include "drmpaneltype.h"
#include "logging.h"

#include <QCryptographicHash>
#include <QDir>
#include <QFile>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QRegularExpression>

using namespace Qt::StringLiterals;

namespace OledCare
{

static std::optional<Edid> parseEdid(const QByteArray &data)
{
    return Edid::parse({reinterpret_cast<const quint8 *>(data.constData()), size_t(data.size())});
}

PanelDatabase PanelDatabase::builtIn()
{
    QFile file(u":/oledcare/panels.json"_s);
    if (!file.open(QIODevice::ReadOnly)) {
        qCWarning(OLEDCARE) << "The database of panels is missing";
        return {};
    }
    QString error;
    const PanelDatabase database = fromJson(file.readAll(), &error);
    if (!error.isEmpty()) {
        qCWarning(OLEDCARE) << "The database of panels is not valid:" << error;
    }
    return database;
}

PanelDatabase PanelDatabase::fromJson(const QByteArray &json, QString *error)
{
    const auto fail = [error](const QString &reason) {
        if (error) {
            *error = reason;
        }
        return PanelDatabase();
    };
    QJsonParseError parseError;
    const QJsonDocument document = QJsonDocument::fromJson(json, &parseError);
    if (parseError.error != QJsonParseError::NoError) {
        return fail(parseError.errorString());
    }
    PanelDatabase database;
    const QJsonArray panels = document.object().value("panels"_L1).toArray();
    for (const QJsonValue &panel : panels) {
        const Entry entry{panel["match"_L1].toString(), panelTypeFromString(panel["type"_L1].toString())};
        if (entry.pattern.isEmpty() || entry.type == PanelType::Unknown) {
            return fail(u"an entry has no valid \"match\" and \"type\""_s);
        }
        database.m_entries += entry;
    }
    return database;
}

PanelType PanelDatabase::lookup(const Edid &edid) const
{
    const QStringList texts = edid.texts + QStringList{edid.name};
    for (const Entry &entry : m_entries) {
        const auto pattern = QRegularExpression::fromWildcard(entry.pattern, Qt::CaseInsensitive);
        for (const QString &text : texts) {
            if (pattern.match(text).hasMatch()) {
                return entry.type;
            }
        }
    }
    return PanelType::Unknown;
}

qsizetype PanelDatabase::size() const
{
    return m_entries.size();
}

Connector Connector::read(const QString &name)
{
    Connector connector{.name = name, .edid = {}, .drmType = PanelType::Unknown};
    const QDir root(qEnvironmentVariable("OLEDCARE_SYSFS_DRM", u"/sys/class/drm"_s));
    // With two GPUs, both can have a connector with this name: the one in use is the one with a monitor.
    static const QRegularExpression card(u"^(card\\d+)-(.*)$"_s);
    const QStringList entries = root.entryList({u"card*"_s}, QDir::AllEntries | QDir::NoDotAndDotDot, QDir::Name);
    for (const QString &entry : entries) {
        const auto match = card.match(entry);
        if (!match.hasMatch() || match.captured(2) != name) {
            continue;
        }
        const auto contents = [&root, &entry](QLatin1StringView attribute) {
            QFile file(root.filePath(entry + u'/' + attribute));
            constexpr qint64 largestEdid = 256 * 128;
            return file.open(QIODevice::ReadOnly) ? file.read(largestEdid) : QByteArray();
        };
        connector.edid = contents("edid"_L1);
        if (!connector.edid.isEmpty()) {
            const QDir devices(qEnvironmentVariable("OLEDCARE_DEV_DRI", u"/dev/dri"_s));
            bool ok = false;
            const uint id = contents("connector_id"_L1).trimmed().toUInt(&ok);
            if (ok) {
                connector.drmType = Drm::panelType(devices.filePath(match.captured(1)), id);
            }
            break;
        }
    }
    return connector;
}

QString Connector::displayId() const
{
    if (edid.isEmpty()) {
        return u"connector:"_s + name;
    }
    return QString::fromLatin1(QCryptographicHash::hash(edid, QCryptographicHash::Sha256).toHex().first(16));
}

bool Display::isConfirmed() const
{
    return source == Source::User || source == Source::Drm || source == Source::DisplayId;
}

Display Display::detect(const Connector &connector, PanelType choice, const PanelDatabase &database)
{
    Display display{.id = connector.displayId(), .connector = connector.name, .label = connector.name};
    const std::optional<Edid> edid = parseEdid(connector.edid);
    if (edid) {
        const QString model = !edid->name.isEmpty() ? edid->name : edid->texts.value(0);
        display.label = model.isEmpty() ? edid->manufacturer : edid->manufacturer + u' ' + model;
    }
    const auto settle = [&display](PanelType type, Source source) {
        if (type == PanelType::Unknown) {
            return false;
        }
        display.autoType = type;
        display.autoSource = source;
        return true;
    };
    settle(connector.drmType, Source::Drm) || (edid && (settle(edid->declared, Source::DisplayId) || settle(database.lookup(*edid), Source::Database)));
    const bool chosen = choice != PanelType::Unknown;
    display.type = chosen ? choice : display.autoType;
    display.source = chosen ? Source::User : display.autoSource;
    return display;
}

QString nameOf(PanelType type)
{
    switch (type) {
    case PanelType::Oled:
        return u"oled"_s;
    case PanelType::Lcd:
        return u"lcd"_s;
    case PanelType::Unknown:
        break;
    }
    return u"unknown"_s;
}

QString nameOf(Source source)
{
    switch (source) {
    case Source::User:
        return u"user"_s;
    case Source::Drm:
        return u"drm"_s;
    case Source::DisplayId:
        return u"displayid"_s;
    case Source::Database:
        return u"database"_s;
    case Source::None:
        break;
    }
    return u"none"_s;
}

PanelType panelTypeFromString(const QString &text)
{
    if (text.compare("oled"_L1, Qt::CaseInsensitive) == 0) {
        return PanelType::Oled;
    }
    if (text.compare("lcd"_L1, Qt::CaseInsensitive) == 0) {
        return PanelType::Lcd;
    }
    return PanelType::Unknown;
}

}
