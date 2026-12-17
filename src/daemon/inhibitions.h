/*
    SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
    SPDX-License-Identifier: GPL-2.0-or-later
*/

#pragma once

#include <QDBusMessage>
#include <QDBusServiceWatcher>
#include <QObject>

#include <optional>

/**
 * Whether someone asks PowerDevil to keep the screen on, e.g. a browser that plays a video.
 *
 * KWin does not know about these, nor does PowerDevil about those of Wayland. Only follows the changes between start() and
 * stop(), so that nothing wakes the daemon the rest of the time.
 */
class Inhibitions : public QObject
{
    Q_OBJECT

public:
    explicit Inhibitions(QObject *parent = nullptr);

    void start();
    void stop();

Q_SIGNALS:
    /** The first answer after start(), and every change. */
    void changed(bool inhibited);

private Q_SLOTS:
    void onPropertiesChanged(const QString &interface, const QVariantMap &changed, const QStringList &invalidated);

private:
    void ask();
    void set(bool inhibited);

    QDBusServiceWatcher m_watcher;
    std::optional<bool> m_inhibited;
    int m_round = 0; ///< To ignore the answers to earlier questions.
    bool m_following = false;
};
