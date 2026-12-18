/*
    SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
    SPDX-License-Identifier: GPL-2.0-or-later
*/

#pragma once

#include "audit.h"
#include "display.h"
#include "effect.h"
#include "guard.h"
#include "settings.h"
#include "shortcut.h"
#include "walltimer.h"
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
    Q_PROPERTY(QStringList OtherDimmingEffects READ otherDimmingEffects)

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
    QStringList otherDimmingEffects();

public Q_SLOTS:
    void Pause(uint seconds);
    void Resume();
    void SetOutputType(const QString &uuid, const QString &type);
    void Reset();
    void EnableEffect();
    void Preview(const QVariantMap &parameters);
    void StopPreview();
    QList<QVariantMap> Audit();
    void ApplyFix(const QString &id, const QString &choice);
    void UndoFix(const QString &id);

private:
    void onReady(const QStringList &connectors);
    void onLost();
    void onKWinStarted();
    void detect();
    void askTypes();
    void openSettings();
    void setType(const QString &uuid, OledCare::PanelType type, const QString &label);
    void update();
    void apply();
    void scheduleTick();
    void tick();
    void waitForEffect();
    void checkPause();
    void checkEffect();
    void publish();
    QStringList protectedOutputs() const;
    QStringList oledOutputs() const;

    OledCare::Settings m_settings;
    KConfigWatcher::Ptr m_settingsWatcher;
    const OledCare::PanelDatabase m_database;
    WaylandSession m_session;
    Guard m_guard;
    Auditor m_auditor;
    PauseShortcut m_shortcut;
    QDBusServiceWatcher m_notifications;
    QDBusServiceWatcher m_kwin;
    QStringList m_connectors;
    bool m_connectorsKnown = false;
    QList<OledCare::Display> m_displays;
    OledCare::Effect::State m_effectState = OledCare::Effect::State::Unknown;
    WallTimer m_tick;
    QTimer m_effectWait;
    QStringList m_otherDimming;
    QVariantMap m_preview; ///< Parameters shown instead of the saved ones.
    QTimer m_previewEnd;
    QDBusServiceWatcher m_previewCaller;
    WallTimer m_pauseEnd;
    qlonglong m_pausedUntil = 0;
    bool m_released = false; ///< Since Reset(), until Resume(): the parameters of the effect are not written.
    QVariantMap m_published;
};
