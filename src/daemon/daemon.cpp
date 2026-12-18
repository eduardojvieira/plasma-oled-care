/*
    SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
    SPDX-License-Identifier: GPL-2.0-or-later
*/

#include "daemon.h"

#include "logging.h"

#include <KConfigGroup>
#include <KLocalizedString>
#include <KNotification>
#include <KSharedConfig>

#include <QDBusConnection>
#include <QDBusConnectionInterface>
#include <QDBusMessage>
#include <QDateTime>
#include <QProcess>

#include <algorithm>

using namespace OledCare;
using namespace Qt::StringLiterals;
using namespace std::chrono_literals;

static constexpr qlonglong s_untilResumed = -1;

// dimscreen also dims, but only behind the dialogs that ask for a password.
static const QStringList s_dimmingEffects = {u"diminactive"_s};

static const QStringList s_previewKeys = {u"PanelDim"_s, u"TargetDim"_s, u"GuardPanelDim"_s, u"GuardScreenDim"_s};
static constexpr auto s_previewTimeout = 15s; // System Settings renews it every 5 s: see Daemon1.xml.

Daemon::Daemon(QObject *parent)
    : QObject(parent)
    , m_settingsWatcher(KConfigWatcher::create(m_settings.sharedConfig()))
    , m_database(PanelDatabase::builtIn())
    , m_guard(m_session)
    , m_auditor(m_session)
    , m_notifications(u"org.freedesktop.Notifications"_s, QDBusConnection::sessionBus(), QDBusServiceWatcher::WatchForRegistration)
    , m_kwin(u"org.kde.KWin"_s, QDBusConnection::sessionBus(), QDBusServiceWatcher::WatchForRegistration)
    , m_previewCaller(QString(), QDBusConnection::sessionBus(), QDBusServiceWatcher::WatchForUnregistration)
{
    m_settings.importEffectKeys();
    connect(m_settingsWatcher.get(), &KConfigWatcher::configChanged, this, [this] {
        m_settings.load();
        detect();
    });

    // The effect computes the step of the shift from the clock, so a tick has to come just after each change.
    connect(&m_tick, &WallTimer::timeout, this, &Daemon::tick);
    m_effectWait.setSingleShot(true);
    connect(&m_effectWait, &QTimer::timeout, this, &Daemon::waitForEffect);
    connect(&m_pauseEnd, &WallTimer::timeout, this, &Daemon::checkPause);
    m_previewEnd.setSingleShot(true);
    connect(&m_previewEnd, &QTimer::timeout, this, &Daemon::StopPreview);
    connect(&m_previewCaller, &QDBusServiceWatcher::serviceUnregistered, this, &Daemon::StopPreview);

    connect(&m_guard, &Guard::changed, this, &Daemon::update);
    connect(&m_session, &WaylandSession::ready, this, &Daemon::onReady);
    connect(&m_session, &WaylandSession::lost, this, &Daemon::onLost);
    connect(&m_kwin, &QDBusServiceWatcher::serviceRegistered, this, &Daemon::onKWinStarted);
    // At login the daemon may start before Plasma, which shows the notifications: a question then would be lost.
    connect(&m_notifications, &QDBusServiceWatcher::serviceRegistered, this, &Daemon::askTypes);
    connect(&m_shortcut, &PauseShortcut::pressed, this, [this] {
        qCInfo(OLEDCARE) << (m_pausedUntil != 0 ? "Resumed" : "Paused") << "with the shortcut";
        m_pausedUntil != 0 ? Resume() : Pause(0);
    });
    onKWinStarted();
}

void Daemon::quit()
{
    m_auditor.save();
    Effect::reset(m_settings);
}

// ---- KWin ----

void Daemon::onKWinStarted()
{
    m_session.connectNow();
    m_effectWait.start(0ms);
}

// KWin loads its effects some time after it appears on the bus, and does not tell.
void Daemon::waitForEffect()
{
    checkEffect();
    if (m_effectState == Effect::State::Loaded) {
        m_effectWait.setInterval(0ms);
        return;
    }
    if (m_effectWait.intervalAsDuration() < 30s) {
        m_effectWait.start(std::max<std::chrono::milliseconds>(250ms, m_effectWait.intervalAsDuration() * 2));
    }
}

void Daemon::checkEffect()
{
    m_effectState = Effect::queryState();
    publish();
}

