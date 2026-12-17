/*
    SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
    SPDX-License-Identifier: GPL-2.0-or-later
*/

#pragma once

#include <effect/effect.h>
#include <effect/effecthandler.h>

#include <QTimer>

#include <memory>

namespace KWin
{
class GLFramebuffer;
class GLTexture;

// Proof that a C++ effect can read a reduced copy of the screen without extra frames.
class SenseSpike : public Effect
{
    Q_OBJECT

public:
    SenseSpike();
    ~SenseSpike() override;

    void prePaintScreen(ScreenPrePaintData &data) override;
    bool paintScreen(const RenderTarget &target, const RenderViewport &viewport, int mask, const Region &deviceRegion, LogicalOutput *screen) override;
    bool isActive() const override { return true; }
    bool blocksDirectScanout() const override { return false; }

private:
    void sample(const RenderTarget &target);

    QTimer m_report;
    int m_frames = 0;
    bool m_samplePending = true;
    bool m_sampledLastFrame = false;
    Region m_damage;
    std::unique_ptr<GLTexture> m_texture;
    std::unique_ptr<GLFramebuffer> m_framebuffer;
};
}
