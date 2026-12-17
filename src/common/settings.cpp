/*
    SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
    SPDX-License-Identifier: GPL-2.0-or-later
*/

#include "settings.h"

#include "effect.h"
#include "logging.h"

#include <KConfigGroup>

using namespace Qt::StringLiterals;

namespace OledCare
{

Settings::Settings()
    : SettingsBase(KSharedConfig::openConfig(u"plasmaoledcarerc"_s))
{
}

PanelType Settings::displayType(const QString &id) const
{
    return panelTypeFromString(config()->group(u"Displays"_s).group(id).readEntry("Type", QString()));
}

void Settings::setDisplayType(const QString &id, PanelType type, const QString &label)
{
    KConfigGroup group = config()->group(u"Displays"_s).group(id);
    if (type == PanelType::Unknown) {
        group.deleteGroup();
    } else {
        group.writeEntry("Type", nameOf(type));
        group.writeEntry("Label", label); // Only so that a person can tell them apart.
    }
    group.sync();
}

QVariantMap Settings::effectParameters() const
{
    QVariantMap parameters;
    for (const KConfigSkeletonItem *item : items()) {
        if (item->group() == "Effect"_L1) {
            parameters.insert(item->key(), item->property());
        }
    }
    return parameters;
}

void Settings::importEffectKeys()
{
    if (effectKeysImported()) {
        return;
    }
    const auto config = Effect::openConfig();
    const KConfigGroup written = config->group(Effect::s_group);
    for (KConfigSkeletonItem *item : items()) {
        if (item->group() == "Effect"_L1 && written.hasKey(item->key())) {
            item->setProperty(written.readEntry(item->key(), item->property()));
            qCInfo(OLEDCARE) << "Imported from kwinrc:" << item->key() << "=" << item->property().toString();
        }
    }
    const QStringList outputs = written.readEntry("Outputs", QStringList());
    for (const QString &name : outputs) {
        const Display display = Display::detect(Connector::read(name.trimmed()), PanelType::Oled, {});
        qCInfo(OLEDCARE) << "Imported from kwinrc: the display on" << display.connector << "is OLED";
        setDisplayType(display.id, display.type, display.label);
    }
    setEffectKeysImported(true);
    save();
    load(); // Puts the values within their limits.
}

}
