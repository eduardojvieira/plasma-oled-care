/*
    SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
    SPDX-License-Identifier: GPL-2.0-or-later
*/

#pragma once

#include <KSharedConfig>

#include <QDBusServiceWatcher>
#include <QObject>
#include <QVariantMap>

#include <chrono>
#include <functional>
#include <optional>

class WaylandSession;

/**
 * The audit of other settings (RF6): see docs/SPEC.md. Reviewing them changes nothing. A fix keeps what it replaced in the
 * state of the daemon, so that it can be undone after a restart too, but only while nobody has changed it since.
 *
 * It also follows, without waking the daemon for anything else, the brightness of the screen and whether it is on.
 */
class Auditor : public QObject
{
    Q_OBJECT

public:
    using Entries = QList<QVariantMap>;
    /** Gets nothing when it worked, or why it did not. */
    using Done = std::function<void(const QString &error)>;

    explicit Auditor(WaylandSession &session, QObject *parent = nullptr);

    /** Keeps what has been seen until now for the next start: the daemon starts again at each login. */
    void save();

    /** One entry per check and target. @p oled are the connectors of the OLED displays, those whose panels count. */
    void review(const QStringList &oled, const std::function<void(const Entries &)> &done);
    void applyFix(const QString &id, const QString &choice, const QStringList &oled, const Done &done);
    void undoFix(const QString &id, const Done &done);

private Q_SLOTS:
    void onBrightnessChanged(const QString &interface, const QVariantMap &changed, const QStringList &invalidated);

private:
    /** CLOCK_MONOTONIC, which stops while the machine is suspended, and CLOCK_BOOTTIME, which does not. */
    struct Clocks {
        std::chrono::milliseconds awake, total;
        static Clocks now();
    };
    /** Some time with the same brightness, and the screen on. */
    struct Stretch {
        qint64 start; ///< Seconds since 1970.
        qint64 seconds; ///< Awake.
        int percent;
    };
    struct Fix {
        QVariant previous, applied;
    };

    Entries screenOff() const;
    void fixScreenOff(const QString &id, const QString &profile, const QString &choice, const Done &done);
    void undoScreenOff(const QString &id, const QString &profile, const Done &done);
    Entries panels(const QString &found) const;
    void fixPanel(const QString &id, const QString &panel, const QString &choice, const QStringList &oled, const Done &done);
    void undoPanel(const QString &id, const QString &panel, const Done &done);
    QVariantMap darkTheme() const;
    void fixTheme(const QString &choice, const Done &done);
    void undoTheme(const Done &done);
    void applyScheme(const QString &scheme, const std::function<void(const QString &error)> &done);
    QVariantMap brightness();
    QVariantMap rest();

    std::optional<Fix> fixOf(const QString &id) const;
    void remember(const QString &id, const QVariant &previous, const QVariant &applied);
    void forget(const QString &id);
    /** The fields of an entry about undoing its fix, now that it is @p current. */
    QVariantMap undoFields(const QString &id, const QVariant &current) const;

    void askBrightness();
    void setBrightness(std::optional<int> percent);
    void openStretch();
    void closeStretch();
    void onScreenOn(bool on);
    void advanceRest();

    KSharedConfig::Ptr m_state;
    WaylandSession &m_session;

    QDBusServiceWatcher m_brightnessService;
    int m_rawBrightness = 0;
    int m_maxBrightness = 0;
    std::optional<int> m_brightness; ///< Percent, if PowerDevil tells it.
    QList<Stretch> m_brightnessHistory; ///< Of the last day, oldest first.
    std::optional<std::pair<qint64, std::chrono::steady_clock::time_point>> m_openStretch;
    qint64 m_brightnessSince = 0; ///< The first data ever, in seconds since 1970.

    bool m_screenOn;
    Clocks m_restLook; ///< When m_onTime and m_dark were last brought up to date.
    std::chrono::milliseconds m_onTime{0}; ///< Since the screen last rested.
    std::chrono::milliseconds m_dark{0}; ///< Since it was turned off or suspended, if it is.
};
