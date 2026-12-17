/*
    SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
    SPDX-License-Identifier: GPL-2.0-or-later
*/

#include "display.h"

#include <QDir>
#include <QTemporaryDir>
#include <QTest>

#include <random>
#include <vector>

using namespace OledCare;
using namespace Qt::StringLiterals;

// This test is also built with ASan and UBSan. Each EDID is parsed from a buffer of its exact size, so that they notice any
// read past its end.
static std::optional<Edid> parse(const QByteArray &data)
{
    const std::vector<quint8> exact(data.begin(), data.end());
    return Edid::parse(exact);
}

static QByteArray fixture(const QString &name)
{
    QFile file(QFINDTESTDATA(u"edid/"_s + name));
    return file.open(QIODevice::ReadOnly) ? file.readAll() : QByteArray();
}

static void fixChecksum(QByteArray &edid, qsizetype block)
{
    quint8 sum = 0;
    for (qsizetype i = 0; i < 127; ++i) {
        sum += quint8(edid[block * 128 + i]);
    }
    edid[block * 128 + 127] = char(-sum);
}

class DisplayTest : public QObject
{
    Q_OBJECT

private Q_SLOTS:
    void testDetection_data();
    void testDetection();
    void testOrderOfLayers();
    void testLies_data();
    void testLies();
    void testCorruptBase();
    void testTruncated();
    void testGarbage();
    void testUnprintableText();
    void testDatabase();
    void testInvalidDatabase_data();
    void testInvalidDatabase();
    void testReadConnector();
    void testDisplayId();
};

void DisplayTest::testDetection_data()
{
    QTest::addColumn<QString>("file");
    QTest::addColumn<QString>("label");
    QTest::addColumn<PanelType>("declared");
    QTest::addColumn<PanelType>("type");
    QTest::addColumn<Source>("source");
    QTest::addColumn<bool>("confirmed");

    QTest::newRow("OLED that says so") << u"oled-declared-atna60hu02.bin"_s << u"SDC ATNA60HU02-0"_s << PanelType::Oled << PanelType::Oled << Source::DisplayId
                                       << true;
    QTest::newRow("OLED laptop that does not") << u"oled-undeclared-atna60yv02.bin"_s << u"SDC ATNA60YV02-0"_s << PanelType::Unknown << PanelType::Oled
                                               << Source::Database << false;
    QTest::newRow("OLED monitor that does not") << u"oled-undeclared-aw3423dw.bin"_s << u"DEL Dell AW3423DW"_s << PanelType::Unknown << PanelType::Oled
                                                << Source::Database << false;
    QTest::newRow("LCD that says so") << u"lcd-declared-lq160r1jw02.bin"_s << u"SHP LQ160R1JW02"_s << PanelType::Lcd << PanelType::Lcd << Source::DisplayId
                                      << true;
    QTest::newRow("LCD that does not") << u"lcd-undeclared-dell.bin"_s << u"DEL DELL U2723QE"_s << PanelType::Unknown << PanelType::Unknown << Source::None
                                       << false;
}

void DisplayTest::testDetection()
{
    QFETCH(QString, file);
    const QByteArray data = fixture(file);
    QVERIFY(!data.isEmpty());
    const auto edid = parse(data);
    QVERIFY(edid);
    QTEST(edid->declared, "declared");

    const Display display = Display::detect({.name = u"DP-1"_s, .edid = data}, PanelType::Unknown, PanelDatabase::builtIn());
    QCOMPARE(display.connector, u"DP-1"_s);
    QTEST(display.label, "label");
    QTEST(display.type, "type");
    QTEST(display.source, "source");
    QTEST(display.isConfirmed(), "confirmed");
}

void DisplayTest::testOrderOfLayers()
{
    const PanelDatabase database = PanelDatabase::builtIn();
    Connector connector{.name = u"eDP-1"_s, .edid = fixture(u"oled-declared-atna60hu02.bin"_s), .drmType = PanelType::Lcd};

    const Display byUser = Display::detect(connector, PanelType::Oled, database);
    QCOMPARE(byUser.type, PanelType::Oled);
    QCOMPARE(byUser.source, Source::User);
    const Display byDriver = Display::detect(connector, PanelType::Unknown, database);
    QCOMPARE(byDriver.type, PanelType::Lcd);
    QCOMPARE(byDriver.source, Source::Drm);
    QVERIFY(byDriver.isConfirmed());
    connector.drmType = PanelType::Unknown;
    QCOMPARE(Display::detect(connector, PanelType::Unknown, database).source, Source::DisplayId);

    // The user can correct a model of the database, and say what a display without an EDID is.
    connector.edid = fixture(u"oled-undeclared-atna60yv02.bin"_s);
    QCOMPARE(Display::detect(connector, PanelType::Lcd, database).type, PanelType::Lcd);
    connector.edid.clear();
    QCOMPARE(Display::detect(connector, PanelType::Unknown, database).type, PanelType::Unknown);
    QCOMPARE(Display::detect(connector, PanelType::Oled, database).type, PanelType::Oled);
}

