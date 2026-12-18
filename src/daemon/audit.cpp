/*
    SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
    SPDX-License-Identifier: GPL-2.0-or-later
*/

#include "audit.h"

#include "logging.h"
#include "waylandsession.h"

#include <KConfig>
#include <KConfigGroup>

#include <QDBusConnection>
#include <QDBusMessage>
#include <QDBusPendingCallWatcher>
#include <QDBusPendingReply>
#include <QDateTime>
#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QProcess>
#include <QStandardPaths>
#include <QTimer>

#include <algorithm>
#include <cmath>
#include <ctime>
#include <tuple>

using namespace Qt::StringLiterals;
using namespace std::chrono;
using namespace std::chrono_literals;

namespace
{

// RF6, and docs/SPEC.md for why.
constexpr auto s_rest = 10min; // Off this long, a panel has rested.
constexpr auto s_longestOn = 8h; // Without a rest.
constexpr qint64 s_day = 24 * 3600;
constexpr int s_brightest = 80; // Percent, on average.
constexpr int s_longestScreenOff = 600; // Seconds until PowerDevil turns off the screen.
constexpr int s_proposedScreenOff = 300;
constexpr auto s_schemeTimeout = 20s; // Less than the 25 s that a caller waits on D-Bus.
constexpr double s_lightest = 0.18; // Relative luminance of a background, CIE L* 50: above it, a color scheme is light.

const QString s_nothingToFix = u"There is nothing to fix"_s;
const QString s_nothingToUndo = u"There is nothing to undo"_s;
const QString s_notKept = u"Could not keep what to undo, so nothing was changed"_s;
const QString s_changedSince = u"It was changed after the fix, so it is left as it is"_s;
const QString s_whenIdle = u"TurnOffDisplayWhenIdle"_s;
const QString s_idleTimeout = u"TurnOffDisplayIdleTimeoutSec"_s;
const QStringList s_hiding = {u"autohide"_s, u"dodgewindows"_s}; // Those that hide the panel.
const QString s_brightnessService = u"org.kde.ScreenBrightness"_s;
const QString s_brightnessPath = u"/org/kde/ScreenBrightness"_s;
const QString s_brightnessInterface = u"org.kde.ScreenBrightness"_s;
const QString s_displayInterface = u"org.kde.ScreenBrightness.Display"_s;
const QString s_properties = u"org.freedesktop.DBus.Properties"_s;

// The scripting of Plasma 6.8 says "none" for windowsgobelow, but plasmashell keeps it right.
const QString s_hidingOf =
    uR"(
function hidingOf(panel) {
    const kept = ConfigFile(ConfigFile('plasmashellrc', 'PlasmaViews'), 'Panel ' + panel.id).readEntry('panelVisibility');
    return panel.hiding === 'none' && Number(kept) === 3 ? 'windowsgobelow' : panel.hiding;
}
)"_s;

QVariantMap entryOf(const QString &id, const QString &target, bool ok, const QVariant &current)
{
    return {{u"id"_s, id}, {u"check"_s, id.section(u'/', 0, 0)}, {u"target"_s, target}, {u"ok"_s, ok}, {u"current"_s, current}};
}

QString json(const QJsonValue &value)
{
    const QByteArray array = QJsonDocument(QJsonArray{value}).toJson(QJsonDocument::Compact);
    return QString::fromUtf8(array.mid(1, array.size() - 2));
}

/** Runs a script in plasmashell, as its interactive console does, with hidingOf(). */
void evaluate(QObject *context, const QString &script, const std::function<void(const QString &output, const QString &error)> &done)
{
    QDBusMessage message = QDBusMessage::createMethodCall(u"org.kde.plasmashell"_s, u"/PlasmaShell"_s, u"org.kde.PlasmaShell"_s, u"evaluateScript"_s);
    message << QString(s_hidingOf + script);
    message.setAutoStartService(false);
    const auto watcher = new QDBusPendingCallWatcher(QDBusConnection::sessionBus().asyncCall(message), context);
    QObject::connect(watcher, &QDBusPendingCallWatcher::finished, context, [done](QDBusPendingCallWatcher *watcher) {
        watcher->deleteLater();
        const QDBusPendingReply<QString> reply = *watcher;
        reply.isError() ? done({}, reply.error().message()) : done(reply.value(), {});
    });
}

// ---- screen-off ----

