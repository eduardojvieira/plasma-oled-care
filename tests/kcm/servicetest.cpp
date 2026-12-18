/*
    SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
    SPDX-License-Identifier: GPL-2.0-or-later
*/

// ServiceControl against tests/nested/fakesystemd.py on the session bus of run-nested.sh: every state it reports, and
// what systemd is asked for by "Start" and "Try Again".

#include "service.h"

#include <QDBusConnection>
#include <QDBusConnectionInterface>
#include <QDBusMessage>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QProcess>
#include <QSignalSpy>
#include <QTest>

using namespace Qt::StringLiterals;

static const QString s_systemd = u"org.freedesktop.systemd1"_s;
static const QString s_unitName = u"oledcared.service"_s;

// What fakesystemd.py takes: the unit, and how a start ends.
static QJsonObject unit(const QString &load, const QString &active, const QString &result = u"success"_s, const QString &start = u"active"_s)
{
    return {{u"LoadState"_s, load}, {u"ActiveState"_s, active}, {u"Result"_s, result}, {u"Start"_s, start}};
}

class ServiceTest : public QObject
{
    Q_OBJECT

private Q_SLOTS:
    void initTestCase();
    void withoutSystemd();
    void states_data();
    void states();
    void follows();
    void start();
    void tryAgain_data();
    void tryAgain();
    void refused();
    void cleanupTestCase();

private:
    void set(const QJsonObject &state);
    QJsonArray calls();
    QJsonArray callsSince(qsizetype first, const QStringList &methods = {});
    void record(ServiceControl *service);

    QProcess m_fake;
    QStringList m_seen;
};

void ServiceTest::initTestCase()
{
    const QByteArray box = qgetenv("OLEDCARE_NESTED_BOX");
    if (box.isEmpty() || !qgetenv("XDG_CONFIG_HOME").startsWith(QByteArray(box + '/'))) {
        QFAIL("Refusing to run outside run-nested.sh: it would start oledcared with the real systemd.");
    }
    // Only the fake may answer for systemd here.
    QVERIFY(!QDBusConnection::sessionBus().interface()->isServiceRegistered(s_systemd));
}

// Every state that service goes through from now on, in order, into m_seen.
void ServiceTest::record(ServiceControl *service)
{
    m_seen.clear();
    connect(service, &ServiceControl::stateChanged, this, [this, service] {
        m_seen.append(service->state());
    });
}

void ServiceTest::set(const QJsonObject &state)
{
    if (m_fake.state() == QProcess::NotRunning) {
        m_fake.setProcessChannelMode(QProcess::ForwardedChannels);
        m_fake.start(u"python3"_s, {QStringLiteral(FAKESYSTEMD)});
        QTRY_VERIFY(QDBusConnection::sessionBus().interface()->isServiceRegistered(s_systemd));
    }
    QDBusMessage message = QDBusMessage::createMethodCall(s_systemd, u"/org/freedesktop/systemd1"_s, u"org.plasmaoledcare.Test"_s, u"Set"_s);
    message.setArguments({QString::fromUtf8(QJsonDocument(state).toJson(QJsonDocument::Compact))});
    const QDBusMessage reply = QDBusConnection::sessionBus().call(message);
    QCOMPARE(reply.errorMessage(), QString());
}

QJsonArray ServiceTest::calls()
{
    const QDBusMessage message = QDBusMessage::createMethodCall(s_systemd, u"/org/freedesktop/systemd1"_s, u"org.plasmaoledcare.Test"_s, u"Calls"_s);
    const QDBusMessage reply = QDBusConnection::sessionBus().call(message);
    return QJsonDocument::fromJson(reply.arguments().value(0).toString().toUtf8()).array();
}

// The calls from that one on, only of those methods if any are given.
QJsonArray ServiceTest::callsSince(qsizetype first, const QStringList &methods)
{
    QJsonArray found;
    const QJsonArray all = calls();
    for (qsizetype i = first; i < all.size(); ++i) {
        if (methods.isEmpty() || methods.contains(all[i].toArray().first().toString())) {
            found.append(all[i]);
        }
    }
    return found;
}

static const QStringList s_actions = {u"ResetFailedUnit"_s, u"EnableUnitFiles"_s, u"StartUnit"_s};
static const QJsonArray s_enable = {u"EnableUnitFiles"_s, QJsonArray{s_unitName}, false, true};
static const QJsonArray s_start = {u"StartUnit"_s, s_unitName, u"replace"_s};
static const QJsonArray s_reset = {u"ResetFailedUnit"_s, s_unitName};

void ServiceTest::withoutSystemd()
{
    ServiceControl service;
    record(&service);
    QSignalSpy failed(&service, &ServiceControl::failed);
    service.setWatching(true);
    service.start();
    QTRY_COMPARE(failed.count(), 1);
    QVERIFY2(failed.at(0).at(0).toString().startsWith(u"systemd could not start the protection service: "_s), qPrintable(failed.at(0).at(0).toString()));
    QTRY_COMPARE(m_seen, (QStringList{u"starting"_s, u"unknown"_s}));
}

