// SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
// SPDX-License-Identifier: GPL-2.0-or-later

// The applet of the system tray: the state of the protection, and a way to pause it. It only shows what the daemon
// publishes; the module of System Settings does the rest.

import QtQuick
import QtQuick.Layouts
import org.kde.kcmutils as KCMUtils
import org.kde.kirigami as Kirigami
import org.kde.plasma.components as PlasmaComponents
import org.kde.plasma.core as PlasmaCore
import org.kde.plasma.extras as PlasmaExtras
import org.kde.plasma.plasmoid
import org.kde.plasma.workspace.dbus as DBus

import "status.js" as Status

PlasmoidItem {
    id: root

    readonly property string domain: "plasma_oled_care"
    property var daemon: ({})
    readonly property var daemonState: ({
        running: watcher.registered && daemon.EffectState !== undefined,
        service: "",
        effectState: daemon.EffectState,
        enabled: daemon.Enabled !== false,
        pausedUntil: Number(daemon.PausedUntil || 0),
        outputs: daemon.Outputs || [],
        otherDimmingEffects: daemon.OtherDimmingEffects || [],
    })
    readonly property var summary: Status.summary(daemonState)

    // The module wraps numbers and strings in objects with a value, so that it can send them back with their D-Bus type.
    function plain(value) {
        if (value === null || typeof value !== "object") {
            return value;
        }
        if (typeof value.length === "number") { // A list of strings is not an Array, only like one.
            return Array.from(value, plain);
        }
        if (Object.getPrototypeOf(value) !== Object.prototype && "value" in value) {
            return value.value;
        }
        const map = {};
        for (const key of Object.keys(value)) {
            map[key] = plain(value[key]);
        }
        return map;
    }
    // signature is that of all the arguments, in parentheses: "(su)". The callbacks get the reply, with value and error.
    function call(member, signature, args, done) {
        DBus.SessionBus.asyncCall({
            service: "org.plasmaoledcare.Daemon", path: "/Daemon", iface: member === "GetAll" ? "org.freedesktop.DBus.Properties" : "org.plasmaoledcare.Daemon1",
            member: member, signature: signature, arguments: args,
        }, done || (() => {}), error => console.warn("oledcare: " + member + " failed: " + error.error.message));
    }
    // Not DBus.Properties: in Plasma 6.8 it passes the changes on without decoding them, and a list of maps arrives unreadable.
    function refresh() {
        call("GetAll", "(s)", ["org.plasmaoledcare.Daemon1"], reply => root.daemon = plain(reply.value));
    }
    function pause(seconds) { call("Pause", "(u)", [new DBus.uint32(seconds)]); }
    function resume() { call("Resume", "()", []); }
    function configure() { KCMUtils.KCMLauncher.openSystemSettings("kcm_oledcare"); }

    DBus.DBusServiceWatcher {
        id: watcher
        busType: DBus.BusType.Session
        watchedService: "org.plasmaoledcare.Daemon"
        onRegisteredChanged: registered ? root.refresh() : (root.daemon = {})
        Component.onCompleted: if (registered) root.refresh()
    }
    DBus.SignalWatcher {
        busType: DBus.BusType.Session
        service: "org.plasmaoledcare.Daemon"
        path: "/Daemon"
        iface: "org.freedesktop.DBus.Properties"
        function dbusPropertiesChanged(iface, changed, invalidated) {
            if (String(iface) === "org.plasmaoledcare.Daemon1") { // Strings come wrapped, with their D-Bus type.
                root.daemon = Object.assign({}, root.daemon, root.plain(changed));
            }
        }
    }

    Plasmoid.icon: summary.icon
    Plasmoid.status: summary.status === "active" ? PlasmaCore.Types.ActiveStatus : PlasmaCore.Types.PassiveStatus
    toolTipMainText: summary.title
    toolTipSubText: summary.detail
    Plasmoid.contextualActions: [
        PlasmaCore.Action {
            text: i18nd(root.domain, "Configure OLED Care…")
            icon.name: "configure"
            onTriggered: root.configure()
        }
    ]

    fullRepresentation: PlasmaExtras.Representation {
        id: full
        Layout.minimumWidth: Kirigami.Units.gridUnit * 18
        Layout.minimumHeight: Kirigami.Units.gridUnit * 10
        collapseMarginsHint: true

        readonly property var problems: Status.messages(root.daemonState).filter(message => message.kind === "Error" || message.kind === "Warning")
        readonly property bool paused: root.daemonState.running && root.daemonState.pausedUntil !== 0
        readonly property bool canPause: root.daemonState.running && root.daemonState.enabled && !paused && problems.length === 0
                                         && Status.oledOutputs(root.daemonState).length > 0

        header: PlasmaExtras.PlasmoidHeading {
            RowLayout {
                anchors.fill: parent
                Kirigami.Heading {
                    Layout.fillWidth: true
                    level: 1
                    text: i18nd(root.domain, "OLED Care")
                    elide: Text.ElideRight
                }
                PlasmaComponents.ToolButton {
                    icon.name: "configure"
                    display: PlasmaComponents.AbstractButton.IconOnly
                    text: i18nd(root.domain, "Configure OLED Care…")
                    Accessible.name: text
                    onClicked: root.configure()
                    PlasmaComponents.ToolTip { text: parent.text }
                }
            }
        }

        contentItem: ColumnLayout {
            spacing: Kirigami.Units.largeSpacing

            RowLayout {
                Layout.fillWidth: true
                Layout.margins: Kirigami.Units.largeSpacing
                spacing: Kirigami.Units.largeSpacing

                Kirigami.Icon {
                    Layout.alignment: Qt.AlignTop
                    implicitWidth: Kirigami.Units.iconSizes.medium
                    implicitHeight: implicitWidth
                    source: root.summary.icon
                    Accessible.ignored: true
                }
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: Kirigami.Units.smallSpacing
                    Kirigami.Heading {
                        Layout.fillWidth: true
                        level: 3
                        text: root.summary.title
                        wrapMode: Text.Wrap
                    }
                    PlasmaComponents.Label {
                        Layout.fillWidth: true
                        visible: text !== ""
                        text: full.problems.length > 0 || full.paused ? root.summary.detail : ""
                        wrapMode: Text.Wrap
                    }
                }
            }

            // The displays, and what is known of each.
            ColumnLayout {
                Layout.fillWidth: true
                Layout.leftMargin: Kirigami.Units.largeSpacing
                Layout.rightMargin: Kirigami.Units.largeSpacing
                visible: root.daemonState.running && full.problems.length === 0
                spacing: Kirigami.Units.smallSpacing

                Repeater {
                    model: root.daemonState.outputs
                    delegate: RowLayout {
                        required property var modelData
                        Layout.fillWidth: true
                        spacing: Kirigami.Units.largeSpacing
                        PlasmaComponents.Label {
                            text: modelData.connector
                            font: Kirigami.Theme.fixedWidthFont
                        }
                        PlasmaComponents.Label {
                            Layout.fillWidth: true
                            text: modelData.label
                            elide: Text.ElideRight
                        }
                        PlasmaComponents.Label {
                            text: Status.typeText(modelData)
                            color: Kirigami.Theme.disabledTextColor
                        }
                    }
                }
            }

            Kirigami.Separator {
                Layout.fillWidth: true
                visible: full.canPause || full.paused
            }

            RowLayout {
                Layout.fillWidth: true
                Layout.margins: Kirigami.Units.largeSpacing
                visible: full.canPause
                spacing: Kirigami.Units.smallSpacing
                PlasmaComponents.Label {
                    text: i18nd(root.domain, "Pause:")
                }
                PlasmaComponents.Button {
                    text: i18nd(root.domain, "15 min")
                    Accessible.name: i18nd(root.domain, "Pause for 15 minutes")
                    onClicked: root.pause(15 * 60)
                }
                PlasmaComponents.Button {
                    text: i18nd(root.domain, "1 hour")
                    Accessible.name: i18nd(root.domain, "Pause for 1 hour")
                    onClicked: root.pause(60 * 60)
                }
                PlasmaComponents.Button {
                    text: i18nd(root.domain, "Until resumed")
                    Accessible.name: i18nd(root.domain, "Pause until resumed")
                    onClicked: root.pause(0)
                }
            }

            PlasmaComponents.Button {
                Layout.alignment: Qt.AlignRight
                Layout.margins: Kirigami.Units.largeSpacing
                visible: full.paused
                icon.name: "media-playback-start"
                text: i18nd(root.domain, "Resume")
                onClicked: root.resume()
            }

            PlasmaComponents.Button {
                Layout.alignment: Qt.AlignRight
                Layout.margins: Kirigami.Units.largeSpacing
                visible: full.problems.length > 0 || !root.daemonState.enabled
                icon.name: "configure"
                text: i18nd(root.domain, "Configure…")
                onClicked: root.configure()
            }

            Item {
                Layout.fillHeight: true
            }
        }
    }
}
