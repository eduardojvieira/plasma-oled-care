/*
    SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
    SPDX-License-Identifier: GPL-2.0-or-later
*/

// Test-only effect that counts the frames KWin composes, for RN1. It never asks for a repaint, so it does not
// disturb what it measures. Read it with org.kde.kwin.Effects.debug("oledcare-framecounter", "").

#include <effect/effect.h>
#include <effect/effecthandler.h>

namespace KWin
{
class FrameCounter : public Effect
{
    Q_OBJECT

public:
    void prePaintScreen(ScreenPrePaintData &data) override
    {
        ++m_frames;
        effects->prePaintScreen(data);
    }

    QString debug(const QString &) const override
    {
        return QString::number(m_frames);
    }

    bool isActive() const override
    {
        return true;
    }

    bool blocksDirectScanout() const override
    {
        return false;
    }

private:
    quint64 m_frames = 0;
};

KWIN_EFFECT_FACTORY(FrameCounter, "metadata.json")
}

#include "framecounter.moc"
