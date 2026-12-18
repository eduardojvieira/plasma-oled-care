/*
    SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
    SPDX-License-Identifier: GPL-2.0-or-later
*/

#pragma once

#include <QDBusServiceWatcher>
#include <QObject>
#include <QVariantMap>

/**
 * The daemon as QML sees it: its properties, kept up to date by its PropertiesChanged signals, and its methods, called
 * without waiting. Holds no logic of its own. See src/common/org.plasmaoledcare.Daemon1.xml.
 */
class DaemonClient : public QObject
{
    Q_OBJECT
    Q_PROPERTY(bool running READ isRunning NOTIFY changed)
    Q_PROPERTY(int stage READ stage NOTIFY changed)
    Q_PROPERTY(bool enabled READ isEnabled NOTIFY changed)
    Q_PROPERTY(qlonglong pausedUntil READ pausedUntil NOTIFY changed)
    Q_PROPERTY(QVariantList outputs READ outputs NOTIFY changed)
    Q_PROPERTY(QString effectState READ effectState NOTIFY changed)
    Q_PROPERTY(QStringList otherDimmingEffects READ otherDimmingEffects NOTIFY changed)
    Q_PROPERTY(QVariantList audit READ audit NOTIFY auditChanged)

public:
    explicit DaemonClient(QObject *parent = nullptr);

    bool isRunning() const;
    int stage() const;
    bool isEnabled() const;
    qlonglong pausedUntil() const;
    QVariantList outputs() const;
    QString effectState() const;
    QStringList otherDimmingEffects() const;
    QVariantList audit() const;

    Q_INVOKABLE void pause(uint seconds);
    Q_INVOKABLE void resume();
    Q_INVOKABLE void setOutputType(const QString &uuid, const QString &type);
    Q_INVOKABLE void enableEffect();
    /** Shows these parameters of the effect until stopPreview(), and for a while after the last call. */
    Q_INVOKABLE void preview(const QVariantMap &parameters);
    Q_INVOKABLE void stopPreview();
    /** Asks for the audit again. Changes nothing. */
    Q_INVOKABLE void refreshAudit();
    Q_INVOKABLE void applyFix(const QString &id, const QString &choice);
    Q_INVOKABLE void undoFix(const QString &id);

Q_SIGNALS:
    void changed();
    void auditChanged();
    /** A call failed. The message is for people, already translated. */
    void failed(const QString &message);

private Q_SLOTS:
    void onPropertiesChanged(const QString &interface, const QVariantMap &changed, const QStringList &invalidated);

private:
    void onRegistered();
    void onUnregistered();
    void merge(const QVariantMap &properties);
    void call(const QString &method, const QVariantList &arguments = {}, std::function<void()> done = {});

    QDBusServiceWatcher m_watcher;
    bool m_running = false;
    QVariantMap m_properties;
    QVariantList m_audit;
};
