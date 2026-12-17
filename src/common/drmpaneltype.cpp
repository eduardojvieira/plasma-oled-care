/*
    SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
    SPDX-License-Identifier: GPL-2.0-or-later
*/

#include "drmpaneltype.h"

#include "display.h"

#include <QFile>

#include <fcntl.h>
#include <unistd.h>
#include <xf86drm.h>
#include <xf86drmMode.h>

#include <memory>

using namespace Qt::StringLiterals;

namespace OledCare::Drm
{

PanelType panelType(const QString &device, quint32 connectorId)
{
    const int fd = open(QFile::encodeName(device).constData(), O_RDWR | O_CLOEXEC);
    if (fd < 0) {
        return PanelType::Unknown;
    }
    // Whoever opens a card that has no master becomes its master, and KWin could not get it back, e.g. when the user
    // returns from another virtual terminal. Reading needs no privilege.
    if (drmIsMaster(fd)) {
        drmDropMaster(fd);
    }
    PanelType type = PanelType::Unknown;
    const std::unique_ptr<drmModeObjectProperties, decltype(&drmModeFreeObjectProperties)> properties(
        drmModeObjectGetProperties(fd, connectorId, DRM_MODE_OBJECT_CONNECTOR),
        drmModeFreeObjectProperties);
    for (uint32_t i = 0; properties && i < properties->count_props; ++i) {
        const std::unique_ptr<drmModePropertyRes, decltype(&drmModeFreeProperty)> property(drmModeGetProperty(fd, properties->props[i]), drmModeFreeProperty);
        if (!property || qstrncmp(property->name, "panel_type", DRM_PROP_NAME_LEN) != 0) {
            continue;
        }
        for (int j = 0; j < property->count_enums; ++j) {
            const drm_mode_property_enum &value = property->enums[j];
            if (value.value == properties->prop_values[i]) {
                type = panelTypeFromString(QString::fromLatin1(value.name, qstrnlen(value.name, DRM_PROP_NAME_LEN)));
            }
        }
    }
    close(fd);
    return type;
}

}
