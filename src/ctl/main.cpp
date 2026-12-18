/*
    SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
    SPDX-License-Identifier: GPL-2.0-or-later
*/

#include "daemoninterface.h"
#include "effect.h"
#include "settings.h"

#include <KLocalizedString>

#include <QCommandLineParser>
#include <QCoreApplication>
#include <QDBusConnectionInterface>
#include <QDBusMetaType>
#include <QDBusReply>
#include <QDateTime>
#include <QLocale>
#include <QTextStream>

#include <algorithm>
#include <limits>
#include <optional>

using namespace OledCare;
using namespace Qt::StringLiterals;

namespace
{

const QString s_service = u"org.plasmaoledcare.Daemon"_s;

void print(const QString &text)
{
    QTextStream(stdout) << text << Qt::endl;
}

int fail(const QString &text)
{
    QTextStream(stderr) << text << Qt::endl;
    return 1;
}

int usage(const QString &text)
{
    QTextStream(stderr) << text << u'\n' << i18n("See: oledcarectl --help") << Qt::endl;
    return 2;
}

// "90s", "15m" or "1h".
std::optional<uint> seconds(const QString &text)
{
    const qsizetype unit = u"smh"_s.indexOf(text.isEmpty() ? QChar() : text.back());
    bool ok = false;
    const qulonglong value = text.chopped(text.isEmpty() ? 0 : 1).toUInt(&ok) * (unit == 2 ? 3600ULL : unit == 1 ? 60ULL : 1ULL);
    if (unit < 0 || !ok || value == 0 || value > std::numeric_limits<uint>::max()) {
        return std::nullopt;
    }
    return uint(value);
}

QString describeEffect(const QString &state)
{
    if (state == "loaded"_L1) {
        return i18nc("the effect is", "working");
    }
    if (state == "not-installed"_L1) {
        return i18nc("the effect is", "not installed. Install the effect \"oledcare\" for KWin.");
    }
    if (state == "not-loaded"_L1) {
        return i18nc("the effect is", "installed but not enabled. Enable \"OLED Care\" in System Settings, under Desktop Effects.");
    }
    if (state == "unsupported"_L1) {
        return i18nc("the effect is",
                     "not supported here. KWin is not using graphics acceleration, and then it loads no effects "
                     "like this one.");
    }
    return i18nc("the effect is", "unknown: KWin does not answer");
}

QString describeStage(const OrgPlasmaoledcareDaemon1Interface &daemon, const QString &effect, const QList<QVariantMap> &displays)
{
    if (effect != "loaded"_L1) {
        return i18nc("the protection is", "none, because the effect does not work");
    }
    if (!daemon.enabled()) {
        return i18nc("the protection is", "disabled");
    }
    if (daemon.pausedUntil() < 0) {
        return i18nc("the protection is", "paused until \"oledcarectl resume\"");
    }
    if (daemon.pausedUntil() > 0) {
        const QDateTime end = QDateTime::fromSecsSinceEpoch(daemon.pausedUntil());
        return i18nc("the protection is", "paused until %1", QLocale().toString(end, QLocale::ShortFormat));
    }
    if (std::ranges::none_of(displays, [](const QVariantMap &display) {
            return display[u"type"_s] == u"oled"_s;
        })) {
        return i18nc("the protection is", "none, because no display is OLED");
    }
    return daemon.stage() == int(Effect::Stage::Guard) ? i18nc("the protection is", "on, and dimming the screen because nobody is using it")
                                                       : i18nc("the protection is", "on");
}

void printDisplays(const QList<QVariantMap> &displays)
{
    for (const QVariantMap &display : displays) {
        const QString type = display[u"type"_s].toString();
        const QString name = type == "oled"_L1 ? i18n("OLED") : type == "lcd"_L1 ? i18n("LCD") : i18n("unknown type, not protected");
        const QString connector = display[u"connector"_s].toString();
        print(i18nc("connector: model: type", "%1: %2: %3", connector, display[u"label"_s].toString(), name));
        if (!display[u"confirmed"_s].toBool()) {
            print(type == "unknown"_L1 ? i18n("    If it is OLED: oledcarectl set-type %1 oled", connector)
                                       : i18n("    This is only probable. To confirm it: oledcarectl set-type %1 %2", connector, type));
        }
    }
}

QString duration(qlonglong seconds)
{
    const qlonglong minutes = (seconds + 30) / 60;
    if (minutes < 60) {
        return i18np("%1 min", "%1 min", minutes);
    }
    return minutes % 60 == 0 ? i18np("%1 h", "%1 h", minutes / 60) : i18nc("hours and minutes", "%1 h %2 min", minutes / 60, minutes % 60);
}

QString hidingName(const QString &mode)
{
    return mode == "autohide"_L1      ? i18nc("the panel", "hides automatically")
        : mode == "dodgewindows"_L1   ? i18nc("the panel", "dodges windows")
        : mode == "windowsgobelow"_L1 ? i18nc("the panel", "windows go below it")
                                      : i18nc("the panel", "always visible");
}

QString profileName(const QString &profile)
{
    return profile == "AC"_L1     ? i18nc("power profile", "on AC power")
        : profile == "Battery"_L1 ? i18nc("power profile", "on battery")
                                  : i18nc("power profile", "on low battery");
}

// An entry of the audit, as the KCM shows it: see AuditPage.qml.
void printEntry(const QVariantMap &entry)
{
    const QString id = entry[u"id"_s].toString();
    const QString check = entry[u"check"_s].toString();
    const bool ok = entry[u"ok"_s].toBool();
    const QString fix = u"oledcarectl fix "_s + id;
    QString title;
    QString current;
    QString previous;
    QStringList advice;
    if (check == "screen-off"_L1) {
        title = i18n("Turn off the screen %1", profileName(entry[u"target"_s].toString()));
        const auto after = [&entry](const QString &key) {
            const qlonglong seconds = entry[key].toLongLong();
            return seconds > 0 ? duration(seconds) : i18nc("the screen turns off", "never");
        };
        current = after(u"current"_s);
        previous = after(u"previous"_s);
        if (!ok) {
            advice += i18n("Proposed: %1. To apply it: %2", after(u"proposed"_s), fix);
        }
    } else if (check == "panel-autohide"_L1) {
        title = i18n("Taskbar or panel on %1", entry[u"target"_s].toString());
        current = hidingName(entry[u"current"_s].toString());
        previous = hidingName(entry[u"previous"_s].toString());
        if (!ok) {
            advice += i18n("To hide it: %1 autohide, or to dodge windows: %1 dodgewindows", fix);
        }
    } else if (check == "dark-theme"_L1) {
        title = i18n("Color scheme");
        current =
            ok ? i18nc("color scheme", "%1, dark", entry[u"currentName"_s].toString()) : i18nc("color scheme", "%1, light", entry[u"currentName"_s].toString());
        previous = entry[u"previousName"_s].toString();
        if (!ok && !entry[u"proposed"_s].toString().isEmpty()) {
            advice += i18n("Proposed: %1. To apply it: %2", entry[u"proposedName"_s].toString(), fix);
        }
    } else if (check == "brightness"_L1) {
        const qlonglong average = entry[u"current"_s].toLongLong();
        const QString since = QLocale().toString(QDateTime::fromSecsSinceEpoch(entry[u"since"_s].toLongLong()), QLocale::ShortFormat);
        title = average < 0                 ? i18n("Average brightness")
            : entry[u"complete"_s].toBool() ? i18n("Average brightness of the last day")
                                            : i18n("Average brightness since %1", since);
        current = average >= 0 ? i18nc("percentage", "%1%", average) : entry[u"available"_s].toBool() ? i18n("no data yet") : i18n("cannot be read");
        if (!ok) {
            advice += i18n("Lowering it is the most effective way to slow down wear.");
        }
    } else if (check == "panel-rest"_L1) {
        title = i18n("On since the screen last stayed off for 10 minutes");
        current = duration(entry[u"current"_s].toLongLong());
        advice += entry[u"everyScreen"_s].toBool() ? i18n("Many OLED displays even out their wear while they stay off. To turn off every screen now: %1", fix)
                                                   : i18n("Many OLED displays even out their wear while they stay off. To turn off the screen now: %1", fix);
    }
    print(i18nc("id: what: how it is", "%1: %2: %3", id, title, current));
    if (entry[u"undoable"_s].toBool()) {
        advice += i18n("Before the fix: %1. To undo it: oledcarectl undo %2", previous, id);
    } else if (entry[u"undoBlocked"_s].toBool()) {
        advice += i18n("It was changed after the fix, so it cannot be undone from here.");
    }
    for (const QString &line : std::as_const(advice)) {
        print(u"    "_s + line);
    }
}

int report(const QDBusReply<void> &reply)
{
    return reply.isValid() ? 0 : fail(i18n("The service refused: %1", reply.error().message()));
}

int reset(OrgPlasmaoledcareDaemon1Interface &daemon, bool running)
{
    // systemd runs this when the daemon dies. It may have hung, too.
    if (running && QDBusReply<void>(daemon.Reset()).isValid()) {
        print(i18n("The screens are back to normal. To protect them again: oledcarectl resume"));
        return 0;
    }
    Settings settings;
    if (!Effect::reset(settings)) {
        return fail(i18n("Could not write kwinrc."));
    }
    print(i18n("The screens are back to normal."));
    return 0;
}

}

