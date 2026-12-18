/*
    SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
    SPDX-License-Identifier: GPL-2.0-or-later
*/

#pragma once

#include <QDBusServiceWatcher>
#include <QObject>

/**
 * The global shortcut that pauses or resumes protection (RF7). It has no key until the user gives it one in System
 * Settings, which saves it under the same names.
 *
 * Talks to kglobalaccel over D-Bus: KGlobalAccel needs a QAction, and a QAction crashes in a QCoreApplication (D9).
 * Never waits for an answer.
 */
class PauseShortcut : public QObject
{
    Q_OBJECT

public:
    explicit PauseShortcut(QObject *parent = nullptr);

Q_SIGNALS:
    void pressed();

private Q_SLOTS:
    void onPressed(const QString &component, const QString &action);

private:
    void announce();

    QDBusServiceWatcher m_service;
};
