/*
    SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
    SPDX-License-Identifier: GPL-2.0-or-later
*/

#include "settings.h"
#include "effect.h"

#include <KConfigGroup>

#include <QStandardPaths>
#include <QTemporaryDir>
#include <QTest>
#include <QXmlStreamReader>

using namespace OledCare;
using namespace Qt::StringLiterals;

// Each test starts without any configuration. Nothing here talks to KWin.
class SettingsTest : public QObject
{
    Q_OBJECT

private Q_SLOTS:
    void init();
    void testContractWithEffect();
    void testWriteOnlyChanges();
    void testImport();
    void testImportNothing();
    void testDisplayType();

private:
    QString path(const QString &name) const
    {
        return QStandardPaths::writableLocation(QStandardPaths::GenericConfigLocation) + u'/' + name;
    }
};

void SettingsTest::init()
{
    QFile::remove(path(u"kwinrc"_s));
    QFile::remove(path(u"plasmaoledcarerc"_s));
    KSharedConfig::openConfig(u"plasmaoledcarerc"_s)->reparseConfiguration();
}

void SettingsTest::testContractWithEffect()
{
    QFile file(QFINDTESTDATA("../../src/effect/contents/config/main.xml"));
    QVERIFY(file.open(QIODevice::ReadOnly));
    QVariantMap schema;
    QXmlStreamReader reader(&file);
    QString name;
    while (!reader.atEnd()) {
        if (reader.readNextStartElement()) {
            if (reader.name() == "entry"_L1) {
                name = reader.attributes().value("name"_L1).toString();
            } else if (reader.name() == "default"_L1) {
                schema.insert(name, reader.readElementText());
            }
        }
    }
    QVERIFY(schema.size() > 10);

    const QVariantMap parameters = Settings().effectParameters();
    for (const auto &[key, value] : parameters.asKeyValueRange()) {
        QVERIFY2(schema.contains(key), qPrintable(u"the effect does not read "_s + key));
        QCOMPARE(value.toString(), schema.take(key).toString());
    }
    // What is left is not for the user to choose.
    QCOMPARE(schema.keys(), (QStringList{u"Outputs"_s, u"ShiftStepOverride"_s, u"Stage"_s}));
}

void SettingsTest::testWriteOnlyChanges()
{
    KConfig other(u"kwinrc"_s, KConfig::SimpleConfig);
    other.group(u"Plugins"_s).writeEntry("blurEnabled", false);
    other.sync();

    QVERIFY(Effect::write({{u"PanelDim"_s, 0.6}, {u"Outputs"_s, QString()}}));
    QVERIFY(!Effect::write({{u"PanelDim"_s, 0.6}, {u"Outputs"_s, QString()}}));
    QVERIFY(Effect::write({{u"PanelDim"_s, 0.7}}));
    const auto config = Effect::openConfig();
    QCOMPARE(config->group(Effect::s_group).readEntry("PanelDim"), u"0.7"_s);
    QCOMPARE(config->group(u"Plugins"_s).readEntry("blurEnabled", true), false);

    Settings settings;
    QVERIFY(Effect::reset(settings));
    QVERIFY(!Effect::openConfig()->hasGroup(Effect::s_group));
    QCOMPARE(Effect::openConfig()->group(u"Plugins"_s).readEntry("blurEnabled", true), false);
}

void SettingsTest::testImport()
{
    const auto write = [](double panelDim) {
        Effect::write({
            {u"Outputs"_s, u"DP-9, HDMI-A-9"_s},
            {u"PanelDim"_s, panelDim},
            {u"TargetDim"_s, 7.5}, // The effect would take it as 1.0.
            {u"ShiftEnabled"_s, false},
            {u"ShiftStepOverride"_s, 5}, // Only for tests: it would stop the shift for ever.
            {u"Stage"_s, 1},
        });
    };
    write(0.3);
    {
        Settings settings;
        settings.importEffectKeys();
        const QVariantMap parameters = settings.effectParameters();
        QCOMPARE(parameters[u"PanelDim"_s], 0.3);
        QCOMPARE(parameters[u"TargetDim"_s], 1.0);
        QCOMPARE(parameters[u"ShiftEnabled"_s], false);
        QCOMPARE(parameters[u"FadeMs"_s], 150);
        QVERIFY(!parameters.contains(u"ShiftStepOverride"_s));
        QCOMPARE(settings.displayType(u"connector:DP-9"_s), PanelType::Oled);
        QCOMPARE(settings.displayType(u"connector:HDMI-A-9"_s), PanelType::Oled);
    }
    // From now on those keys are the daemon's.
    write(0.9);
    Settings settings;
    settings.importEffectKeys();
    QCOMPARE(settings.effectParameters()[u"PanelDim"_s], 0.3);

    // A reset takes care of them too, for whoever never ran the daemon.
    QFile::remove(path(u"plasmaoledcarerc"_s));
    KSharedConfig::openConfig(u"plasmaoledcarerc"_s)->reparseConfiguration();
    Settings fresh;
    QVERIFY(Effect::reset(fresh));
    QCOMPARE(fresh.effectParameters()[u"PanelDim"_s], 0.9);
}

void SettingsTest::testImportNothing()
{
    Settings settings;
    settings.importEffectKeys();
    QVERIFY(settings.effectKeysImported());
    QCOMPARE(settings.effectParameters()[u"PanelDim"_s], 0.6);
}

void SettingsTest::testDisplayType()
{
    Settings settings;
    QCOMPARE(settings.displayType(u"abc"_s), PanelType::Unknown);
    settings.setDisplayType(u"abc"_s, PanelType::Lcd, u"DEL U2723"_s);
    QCOMPARE(settings.displayType(u"abc"_s), PanelType::Lcd);
    settings.setDisplayType(u"abc"_s, PanelType::Unknown, {});
    QCOMPARE(settings.displayType(u"abc"_s), PanelType::Unknown);
}

int main(int argc, char **argv)
{
    QTemporaryDir directory;
    qputenv("XDG_CONFIG_HOME", directory.path().toUtf8());
    qputenv("XDG_CONFIG_DIRS", directory.path().toUtf8());
    qputenv("OLEDCARE_SYSFS_DRM", directory.path().toUtf8());
    qputenv("DBUS_SESSION_BUS_ADDRESS", "unix:path=/nonexistent"); // Away from the KWin of whoever runs this.
    QCoreApplication app(argc, argv);
    SettingsTest test;
    return QTest::qExec(&test, argc, argv);
}

#include "settingstest.moc"