// A battery of the computer, not that of a mouse, which PowerDevil ignores too.
bool hasBattery()
{
    const QDir root(qEnvironmentVariable("OLEDCARE_SYSFS_POWER", u"/sys/class/power_supply"_s));
    const auto read = [&root](const QString &supply, const QString &name) {
        QFile file(root.filePath(supply + u'/' + name));
        return file.open(QIODevice::ReadOnly) ? QString::fromLatin1(file.readAll()).trimmed() : QString();
    };
    return std::ranges::any_of(root.entryList(QDir::Dirs | QDir::NoDotAndDotDot), [&read](const QString &supply) {
        return read(supply, u"type"_s) == "Battery"_L1 && read(supply, u"scope"_s) != "Device"_L1;
    });
}

QStringList profiles()
{
    return hasBattery() ? QStringList{u"AC"_s, u"Battery"_s, u"LowBattery"_s} : QStringList{u"AC"_s};
}

// The keys of a profile as they are, to put them back as they were, missing ones included.
QVariantMap screenOffKeys(const KConfig &config, const QString &profile)
{
    const KConfigGroup display = config.group(profile).group(u"Display"_s);
    QVariantMap keys;
    for (const QString &key : {s_whenIdle, s_idleTimeout}) {
        if (display.hasKey(key)) {
            keys.insert(key, display.readEntry(key, QString()));
        }
    }
    return keys;
}

bool writeScreenOffKeys(KConfig &config, const QString &profile, const QVariantMap &keys)
{
    KConfigGroup display = config.group(profile).group(u"Display"_s);
    for (const QString &key : {s_whenIdle, s_idleTimeout}) {
        keys.contains(key) ? display.writeEntry(key, keys[key].toString()) : display.deleteEntry(key);
    }
    return config.sync();
}

// After how long PowerDevil turns off the screen, 0 for never. As in powerdevil 6.8.4, DPMS::loadAction().
// shortcut: the defaults of a desktop, while PowerDevil has others in tablet mode; upgrade if someone has a convertible.
int screenOffSeconds(const QString &profile, const QVariantMap &keys)
{
    const bool whenIdle = !QStringList{u"false"_s, u"no"_s, u"off"_s, u"0"_s}.contains(keys.value(s_whenIdle).toString().toLower());
    const int timeout = keys.value(s_idleTimeout, profile == "Battery"_L1 ? 300 : profile == "LowBattery"_L1 ? 120 : 600).toInt();
    return !whenIdle || timeout < 0 ? 0 : std::max(timeout, 30);
}

bool isScreenOffOk(int seconds)
{
    return seconds > 0 && seconds <= s_longestScreenOff;
}

// powerdevilrc has no watcher: refreshStatus() reloads the profile, and with it the time; reparseConfiguration() does not.
void refreshPowerDevil()
{
    QDBusMessage message = QDBusMessage::createMethodCall(u"org.kde.Solid.PowerManagement"_s,
                                                          u"/org/kde/Solid/PowerManagement"_s,
                                                          u"org.kde.Solid.PowerManagement"_s,
                                                          u"refreshStatus"_s);
    message.setAutoStartService(false);
    QDBusConnection::sessionBus().asyncCall(message);
}

// ---- dark-theme ----

struct Scheme {
    QString id; ///< The name of its file, which is what kdeglobals and plasma-apply-colorscheme use.
    QString name;
    double luminance; ///< Of the background of windows, from 0 to 1.
};

// A color as KConfig writes it, "r,g,b", or as it also reads it, "#rrggbb" or "#aarrggbb".
double luminance(const QString &color)
{
    QList<double> channels;
    bool valid = true;
    if (color.startsWith(u'#') && (color.size() == 7 || color.size() == 9)) {
        for (qsizetype i = color.size() - 6; i < color.size() && valid; i += 2) {
            channels += color.mid(i, 2).toUInt(&valid, 16);
        }
    } else {
        for (const QString &channel : color.split(u',')) {
            channels += channel.trimmed().toDouble(&valid);
            if (!valid) {
                break;
            }
        }
    }
    if (!valid || channels.size() < 3) {
        return 1; // Only a known dark background makes a scheme dark.
    }
    const auto linear = [](double channel) {
        channel /= 255;
        return channel <= 0.04045 ? channel / 12.92 : std::pow((channel + 0.055) / 1.055, 2.4);
    };
    return 0.2126 * linear(channels[0]) + 0.7152 * linear(channels[1]) + 0.0722 * linear(channels[2]);
}

Scheme readScheme(const QString &id, const KConfig &config)
{
    return {id, config.group(u"General"_s).readEntry("Name", id), luminance(config.group(u"Colors:Window"_s).readEntry("BackgroundNormal", QString()))};
}

