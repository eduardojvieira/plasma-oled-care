/*
    SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
    SPDX-License-Identifier: GPL-2.0-or-later
*/

#pragma once

#include "display.h"
#include "effect.h"
#include "guard.h"
#include "settings.h"
#include "waylandsession.h"

#include <KConfigWatcher>

#include <QDBusContext>
#include <QDBusServiceWatcher>
#include <QTimer>

/** Decides what the effect does. The D-Bus object: see org.plasmaoledcare.Daemon1.xml. */
class Daemon : public QObject, protected QDBusContext
{
    Q_OBJECT
    Q_PROPERTY(int Stage READ stage)
    Q_PROPERTY(bool Enabled READ isEnabled)
    Q_PROPERTY(qlonglong PausedUntil READ pausedUntil)
    Q_PROPERTY(QList<QVariantMap> Outputs READ outputs)
    Q_PROPERTY(QString EffectState READ effectState)
    Q_PROPERTY(bool SenseAvailable READ isSenseAvailable)

public:
    explicit Daemon(QObject *parent = nullptr);

    /** Leaves the screens as they were before starting. */
    void quit();

    int stage() const;
    bool isEnabled() const;
    qlonglong pausedUntil() const;
    QList<QVariantMap> outputs() const;
    QString effectState();
    bool isSenseAvailable() const;

public Q_SLOTS:
    void Pause(uint seconds);
    void Resume();
    void SetOutputType(const QString &uuid, const QString &type);
    void Reset();

private:
    void onReady(const QStringList &connectors);
    void onLost();
    void onKWinStarted();
    void detect();
    void update();
    void apply(bool evenIfEqual = false);
    void scheduleTick();
    void tick();
    void waitForEffect();
    void checkPause();
    void checkEffect();
    void publish();
    QStringList protectedOutputs() const;

    OledCare::Settings m_settings;
    KConfigWatcher::Ptr m_settingsWatcher;
    const OledCare::PanelDatabase m_database;
    WaylandSession m_session;
    Guard m_guard;
    QDBusServiceWatcher m_kwin;
    QStringList m_connectors;
    bool m_connectorsKnown = false;
    QList<OledCare::Display> m_displays;
    OledCare::Effect::State m_effectState = OledCare::Effect::State::Unknown;
    QTimer m_tick;
    QTimer m_effectWait;
    QTimer m_pauseEnd;
    qlonglong m_pausedUntil = 0;
    bool m_released = false; ///< Since Reset(), until Resume(): the parameters of the effect are not written.
    bool m_applying = false;
    bool m_applyAgain = false;
    QVariantMap m_published;
};
