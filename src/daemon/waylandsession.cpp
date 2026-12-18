/*
    SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
    SPDX-License-Identifier: GPL-2.0-or-later
*/

#include "waylandsession.h"

#include "logging.h"

#include <algorithm>
#include <utility>

#include <wayland-client-protocol.h>
#include <wayland-dpms-client-protocol.h>
#include <wayland-ext-idle-notify-v1-client-protocol.h>

using namespace std::chrono_literals;

static constexpr auto s_firstWait = 1s;
static constexpr auto s_longestWait = 30s;

IdleNotification::~IdleNotification()
{
    if (m_notification) {
        ext_idle_notification_v1_destroy(m_notification);
    }
}

// The C callbacks of Wayland.
struct WaylandSession::Listeners {
    static WaylandSession *session(void *data)
    {
        return static_cast<WaylandSession *>(data);
    }

    static void global(void *data, wl_registry *registry, uint32_t name, const char *interface, uint32_t version)
    {
        const auto is = [interface](const wl_interface &other) {
            return qstrcmp(interface, other.name) == 0;
        };
        WaylandSession *self = session(data);
        if (is(wl_output_interface) && version >= WL_OUTPUT_NAME_SINCE_VERSION) {
            const auto output = static_cast<wl_output *>(wl_registry_bind(registry, name, &wl_output_interface, WL_OUTPUT_NAME_SINCE_VERSION));
            wl_output_add_listener(output, &s_output, self);
            self->watchPower(*self->m_outputs.insert(name, {output, {}}));
        } else if (is(wl_seat_interface) && !self->m_seat) {
            self->m_seat = static_cast<wl_seat *>(wl_registry_bind(registry, name, &wl_seat_interface, 1));
        } else if (is(ext_idle_notifier_v1_interface) && version >= EXT_IDLE_NOTIFIER_V1_GET_INPUT_IDLE_NOTIFICATION_SINCE_VERSION) {
            self->m_notifier = static_cast<ext_idle_notifier_v1 *>(
                wl_registry_bind(registry, name, &ext_idle_notifier_v1_interface, EXT_IDLE_NOTIFIER_V1_GET_INPUT_IDLE_NOTIFICATION_SINCE_VERSION));
        } else if (is(org_kde_kwin_dpms_manager_interface) && !self->m_dpms) {
            self->m_dpms = static_cast<org_kde_kwin_dpms_manager *>(wl_registry_bind(registry, name, &org_kde_kwin_dpms_manager_interface, 1));
            for (Output &output : self->m_outputs) {
                self->watchPower(output);
            }
        }
    }

    static void globalRemove(void *data, wl_registry *, uint32_t name)
    {
        const Output removed = session(data)->m_outputs.take(name);
        if (removed.output) {
            if (removed.dpms) {
                org_kde_kwin_dpms_release(removed.dpms);
            }
            wl_output_destroy(removed.output);
            session(data)->announce();
            session(data)->updateScreenOn();
        }
    }

    static void powerMode(void *data, org_kde_kwin_dpms *dpms, uint32_t mode)
    {
        for (Output &output : session(data)->m_outputs) {
            if (output.dpms == dpms) {
                output.on = mode == ORG_KDE_KWIN_DPMS_MODE_ON;
            }
        }
        session(data)->updateScreenOn();
    }

    static void outputName(void *data, wl_output *output, const char *name)
    {
        for (Output &known : session(data)->m_outputs) {
            if (known.output == output) {
                known.name = QString::fromUtf8(name);
            }
        }
    }

    static void outputDone(void *data, wl_output *)
    {
        session(data)->announce();
    }

    static constexpr wl_registry_listener s_registry = {.global = global, .global_remove = globalRemove};
    static constexpr wl_output_listener s_output = {
        .geometry = [](void *, wl_output *, int32_t, int32_t, int32_t, int32_t, int32_t, const char *, const char *, int32_t) { },
        .mode = [](void *, wl_output *, uint32_t, int32_t, int32_t, int32_t) { },
        .done = outputDone,
        .scale = [](void *, wl_output *, int32_t) { },
        .name = outputName,
        .description = [](void *, wl_output *, const char *) { },
    };
    static constexpr org_kde_kwin_dpms_listener s_power = {
        .supported = [](void *, org_kde_kwin_dpms *, uint32_t) { }, // KWin can turn them off anyway, at least a virtual one.
        .mode = powerMode,
        .done = [](void *, org_kde_kwin_dpms *) { },
    };
    static constexpr ext_idle_notification_v1_listener s_notification = {
        .idled =
            [](void *data, ext_idle_notification_v1 *) {
                Q_EMIT static_cast<IdleNotification *>(data)->idled();
            },
        .resumed =
            [](void *data, ext_idle_notification_v1 *) {
                Q_EMIT static_cast<IdleNotification *>(data)->resumed();
            },
    };
};

