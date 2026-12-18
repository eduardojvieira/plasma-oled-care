/*
    SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
    SPDX-License-Identifier: GPL-2.0-or-later
*/

#pragma once

#include <QDBusObjectPath>
#include <QObject>

/**
 * The systemd user unit of the daemon, which has no D-Bus activation. Starting it here is what "systemctl --user enable
 * --now oledcared" does, after clearing a failed state. Listens to systemd only while watching() is on.
 */
class ServiceControl : public QObject
{
    Q_OBJECT
    /// unknown (no systemd), missing, inactive, starting, active, failed or start-limit-hit.
    Q_PROPERTY(QString state READ state NOTIFY stateChanged)
    Q_PROPERTY(bool watching READ isWatching WRITE setWatching NOTIFY watchingChanged)

public:
    explicit ServiceControl(QObject *parent = nullptr);

    QString state() const;
    bool isWatching() const;
    void setWatching(bool watching);

    Q_INVOKABLE void start();

Q_SIGNALS:
    void stateChanged();
    void watchingChanged();
    void failed(const QString &message);

private Q_SLOTS:
    void refresh();

private:
    void setState(const QString &state);
    void manager(const QString &method, const QVariantList &arguments, std::function<void(const QVariantList &)> done);

    QString m_state = QStringLiteral("unknown");
    bool m_watching = false;
    QDBusObjectPath m_unit;
};
