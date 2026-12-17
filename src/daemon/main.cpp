/*
    SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
    SPDX-License-Identifier: GPL-2.0-or-later
*/

#include "daemon.h"
#include "daemon1adaptor.h"
#include "logging.h"

#include <KSignalHandler>

#include <QCoreApplication>
#include <QDBusConnection>
#include <QDBusError>
#include <QDBusMetaType>

#include <csignal>

using namespace Qt::StringLiterals;

int main(int argc, char **argv)
{
    QCoreApplication app(argc, argv);
    app.setApplicationName(u"oledcared"_s);
    app.setApplicationVersion(QStringLiteral(OLEDCARE_VERSION));
    qDBusRegisterMetaType<QList<QVariantMap>>();

    QDBusConnection bus = QDBusConnection::sessionBus();
    // Before touching anything: there can be only one.
    if (!bus.registerService(u"org.plasmaoledcare.Daemon"_s)) {
        qCCritical(OLEDCARE) << "Could not register on D-Bus. Is it already running?" << bus.lastError().message();
        return 1;
    }
    Daemon daemon;
    new Daemon1Adaptor(&daemon);
    bus.registerObject(u"/Daemon"_s, &daemon);

    KSignalHandler::self()->watchSignal(SIGTERM);
    KSignalHandler::self()->watchSignal(SIGINT);
    QObject::connect(KSignalHandler::self(), &KSignalHandler::signalReceived, &app, &QCoreApplication::quit);
    const int status = app.exec();
    daemon.quit();
    return status;
}
