/*
    SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
    SPDX-License-Identifier: GPL-2.0-or-later
*/

#pragma once

#include "edid.h"

namespace OledCare::Drm
{

/** The panel_type property of a connector, if the driver has it. @p device is a node such as /dev/dri/card1. */
PanelType panelType(const QString &device, quint32 connectorId);

}
