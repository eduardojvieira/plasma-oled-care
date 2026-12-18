/*
    SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
    SPDX-License-Identifier: GPL-2.0-or-later
*/

#include "daemonclient.h"

#include <KLocalizedString>

#include <QDBusArgument>
#include <QDBusConnection>
#include <QDBusConnectionInterface>
#include <QDBusMessage>
#include <QDBusMetaType>
#include <QDBusPendingCallWatcher>
#include <QDBusPendingReply>

using namespace Qt::StringLiterals;

static const QString s_service = u"org.plasmaoledcare.Daemon"_s;
static const QString s_path = u"/Daemon"_s;
static const QString s_interface = u"org.plasmaoledcare.Daemon1"_s;
static const QString s_properties = u"org.freedesktop.DBus.Properties"_s;

// aa{sv} arrives as a QDBusArgument, which QML cannot read.
static QVariant plain(const QVariant &value)
{
    if (value.metaType() != QMetaType::fromType<QDBusArgument>()) {
        return value;
    }
    const auto argument = value.value<QDBusArgument>();
    if (argument.currentSignature() == "aa{sv}"_L1) {
        QVariantList list;
        for (const QVariantMap &map : qdbus_cast<QList<QVariantMap>>(argument)) {
            list += map;
        }
        return list;
    }
    return value;
}

DaemonClient::DaemonClient(QObject *parent)
    : QObject(parent)
    , m_watcher(s_service, QDBusConnection::sessionBus(), QDBusServiceWatcher::WatchForOwnerChange)
{
    qDBusRegisterMetaType<QList<QVariantMap>>();
    QDBusConnection::sessionBus()
        .connect(s_service, s_path, s_properties, u"PropertiesChanged"_s, this, SLOT(onPropertiesChanged(QString, QVariantMap, QStringList)));
    connect(&m_watcher, &QDBusServiceWatcher::serviceRegistered, this, &DaemonClient::onRegistered);
    connect(&m_watcher, &QDBusServiceWatcher::serviceUnregistered, this, &DaemonClient::onUnregistered);
    if (QDBusConnection::sessionBus().interface()->isServiceRegistered(s_service)) {
        onRegistered();
    }
}

void DaemonClient::onRegistered()
{
    QDBusMessage message = QDBusMessage::createMethodCall(s_service, s_path, s_properties, u"GetAll"_s);
    message.setArguments({s_interface});
    auto *watcher = new QDBusPendingCallWatcher(QDBusConnection::sessionBus().asyncCall(message), this);
    connect(watcher, &QDBusPendingCallWatcher::finished, this, [this](QDBusPendingCallWatcher *watcher) {
        watcher->deleteLater();
        const QDBusPendingReply<QVariantMap> reply = *watcher;
        if (reply.isError()) {
            return; // It went away meanwhile: the watcher says so.
        }
        m_running = true;
        merge(reply.value());
        if (!m_audit.isEmpty()) {
            refreshAudit();
        }
    });
}

void DaemonClient::onUnregistered()
{
    m_running = false;
    m_properties.clear();
    Q_EMIT changed();
}

void DaemonClient::onPropertiesChanged(const QString &interface, const QVariantMap &changed, const QStringList &invalidated)
{
    Q_UNUSED(invalidated)
    if (interface == s_interface) {
        merge(changed);
    }
}

void DaemonClient::merge(const QVariantMap &properties)
{
    for (const auto &[name, value] : properties.asKeyValueRange()) {
        m_properties.insert(name, plain(value));
    }
    Q_EMIT changed();
}

bool DaemonClient::isRunning() const
{
    return m_running;
}

int DaemonClient::stage() const
{
    return m_properties.value(u"Stage"_s).toInt();
}

bool DaemonClient::isEnabled() const
{
    return m_properties.value(u"Enabled"_s, true).toBool();
}

qlonglong DaemonClient::pausedUntil() const
{
    return m_properties.value(u"PausedUntil"_s).toLongLong();
}

QVariantList DaemonClient::outputs() const
{
    return m_properties.value(u"Outputs"_s).toList();
}

QString DaemonClient::effectState() const
{
    return m_properties.value(u"EffectState"_s, u"unknown"_s).toString();
}

QStringList DaemonClient::otherDimmingEffects() const
{
    return m_properties.value(u"OtherDimmingEffects"_s).toStringList();
}

QVariantList DaemonClient::audit() const
{
    return m_audit;
}

void DaemonClient::call(const QString &method, const QVariantList &arguments, std::function<void()> done)
{
    QDBusMessage message = QDBusMessage::createMethodCall(s_service, s_path, s_interface, method);
    message.setArguments(arguments);
    auto *watcher = new QDBusPendingCallWatcher(QDBusConnection::sessionBus().asyncCall(message), this);
    connect(watcher, &QDBusPendingCallWatcher::finished, this, [this, done](QDBusPendingCallWatcher *watcher) {
        watcher->deleteLater();
        if (watcher->isError()) {
            Q_EMIT failed(m_running ? i18nd("plasma_oled_care", "The protection service could not do it: %1", watcher->error().message())
                                    : i18nd("plasma_oled_care", "The protection service is not running."));
            return;
        }
        if (done) {
            done();
        }
    });
}

void DaemonClient::pause(uint seconds)
{
    call(u"Pause"_s, {seconds});
}

void DaemonClient::resume()
{
    call(u"Resume"_s);
}

void DaemonClient::setOutputType(const QString &uuid, const QString &type)
{
    call(u"SetOutputType"_s, {uuid, type});
}

void DaemonClient::enableEffect()
{
    call(u"EnableEffect"_s);
}

void DaemonClient::preview(const QVariantMap &parameters)
{
    call(u"Preview"_s, {parameters});
}

void DaemonClient::stopPreview()
{
    if (m_running) {
        call(u"StopPreview"_s);
    }
}

void DaemonClient::refreshAudit()
{
    QDBusMessage message = QDBusMessage::createMethodCall(s_service, s_path, s_interface, u"Audit"_s);
    auto *watcher = new QDBusPendingCallWatcher(QDBusConnection::sessionBus().asyncCall(message), this);
    connect(watcher, &QDBusPendingCallWatcher::finished, this, [this](QDBusPendingCallWatcher *watcher) {
        watcher->deleteLater();
        const QDBusPendingReply<QList<QVariantMap>> reply = *watcher;
        if (reply.isError()) {
            Q_EMIT failed(i18nd("plasma_oled_care", "Could not review the system settings: %1", reply.error().message()));
            return;
        }
        m_audit.clear();
        for (const QVariantMap &entry : reply.value()) {
            m_audit += entry;
        }
        Q_EMIT auditChanged();
    });
}

void DaemonClient::applyFix(const QString &id, const QString &choice)
{
    call(u"ApplyFix"_s, {id, choice}, [this] {
        refreshAudit();
    });
}

void DaemonClient::undoFix(const QString &id)
{
    call(u"UndoFix"_s, {id}, [this] {
        refreshAudit();
    });
}