void DisplayTest::testLies_data()
{
    QTest::addColumn<int>("offset");
    QTest::addColumn<int>("value");
    QTest::addColumn<bool>("fixSums");
    // Inside the first extension, which starts at 128: 130 is the length of the section, 133 its first data block.
    QTest::newRow("wrong checksum of the section") << 160 << 0x55 << false;
    QTest::newRow("wrong checksum of the extension") << 255 << 0x55 << false;
    QTest::newRow("section longer than the extension") << 130 << 0xff << true;
    QTest::newRow("section that reaches the checksum") << 130 << 0x7a << true;
    QTest::newRow("data block longer than the section") << 135 << 0xff << true;
    QTest::newRow("other version of DisplayID") << 129 << 0x12 << true;
    QTest::newRow("other extension") << 128 << 0x02 << true;
}

void DisplayTest::testLies()
{
    QFETCH(int, offset);
    QFETCH(int, value);
    QFETCH(bool, fixSums);
    QByteArray data = fixture(u"oled-declared-atna60hu02.bin"_s);
    data[offset] = char(value);
    if (fixSums) {
        // The checksum of the section too, if it fits: only the lie must be wrong.
        const int end = 133 + quint8(data[130]);
        if (end < 255) {
            quint8 sum = 0;
            for (int i = 129; i < end; ++i) {
                sum += quint8(data[i]);
            }
            data[end] = char(-sum);
        }
        fixChecksum(data, 1);
    }
    const auto edid = parse(data);
    QVERIFY(edid); // The base block is still good.
    QCOMPARE(edid->declared, PanelType::Unknown);
}

void DisplayTest::testCorruptBase()
{
    const QByteArray good = fixture(u"oled-declared-atna60hu02.bin"_s);
    QByteArray header = good;
    header[0] = 1;
    fixChecksum(header, 0);
    QByteArray checksum = good;
    checksum[60] = char(checksum[60] + 1);
    for (const QByteArray &data : {header, checksum, QByteArray(384, '\0'), QByteArray(384, '\xff')}) {
        QVERIFY(!parse(data));
        // It still is the same display every time, so the user can say what it is.
        const Connector connector{.name = u"DP-1"_s, .edid = data};
        const Display display = Display::detect(connector, PanelType::Unknown, PanelDatabase::builtIn());
        QCOMPARE(display.type, PanelType::Unknown);
        QCOMPARE(display.label, u"DP-1"_s);
        QCOMPARE(display.id, connector.displayId());
    }
}

void DisplayTest::testTruncated()
{
    for (const auto &file : {u"oled-declared-atna60hu02.bin"_s, u"oled-undeclared-atna60yv02.bin"_s}) {
        const QByteArray whole = fixture(file);
        QVERIFY(!whole.isEmpty());
        for (qsizetype size = 0; size < whole.size(); ++size) {
            const auto edid = parse(whole.first(size));
            QCOMPARE(edid.has_value(), size >= 128);
            QVERIFY(!edid || size >= 256 || edid->declared == PanelType::Unknown);
        }
    }
}

void DisplayTest::testGarbage()
{
    std::mt19937 random(20261217); // Always the same, so that a failure can be repeated.
    const QByteArray good = fixture(u"oled-declared-atna60hu02.bin"_s);
    QVERIFY(!good.isEmpty());
    for (int round = 0; round < 50000; ++round) {
        QByteArray data = good;
        for (int changes = 1 + int(random() % 8); changes > 0; --changes) {
            data[qsizetype(random() % quint32(data.size()))] = char(random());
        }
        if (round % 4 != 0) { // Otherwise the checksums would stop almost everything.
            data.replace(0, 8, good.first(8));
            data[130] = char(random() % 130);
            for (qsizetype block = 0; block < data.size() / 128; ++block) {
                const qsizetype end = block * 128 + 5 + quint8(data[block * 128 + 2]);
                if (block > 0 && end < block * 128 + 127) {
                    quint8 sum = 0;
                    for (qsizetype i = block * 128 + 1; i < end; ++i) {
                        sum += quint8(data[i]);
                    }
                    data[end] = char(-sum);
                }
                fixChecksum(data, block);
            }
        }
        if (round % 3 == 0) {
            data.truncate(qsizetype(random() % quint32(data.size() + 1)));
        }
        parse(data); // It is enough that the sanitizers have nothing to say.
    }
}