void ServiceTest::states_data()
{
    QTest::addColumn<QJsonObject>("unit");
    QTest::addColumn<QString>("state");
    QTest::newRow("missing") << unit(u"not-found"_s, u"inactive"_s) << u"missing"_s;
    QTest::newRow("inactive") << unit(u"loaded"_s, u"inactive"_s) << u"inactive"_s;
    QTest::newRow("starting") << unit(u"loaded"_s, u"activating"_s) << u"starting"_s;
    QTest::newRow("active") << unit(u"loaded"_s, u"active"_s) << u"active"_s;
    QTest::newRow("failed") << unit(u"loaded"_s, u"failed"_s, u"exit-code"_s) << u"failed"_s;
    QTest::newRow("start-limit-hit") << unit(u"loaded"_s, u"failed"_s, u"start-limit-hit"_s) << u"start-limit-hit"_s;
}

// What it finds when it starts to watch.
void ServiceTest::states()
{
    QFETCH(QJsonObject, unit);
    QFETCH(QString, state);
    set(unit);
    const qsizetype first = calls().size();
    ServiceControl service;
    record(&service);
    service.setWatching(true);
    QTRY_COMPARE(m_seen, QStringList{state});
    const QJsonArray expected = {QJsonArray{u"Subscribe"_s}, QJsonArray{u"LoadUnit"_s, s_unitName}, QJsonArray{u"GetAll"_s, QString()}};
    QCOMPARE(callsSince(first), expected);
}

// The changes that systemd sends while it watches.
void ServiceTest::follows()
{
    set(unit(u"loaded"_s, u"inactive"_s));
    ServiceControl service;
    service.setWatching(true);
    QTRY_COMPARE(service.state(), u"inactive"_s);
    for (const auto &[changed, state] : {std::pair{unit(u"loaded"_s, u"activating"_s), u"starting"_s},
                                         {unit(u"loaded"_s, u"active"_s), u"active"_s},
                                         {unit(u"loaded"_s, u"failed"_s, u"exit-code"_s), u"failed"_s},
                                         {unit(u"loaded"_s, u"failed"_s, u"start-limit-hit"_s), u"start-limit-hit"_s},
                                         {unit(u"not-found"_s, u"inactive"_s), u"missing"_s},
                                         {unit(u"loaded"_s, u"inactive"_s), u"inactive"_s}}) {
        set(changed);
        QTRY_COMPARE(service.state(), state);
    }
}

// "Start", from a unit that is only stopped: as "systemctl --user enable --now", with nothing to reset.
void ServiceTest::start()
{
    set(unit(u"loaded"_s, u"inactive"_s));
    ServiceControl service;
    record(&service);
    service.setWatching(true);
    QTRY_COMPARE(service.state(), u"inactive"_s);
    const qsizetype first = calls().size();
    service.start();
    QTRY_COMPARE(service.state(), u"active"_s);
    QCOMPARE(m_seen, (QStringList{u"inactive"_s, u"starting"_s, u"active"_s}));
    QCOMPARE(callsSince(first, s_actions), (QJsonArray{s_enable, s_start}));
}

void ServiceTest::tryAgain_data()
{
    QTest::addColumn<QString>("result");
    QTest::addColumn<QString>("state");
    QTest::newRow("failed") << u"exit-code"_s << u"failed"_s;
    QTest::newRow("start-limit-hit") << u"start-limit-hit"_s << u"start-limit-hit"_s;
}

// "Try Again": systemd forgets the failure first, or a unit that hit the start limit would not start.
void ServiceTest::tryAgain()
{
    QFETCH(QString, result);
    QFETCH(QString, state);
    set(unit(u"loaded"_s, u"failed"_s, result));
    ServiceControl service;
    record(&service);
    service.setWatching(true);
    QTRY_COMPARE(service.state(), state);
    const qsizetype first = calls().size();
    service.start();
    QTRY_COMPARE(service.state(), u"active"_s);
    QCOMPARE(m_seen, (QStringList{state, u"starting"_s, u"active"_s}));
    QCOMPARE(callsSince(first, s_actions), (QJsonArray{s_reset, s_enable, s_start}));
}

// systemd says no: the reason reaches the user, and the state is the one systemd has.
void ServiceTest::refused()
{
    set(unit(u"not-found"_s, u"inactive"_s));
    ServiceControl service;
    record(&service);
    QSignalSpy failed(&service, &ServiceControl::failed);
    service.setWatching(true);
    QTRY_COMPARE(service.state(), u"missing"_s);
    const qsizetype first = calls().size();
    service.start();
    QTRY_COMPARE(failed.count(), 1);
    QCOMPARE(failed.at(0).at(0).toString(), u"systemd could not start the protection service: Unit file oledcared.service does not exist."_s);
    QTRY_COMPARE(m_seen, (QStringList{u"missing"_s, u"starting"_s, u"missing"_s}));
    QCOMPARE(callsSince(first, s_actions), QJsonArray{s_enable});
}

void ServiceTest::cleanupTestCase()
{
    m_fake.terminate();
    m_fake.waitForFinished();
}

QTEST_GUILESS_MAIN(ServiceTest)

#include "servicetest.moc"
