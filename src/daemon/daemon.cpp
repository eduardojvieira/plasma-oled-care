/*
    SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
    SPDX-License-Identifier: GPL-2.0-or-later
*/

#include "daemon.h"

#include "logging.h"

#include <QDBusConnection>
#include <QDBusMessage>
#include <QDBusPendingCallWatcher>
#include <QDateTime>

#include <algorithm>
#include <limits>

using namespace OledCare;
using namespace Qt::StringLiterals;
using namespace std::chrono_literals;

static constexpr qlonglong s_untilResumed = -1;

Daemon::Daemon(QObject *parent)
    : QObject(parent)
    , m_settingsWatcher(KConfigWatcher::create(m_settings.sharedConfig()))
    , m_database(PanelDatabase::builtIn())
    , m_guard(m_session)
    , m_kwin(u"org.kde.KWin"_s, QDBusConnection::sessionBus(), QDBusServiceWatcher::WatchForRegistration)
{
    m_settings.importEffectKeys();
    connect(m_settingsWatcher.get(), &KConfigWatcher::configChanged, this, [this] {
        m_settings.load();
        detect();
    });

    // The effect computes the step of the shift from the clock, so a tick has to come just after each change.
    m_tick.setSingleShot(true);
    m_tick.setTimerType(Qt::PreciseTimer);
    connect(&m_tick, &QTimer::timeout, this, &Daemon::tick);
    m_effectWait.setSingleShot(true);
    connect(&m_effectWait, &QTimer::timeout, this, &Daemon::waitForEffect);
    m_pauseEnd.setSingleShot(true);
    connect(&m_pauseEnd, &QTimer::timeout, this, &Daemon::checkPause);

    connect(&m_guard, &Guard::changed, this, &Daemon::update);
    connect(&m_session, &WaylandSession::ready, this, &Daemon::onReady);
    connect(&m_session, &WaylandSession::lost, this, &Daemon::onLost);
    connect(&m_kwin, &QDBusServiceWatcher::serviceRegistered, this, &Daemon::onKWinStarted);
    onKWinStarted();
}

void Daemon::quit()
{
    Effect::reset(m_settings);
}

// ---- KWin ----

void Daemon::onKWinStarted()
{
    m_session.connectNow();
    m_effectWait.start(0ms);
}

// KWin loads its effects some time after it appears on the bus. The effect reads kwinrc then, but from what KWin had read when
// it started, which may be older than what is there now.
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
    const bool wasLoaded = m_effectState == Effect::State::Loaded;
    m_effectState = Effect::queryState();
    if (m_effectState == Effect::State::Loaded && !wasLoaded) {
        apply(true);
    }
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
    update();
}

QStringList Daemon::protectedOutputs() const
{
    QStringList names;
    for (const Display &display : m_displays) {
        if (display.type == PanelType::Oled) {
            names += display.connector;
        }
    }
    return m_settings.enabled() ? names : QStringList();
}

void Daemon::update()
{
    const bool acts = !protectedOutputs().isEmpty() && m_pausedUntil == 0;
    m_guard.setTimeout(std::chrono::seconds(acts && m_settings.guardEnabled() ? m_settings.guardTimeoutSec() : 0));
    apply();
    scheduleTick();
    publish();
}

// KWin reads the file some time after it is told to. Waiting for its answer before writing again keeps it from missing a state
// in between: the effect has to see the stage change to dim the screen again.
void Daemon::apply(bool evenIfEqual)
{
    if (m_released || !m_connectorsKnown) {
        return;
    }
    if (m_applying) {
        m_applyAgain = true;
        return;
    }
    QVariantMap parameters = m_settings.effectParameters();
    parameters[u"Outputs"_s] = protectedOutputs().join(u',');
    parameters[u"Stage"_s] = stage();
    if (!m_guard.isScreenFree()) {
        parameters[u"GuardScreenDim"_s] = 1.0;
    }
    if (!Effect::write(parameters) && !evenIfEqual) {
        return;
    }
    m_applying = true;
    const auto watcher = new QDBusPendingCallWatcher(Effect::reconfigure(), this);
    connect(watcher, &QDBusPendingCallWatcher::finished, this, [this, watcher] {
        watcher->deleteLater();
        m_applying = false;
        if (std::exchange(m_applyAgain, false)) {
            apply();
        }
    });
}

// ---- Rhythm ----

void Daemon::scheduleTick()
{
    if (protectedOutputs().isEmpty() || m_pausedUntil != 0 || !m_settings.shiftEnabled()) {
        m_tick.stop();
        return;
    }
    const std::chrono::milliseconds interval = std::chrono::seconds(m_settings.shiftIntervalSec());
    const std::chrono::milliseconds now(QDateTime::currentMSecsSinceEpoch());
    m_tick.start(interval - now % interval + 20ms);
}

void Daemon::tick()
{
    if (m_effectState == Effect::State::Loaded) {
        Effect::tick();
    } else {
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
        const qlonglong left = m_pausedUntil - QDateTime::currentSecsSinceEpoch();
        if (left <= 0) {
            Resume();
            return;
        }
        constexpr qlonglong longest = std::numeric_limits<int>::max() / 1000;
        m_pauseEnd.start(std::chrono::seconds(std::min(left, longest)));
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
    m_settings.setDisplayType(uuid, choice, display->label);
    detect();
}

void Daemon::Reset()
{
    Pause(0);
    m_released = true;
    Effect::reset(m_settings);
}

void Daemon::publish()
{
    const QVariantMap now = {
        {u"Stage"_s, stage()},
        {u"Enabled"_s, isEnabled()},
        {u"PausedUntil"_s, m_pausedUntil},
        {u"Outputs"_s, QVariant::fromValue(outputs())},
        {u"EffectState"_s, Effect::nameOf(m_effectState)},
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