void Daemon::onReady(const QStringList &connectors)
{
    m_connectors = connectors;
    m_connectorsKnown = true;
    detect();
    m_guard.start();
}

void Daemon::onLost()
{
    m_effectState = Effect::State::Unknown;
    m_guard.stop(); // The next KWin must not find the guard in kwinrc.
    publish();
}

// ---- State ----

void Daemon::detect()
{
    m_displays.clear();
    for (const QString &name : std::as_const(m_connectors)) {
        const Connector connector = Connector::read(name);
        const Display display = Display::detect(connector, m_settings.displayType(connector.displayId()), m_database);
        qCDebug(OLEDCARE) << name << "is" << display.label << nameOf(display.type) << "according to" << nameOf(display.source);
        m_displays += display;
    }
    m_auditor.setDisplays(oledOutputs(), m_displays.size());
    update();
    askTypes();
}

// A display that only looks OLED by its model name is protected, and the user is asked once whether it is: also across
// restarts of the daemon, whether or not they answer.
void Daemon::askTypes()
{
    if (!QDBusConnection::sessionBus().interface()->isServiceRegistered(m_notifications.watchedServices().constFirst())) {
        return;
    }
    const auto configure = [this](KNotification *notification) {
        connect(notification->addAction(i18nc("@action:button opens the settings", "Configure…")),
                &KNotificationAction::activated,
                this,
                &Daemon::openSettings);
    };
    bool asking = false;
    KConfigGroup asked = KSharedConfig::openStateConfig()->group(u"AskedType"_s);
    for (const Display &display : std::as_const(m_displays)) {
        if (display.source != Source::Database || asked.readEntry(display.id, false)) {
            continue;
        }
        asked.writeEntry(display.id, true);
        asked.sync();
        qCInfo(OLEDCARE) << "Asking whether" << display.connector << "is OLED";
        auto *notification = new KNotification(u"askType"_s, KNotification::Persistent, this);
        notification->setTitle(display.label.isEmpty() ? display.connector : u"%1 (%2)"_s.arg(display.label, display.connector));
        notification->setText(i18n("This display seems to be OLED, so it is being protected. Is that right?"));
        const QString uuid = display.id;
        const QString label = display.label;
        connect(notification->addAction(i18n("Yes, it is OLED")), &KNotificationAction::activated, this, [this, uuid, label] {
            setType(uuid, PanelType::Oled, label);
        });
        connect(notification->addAction(i18n("No, it is not")), &KNotificationAction::activated, this, [this, uuid, label] {
            setType(uuid, PanelType::Lcd, label);
        });
        configure(notification);
        notification->sendEvent();
        asking = true;
    }

    // Once, so that somebody who has just installed it learns that it is at work and that it has settings. A question
    // already says both.
    KConfigGroup state = KSharedConfig::openStateConfig()->group(u"General"_s);
    if (state.readEntry("Welcomed", false)) {
        return;
    }
    state.writeEntry("Welcomed", true);
    state.sync();
    if (asking) {
        return;
    }
    const QStringList oled = oledOutputs();
    auto *notification = new KNotification(u"welcome"_s, KNotification::Persistent, this);
    notification->setTitle(i18n("Plasma OLED Care"));
    notification->setText(oled.isEmpty() ? i18n("None of your displays looks OLED, so nothing is protected. If one is, say so in the settings.")
                                         : i18n("Your OLED display is now protected: the taskbar is dimmed and moves a few pixels from time to "
                                                "time. You can change how in the settings."));
    configure(notification);
    notification->sendEvent();
}

// With systemd-run, out of this unit: its restrictions would reach the module, which needs memory that is writable and
// executable for QML, and stopping the daemon would close it.
void Daemon::openSettings()
{
    const QString module = qEnvironmentVariable("OLEDCARE_KCM", u"kcm_oledcare"_s); // The unit gives the installed plugin.
    if (!QProcess::startDetached(u"systemd-run"_s, {u"--user"_s, u"--collect"_s, u"--quiet"_s, u"kcmshell6"_s, module})) {
        qCWarning(OLEDCARE) << "Could not run systemd-run to open the settings";
    }
}

void Daemon::setType(const QString &uuid, PanelType type, const QString &label)
{
    m_settings.setDisplayType(uuid, type, label);
    detect();
}

