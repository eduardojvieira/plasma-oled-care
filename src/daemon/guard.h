/*
    SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
    SPDX-License-Identifier: GPL-2.0-or-later
*/

#pragma once

#include "inhibitions.h"
#include "waylandsession.h"

/**
 * The static guard of docs/SPEC.md, RF4: whether the user has been away for a while, and whether something needs the screen.
 *
 * KWin only tells about its inhibitors to a notification that is not idle yet. To learn that one appeared while the screen is
 * dimmed, it asks again from time to time with a new notification, which gets its answer at once if there are none.
 */
class Guard : public QObject
{
    Q_OBJECT

public:
    explicit Guard(WaylandSession &session, QObject *parent = nullptr);

    /** Starts to count if the timeout is another one. 0 turns it off. */
    void setTimeout(std::chrono::seconds timeout);

    /** After the session connects, and before it is lost. */
    void start();
    void stop();

    bool isActive() const;
    /** Whether the whole screen can be dimmed, and not only the panels. Only while it is active. */
    bool isScreenFree() const;

Q_SIGNALS:
    void changed();

private:
    void begin();
    void end();
    void setScreenFree(bool free);
    void probe();
    void waitUntilFree();

    WaylandSession &m_session;
    std::chrono::seconds m_timeout = std::chrono::seconds(0);
    std::unique_ptr<IdleNotification> m_input; ///< Nobody has touched anything for a while.
    std::unique_ptr<IdleNotification> m_free; ///< Only while it is active: nothing in KWin keeps the screen on.
    Inhibitions m_inhibitions;
    QTimer m_probe;
    QTimer m_verdict;
    bool m_active = false;
    bool m_screenFree = false;
    bool m_wasInhibited = false; ///< By PowerDevil, at some point since the guard began.
};
