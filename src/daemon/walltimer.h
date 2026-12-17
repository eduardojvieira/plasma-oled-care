/*
    SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
    SPDX-License-Identifier: GPL-2.0-or-later
*/

#pragma once

#include <QObject>
#include <QSocketNotifier>

#include <chrono>

/**
 * Tells when the clock on the wall reaches a time. A QTimer does not count the time that the machine is suspended, and does not
 * notice that somebody sets the clock.
 */
class WallTimer : public QObject
{
    Q_OBJECT

public:
    explicit WallTimer(QObject *parent = nullptr);
    ~WallTimer() override;

    void start(std::chrono::sys_time<std::chrono::milliseconds> when);
    void stop();

Q_SIGNALS:
    /** It is time, or the clock has jumped: look at it, and start again if it is still early. */
    void timeout();

private:
    void set(std::chrono::milliseconds when);

    int m_fd;
    QSocketNotifier m_notifier;
};