void DisplayTest::testUnprintableText()
{
    QByteArray data = fixture(u"oled-undeclared-atna60yv02.bin"_s);
    data[113] = '\x1b';
    data[114] = '\x80';
    fixChecksum(data, 0);
    const auto edid = parse(data);
    QVERIFY(edid);
    QCOMPARE(edid->texts, QStringList{u"??NA60YV02-0"_s});
}

void DisplayTest::testDatabase()
{
    const PanelDatabase builtIn = PanelDatabase::builtIn();
    QVERIFY(builtIn.size() > 0);
    const auto typeOf = [&builtIn](const QString &name) {
        return builtIn.lookup({.manufacturer = u"XYZ"_s, .name = name});
    };
    QCOMPARE(typeOf(u"MPG321UX OLED"_s), PanelType::Oled);
    QCOMPARE(typeOf(u"QLED TV"_s), PanelType::Unknown);
    QCOMPARE(typeOf(u"LG TV SSCR2"_s), PanelType::Unknown); // LG uses it for its OLED and its LCD televisions.
    QCOMPARE(typeOf(u"MYATNA60"_s), PanelType::Unknown);
    QCOMPARE(typeOf(QString()), PanelType::Unknown);

    const PanelDatabase lcd = PanelDatabase::fromJson(R"({"panels": [{"match": "U27*", "type": "lcd"}]})");
    QCOMPARE(lcd.lookup({.texts = {u"other"_s, u"U2723"_s}}), PanelType::Lcd);
}

void DisplayTest::testInvalidDatabase_data()
{
    QTest::addColumn<QByteArray>("json");
    QTest::newRow("not JSON") << QByteArray("{");
    QTest::newRow("no pattern") << QByteArray(R"({"panels": [{"type": "oled"}]})");
    QTest::newRow("unknown type") << QByteArray(R"({"panels": [{"match": "A*", "type": "plasma"}]})");
}

void DisplayTest::testInvalidDatabase()
{
    QFETCH(QByteArray, json);
    QString error;
    QCOMPARE(PanelDatabase::fromJson(json, &error).size(), 0);
    QVERIFY(!error.isEmpty());
}

void DisplayTest::testReadConnector()
{
    QTemporaryDir directory;
    QVERIFY(directory.isValid());
    const QDir root(directory.path());
    const auto add = [&root](const QString &entry, const QByteArray &edid) {
        QVERIFY(root.mkpath(entry));
        QFile file(root.filePath(entry + u"/edid"_s));
        QVERIFY(file.open(QIODevice::WriteOnly));
        file.write(edid);
    };
    const QByteArray oled = fixture(u"oled-undeclared-atna60yv02.bin"_s);
    const QByteArray lcd = fixture(u"lcd-undeclared-dell.bin"_s);
    add(u"card1-DP-1"_s, {}); // Two GPUs, and the monitor is on the second.
    add(u"card2-DP-1"_s, lcd);
    add(u"card1-eDP-1"_s, oled);
    qputenv("OLEDCARE_SYSFS_DRM", directory.path().toUtf8());

    QCOMPARE(Connector::read(u"DP-1"_s).edid, lcd);
    QCOMPARE(Connector::read(u"eDP-1"_s).edid, oled); // And not "card1-eDP-1" for a connector called "DP-1".
    QCOMPARE(Connector::read(u"HDMI-A-1"_s).edid, QByteArray());
    QCOMPARE(Connector::read(u"../../etc"_s).edid, QByteArray());
    qunsetenv("OLEDCARE_SYSFS_DRM");
}

void DisplayTest::testDisplayId()
{
    const QByteArray oled = fixture(u"oled-undeclared-atna60yv02.bin"_s);
    const Connector first{.name = u"eDP-1"_s, .edid = oled};
    const Connector moved{.name = u"eDP-2"_s, .edid = oled};
    const Connector other{.name = u"eDP-1"_s, .edid = fixture(u"lcd-undeclared-dell.bin"_s)};
    QCOMPARE(first.displayId(), moved.displayId());
    QVERIFY(first.displayId() != other.displayId());
    QCOMPARE(Connector{.name = u"Virtual-0"_s}.displayId(), u"connector:Virtual-0"_s);
}

QTEST_GUILESS_MAIN(DisplayTest)

#include "displaytest.moc"
