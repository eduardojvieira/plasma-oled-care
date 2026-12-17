/*
    SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
    SPDX-License-Identifier: GPL-2.0-or-later
*/

#include "guard.h"

#include <algorithm>

using namespace std::chrono_literals;

// How long the screen can stay dimmed after e.g. a video starts by itself.
static constexpr auto s_probeInterval = 10s;
// KWin answers a probe at once. Without an answer, there is an inhibitor.
static constexpr auto s_verdictTimeout = 1s;
// How long the inhibitors have to be gone, at most: between two videos of a list there is none for a moment.
static constexpr auto s_settleTime = 30s;

Guard::Guard(WaylandSession &session, QObject *parent)
    : QObject(parent)
    , m_session(session)
{
    m_probe.setSingleShot(true);
    m_probe.setInterval(s_probeInterval);
    connect(&m_probe, &QTimer::timeout, this, &Guard::probe);
    m_verdict.setSingleShot(true);
    m_verdict.setInterval(s_verdictTimeout);
    connect(&m_verdict, &QTimer::timeout, this, &Guard::waitUntilFree);

    connect(&m_inhibitions, &Inhibitions::changed, this, [this](bool inhibited) {
        if (inhibited) {
            m_wasInhibited = true;
            m_free.reset();
            m_probe.stop();
            m_verdict.stop();
            setScreenFree(false);
        } else if (m_wasInhibited) {
            waitUntilFree();
        } else {
            probe();
        }
    });
}

void Guard::setTimeout(std::chrono::seconds timeout)
{
    if (m_timeout != timeout) {
        stop();
        m_timeout = timeout;
        start();
    }
}

void Guard::start()
{
    if (m_input || m_timeout == 0s) {
        return;
    }
    m_input = m_session.notifyWhenIdle(m_timeout, IdleNotification::Inhibitors::Ignore);
    if (m_input) {
        connect(m_input.get(), &IdleNotification::idled, this, &Guard::begin);
        connect(m_input.get(), &IdleNotification::resumed, this, &Guard::end);
    }
}

void Guard::stop()
{
    m_input.reset();
    end();
}

bool Guard::isActive() const
{
    return m_active;
}

bool Guard::isScreenFree() const
{
    return m_screenFree;
}

void Guard::begin()
{
    m_active = true;
    m_wasInhibited = false;
    Q_EMIT changed();
    m_inhibitions.start(); // And then, depending on its answer, probe().
}

void Guard::end()
{
    if (!m_active) {
        return;
    }
    m_active = false;
    m_screenFree = false;
    Q_EMIT changed(); // Before anything else: the user is waiting.
    m_inhibitions.stop();
    m_probe.stop();
    m_verdict.stop();
    m_free.reset();
}

void Guard::setScreenFree(bool free)
{
    if (m_screenFree != free) {
        m_screenFree = free;
        Q_EMIT changed();
    }
}

void Guard::probe()
{
    m_free = m_session.notifyWhenIdle(0ms, IdleNotification::Inhibitors::Follow);
    if (!m_free) {
        return;
    }
    m_verdict.start();
    connect(m_free.get(), &IdleNotification::idled, this, [this] {
        m_verdict.stop();
        setScreenFree(true);
        m_probe.start();
    });
}

void Guard::waitUntilFree()
{
    setScreenFree(false);
    m_free = m_session.notifyWhenIdle(std::min<std::chrono::milliseconds>(m_timeout, s_settleTime), IdleNotification::Inhibitors::Follow);
    if (m_free) {
        connect(m_free.get(), &IdleNotification::idled, this, [this] {
            setScreenFree(true);
            m_probe.start();
        });
    }
}