int main(int argc, char **argv)
{
    QCoreApplication app(argc, argv);
    app.setApplicationName(u"oledcarectl"_s);
    app.setApplicationVersion(QStringLiteral(OLEDCARE_VERSION));
    KLocalizedString::setApplicationDomain("plasma_oled_care");
    qDBusRegisterMetaType<QList<QVariantMap>>();

    QCommandLineParser parser;
    parser.setApplicationDescription(
        i18n("Controls the protection of OLED displays.\n\n"
             "Commands:\n"
             "  status                                    What is being protected, and whether it works\n"
             "  set-type <connector> <oled|lcd|auto>      Says what a display is\n"
             "  pause [time]                              Stops for 90s, 15m, 1h... or until resume\n"
             "  resume                                    Ends the pause\n"
             "  reset                                     Brings the screens back to normal\n"
             "  audit                                     Reviews other settings that wear OLED displays\n"
             "  fix <id> [choice]                         Applies the fix of an entry of the audit\n"
             "  undo <id>                                 Puts back what there was before a fix"));
    const QCommandLineOption help = parser.addHelpOption();
    const QCommandLineOption version = parser.addVersionOption();
    parser.addPositionalArgument(u"command"_s, i18n("One of those above."));
    parser.addPositionalArgument(u"arguments"_s, i18n("Those of the command."), u"[arguments...]"_s);
    if (!parser.parse(app.arguments())) {
        return usage(parser.errorText());
    }
    if (parser.isSet(help)) {
        parser.showHelp();
    }
    if (parser.isSet(version)) {
        parser.showVersion();
    }
    const QStringList arguments = parser.positionalArguments();
    const QString command = arguments.value(0);
    const qsizetype given = arguments.size() - 1;

    QDBusConnection bus = QDBusConnection::sessionBus();
    OrgPlasmaoledcareDaemon1Interface daemon(s_service, u"/Daemon"_s, bus);
    daemon.setTimeout(3000); // It answers at once. Longer, and systemd could give up before a reset without it.
    const bool running = bus.interface() && bus.interface()->isServiceRegistered(s_service);

    if (command == "reset"_L1 && given == 0) {
        return reset(daemon, running);
    }
    std::optional<uint> pause;
    if (command == "pause"_L1 && given <= 1) {
        pause = given == 0 ? 0 : seconds(arguments[1]);
        if (!pause) {
            return usage(i18n("\"%1\" is not a time. Use for example 90s, 15m or 1h.", arguments[1]));
        }
    } else if (!(command == "status"_L1 && given == 0) && !(command == "resume"_L1 && given == 0) && !(command == "set-type"_L1 && given == 2)
               && !(command == "audit"_L1 && given == 0) && !(command == "fix"_L1 && (given == 1 || given == 2)) && !(command == "undo"_L1 && given == 1)) {
        return usage(command.isEmpty() ? i18n("A command is missing.") : i18n("Not a command, or with the wrong arguments: %1", arguments.join(u' ')));
    }
    if (command == "set-type"_L1 && !QStringList{u"oled"_s, u"lcd"_s, u"auto"_s}.contains(arguments[2])) {
        return usage(i18n("\"%1\" is not a type. Use oled, lcd or auto.", arguments[2]));
    }
    if (!running) {
        return fail(i18n("The service is not running: nothing is protected. To start it: systemctl --user start oledcared"));
    }

    if (pause) {
        return report(daemon.Pause(*pause));
    }
    if (command == "resume"_L1) {
        return report(daemon.Resume());
    }
    if (command == "audit"_L1 || command == "fix"_L1 || command == "undo"_L1) {
        daemon.setTimeout(30000); // A fix may run a program, or wait for plasmashell.
    }
    if (command == "fix"_L1) {
        return report(daemon.ApplyFix(arguments[1], arguments.value(2)));
    }
    if (command == "undo"_L1) {
        return report(daemon.UndoFix(arguments[1]));
    }
    if (command == "audit"_L1) {
        const QDBusReply<QList<QVariantMap>> entries = daemon.Audit();
        if (!entries.isValid()) {
            return fail(i18n("The service does not answer: %1", entries.error().message()));
        }
        std::ranges::for_each(entries.value(), printEntry);
        return 0;
    }
    const QList<QVariantMap> displays = daemon.outputs();
    if (daemon.lastError().isValid()) {
        return fail(i18n("The service does not answer: %1", daemon.lastError().message()));
    }
    if (command == "set-type"_L1) {
        for (const QVariantMap &display : displays) {
            if (display[u"connector"_s] == arguments[1] || display[u"uuid"_s] == arguments[1]) {
                return report(daemon.SetOutputType(display[u"uuid"_s].toString(), arguments[2]));
            }
        }
        return fail(i18n("There is no display \"%1\". See: oledcarectl status", arguments[1]));
    }
    const QString effect = daemon.effectState();
    print(i18n("Protection: %1", describeStage(daemon, effect, displays)));
    print(i18n("Effect: %1", describeEffect(effect)));
    printDisplays(displays);
    return effect == "loaded"_L1 ? 0 : 1;
}