QList<Scheme> installedSchemes()
{
    QList<Scheme> schemes;
    const QStringList folders = QStandardPaths::locateAll(QStandardPaths::GenericDataLocation, u"color-schemes"_s, QStandardPaths::LocateDirectory);
    for (const QString &folder : folders) {
        for (const QFileInfo &file : QDir(folder).entryInfoList({u"*.colors"_s}, QDir::Files)) {
            // The first folder is that of the user, which hides the others.
            if (std::ranges::find(schemes, file.completeBaseName(), &Scheme::id) == schemes.end()) {
                schemes += readScheme(file.completeBaseName(), KConfig(file.absoluteFilePath(), KConfig::SimpleConfig));
            }
        }
    }
    return schemes;
}

KConfig kdeglobals()
{
    return KConfig(u"kdeglobals"_s, KConfig::CascadeConfig);
}

QString currentScheme()
{
    return kdeglobals().group(u"General"_s).readEntry("ColorScheme", u"BreezeLight"_s); // The default of Plasma.
}

// The dark scheme with the longest name in common, so that it looks alike; else Breeze Dark; else the darkest.
std::optional<Scheme> darkRelative(const QList<Scheme> &schemes, const QString &current)
{
    const auto rank = [&current](const Scheme &scheme) {
        return std::tuple(std::ranges::mismatch(scheme.id, current).in1 - scheme.id.cbegin(), scheme.id == "BreezeDark"_L1, -scheme.luminance);
    };
    std::optional<Scheme> best;
    for (const Scheme &scheme : schemes) {
        if (scheme.luminance < s_lightest && (!best || rank(scheme) > rank(*best))) {
            best = scheme;
        }
    }
    return best;
}

}

Auditor::Clocks Auditor::Clocks::now()
{
    const auto read = [](clockid_t clock) {
        timespec time{};
        clock_gettime(clock, &time);
        return duration_cast<milliseconds>(seconds(time.tv_sec) + nanoseconds(time.tv_nsec));
    };
    return {read(CLOCK_MONOTONIC), read(CLOCK_BOOTTIME)};
}

Auditor::Auditor(WaylandSession &session, QObject *parent)
    : QObject(parent)
    , m_state(KSharedConfig::openStateConfig())
    , m_session(session)
    , m_restLook(Clocks::now())
{
    const KConfigGroup brightness = m_state->group(u"Brightness"_s);
    for (const QString &stretch : brightness.readEntry("History", QStringList())) {
        const QStringList fields = stretch.split(u' ');
        if (fields.size() == 3) {
            m_brightnessHistory += Stretch{fields[0].toLongLong(), fields[1].toLongLong(), fields[2].toInt()};
        }
    }
    m_brightnessSince = brightness.readEntry("Since", qint64(0));
    // While nobody is logged in, or the machine is off, nobody sees the screen. 10 min of that are taken for a rest.
    const KConfigGroup rest = m_state->group(u"Rest"_s);
    if (QDateTime::currentSecsSinceEpoch() - rest.readEntry("SavedAt", qint64(0)) < seconds(s_rest).count()) {
        m_onTime = seconds(rest.readEntry("OnSeconds", qint64(0)));
    }
    connect(&m_session, &WaylandSession::powerChanged, this, &Auditor::updateScreenOn);

    // Only its changes wake the daemon: RN2.
    m_brightnessService.setConnection(QDBusConnection::sessionBus());
    m_brightnessService.addWatchedService(s_brightnessService);
    connect(&m_brightnessService, &QDBusServiceWatcher::serviceOwnerChanged, this, &Auditor::askBrightness);
    for (const QString &change : {u"DisplayAdded"_s, u"DisplayRemoved"_s}) {
        QDBusConnection::sessionBus().connect(s_brightnessService, s_brightnessPath, s_brightnessInterface, change, this, SLOT(askBrightness()));
    }
}

void Auditor::setDisplays(const QStringList &oled, qsizetype connected)
{
    if (oled == m_oled && connected == m_connected) {
        return;
    }
    m_oled = oled;
    m_connected = connected;
    updateScreenOn();
    askBrightness();
}

void Auditor::save()
{
    advanceRest();
    closeStretch();
    QStringList history;
    for (const Stretch &stretch : std::as_const(m_brightnessHistory)) {
        history += u"%1 %2 %3"_s.arg(stretch.start).arg(stretch.seconds).arg(stretch.percent);
    }
    KConfigGroup brightness = m_state->group(u"Brightness"_s);
    brightness.writeEntry("History", history);
    brightness.writeEntry("Since", m_brightnessSince);
    KConfigGroup rest = m_state->group(u"Rest"_s);
    rest.writeEntry("OnSeconds", qint64(duration_cast<seconds>(m_onTime).count()));
    rest.writeEntry("SavedAt", QDateTime::currentSecsSinceEpoch());
    m_state->sync();
    openStretch();
}