QStringList Daemon::oledOutputs() const
{
    QStringList names;
    for (const Display &display : m_displays) {
        if (display.type == PanelType::Oled) {
            names += display.connector;
        }
    }
    return names;
}

QStringList Daemon::protectedOutputs() const
{
    return m_settings.enabled() ? oledOutputs() : QStringList();
}

void Daemon::update()
{
    const bool acts = !protectedOutputs().isEmpty() && m_pausedUntil == 0;
    m_guard.setTimeout(std::chrono::seconds(acts && m_settings.guardEnabled() ? m_settings.guardTimeoutSec() : 0));
    apply();
    scheduleTick();
    publish();
}

void Daemon::apply()
{
    if (m_released || !m_connectorsKnown) {
        return;
    }
    QVariantMap parameters = m_settings.effectParameters();
    parameters[u"Outputs"_s] = protectedOutputs().join(u',');
    parameters[u"Stage"_s] = stage();
    if (!m_guard.isScreenFree()) {
        parameters[u"GuardScreenDim"_s] = 1.0;
    }
    if (!m_preview.isEmpty()) {
        // A brightness of the guard is chosen by looking at the guard.
        const bool guard = m_preview.contains(u"GuardPanelDim"_s) || m_preview.contains(u"GuardScreenDim"_s);
        parameters.insert(m_preview);
        parameters[u"Stage"_s] = int(guard ? Effect::Stage::Guard : Effect::Stage::Active);
    }
    if (Effect::write(parameters)) {
        Effect::reconfigure();
    }
}

// ---- Rhythm ----

void Daemon::scheduleTick()
{
    if (protectedOutputs().isEmpty() || m_pausedUntil != 0 || !m_settings.shiftEnabled()) {
        m_tick.stop();
        return;
    }
    const std::chrono::milliseconds interval = std::chrono::seconds(m_settings.shiftIntervalSec());
    const auto now = std::chrono::floor<std::chrono::milliseconds>(std::chrono::system_clock::now());
    m_tick.start(now + (interval - now.time_since_epoch() % interval) + 20ms);
}

void Daemon::tick()
{
    Effect::reconfigure();
    if (m_effectState != Effect::State::Loaded) {
        checkEffect();
    }
    scheduleTick();
}

// ---- D-Bus ----

int Daemon::stage() const
{
    return int(m_pausedUntil != 0 ? Effect::Stage::Paused : m_guard.isActive() ? Effect::Stage::Guard : Effect::Stage::Active);
}

bool Daemon::isEnabled() const
{
    return m_settings.enabled();
}

qlonglong Daemon::pausedUntil() const
{
    return m_pausedUntil;
}

QList<QVariantMap> Daemon::outputs() const
{
    QList<QVariantMap> list;
    for (const Display &display : m_displays) {
        list += QVariantMap{
            {u"uuid"_s, display.id},
            {u"connector"_s, display.connector},
            {u"label"_s, display.label},
            {u"type"_s, nameOf(display.type)},
            {u"source"_s, nameOf(display.source)},
            {u"confirmed"_s, display.isConfirmed()},
            {u"autoType"_s, nameOf(display.autoType)},
            {u"autoSource"_s, nameOf(display.autoSource)},
        };
    }
    return list;
}

// The user may have just installed or enabled it, and KWin does not tell.
QString Daemon::effectState()
{
    checkEffect();
    return Effect::nameOf(m_effectState);
}

bool Daemon::isSenseAvailable() const
{
    return false;
}

void Daemon::Pause(uint seconds)
{
    m_pausedUntil = seconds == 0 ? s_untilResumed : QDateTime::currentSecsSinceEpoch() + seconds;
    checkPause();
}

void Daemon::Resume()
{
    m_pausedUntil = 0;
    m_pauseEnd.stop();
    const bool released = std::exchange(m_released, false);
    update();
    if (released) {
        qCInfo(OLEDCARE) << "Back after a reset";
    }
}

void Daemon::checkPause()
{
    m_pauseEnd.stop();
    if (m_pausedUntil > 0) {
        if (m_pausedUntil <= QDateTime::currentSecsSinceEpoch()) {
            Resume();
            return;
        }
        m_pauseEnd.start(std::chrono::sys_seconds(std::chrono::seconds(m_pausedUntil)));
    }
    update();
}

