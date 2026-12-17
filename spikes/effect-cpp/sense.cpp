/*
    SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
    SPDX-License-Identifier: GPL-2.0-or-later
*/

#include "sense.h"

#include <core/rendertarget.h>
#include <core/renderviewport.h>
#include <opengl/glframebuffer.h>
#include <opengl/gltexture.h>

#include <QDebug>
#include <QElapsedTimer>

namespace KWin
{
static constexpr QSize s_grid(160, 100);

SenseSpike::SenseSpike()
{
    connect(&m_report, &QTimer::timeout, this, [this] {
        qWarning() << "SENSE frames" << m_frames << "damage" << m_damage.boundingRect();
        // Content may have changed after the last sample and then gone still, so that sample would be stale.
        // Force one repaint in that case, and none if nothing was painted since.
        m_samplePending = m_frames > 0 && !m_sampledLastFrame;
        if (m_samplePending) {
            effects->addRepaintFull();
        }
        m_frames = 0;
        m_damage = Region();
    });
    m_report.start(2000);
}

SenseSpike::~SenseSpike()
{
    effects->makeOpenGLContextCurrent();
    m_framebuffer.reset();
    m_texture.reset();
}

void SenseSpike::prePaintScreen(ScreenPrePaintData &data)
{
    // data.paint is empty here: the real damage only arrives in paintScreen().
    ++m_frames;
    effects->prePaintScreen(data);
}

bool SenseSpike::paintScreen(const RenderTarget &target, const RenderViewport &viewport, int mask, const Region &deviceRegion, LogicalOutput *screen)
{
    m_damage += deviceRegion;
    const bool painted = effects->paintScreen(target, viewport, mask, deviceRegion, screen);
    m_sampledLastFrame = painted && m_samplePending;
    if (m_sampledLastFrame) {
        m_samplePending = false;
        sample(target);
    }
    return painted;
}

void SenseSpike::sample(const RenderTarget &target)
{
    if (!m_texture) {
        m_texture = GLTexture::allocate(GL_RGBA8, s_grid);
        m_framebuffer = std::make_unique<GLFramebuffer>(m_texture.get());
    }
    QElapsedTimer timer;
    timer.start();

    GLint previousRead = 0;
    GLint previousDraw = 0;
    glGetIntegerv(GL_READ_FRAMEBUFFER_BINDING, &previousRead);
    glGetIntegerv(GL_DRAW_FRAMEBUFFER_BINDING, &previousDraw);

    // A single linear blit aliases. The real implementation needs a proper reduction and an async PBO read.
    const QSize source = target.size();
    glBindFramebuffer(GL_DRAW_FRAMEBUFFER, m_framebuffer->handle());
    glBlitFramebuffer(0, 0, source.width(), source.height(), 0, 0, s_grid.width(), s_grid.height(), GL_COLOR_BUFFER_BIT, GL_LINEAR);
    glBindFramebuffer(GL_READ_FRAMEBUFFER, m_framebuffer->handle());
    QByteArray pixels(s_grid.width() * s_grid.height() * 4, Qt::Uninitialized);
    glReadPixels(0, 0, s_grid.width(), s_grid.height(), GL_RGBA, GL_UNSIGNED_BYTE, pixels.data());

    glBindFramebuffer(GL_READ_FRAMEBUFFER, previousRead);
    glBindFramebuffer(GL_DRAW_FRAMEBUFFER, previousDraw);

    const auto green = [&](int x, int y) {
        return int(uchar(pixels[(y * s_grid.width() + x) * 4 + 1]));
    };
    qWarning() << "SENSE sample" << timer.nsecsElapsed() / 1000 << "us, green at middle" << green(80, 50) << "and at panel" << green(80, 99);
}

KWIN_EFFECT_FACTORY_SUPPORTED(SenseSpike, "metadata.json", return effects->isOpenGLCompositing();)
}

#include "sense.moc"