void Auditor::review(const std::function<void(const Entries &)> &done)
{
    const Entries first = screenOff();
    if (m_oled.isEmpty()) {
        done(first + Entries{darkTheme()});
        return;
    }
    const Entries last = {darkTheme(), brightness(), rest()};
    const QString script =
        uR"(
const connectors = %1;
const found = [];
for (const panel of panels()) {
    const connector = connectors.find(name => screenForConnector(name) >= 0 && screenForConnector(name) === panel.screen);
    if (connector !== undefined) {
        found.push({id: panel.id, connector: connector, hiding: hidingOf(panel)});
    }
}
print(JSON.stringify(found));
)"_s.arg(json(QJsonArray::fromStringList(m_oled)));
    evaluate(this, script, [this, first, last, done](const QString &output, const QString &error) {
        if (!error.isEmpty()) {
            qCDebug(OLEDCARE) << "Could not ask plasmashell for its panels:" << error;
        }
        done(first + panels(output) + last);
    });
}

void Auditor::applyFix(const QString &id, const QString &choice, const Done &done)
{
    const QString check = id.section(u'/', 0, 0);
    const QString target = id.section(u'/', 1);
    if (check == "screen-off"_L1 && profiles().contains(target)) {
        fixScreenOff(id, target, choice, done);
    } else if (check == "panel-autohide"_L1) {
        fixPanel(id, target, choice, done);
    } else if (id == "dark-theme"_L1) {
        fixTheme(choice, done);
    } else if (id == "panel-rest"_L1) {
        // KWin turns off every screen together, so the entry says when there are others: see rest().
        done(!choice.isEmpty()                ? u"This fix has no choices"_s
                 : m_oled.isEmpty()           ? u"There is no OLED display"_s
                 : m_session.turnScreensOff() ? QString()
                                              : u"KWin does not offer to turn off the screen"_s);
    } else if (id == "brightness"_L1) {
        done(u"The brightness is only advice: there is nothing to apply"_s);
    } else {
        done(u"There is no check \"%1\""_s.arg(id));
    }
}

void Auditor::undoFix(const QString &id, const Done &done)
{
    const QString check = id.section(u'/', 0, 0);
    const QString target = id.section(u'/', 1);
    if (check == "screen-off"_L1) {
        undoScreenOff(id, target, done);
    } else if (check == "panel-autohide"_L1) {
        undoPanel(id, target, done);
    } else if (id == "dark-theme"_L1) {
        undoTheme(done);
    } else {
        done(s_nothingToUndo);
    }
}

// ---- Fixes ----

std::optional<Auditor::Fix> Auditor::fixOf(const QString &id) const
{
    const QString saved = m_state->group(u"Fixes"_s).readEntry(id, QString());
    if (saved.isEmpty()) {
        return std::nullopt;
    }
    const QJsonObject fix = QJsonDocument::fromJson(saved.toUtf8()).object();
    return Fix{fix[u"previous"_s].toVariant(), fix[u"applied"_s].toVariant()};
}

bool Auditor::remember(const QString &id, const QVariant &previous, const QVariant &applied)
{
    const std::optional<Fix> before = fixOf(id);
    const QJsonObject fix = {{u"previous"_s, QJsonValue::fromVariant(previous)}, {u"applied"_s, QJsonValue::fromVariant(applied)}};
    m_state->group(u"Fixes"_s).writeEntry(id, QString::fromUtf8(QJsonDocument(fix).toJson(QJsonDocument::Compact)));
    if (!m_state->sync()) {
        qCWarning(OLEDCARE) << "Could not keep what the fix" << id << "replaces";
        restore(id, before); // Or a later sync would keep a fix that was never applied.
        return false;
    }
    return true;
}

void Auditor::restore(const QString &id, const std::optional<Fix> &fix)
{
    KConfigGroup fixes = m_state->group(u"Fixes"_s);
    if (fix) {
        const QJsonObject kept = {{u"previous"_s, QJsonValue::fromVariant(fix->previous)}, {u"applied"_s, QJsonValue::fromVariant(fix->applied)}};
        fixes.writeEntry(id, QString::fromUtf8(QJsonDocument(kept).toJson(QJsonDocument::Compact)));
    } else {
        fixes.deleteEntry(id);
    }
    m_state->sync();
}

void Auditor::forget(const QString &id)
{
    m_state->group(u"Fixes"_s).deleteEntry(id);
    m_state->sync();
    qCInfo(OLEDCARE) << "Undid the fix" << id;
}

QVariantMap Auditor::undoFields(const QString &id, const QVariant &current) const
{
    const std::optional<Fix> fix = fixOf(id);
    const bool same = fix && fix->applied == current;
    QVariantMap fields = {{u"undoable"_s, same}, {u"undoBlocked"_s, fix && !same}};
    if (fix) {
        fields[u"previous"_s] = fix->previous;
    }
    return fields;
}