void Daemon::SetOutputType(const QString &uuid, const QString &type)
{
    const auto display = std::ranges::find(m_displays, uuid, &Display::id);
    const PanelType choice = panelTypeFromString(type);
    if (display == m_displays.end() || (choice == PanelType::Unknown && type != "auto"_L1)) {
        sendErrorReply(QDBusError::InvalidArgs,
                       display == m_displays.end() ? u"There is no display \"%1\""_s.arg(uuid) : u"The type has to be oled, lcd or auto"_s);
        return;
    }
    setType(uuid, choice, display->label);
}

void Daemon::Reset()
{
    Pause(0);
    m_released = true;
    if (!Effect::reset(m_settings)) {
        sendErrorReply(QDBusError::Failed, u"Could not write kwinrc"_s);
    }
}

QStringList Daemon::otherDimmingEffects()
{
    m_otherDimming.clear();
    for (const QString &id : Effect::loaded()) {
        if (s_dimmingEffects.contains(id)) {
            m_otherDimming += id;
        }
    }
    publish();
    return m_otherDimming;
}

void Daemon::EnableEffect()
{
    if (!Effect::enable()) {
        sendErrorReply(QDBusError::Failed, u"Could not write kwinrc"_s);
        return;
    }
    m_effectWait.start(0ms); // KWin loads it in a moment, and does not tell.
}

void Daemon::Preview(const QVariantMap &parameters)
{
    QVariantMap preview;
    for (const auto &[key, value] : parameters.asKeyValueRange()) {
        bool number = false;
        const double level = value.toDouble(&number);
        if (!s_previewKeys.contains(key) || !number || level < 0 || level > 1) {
            sendErrorReply(QDBusError::InvalidArgs, u"Only %1 can be previewed, from 0 to 1"_s.arg(s_previewKeys.join(u", "_s)));
            return;
        }
        preview.insert(key, level);
    }
    if (preview.isEmpty()) {
        StopPreview();
        return;
    }
    m_preview = preview;
    m_previewCaller.setWatchedServices({message().service()});
    m_previewEnd.start(s_previewTimeout);
    apply();
}

void Daemon::StopPreview()
{
    m_previewEnd.stop();
    m_previewCaller.setWatchedServices({});
    if (!std::exchange(m_preview, {}).isEmpty()) {
        apply();
    }
}

// The audit may have to ask plasmashell or run a program: these answer when it is done, and the daemon goes on meanwhile.

static Auditor::Done answer(const QDBusMessage &request)
{
    return [request](const QString &error) {
        QDBusConnection::sessionBus().send(error.isEmpty() ? request.createReply() : request.createErrorReply(QDBusError::Failed, error));
    };
}

QList<QVariantMap> Daemon::Audit()
{
    setDelayedReply(true);
    m_auditor.review([request = message()](const QList<QVariantMap> &entries) {
        QDBusConnection::sessionBus().send(request.createReply(QVariant::fromValue(entries)));
    });
    return {};
}

void Daemon::ApplyFix(const QString &id, const QString &choice)
{
    setDelayedReply(true);
    m_auditor.applyFix(id, choice, answer(message()));
}

void Daemon::UndoFix(const QString &id)
{
    setDelayedReply(true);
    m_auditor.undoFix(id, answer(message()));
}

void Daemon::publish()
{
    const QVariantMap now = {
        {u"Stage"_s, stage()},
        {u"Enabled"_s, isEnabled()},
        {u"PausedUntil"_s, m_pausedUntil},
        {u"Outputs"_s, QVariant::fromValue(outputs())},
        {u"EffectState"_s, Effect::nameOf(m_effectState)},
        {u"OtherDimmingEffects"_s, m_otherDimming},
    };
    QVariantMap changed;
    for (const auto &[name, value] : now.asKeyValueRange()) {
        if (m_published.value(name) != value) {
            changed.insert(name, value);
        }
    }
    m_published = now;
    if (!changed.isEmpty()) {
        QDBusMessage signal = QDBusMessage::createSignal(u"/Daemon"_s, u"org.freedesktop.DBus.Properties"_s, u"PropertiesChanged"_s);
        signal.setArguments({u"org.plasmaoledcare.Daemon1"_s, changed, QStringList()});
        QDBusConnection::sessionBus().send(signal);
    }
}
