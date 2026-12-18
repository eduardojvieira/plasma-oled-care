/*
    SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
    SPDX-License-Identifier: GPL-2.0-or-later
*/

// A white application window, with an optional white dialog and tooltip.
// Properties: title, width, height, output, state (normal, fullscreen, minimized, maximized, hidden), dialog, tooltip.
import QtQuick
import QtQuick.Window

Window {
    id: main

    color: "#ffffff"

    Remote {
        onPropsChanged: {
            main.title = props.title;
            main.screen = Qt.application.screens[props.output];
            // Qt goes back to the screen that contains the window's position.
            main.x = Qt.application.screens[props.output].virtualX;
            main.y = Qt.application.screens[props.output].virtualY;
            // Only its size as a normal window. Asking for it on the way to fullscreen races with KWin: when it loses, the
            // window is fullscreen for KWin and keeps this size, with the rest of the screen empty.
            if (props.state === "normal" || main.visibility === Window.Hidden) {
                main.width = props.width;
                main.height = props.height;
            }
            main.visibility = {
                normal: Window.Windowed,
                fullscreen: Window.FullScreen,
                minimized: Window.Minimized,
                maximized: Window.Maximized,
                hidden: Window.Hidden
            }[props.state];
            dialog.visible = props.dialog;
            tooltip.visible = props.tooltip;
        }
    }
    Window {
        id: dialog
        transientParent: main
        flags: Qt.Dialog
        title: main.title + " dialog"
        color: "#ffffff"
        width: 150
        height: 100
    }
    Window {
        id: tooltip
        transientParent: main
        flags: Qt.ToolTip
        color: "#ffffff"
        x: main.x + 20
        y: main.y + main.height + 20
        width: 150
        height: 100
    }
}
