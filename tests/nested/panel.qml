/*
    SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
    SPDX-License-Identifier: GPL-2.0-or-later
*/

// Fake Plasma panel: KWin reports it as dock=true thanks to the layer-shell scope.
// Two black lines, each exactly one device pixel wide, show its position and sharpness on both axes.
// Properties: edge (top, bottom, left, right), thickness, length (0: the whole edge), margin, output, shown, color,
// and the scale of the output: Screen.devicePixelRatio rounds it up to an integer.
// A click toggles a white popup: like a panel menu, an xdg_popup whose parent is the panel.
import QtQuick
import QtQuick.Window
import org.kde.layershell as LS

Window {
    id: panel

    property real scale: 1

    color: "#ffffff"
    LS.Window.scope: "dock"
    LS.Window.layer: LS.Window.LayerTop
    LS.Window.keyboardInteractivity: LS.Window.KeyboardInteractivityNone // Like Plasma: panels do not take the focus.

    Remote {
        property var current: ({})
        onPropsChanged: {
            const horizontal = props.edge === "top" || props.edge === "bottom";
            const edges = {
                top: LS.Window.AnchorTop,
                bottom: LS.Window.AnchorBottom,
                left: LS.Window.AnchorLeft,
                right: LS.Window.AnchorRight
            };
            const along = horizontal ? edges.left | edges.right : edges.top | edges.bottom;
            // A layer surface belongs to its output and edge from its creation. To move it, close it and open another.
            if (props.output !== current.output || props.edge !== current.edge) {
                panel.visible = false;
            }
            current = props;
            panel.scale = props.scale;
            panel.color = props.color;
            panel.screen = Qt.application.screens[props.output];
            // Qt goes back to the screen that contains the window's position.
            panel.x = Qt.application.screens[props.output].virtualX;
            panel.y = Qt.application.screens[props.output].virtualY;
            panel.LS.Window.anchors = edges[props.edge] | (props.length ? 0 : along);
            panel.LS.Window.margins.left = props.margin;
            panel.LS.Window.margins.right = props.margin;
            panel.LS.Window.margins.top = props.margin;
            panel.LS.Window.margins.bottom = props.margin;
            panel.width = horizontal ? props.length || panel.screen.width : props.thickness;
            panel.height = horizontal ? props.thickness : props.length || panel.screen.height;
            panel.visible = props.shown;
        }
    }
    Rectangle {
        x: 12 / panel.scale
        width: 1 / panel.scale
        height: parent.height
        color: "#000000"
        antialiasing: false
    }
    Rectangle {
        y: 12 / panel.scale
        width: parent.width
        height: 1 / panel.scale
        color: "#000000"
        antialiasing: false
    }
    MouseArea {
        anchors.fill: parent
        onClicked: popup.visible = !popup.visible
    }
    Window {
        id: popup
        transientParent: panel
        flags: Qt.Popup
        color: "#ffffff"
        x: panel.x + 200
        y: panel.y - 210
        width: 200
        height: 200
    }
}
