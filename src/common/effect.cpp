/*
    SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
    SPDX-License-Identifier: GPL-2.0-or-later
*/

#include "effect.h"

#include "logging.h"
#include "settings.h"

#include <KConfigGroup>

#include <QDBusConnection>
#include <QDBusConnectionInterface>
#include <QDBusMessage>
#include <QDBusReply>

using namespace Qt::StringLiterals;

namespace OledCare::Effect
{

namespace
{

const QString s_name = u"oledcare"_s;
const QString s_kwin = u"org.kde.KWin"_s;
constexpr int s_timeout = 2000; // ms. KWin answers in less than one, unless it hangs.

QDBusMessage message(const QString &interface, const QString &method, const QVariantList &arguments)
{
    QDBusMessage message = QDBusMessage::createMethodCall(s_kwin, u"/Effects"_s, interface, method);
    message.setArguments(arguments);
    message.setAutoStartService(false);
    return message;
}

QDBusMessage effectsMessage(const QString &method)
{
    return message(u"org.kde.kwin.Effects"_s, method, {s_name});
}

template<typename T>
QDBusReply<T> ask(const QDBusMessage &message)
{
    return QDBusConnection::sessionBus().call(message, QDBus::Block, s_timeout);
}

}

QString nameOf(State state)
{
    switch (state) {
    case State::NotInstalled:
        return u"not-installed"_s;
    case State::Unsupported:
        return u"unsupported"_s;
    case State::NotLoaded:
        return u"not-loaded"_s;
    case State::Loaded:
        return u"loaded"_s;
    case State::Unknown:
        break;
    }
    return u"unknown"_s;
}

State queryState()
{
    const QDBusReply<bool> loaded = ask<bool>(effectsMessage(u"isEffectLoaded"_s));
    if (!loaded.isValid()) {
        return State::Unknown;
    }
    if (loaded) {
        return State::Loaded;
    }
    // KWin also says that it does not support an effect that it does not have.
    const QDBusReply<QVariant> installed =
        ask<QVariant>(message(u"org.freedesktop.DBus.Properties"_s, u"Get"_s, {u"org.kde.kwin.Effects"_s, u"listOfEffects"_s}));
    const QDBusReply<bool> supported = ask<bool>(effectsMessage(u"isEffectSupported"_s));
    if (!installed.isValid() || !supported.isValid()) {
        return State::Unknown;
    }
    if (!installed.value().toStringList().contains(s_name)) {
        return State::NotInstalled;
    }
    return supported ? State::NotLoaded : State::Unsupported;
}

QStringList loaded()
{
    const QDBusReply<QVariant> reply = ask<QVariant>(message(u"org.freedesktop.DBus.Properties"_s, u"Get"_s, {u"org.kde.kwin.Effects"_s, u"loadedEffects"_s}));
    return reply.isValid() ? reply.value().toStringList() : QStringList();
}

bool enable()
{
    const auto config = openConfig();
    config->group(u"Plugins"_s).writeEntry(s_name + "Enabled"_L1, true, KConfig::Notify);
    return config->sync();
}

std::unique_ptr<KConfig> openConfig()
{
    return std::make_unique<KConfig>(u"kwinrc"_s, KConfig::SimpleConfig);
}

bool write(const QVariantMap &parameters)
{
    const auto config = openConfig();
    KConfigGroup group = config->group(s_group);
    bool changed = false;
    for (const auto &[key, value] : parameters.asKeyValueRange()) {
        if (group.readEntry(key, QString()) != value.toString() || !group.hasKey(key)) {
            group.writeEntry(key, value.toString());
            changed = true;
        }
    }
    if (changed && !config->sync()) {
        qCWarning(OLEDCARE) << "Could not write kwinrc";
    }
    return changed;
}

void reconfigure()
{
    QDBusConnection::sessionBus().send(effectsMessage(u"reconfigureEffect"_s));
}

bool reset(Settings &settings)
{
    settings.importEffectKeys();
    const auto config = openConfig();
    config->deleteGroup(s_group);
    const bool written = config->sync();
    // Waits, because the program may be about to end.
    QDBusConnection::sessionBus().call(effectsMessage(u"reconfigureEffect"_s), QDBus::Block, s_timeout);
    return written;
}

}