// ---- screen-off ----

Auditor::Entries Auditor::screenOff() const
{
    const KConfig effective(u"powerdevilrc"_s, KConfig::CascadeConfig);
    const KConfig user(u"powerdevilrc"_s, KConfig::SimpleConfig); // What the fix writes, and the undo puts back.
    Entries entries;
    for (const QString &profile : profiles()) {
        const QString id = u"screen-off/"_s + profile;
        const int seconds = screenOffSeconds(profile, screenOffKeys(effective, profile));
        QVariantMap entry = undoFields(id, screenOffKeys(user, profile));
        if (entry.contains(u"previous"_s)) {
            entry[u"previous"_s] = screenOffSeconds(profile, entry[u"previous"_s].toMap());
        }
        entry.insert(entryOf(id, profile, isScreenOffOk(seconds), seconds));
        entry[u"proposed"_s] = s_proposedScreenOff;
        entries += entry;
    }
    return entries;
}

void Auditor::fixScreenOff(const QString &id, const QString &profile, const QString &choice, const Done &done)
{
    KConfig user(u"powerdevilrc"_s, KConfig::SimpleConfig);
    const QVariantMap before = screenOffKeys(user, profile);
    const QVariantMap after = {{s_whenIdle, u"true"_s}, {s_idleTimeout, QString::number(s_proposedScreenOff)}};
    if (!choice.isEmpty() || isScreenOffOk(screenOffSeconds(profile, screenOffKeys(KConfig(u"powerdevilrc"_s), profile)))) {
        done(choice.isEmpty() ? s_nothingToFix : u"This fix has no choices"_s);
        return;
    }
    // What to undo is kept first: a fix that nothing can undo must never stay applied.
    const std::optional<Fix> kept = fixOf(id);
    if (!remember(id, before, after)) {
        done(s_notKept);
        return;
    }
    if (!writeScreenOffKeys(user, profile, after)) {
        restore(id, kept);
        done(u"Could not write powerdevilrc"_s);
        return;
    }
    qCInfo(OLEDCARE) << "Applied the fix" << id;
    refreshPowerDevil();
    done({});
}

void Auditor::undoScreenOff(const QString &id, const QString &profile, const Done &done)
{
    KConfig user(u"powerdevilrc"_s, KConfig::SimpleConfig);
    const std::optional<Fix> fix = fixOf(id);
    if (!fix || screenOffKeys(user, profile) != fix->applied.toMap()) {
        done(fix ? s_changedSince : s_nothingToUndo);
        return;
    }
    if (!writeScreenOffKeys(user, profile, fix->previous.toMap())) {
        done(u"Could not write powerdevilrc"_s);
        return;
    }
    forget(id);
    refreshPowerDevil();
    done({});
}

// ---- panel-autohide ----

Auditor::Entries Auditor::panels(const QString &found) const
{
    Entries entries;
    const QJsonArray panels = QJsonDocument::fromJson(found.toUtf8()).array();
    for (const QJsonValue &panel : panels) {
        const QString id = u"panel-autohide/%1"_s.arg(panel[u"id"_s].toInteger());
        const QString hiding = panel[u"hiding"_s].toString();
        QVariantMap entry = undoFields(id, hiding);
        entry.insert(entryOf(id, panel[u"connector"_s].toString(), s_hiding.contains(hiding), hiding));
        entries += entry;
    }
    return entries;
}

void Auditor::fixPanel(const QString &id, const QString &panel, const QString &choice, const Done &done)
{
    bool number = false;
    const int containment = panel.toInt(&number);
    if (!number || !s_hiding.contains(choice)) {
        done(number ? u"Choose %1"_s.arg(s_hiding.join(u" or "_s)) : u"There is no check \"%1\""_s.arg(id));
        return;
    }
    const QString script =
        uR"(
const panel = panelById(%1);
// Only a panel that the audit lists: one on an OLED output.
if (panel && %3.some(name => screenForConnector(name) >= 0 && screenForConnector(name) === panel.screen)) {
    const before = hidingOf(panel);
    if (before === 'none' || before === 'windowsgobelow') {
        panel.hiding = %2;
    }
    print(before);
}
)"_s.arg(containment)
            .arg(json(choice), json(QJsonArray::fromStringList(m_oled)));
    evaluate(this, script, [this, id, choice, done](const QString &before, const QString &error) {
        if (!error.isEmpty() || before.isEmpty() || s_hiding.contains(before)) {
            done(!error.isEmpty() ? error : before.isEmpty() ? u"There is no such panel on an OLED display"_s : s_nothingToFix);
            return;
        }
        if (remember(id, before, choice)) {
            qCInfo(OLEDCARE) << "Applied the fix" << id;
            done({});
            return;
        }
        // plasmashell only tells what there was while it changes it: so it is put back.
        const QString back = u"const panel = panelById(%1); if (panel && hidingOf(panel) === %2) { panel.hiding = %3; }"_s;
        evaluate(this, back.arg(id.section(u'/', 1).toInt()).arg(json(choice), json(before)), [done](const QString &, const QString &) {
            done(s_notKept);
        });
    });
}

