/*
    SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
    SPDX-License-Identifier: GPL-2.0-or-later
*/

#pragma once

#include "daemonclient.h"
#include "kcmsettings.h"
#include "service.h"

#include <KQuickManagedConfigModule>

#include <QKeySequence>
#include <QTimer>

/**
 * The module in System Settings. Saves plasmaoledcarerc through KConfigXT; everything else goes to the daemon. The choices
 * about displays and the shortcut also wait for Apply.
 */
class Kcm : public KQuickManagedConfigModule
{
    Q_OBJECT
    Q_PROPERTY(OledCare::KcmSettings *settings READ settings CONSTANT)
    Q_PROPERTY(DaemonClient *daemon READ daemon CONSTANT)
    Q_PROPERTY(ServiceControl *service READ service CONSTANT)
    Q_PROPERTY(QVariantMap outputTypes READ outputTypes NOTIFY outputTypesChanged)
    Q_PROPERTY(QKeySequence pauseShortcut READ pauseShortcut WRITE setPauseShortcut NOTIFY pauseShortcutChanged)
    /// "audit" opens the audit at once: "kcmshell6 kcm_oledcare --args audit".
    Q_PROPERTY(QString startPage MEMBER m_startPage CONSTANT)

public:
    Kcm(QObject *parent, const KPluginMetaData &metaData, const QVariantList &args);
    ~Kcm() override;

    OledCare::KcmSettings *settings() const;
    DaemonClient *daemon() const;
    ServiceControl *service() const;

    /** What the user chose for each display, by uuid, including what is not applied yet: oled, lcd or auto. */
    QVariantMap outputTypes() const;
    Q_INVOKABLE void setOutputType(const QString &uuid, const QString &type);

    QKeySequence pauseShortcut() const;
    void setPauseShortcut(const QKeySequence &keys);

    void load() override;
    void save() override;
    void defaults() override;

Q_SIGNALS:
    void outputTypesChanged();
    void pauseShortcutChanged();

protected:
    bool isSaveNeeded() const override;
    bool isDefaults() const override;

private:
    QVariantMap appliedOutputTypes() const;
    void updatePreview();

    OledCare::KcmSettings *m_settings;
    DaemonClient *m_daemon;
    ServiceControl *m_service;
    QVariantMap m_outputTypes;
    QKeySequence m_pauseShortcut;
    QKeySequence m_savedPauseShortcut;
    QTimer m_previewRefresh;
    bool m_previewGuard = false; ///< Whether the brightness being chosen is one of the guard.
    QString m_startPage;
};
