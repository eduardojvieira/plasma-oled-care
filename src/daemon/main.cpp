/*
    SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
    SPDX-License-Identifier: GPL-2.0-or-later
*/

#include "daemon.h"
#include "daemon1adaptor.h"
#include "logging.h"

#include <KLocalizedString>
#include <KSignalHandler>

#include <QCommandLineParser>
#include <QCoreApplication>
#include <QDBusConnection>
#include <QDBusError>
#include <QDBusMetaType>
#include <QTextStream>

#include <csignal>

using namespace Qt::StringLiterals;

int main(int argc, char **argv)
{
    QCoreApplication app(argc, argv);
    app.setApplicationName(u"oledcared"_s);
    app.setApplicationVersion(QStringLiteral(OLEDCARE_VERSION));
    KLocalizedString::setApplicationDomain("plasma_oled_care");
    qDBusRegisterMetaType<QList<QVariantMap>>();

    QCommandLineParser parser;
    parser.setApplicationDescription(i18n("The service that protects OLED displays. systemd starts it. To control it, use oledcarectl."));
    const QCommandLineOption help = parser.addHelpOption();
    const QCommandLineOption version = parser.addVersionOption();
    const bool understood = parser.parse(app.arguments());
    if (!understood || !parser.positionalArguments().isEmpty()) {
        QTextStream(stderr) << (understood ? i18n("It takes no arguments.") : parser.errorText()) << Qt::endl;
        return 2;
    }
    if (parser.isSet(help)) {
        parser.showHelp();
    }
    if (parser.isSet(version)) {
        parser.showVersion();
    }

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