void Auditor::undoPanel(const QString &id, const QString &panel, const Done &done)
{
    const std::optional<Fix> fix = fixOf(id);
    if (!fix) {
        done(s_nothingToUndo);
        return;
    }
    const QString script =
        uR"(
const panel = panelById(%1);
if (panel) {
    const now = hidingOf(panel);
    if (now === %2) {
        panel.hiding = %3;
    }
    print(now);
}
)"_s.arg(panel.toInt())
            .arg(json(fix->applied.toString()), json(fix->previous.toString()));
    evaluate(this, script, [this, id, applied = fix->applied.toString(), done](const QString &now, const QString &error) {
        if (!error.isEmpty() || now != applied) {
            done(!error.isEmpty() ? error : now.isEmpty() ? u"There is no such panel"_s : s_changedSince);
            return;
        }
        forget(id);
        done({});
    });
}

// ---- dark-theme ----

QVariantMap Auditor::darkTheme() const
{
    const QList<Scheme> schemes = installedSchemes();
    const QString id = currentScheme();
    const auto known = std::ranges::find(schemes, id, &Scheme::id);
    // One that is not installed any more still shows its colors in kdeglobals.
    const Scheme current = known != schemes.end() ? *known : readScheme(id, kdeglobals());
    const bool light = current.luminance >= s_lightest;
    const std::optional<Scheme> proposed = light ? darkRelative(schemes, id) : std::nullopt;

    QVariantMap entry = undoFields(u"dark-theme"_s, id);
    if (entry.contains(u"previous"_s)) {
        const QString previous = entry[u"previous"_s].toString();
        const auto found = std::ranges::find(schemes, previous, &Scheme::id);
        entry[u"previousName"_s] = found != schemes.end() ? found->name : previous;
    }
    entry.insert(entryOf(u"dark-theme"_s, QString(), !light, id));
    entry[u"currentName"_s] = current.name;
    entry[u"proposed"_s] = proposed ? proposed->id : QString();
    entry[u"proposedName"_s] = proposed ? proposed->name : QString();
    return entry;
}

void Auditor::fixTheme(const QString &choice, const Done &done)
{
    const QVariantMap entry = darkTheme();
    const QString proposed = entry[u"proposed"_s].toString();
    if (!choice.isEmpty() || proposed.isEmpty()) {
        done(!choice.isEmpty() ? u"This fix has no choices"_s : entry[u"ok"_s].toBool() ? s_nothingToFix : u"There is no dark color scheme"_s);
        return;
    }
    const std::optional<Fix> kept = fixOf(u"dark-theme"_s);
    if (!remember(u"dark-theme"_s, entry[u"current"_s].toString(), proposed)) {
        done(s_notKept);
        return;
    }
    applyScheme(proposed, [this, kept, done](const QString &error) {
        if (error.isEmpty()) {
            qCInfo(OLEDCARE) << "Applied the fix" << "dark-theme";
        } else {
            restore(u"dark-theme"_s, kept);
        }
        done(error);
    });
}

void Auditor::undoTheme(const Done &done)
{
    const std::optional<Fix> fix = fixOf(u"dark-theme"_s);
    if (!fix || currentScheme() != fix->applied.toString()) {
        done(fix ? s_changedSince : s_nothingToUndo);
        return;
    }
    applyScheme(fix->previous.toString(), [this, done](const QString &error) {
        if (error.isEmpty()) {
            forget(u"dark-theme"_s);
        }
        done(error);
    });
}

