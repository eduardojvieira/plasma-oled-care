/*
    SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
    SPDX-License-Identifier: GPL-2.0-or-later
*/

#pragma once

#include <KConfig>

#include <QVariantMap>

#include <memory>

namespace OledCare
{

class Settings;

/** The KWin effect, which takes its parameters from kwinrc. See the contract in docs/SPEC.md, section 4. */
namespace Effect
{

enum class Stage {
    Active = 0,
    Guard = 1,
    Paused = 2,
};

enum class State {
    Unknown, ///< KWin does not answer.
    NotInstalled,
    Unsupported, ///< Installed, but KWin loads no scripted effects: it has no graphics acceleration.
    NotLoaded, ///< Installed and supported, but not enabled.
    Loaded,
};

QString nameOf(State state);

/** Asks KWin, and waits for the answer for a short time. */
State queryState();

/** Only the file of the user, which is the one that gets written. The parameters are in the group s_group. */
std::unique_ptr<KConfig> openConfig();
inline const QString s_group = QStringLiteral("Effect-oledcare");

/** Writes the parameters that are different, and returns whether there was any. KWin does not notice by itself. */
bool write(const QVariantMap &parameters);

/**
 * Makes the effect read the parameters again, and look at the clock. Nothing happens if it is not loaded, nor if KWin is not
 * running: it also reads them when it loads. Asks for no answer, which would only wake up the daemon.
 */
void reconfigure();

/** The ids of the effects that KWin has loaded; none if it does not answer. */
QStringList loaded();

/** Turns the effect on where Desktop Effects does: KWin loads it at once, and at every login. */
bool enable();

/** Deletes every parameter, so that the effect leaves the screens alone. Needs no daemon. Imports the keys before, if needed. */
bool reset(Settings &settings);

}

}
