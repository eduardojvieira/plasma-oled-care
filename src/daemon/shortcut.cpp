/*
    SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
    SPDX-License-Identifier: GPL-2.0-or-later
*/

#include "shortcut.h"

#include <KLocalizedString>

#include <QDBusConnection>
#include <QDBusMessage>

using namespace Qt::StringLiterals;

static const QString s_service = u"org.kde.kglobalaccel"_s;
// As src/kcm/kcm.cpp saves the key.
static const QString s_component = u"plasma-oled-care"_s;
static const QString s_action = u"toggle-pause"_s;
// KGlobalAccel::SetPresent: the action exists and its key works. Without NoAutoloading, the saved key is kept.
static constexpr uint s_setPresent = 2;

PauseShortcut::PauseShortcut(QObject *parent)
    : QObject(parent)
    , m_service(s_service, QDBusConnection::sessionBus(), QDBusServiceWatcher::WatchForRegistration)
{
    // kglobalaccel lives inside KWin, and a new KWin knows of no action until it is told again.
    connect(&m_service, &QDBusServiceWatcher::serviceRegistered, this, &PauseShortcut::announce);
    // The object of the component is named after it: any path, and the names are checked on arrival.
    QDBusConnection::sessionBus()
        .connect(s_service, QString(), u"org.kde.kglobalaccel.Component"_s, u"globalShortcutPressed"_s, this, SLOT(onPressed(QString, QString)));
    announce();
}

void PauseShortcut::announce()
{
    const QStringList id = {s_component, s_action, i18n("Plasma OLED Care"), i18n("Pause or Resume Protection")};
    // Both go out at once, and the bus keeps their order. If kglobalaccel is not there, the watcher calls again.
    for (const auto &[method, arguments] :
         {std::pair{u"doRegister"_s, QVariantList{id}}, std::pair{u"setShortcut"_s, QVariantList{id, QVariant::fromValue(QList<int>()), s_setPresent}}}) {
        QDBusMessage message = QDBusMessage::createMethodCall(s_service, u"/kglobalaccel"_s, u"org.kde.KGlobalAccel"_s, method);
        message.setArguments(arguments);
        QDBusConnection::sessionBus().send(message); // The answer is not needed.
    }
}

void PauseShortcut::onPressed(const QString &component, const QString &action)
{
    if (component == s_component && action == s_action) {
        Q_EMIT pressed();
    }
}