// As the KCM of colors does, with what it installs for that. A program, so it runs under MemoryDenyWriteExecute too.
void Auditor::applyScheme(const QString &scheme, const std::function<void(const QString &error)> &done)
{
    const auto process = new QProcess(this);
    process->setProcessChannelMode(QProcess::MergedChannels);
    QProcessEnvironment environment = QProcessEnvironment::systemEnvironment();
    environment.insert(u"QT_QPA_PLATFORM"_s, u"offscreen"_s); // A QGuiApplication that shows nothing: it needs no compositor.
    process->setProcessEnvironment(environment);
    connect(process, &QProcess::errorOccurred, this, [process, done](QProcess::ProcessError error) {
        if (error == QProcess::FailedToStart) { // Then it does not finish.
            process->deleteLater();
            done(u"Could not run plasma-apply-colorscheme: %1"_s.arg(process->errorString()));
        }
    });
    connect(process, &QProcess::finished, this, [process, scheme, done](int code, QProcess::ExitStatus status) {
        process->deleteLater();
        if (status != QProcess::NormalExit || code != 0 || currentScheme() != scheme) {
            done(u"plasma-apply-colorscheme did not apply %1: %2"_s.arg(scheme, QString::fromLocal8Bit(process->readAll()).trimmed()));
            return;
        }
        done({});
    });
    process->start(u"plasma-apply-colorscheme"_s, {scheme});
    // One that hangs would leave the caller without an answer, and itself running for good.
    const int timeout = qEnvironmentVariableIntValue("OLEDCARE_SCHEME_TIMEOUT_MS");
    QTimer::singleShot(timeout > 0 ? milliseconds(timeout) : milliseconds(s_schemeTimeout), process, [process] {
        qCWarning(OLEDCARE) << "plasma-apply-colorscheme does not end: killing it";
        process->kill(); // Then it finishes, as crashed.
    });
}

// ---- brightness ----

QVariantMap Auditor::brightness()
{
    const qint64 now = QDateTime::currentSecsSinceEpoch();
    const qint64 from = now - s_day;
    double sum = 0;
    qint64 seen = 0;
    const auto add = [&](qint64 start, qint64 seconds, int percent) {
        const qint64 counted = std::clamp(start + seconds - from, qint64(0), seconds);
        sum += double(counted) * percent;
        seen += counted;
    };
    for (const Stretch &stretch : std::as_const(m_brightnessHistory)) {
        add(stretch.start, stretch.seconds, stretch.percent);
    }
    if (m_openStretch) {
        add(m_openStretch->first, duration_cast<seconds>(steady_clock::now() - m_openStretch->second).count(), *m_brightness);
    }
    const int average = seen > 0 ? int(std::lround(sum / double(seen))) : -1;
    const bool complete = m_brightnessSince > 0 && m_brightnessSince <= from;
    QVariantMap entry = entryOf(u"brightness"_s, QString(), average <= s_brightest, average);
    entry.insert(QVariantMap{{u"since"_s, complete ? from : m_brightnessSince}, {u"complete"_s, complete}, {u"available"_s, m_brightness.has_value()}});
    return entry;
}

// PowerDevil tells whether each of its displays is built in, not its connector. So the OLED one is the built-in one if
// that is OLED, or the only one there is. With more to choose from, nobody can tell, and no brightness is better than
// that of another screen.
void Auditor::askBrightness()
{
    const int ask = ++m_brightnessAsk;
    if (m_oled.isEmpty()) {
        watchDisplay({}, {});
        return;
    }
    const auto call = [this](const QString &path, const QString &method, const QVariantList &arguments) {
        QDBusMessage message = QDBusMessage::createMethodCall(s_brightnessService, path, s_properties, method);
        message.setArguments(arguments);
        message.setAutoStartService(false);
        return new QDBusPendingCallWatcher(QDBusConnection::sessionBus().asyncCall(message), this);
    };
    const auto names = call(s_brightnessPath, u"Get"_s, {s_brightnessInterface, u"DisplaysDBusNames"_s});
    connect(names, &QDBusPendingCallWatcher::finished, this, [this, ask, call](QDBusPendingCallWatcher *watcher) {
        watcher->deleteLater();
        const QDBusPendingReply<QDBusVariant> reply = *watcher;
        const QStringList displays = reply.isError() ? QStringList() : reply.value().variant().toStringList();
        if (ask != m_brightnessAsk) {
            return;
        }
        if (displays.isEmpty()) {
            watchDisplay({}, {});
            return;
        }
        const auto found = std::make_shared<QMap<QString, QVariantMap>>();
        const auto pending = std::make_shared<qsizetype>(displays.size());
        for (const QString &display : displays) {
            const QString path = s_brightnessPath + u'/' + display;
            connect(call(path, u"GetAll"_s, {s_displayInterface}), &QDBusPendingCallWatcher::finished, this, [=, this](QDBusPendingCallWatcher *watcher) {
                watcher->deleteLater();
                const QDBusPendingReply<QVariantMap> reply = *watcher;
                if (!reply.isError()) {
                    found->insert(path, reply.value());
                }
                if (--*pending > 0 || ask != m_brightnessAsk) {
                    return;
                }
                const bool builtIn = std::ranges::any_of(m_oled, [](const QString &connector) {
                    return connector.startsWith("eDP"_L1) || connector.startsWith("LVDS"_L1) || connector.startsWith("DSI"_L1);
                });
                QStringList candidates;
                for (const auto &[candidate, properties] : found->asKeyValueRange()) {
                    if (builtIn ? properties.value(u"IsInternal"_s).toBool() : m_connected == 1) {
                        candidates += candidate;
                    }
                }
                candidates.size() == 1 ? watchDisplay(candidates.constFirst(), found->value(candidates.constFirst())) : watchDisplay({}, {});
            });
        }
    });
}

