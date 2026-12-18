/*
    SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
    SPDX-License-Identifier: GPL-2.0-or-later
*/

#pragma once

#include <QMap>
#include <QObject>
#include <QSocketNotifier>
#include <QTimer>

#include <chrono>
#include <memory>

struct ext_idle_notification_v1;
struct ext_idle_notifier_v1;
struct org_kde_kwin_dpms;
struct org_kde_kwin_dpms_manager;
struct wl_display;
struct wl_output;
struct wl_registry;
struct wl_seat;

class WaylandSession;

/** A notification of ext_idle_notifier_v1. Ends with the object, or when the connection is lost. */
class IdleNotification : public QObject
{
    Q_OBJECT

public:
    enum class Inhibitors {
        Follow, ///< Not idle while a visible window inhibits it, which is what KWin knows about. Nobody says when one appears.
        Ignore, ///< Only counts the input of the user.
    };

    ~IdleNotification() override;

Q_SIGNALS:
    void idled();
    void resumed();

private:
    friend class WaylandSession;
    IdleNotification() = default;
    ext_idle_notification_v1 *m_notification = nullptr;
};

/**
 * A connection to KWin that comes back when KWin restarts, for the list of outputs, whether they are on, and the idle
 * notifications.
 *
 * It is not that of a QGuiApplication, which ends with the compositor. It never waits for an answer: while KWin starts, its
 * socket accepts connections that nobody attends yet.
 */
class WaylandSession : public QObject
{
    Q_OBJECT

public:
    explicit WaylandSession(QObject *parent = nullptr);
    ~WaylandSession() override;

    /** Connects now instead of when the next attempt is due. Does nothing if it is connected. */
    void connectNow();

    /** Returns nothing if KWin does not offer it, or not yet: see ready(). */
    std::unique_ptr<IdleNotification> notifyWhenIdle(std::chrono::milliseconds timeout, IdleNotification::Inhibitors inhibitors);

    /** Whether one of those outputs is connected and on. An output is on until KWin says otherwise. */
    bool isOn(const QStringList &connectors) const;
    /** Asks KWin to turn off every output, until the next input: it turns them off together, whichever is asked. False if it
     * cannot be asked. */
    bool turnScreensOff();

Q_SIGNALS:
    /** Connected, with the names of the connectors that are in use. Again when they change. */
    void ready(const QStringList &connectors);
    /** An output was turned on or off, or is gone: see isOn(). */
    void powerChanged();
    /** The connection was lost. Every notification must be destroyed before returning. */
    void lost();

private:
    struct Listeners;
    struct Output {
        wl_output *output;
        QString name;
        org_kde_kwin_dpms *dpms = nullptr;
        bool on = true;
    };

    void dispatch();
    void disconnectFromKWin();
    void tryAgainLater();
    void announce();
    void flush();
    void watchPower(Output &output);

    wl_display *m_display = nullptr;
    wl_registry *m_registry = nullptr;
    wl_seat *m_seat = nullptr;
    ext_idle_notifier_v1 *m_notifier = nullptr;
    org_kde_kwin_dpms_manager *m_dpms = nullptr;
    QMap<quint32, Output> m_outputs;
    std::unique_ptr<QSocketNotifier> m_socket;
    QTimer m_retry;
    std::chrono::seconds m_wait;
};
