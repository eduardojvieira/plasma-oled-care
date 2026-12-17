/*
    SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
    SPDX-License-Identifier: GPL-2.0-or-later
*/

#include "inhibitions.h"

#include "logging.h"

#include <QDBusArgument>
#include <QDBusConnection>
#include <QDBusPendingCallWatcher>
#include <QDBusPendingReply>

using namespace Qt::StringLiterals;

static const QString s_service = u"org.kde.Solid.PowerManagement.PolicyAgent"_s;
static const QString s_path = u"/org/kde/Solid/PowerManagement/PolicyAgent"_s;
static const QString s_properties = u"org.freedesktop.DBus.Properties"_s;
// Not RequestedInhibitions, which also has those that the user has blocked.
static const QString s_active = u"ActiveInhibitions"_s;

// a(ssssu): what, who, why, mode, flags. "what" is a list such as "sleep:idle"; those of "sleep" alone do not keep the
// screen on.
static bool isInhibited(const QVariant &inhibitions)
{
    bool inhibited = false;
    const auto argument = inhibitions.value<QDBusArgument>();
    if (argument.currentSignature() != "a(ssssu)"_L1) {
        qCWarning(OLEDCARE) << "Unexpected type of the inhibitions of PowerDevil:" << argument.currentSignature();
        return false;
    }
    argument.beginArray();
    while (!argument.atEnd()) {
        QString what, who, why, mode;
        uint flags = 0;
        argument.beginStructure();
        argument >> what >> who >> why >> mode >> flags;
        argument.endStructure();
        if (what.split(u':').contains("idle"_L1)) {
            qCDebug(OLEDCARE) << who << "keeps the screen on:" << why;
            inhibited = true;
        }
    }
    argument.endArray();
    return inhibited;
}

Inhibitions::Inhibitions(QObject *parent)
    : QObject(parent)
{
    m_watcher.setConnection(QDBusConnection::sessionBus());
    connect(&m_watcher, &QDBusServiceWatcher::serviceOwnerChanged, this, &Inhibitions::ask);
}

void Inhibitions::start()
{
    if (m_following) {
        return;
    }
    m_following = true;
    m_watcher.addWatchedService(s_service);
    QDBusConnection::sessionBus()
        .connect(s_service, s_path, s_properties, u"PropertiesChanged"_s, this, SLOT(onPropertiesChanged(QString, QVariantMap, QStringList)));
    ask();
}

void Inhibitions::stop()
{
    if (!m_following) {
        return;
    }
    m_following = false;
    ++m_round;
    m_inhibited.reset();
    m_watcher.removeWatchedService(s_service);
    QDBusConnection::sessionBus()
        .disconnect(s_service, s_path, s_properties, u"PropertiesChanged"_s, this, SLOT(onPropertiesChanged(QString, QVariantMap, QStringList)));
}

void Inhibitions::ask()
{
    QDBusMessage message = QDBusMessage::createMethodCall(s_service, s_path, s_properties, u"Get"_s);
    message.setArguments({s_service, s_active});
    message.setAutoStartService(false);
    const auto watcher = new QDBusPendingCallWatcher(QDBusConnection::sessionBus().asyncCall(message, 5000), this);
    connect(watcher, &QDBusPendingCallWatcher::finished, this, [this, watcher, round = ++m_round] {
        watcher->deleteLater();
        if (round == m_round) {
            const QDBusPendingReply<QVariant> reply = *watcher;
            set(!reply.isError() && isInhibited(reply.value())); // Without PowerDevil nobody can ask for anything.
        }
    });
}

void Inhibitions::onPropertiesChanged(const QString &interface, const QVariantMap &changed, const QStringList &invalidated)
{
    if (!m_following || interface != s_service) {
        return;
    }
    if (const auto it = changed.constFind(s_active); it != changed.constEnd()) {
        ++m_round; // Newer than any answer on its way.
        set(isInhibited(*it));
    } else if (invalidated.contains(s_active)) {
        ask();
    }
}

void Inhibitions::set(bool inhibited)
{
    if (m_inhibited != inhibited) {
        m_inhibited = inhibited;
        Q_EMIT changed(inhibited);
    }
}