void Auditor::watchDisplay(const QString &path, const QVariantMap &properties)
{
    if (path != m_display) {
        const auto change = [this](const QString &display, auto method) {
            if (!display.isEmpty()) {
                (QDBusConnection::sessionBus().*method)(s_brightnessService,
                                                        display,
                                                        s_properties,
                                                        u"PropertiesChanged"_s,
                                                        this,
                                                        SLOT(onBrightnessChanged(QString, QVariantMap, QStringList)));
            }
        };
        using Method = bool (QDBusConnection::*)(const QString &, const QString &, const QString &, const QString &, QObject *, const char *);
        change(m_display, Method(&QDBusConnection::disconnect));
        change(path, Method(&QDBusConnection::connect));
        m_display = path;
        qCDebug(OLEDCARE) << "The brightness of the OLED display is that of" << (path.isEmpty() ? u"none"_s : path);
    }
    m_rawBrightness = 0;
    m_maxBrightness = 0;
    onBrightnessChanged(s_displayInterface, properties, {}); // Without a display there is no maximum, so no brightness.
}

void Auditor::onBrightnessChanged(const QString &interface, const QVariantMap &changed, const QStringList &)
{
    if (interface != s_displayInterface) {
        return;
    }
    m_rawBrightness = changed.value(u"Brightness"_s, m_rawBrightness).toInt();
    m_maxBrightness = changed.value(u"MaxBrightness"_s, m_maxBrightness).toInt();
    setBrightness(m_maxBrightness > 0 ? std::optional(int(std::lround(100.0 * m_rawBrightness / m_maxBrightness))) : std::nullopt);
}

void Auditor::setBrightness(std::optional<int> percent)
{
    if (percent != m_brightness) {
        closeStretch();
        m_brightness = percent;
        openStretch();
    }
}

void Auditor::openStretch()
{
    if (m_brightness && m_screenOn && !m_openStretch) {
        const qint64 now = QDateTime::currentSecsSinceEpoch();
        m_openStretch = {now, steady_clock::now()}; // The time awake: a suspension does not count.
        m_brightnessSince = m_brightnessSince > 0 ? m_brightnessSince : now;
    }
}

void Auditor::closeStretch()
{
    if (!m_openStretch) {
        return;
    }
    const qint64 seconds = duration_cast<std::chrono::seconds>(steady_clock::now() - m_openStretch->second).count();
    if (seconds > 0) { // Shorter ones, such as those of a slider on its way, change nothing.
        m_brightnessHistory += Stretch{m_openStretch->first, seconds, *m_brightness};
    }
    m_openStretch.reset();
    const qint64 from = QDateTime::currentSecsSinceEpoch() - s_day;
    m_brightnessHistory.removeIf([from](const Stretch &stretch) {
        return stretch.start + stretch.seconds < from;
    });
}

// ---- panel-rest ----

void Auditor::updateScreenOn()
{
    const bool on = m_session.isOn(m_oled);
    if (on != m_screenOn) {
        onScreenOn(on);
    }
}

void Auditor::onScreenOn(bool on)
{
    advanceRest();
    closeStretch();
    m_screenOn = on;
    m_dark = 0ms;
    openStretch(); // The time off does not count in the brightness.
}

// Called at each change, and when asked: nothing wakes the daemon to keep it up to date.
void Auditor::advanceRest()
{
    const Clocks now = Clocks::now();
    const milliseconds awake = now.awake - m_restLook.awake;
    const milliseconds asleep = now.total - m_restLook.total - awake;
    m_restLook = now;
    if (!m_screenOn) {
        m_dark += awake + asleep;
        m_onTime = m_dark >= s_rest ? 0ms : m_onTime;
    } else if (asleep >= s_rest) {
        m_onTime = awake; // Rested while suspended. On since then, at most for all the time awake.
    } else {
        m_onTime += awake; // A short suspension is neither a rest nor time on.
    }
}

QVariantMap Auditor::rest()
{
    advanceRest();
    QVariantMap entry = entryOf(u"panel-rest"_s, QString(), m_onTime <= s_longestOn, qint64(duration_cast<seconds>(m_onTime).count()));
    entry[u"everyScreen"_s] = m_connected > 1; // What its fix turns off, besides the OLED display.
    return entry;
}
