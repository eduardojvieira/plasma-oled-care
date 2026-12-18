/*
    SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
    SPDX-License-Identifier: GPL-2.0-or-later
*/

#include "service.h"

#include <KLocalizedString>

#include <QDBusConnection>
#include <QDBusMessage>
#include <QDBusPendingCallWatcher>
#include <QDBusPendingReply>
#include <QDBusVariant>

using namespace Qt::StringLiterals;

static const QString s_systemd = u"org.freedesktop.systemd1"_s;
static const QString s_managerPath = u"/org/freedesktop/systemd1"_s;
static const QString s_manager = u"org.freedesktop.systemd1.Manager"_s;
static const QString s_properties = u"org.freedesktop.DBus.Properties"_s;
static const QString s_unitName = u"oledcared.service"_s;

ServiceControl::ServiceControl(QObject *parent)
    : QObject(parent)
{
}

QString ServiceControl::state() const
{
    return m_state;
}

void ServiceControl::setState(const QString &state)
{
    if (m_state != state) {
        m_state = state;
        Q_EMIT stateChanged();
    }
}

bool ServiceControl::isWatching() const
{
    return m_watching;
}

// systemd only sends the changes of a unit to the clients that subscribe.
void ServiceControl::setWatching(bool watching)
{
    if (m_watching == watching) {
        return;
    }
    m_watching = watching;
    Q_EMIT watchingChanged();
    manager(watching ? u"Subscribe"_s : u"Unsubscribe"_s, {}, {});
    if (watching) {
        refresh();
    }
}

void ServiceControl::manager(const QString &method, const QVariantList &arguments, std::function<void(const QVariantList &)> done)
{
    QDBusMessage message = QDBusMessage::createMethodCall(s_systemd, s_managerPath, s_manager, method);
    message.setArguments(arguments);
    auto *watcher = new QDBusPendingCallWatcher(QDBusConnection::sessionBus().asyncCall(message), this);
    connect(watcher, &QDBusPendingCallWatcher::finished, this, [this, done, method](QDBusPendingCallWatcher *watcher) {
        watcher->deleteLater();
        if (watcher->isError()) {
            if (method == "LoadUnit"_L1) {
                setState(u"unknown"_s); // No systemd on this bus.
            } else if (method != "Subscribe"_L1 && method != "Unsubscribe"_L1) {
                Q_EMIT failed(i18nd("plasma_oled_care", "systemd could not start the protection service: %1", watcher->error().message()));
                refresh();
            }
            return;
        }
        if (done) {
            done(watcher->reply().arguments());
        }
    });
}

void ServiceControl::refresh()
{
    manager(u"LoadUnit"_s, {s_unitName}, [this](const QVariantList &reply) {
        const auto unit = reply.value(0).value<QDBusObjectPath>();
        if (unit != m_unit) {
            QDBusConnection bus = QDBusConnection::sessionBus();
            if (!m_unit.path().isEmpty()) {
                bus.disconnect(s_systemd, m_unit.path(), s_properties, u"PropertiesChanged"_s, this, SLOT(refresh()));
            }
            m_unit = unit;
            bus.connect(s_systemd, m_unit.path(), s_properties, u"PropertiesChanged"_s, this, SLOT(refresh()));
        }
        QDBusMessage message = QDBusMessage::createMethodCall(s_systemd, m_unit.path(), s_properties, u"GetAll"_s);
        message.setArguments({QString()});
        auto *watcher = new QDBusPendingCallWatcher(QDBusConnection::sessionBus().asyncCall(message), this);
        connect(watcher, &QDBusPendingCallWatcher::finished, this, [this](QDBusPendingCallWatcher *watcher) {
            watcher->deleteLater();
            const QDBusPendingReply<QVariantMap> reply = *watcher; // Not toMap(): a{sv} arrives as a QDBusArgument.
            const QVariantMap properties = reply.value();
            const QString load = properties.value(u"LoadState"_s).toString();
            const QString active = properties.value(u"ActiveState"_s).toString();
            if (reply.isError()) {
                setState(u"unknown"_s);
            } else if (load == "not-found"_L1) {
                setState(u"missing"_s);
            } else if (active == "failed"_L1) {
                setState(properties.value(u"Result"_s).toString() == "start-limit-hit"_L1 ? u"start-limit-hit"_s : u"failed"_s);
            } else if (active == "activating"_L1 || active == "reloading"_L1) {
                setState(u"starting"_s);
            } else {
                setState(active == "active"_L1 ? u"active"_s : u"inactive"_s);
            }
        });
    });
}

void ServiceControl::start()
{
    const bool failed = m_state == "failed"_L1 || m_state == "start-limit-hit"_L1;
    setState(u"starting"_s);
    const auto enableAndStart = [this] {
        // As "systemctl --user enable": so that it also starts at the next login.
        manager(u"EnableUnitFiles"_s, {QStringList{s_unitName}, false, true}, [this](const QVariantList &) {
            manager(u"StartUnit"_s, {s_unitName, u"replace"_s}, {});
        });
    };
    if (failed) {
        manager(u"ResetFailedUnit"_s, {s_unitName}, [enableAndStart](const QVariantList &) {
            enableAndStart();
        });
    } else {
        enableAndStart();
    }
}