WaylandSession::WaylandSession(QObject *parent)
    : QObject(parent)
    , m_wait(s_firstWait)
{
    m_retry.setSingleShot(true);
    connect(&m_retry, &QTimer::timeout, this, &WaylandSession::connectNow);
}

WaylandSession::~WaylandSession()
{
    disconnectFromKWin();
}

void WaylandSession::connectNow()
{
    if (m_display) {
        return;
    }
    m_retry.stop();
    m_display = wl_display_connect(nullptr);
    if (!m_display) {
        tryAgainLater();
        return;
    }
    m_socket = std::make_unique<QSocketNotifier>(wl_display_get_fd(m_display), QSocketNotifier::Read);
    connect(m_socket.get(), &QSocketNotifier::activated, this, &WaylandSession::dispatch);
    m_registry = wl_display_get_registry(m_display);
    wl_registry_add_listener(m_registry, &Listeners::s_registry, this);
    flush();
}

void WaylandSession::tryAgainLater()
{
    m_retry.start(m_wait);
    m_wait = std::min(m_wait * 2, s_longestWait);
}

void WaylandSession::dispatch()
{
    // Not wl_display_dispatch(), which waits for an event that it can deliver: there may be only some for a notification that has
    // just been destroyed, and then the next one may take hours.
    bool alive = wl_display_dispatch_pending(m_display) >= 0;
    if (alive && wl_display_prepare_read(m_display) == 0) {
        alive = wl_display_read_events(m_display) >= 0 && wl_display_dispatch_pending(m_display) >= 0;
    }
    if (alive) {
        flush();
        return;
    }
    qCInfo(OLEDCARE) << "Lost the connection to KWin";
    Q_EMIT lost(); // The notifications have to go before their connection.
    disconnectFromKWin();
    tryAgainLater();
}

void WaylandSession::disconnectFromKWin()
{
    if (!m_display) {
        return;
    }
    if (m_socket) {
        m_socket->setEnabled(false);
        m_socket.release()->deleteLater(); // It may be the one that is calling.
    }
    for (const Output &output : std::as_const(m_outputs)) {
        if (output.dpms) {
            org_kde_kwin_dpms_release(output.dpms);
        }
        wl_output_destroy(output.output);
    }
    m_outputs.clear();
    if (m_dpms) {
        org_kde_kwin_dpms_manager_destroy(std::exchange(m_dpms, nullptr));
    }
    if (m_notifier) {
        ext_idle_notifier_v1_destroy(std::exchange(m_notifier, nullptr));
    }
    if (m_seat) {
        wl_seat_destroy(std::exchange(m_seat, nullptr));
    }
    wl_registry_destroy(std::exchange(m_registry, nullptr));
    wl_display_disconnect(std::exchange(m_display, nullptr));
}

void WaylandSession::flush()
{
    wl_display_flush(m_display); // A full socket only delays it: there will be something to read, and then it runs again.
}

void WaylandSession::announce()
{
    QStringList names;
    for (const Output &output : std::as_const(m_outputs)) {
        if (output.name.isEmpty()) {
            return; // Its events are on their way.
        }
        names += output.name;
    }
    m_wait = s_firstWait;
    Q_EMIT ready(names);
}

std::unique_ptr<IdleNotification> WaylandSession::notifyWhenIdle(std::chrono::milliseconds timeout, IdleNotification::Inhibitors inhibitors)
{
    if (!m_notifier || !m_seat) {
        return nullptr;
    }
    const auto create =
        inhibitors == IdleNotification::Inhibitors::Ignore ? ext_idle_notifier_v1_get_input_idle_notification : ext_idle_notifier_v1_get_idle_notification;
    std::unique_ptr<IdleNotification> result(new IdleNotification);
    result->m_notification = create(m_notifier, uint32_t(timeout.count()), m_seat);
    ext_idle_notification_v1_add_listener(result->m_notification, &Listeners::s_notification, result.get());
    flush();
    return result;
}

void WaylandSession::watchPower(Output &output)
{
    if (m_dpms && !output.dpms) {
        output.dpms = org_kde_kwin_dpms_manager_get(m_dpms, output.output);
        org_kde_kwin_dpms_add_listener(output.dpms, &Listeners::s_power, this);
    }
}

void WaylandSession::updateScreenOn()
{
    const bool on = m_outputs.isEmpty() || std::ranges::any_of(m_outputs, &Output::on);
    if (on != std::exchange(m_screenOn, on)) {
        qCDebug(OLEDCARE) << "The screens are" << (on ? "on" : "off");
        Q_EMIT screenOnChanged(on);
    }
}

bool WaylandSession::isScreenOn() const
{
    return m_screenOn;
}

bool WaylandSession::turnScreensOff()
{
    bool asked = false;
    for (const Output &output : std::as_const(m_outputs)) {
        if (output.dpms) {
            org_kde_kwin_dpms_set(output.dpms, ORG_KDE_KWIN_DPMS_MODE_OFF);
            asked = true;
        }
    }
    if (asked) {
        flush();
    }
    return asked;
}
