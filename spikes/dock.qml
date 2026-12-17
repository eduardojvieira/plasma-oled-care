/*
    SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
    SPDX-License-Identifier: GPL-2.0-or-later
*/

// Fake Plasma panel: KWin reports it as dock=true thanks to the layer-shell scope.
// The black line is exactly one device pixel wide at x=100, to check position and sharpness.
import QtQuick
import QtQuick.Window
import org.kde.layershell as LS

Window {
    visible: true
    color: "#ffffff"
    height: 40
    width: 800
    LS.Window.scope: "dock"
    LS.Window.layer: LS.Window.LayerTop
    LS.Window.anchors: LS.Window.AnchorBottom | LS.Window.AnchorLeft | LS.Window.AnchorRight
    LS.Window.exclusionZone: 40
    Rectangle {
        x: 100 / Screen.devicePixelRatio
        width: 1 / Screen.devicePixelRatio
        height: parent.height
        color: "#000000"
        antialiasing: false
    }
}
