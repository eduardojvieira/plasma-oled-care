/*
    SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
    SPDX-License-Identifier: GPL-2.0-or-later
*/

#include "walltimer.h"

#include "logging.h"

#include <sys/timerfd.h>
#include <unistd.h>

#include <cerrno>
#include <cstdint>

using namespace std::chrono_literals;

WallTimer::WallTimer(QObject *parent)
    : QObject(parent)
    , m_fd(timerfd_create(CLOCK_REALTIME, TFD_NONBLOCK | TFD_CLOEXEC))
    , m_notifier(m_fd, QSocketNotifier::Read)
{
    if (m_fd < 0) {
        qCCritical(OLEDCARE) << "Could not create a timer:" << qt_error_string(errno);
    }
    connect(&m_notifier, &QSocketNotifier::activated, this, [this] {
        uint64_t times = 0;
        // ECANCELED: the clock has jumped, or the machine was suspended.
        if (read(m_fd, &times, sizeof(times)) == sizeof(times) || errno == ECANCELED) {
            stop();
            Q_EMIT timeout();
        }
    });
}

WallTimer::~WallTimer()
{
    m_notifier.setEnabled(false);
    close(m_fd);
}

void WallTimer::start(std::chrono::sys_time<std::chrono::milliseconds> when)
{
    set(std::max(when.time_since_epoch(), 1ms)); // Zero would stop it. A time that has gone by is reached at once.
}

void WallTimer::stop()
{
    set(0ms);
}

void WallTimer::set(std::chrono::milliseconds when)
{
    const auto seconds = std::chrono::floor<std::chrono::seconds>(when);
    const itimerspec value = {
        .it_interval = {},
        .it_value = {.tv_sec = time_t(seconds.count()), .tv_nsec = long(std::chrono::nanoseconds(when - seconds).count())},
    };
    timerfd_settime(m_fd, when == 0ms ? 0 : TFD_TIMER_ABSTIME | TFD_TIMER_CANCEL_ON_SET, &value, nullptr);
}
