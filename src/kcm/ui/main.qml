// SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
// SPDX-License-Identifier: GPL-2.0-or-later

import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts
import org.kde.kcmutils as KCM
import org.kde.kirigami as Kirigami
import org.kde.kquickcontrols as KQuickControls

import "status.js" as Status

KCM.SimpleKCM {
    id: root

    readonly property string domain: "plasma_oled_care"
    readonly property var daemon: kcm.daemon
    readonly property var state: ({
        running: daemon.running,
        service: kcm.service.state,
        effectState: daemon.effectState,
        enabled: daemon.enabled,
        pausedUntil: daemon.pausedUntil,
        outputs: daemon.outputs,
        otherDimmingEffects: daemon.otherDimmingEffects,
    })
    readonly property bool canPause: daemon.running && daemon.enabled && daemon.pausedUntil === 0

    Component.onCompleted: {
        if (kcm.startPage === "audit") {
            kcm.push("AuditPage.qml");
        }
    }

    // A value from plasmaoledcarerc, as a percentage of light.
    component PercentSlider: RowLayout {
        id: percent
        required property string setting
        property string accessibleName
        property string accessibleDescription
        spacing: Kirigami.Units.smallSpacing

        QQC2.Slider {
            id: slider
            Layout.preferredWidth: Kirigami.Units.gridUnit * 10
            from: 0.1
            to: 1
            stepSize: 0.05
            Accessible.name: percent.accessibleName
            Accessible.description: percent.accessibleDescription
            value: kcm.settings[percent.setting]
            onMoved: kcm.settings[percent.setting] = Math.round(value * 100) / 100
            KCM.SettingStateBinding {
                configObject: kcm.settings
                settingName: percent.setting.charAt(0).toUpperCase() + percent.setting.slice(1)
            }
        }
        QQC2.Label {
            text: i18ndc(root.domain, "@label percentage of light", "%1%", Math.round(slider.value * 100))
            font: Kirigami.Theme.fixedWidthFont
            Layout.minimumWidth: Kirigami.Units.gridUnit * 3
            Accessible.ignored: true // The slider already says it.
        }
    }

    // Under the title of a section: what it does and what for, in plain words. The first control of the section carries
    // the same sentence as its description, which is what a screen reader says on getting there.
    component SectionHint: QQC2.Label {
        font: Kirigami.Theme.smallFont
        color: Kirigami.Theme.disabledTextColor
        wrapMode: Text.Wrap
        Layout.maximumWidth: Kirigami.Units.gridUnit * 22
    }

    // A whole number with its unit, in the fixed-width font.
    component NumberField: QQC2.SpinBox {
        id: field
        required property string setting
        property real scale: 1 // From the setting to what is shown.
        property string unit
        editable: true
        font: Kirigami.Theme.fixedWidthFont
        value: Math.round(kcm.settings[setting] / scale)
        onValueModified: kcm.settings[setting] = value * scale
        textFromValue: (value, locale) => i18ndc(root.domain, "@label number and unit", "%1 %2", Number(value).toLocaleString(locale, "f", 0), unit)
        valueFromText: (text, locale) => Number.fromLocaleString(locale, text.replace(unit, "").trim())
        KCM.SettingStateBinding {
            configObject: kcm.settings
            settingName: field.setting.charAt(0).toUpperCase() + field.setting.slice(1)
        }
    }

    header: ColumnLayout {
        spacing: Kirigami.Units.smallSpacing

        Repeater {
            model: Status.messages(root.state)
            delegate: Kirigami.InlineMessage {
                required property var modelData
                Layout.fillWidth: true
                visible: true
                position: Kirigami.InlineMessage.Position.Header
                type: Kirigami.MessageType[modelData.kind]
                text: modelData.text
                actions: modelData.action ? [action] : []
                Kirigami.Action {
                    id: action
                    text: modelData.actionText || ""
                    onTriggered: {
                        if (modelData.action === "start") {
                            kcm.service.start();
                        } else if (modelData.action === "enable-effect") {
                            root.daemon.enableEffect();
                        } else if (modelData.action === "resume") {
                            root.daemon.resume();
                        }
                    }
                }
            }
        }

        Kirigami.InlineMessage {
            id: failure
            Layout.fillWidth: true
            position: Kirigami.InlineMessage.Position.Header
            type: Kirigami.MessageType.Error
            showCloseButton: true
            Connections {
                target: root.daemon
                function onFailed(message) { failure.text = message; failure.visible = true; }
            }
            Connections {
                target: kcm.service
                function onFailed(message) { failure.text = message; failure.visible = true; }
            }
        }
    }

    ColumnLayout {
        spacing: 0

        // Two forms that line up as one: in a form, what a Repeater creates goes to the end.
        Kirigami.FormLayout {
            id: top
            twinFormLayouts: [rest]

            QQC2.CheckBox {
                Kirigami.FormData.label: i18nd(root.domain, "Protection:")
                text: i18nd(root.domain, "Protect OLED displays")
                checked: kcm.settings.enabled
                onToggled: kcm.settings.enabled = checked
                KCM.SettingStateBinding {
                    configObject: kcm.settings
                    settingName: "Enabled"
                }
            }

            Kirigami.Separator {
                Kirigami.FormData.isSection: true
                Kirigami.FormData.label: i18nd(root.domain, "Displays")
            }
            SectionHint {
                id: displaysHint
                text: i18nd(root.domain, "Only OLED displays are protected. If the automatic answer is wrong for one of yours, correct it here.")
            }

            QQC2.Label {
                visible: root.daemon.outputs.length === 0
                Kirigami.FormData.label: i18nd(root.domain, "Displays:")
                text: root.daemon.running ? i18nd(root.domain, "No display is connected.")
                                          : i18nd(root.domain, "They will appear when the protection service is running.")
                wrapMode: Text.Wrap
                Layout.maximumWidth: Kirigami.Units.gridUnit * 20
            }

            Repeater {
                model: root.daemon.outputs
                delegate: ColumnLayout {
                    id: display
                    required property var modelData
                    required property int index
                    readonly property var auto: ({
                        type: modelData.autoType !== undefined ? modelData.autoType : modelData.type,
                        source: modelData.autoSource !== undefined ? modelData.autoSource : modelData.source,
                        confirmed: modelData.autoSource !== undefined ? modelData.autoSource !== "database" : modelData.confirmed,
                    })
                    Kirigami.FormData.label: modelData.connector + ":"
                    Layout.maximumWidth: Kirigami.Units.gridUnit * 22
                    spacing: Kirigami.Units.smallSpacing

                    QQC2.Label {
                        text: display.modelData.label
                        elide: Text.ElideRight
                        Layout.fillWidth: true
                    }
                    QQC2.ComboBox {
                        id: type
                        implicitContentWidthPolicy: QQC2.ComboBox.WidestText
                        Accessible.name: i18nd(root.domain, "Type of the display on %1", display.modelData.connector)
                        Accessible.description: display.index === 0 ? displaysHint.text : ""
                        textRole: "text"
                        valueRole: "value"
                        model: [
                            { value: "auto", text: i18nd(root.domain, "Automatic: %1", Status.typeText(display.auto)) },
                            { value: "oled", text: i18nd(root.domain, "OLED") },
                            { value: "lcd", text: i18nd(root.domain, "Not OLED") },
                        ]
                        currentIndex: indexOfValue(kcm.outputTypes[display.modelData.uuid] || "auto")
                        onActivated: kcm.setOutputType(display.modelData.uuid, currentValue)
                    }
                    QQC2.Label {
                        text: type.currentValue === "auto" ? Status.sourceText(display.auto)
                                                            : Status.sourceText({ source: "user", type: type.currentValue })
                        font: Kirigami.Theme.smallFont
                        color: Kirigami.Theme.disabledTextColor
                        wrapMode: Text.Wrap
                        Layout.fillWidth: true
                    }
                }
            }

        }

        Kirigami.FormLayout {
            id: rest
            twinFormLayouts: [top]

            Kirigami.Separator {
                Kirigami.FormData.isSection: true
                Kirigami.FormData.label: i18nd(root.domain, "Taskbar and Panels")
            }
            SectionHint {
                id: panelsHint
                text: i18nd(root.domain, "The taskbar and the other panels of the desktop show the same thing in the same place all day, and that is what leaves a mark on an OLED display. Here they are dimmed and moved a little.")
            }

            PercentSlider {
                Kirigami.FormData.label: i18nd(root.domain, "Brightness:")
                setting: "panelDim"
                accessibleName: i18nd(root.domain, "Brightness of the panels")
                accessibleDescription: panelsHint.text
            }
            QQC2.CheckBox {
                text: i18nd(root.domain, "Full brightness while the pointer is over them")
                checked: kcm.settings.hoverRestore
                onToggled: kcm.settings.hoverRestore = checked
                KCM.SettingStateBinding { configObject: kcm.settings; settingName: "HoverRestore" }
            }
            RowLayout {
                spacing: Kirigami.Units.smallSpacing
                enabled: kcm.settings.hoverRestore
                QQC2.Label { text: i18ndc(root.domain, "@label and dim them again 1500 ms after it leaves", "and dim them again") }
                NumberField {
                    setting: "hoverLeaveDelayMs"
                    unit: i18ndc(root.domain, "@label unit: milliseconds", "ms")
                    from: 0
                    to: 60000
                    stepSize: 250
                    Accessible.name: i18nd(root.domain, "Wait before dimming a panel again once the pointer leaves it, in milliseconds")
                }
                QQC2.Label { text: i18ndc(root.domain, "@label and dim them again 1500 ms after it leaves", "after it leaves") }
            }
            RowLayout {
                Kirigami.FormData.label: i18nd(root.domain, "Move them:")
                spacing: Kirigami.Units.smallSpacing
                QQC2.CheckBox {
                    id: shift
                    text: i18nd(root.domain, "Up to")
                    Accessible.name: i18nd(root.domain, "Move the panels a few pixels from time to time")
                    checked: kcm.settings.shiftEnabled
                    onToggled: kcm.settings.shiftEnabled = checked
                    KCM.SettingStateBinding { configObject: kcm.settings; settingName: "ShiftEnabled" }
                }
                NumberField {
                    setting: "shiftAmplitude"
                    unit: i18ndc(root.domain, "@label unit: pixels", "px")
                    from: 1
                    to: 8
                    enabled: shift.checked
                    Accessible.name: i18nd(root.domain, "How far the panels move, in pixels")
                }
                QQC2.Label { text: i18ndc(root.domain, "@label move up to 4 px every 3 min", "every") }
                NumberField {
                    setting: "shiftIntervalSec"
                    scale: 60
                    unit: i18ndc(root.domain, "@label unit: minutes", "min")
                    from: 1
                    to: 1440
                    enabled: shift.checked
                    Accessible.name: i18nd(root.domain, "Minutes between two moves")
                }
            }

            Kirigami.Separator {
                Kirigami.FormData.isSection: true
                Kirigami.FormData.label: i18nd(root.domain, "Windows")
            }
            SectionHint {
                id: windowsHint
                text: i18nd(root.domain, "A window that stays open for hours wears the display too. Dimming the ones you are not using reduces it.")
            }

            QQC2.CheckBox {
                id: target
                Kirigami.FormData.label: i18nd(root.domain, "Windows not in use:")
                text: i18nd(root.domain, "Dim them")
                Accessible.description: windowsHint.text
                checked: kcm.settings.targetMode
                onToggled: kcm.settings.targetMode = checked
                KCM.SettingStateBinding { configObject: kcm.settings; settingName: "TargetMode" }
            }
            PercentSlider {
                enabled: target.checked
                setting: "targetDim"
                accessibleName: i18nd(root.domain, "Brightness of the windows not in use")
            }
            QQC2.CheckBox {
                id: fullScreen
                // RF5: with a single display, a full screen window already stops everything on it.
                visible: root.daemon.outputs.length > 1
                Kirigami.FormData.label: i18nd(root.domain, "Full screen:")
                text: i18nd(root.domain, "Prioritize performance in games")
                Accessible.description: fullScreenHint.text
                checked: kcm.settings.prioritizeFullScreen
                onToggled: kcm.settings.prioritizeFullScreen = checked
                KCM.SettingStateBinding { configObject: kcm.settings; settingName: "PrioritizeFullScreen" }
            }
            // Apart and wrapped: one long line in a longer language would turn the whole form narrow.
            QQC2.Label {
                id: fullScreenHint
                visible: fullScreen.visible
                text: i18nd(root.domain, "A game or video in full screen already turns protection off on its display. With this, it turns it off on the others too, so that nothing slows it down.")
                font: Kirigami.Theme.smallFont
                color: Kirigami.Theme.disabledTextColor
                wrapMode: Text.Wrap
                Layout.maximumWidth: Kirigami.Units.gridUnit * 22
            }

            NumberField {
                Kirigami.FormData.label: i18nd(root.domain, "A change of brightness takes:")
                setting: "fadeMs"
                unit: i18ndc(root.domain, "@label unit: milliseconds", "ms")
                from: 1
                to: 10000
                stepSize: 50
                Accessible.name: i18nd(root.domain, "How long a change of brightness takes, in milliseconds")
            }

            Kirigami.Separator {
                Kirigami.FormData.isSection: true
                Kirigami.FormData.label: i18nd(root.domain, "When Nobody Is Using the Computer")
            }
            SectionHint {
                id: idleHint
                text: i18nd(root.domain, "A picture that does not change for a long time is what wears an OLED display most. After a while without keyboard or mouse, everything is dimmed further, until you come back.")
            }

            RowLayout {
                Kirigami.FormData.label: i18nd(root.domain, "Dim further:")
                spacing: Kirigami.Units.smallSpacing
                QQC2.CheckBox {
                    id: guard
                    text: i18nd(root.domain, "After")
                    Accessible.name: i18nd(root.domain, "Dim further when nobody uses the computer")
                    Accessible.description: idleHint.text
                    checked: kcm.settings.guardEnabled
                    onToggled: kcm.settings.guardEnabled = checked
                    KCM.SettingStateBinding { configObject: kcm.settings; settingName: "GuardEnabled" }
                }
                NumberField {
                    setting: "guardTimeoutSec"
                    scale: 60
                    unit: i18ndc(root.domain, "@label unit: minutes", "min")
                    from: 1
                    to: 1440
                    enabled: guard.checked
                    Accessible.name: i18nd(root.domain, "Minutes without use before dimming further")
                }
                QQC2.Label { text: i18nd(root.domain, "without use") }
            }
            PercentSlider {
                Kirigami.FormData.label: i18nd(root.domain, "Panels, down to:")
                enabled: guard.checked
                setting: "guardPanelDim"
                accessibleName: i18nd(root.domain, "Brightness of the panels when nobody uses the computer")
            }
            PercentSlider {
                Kirigami.FormData.label: i18nd(root.domain, "Whole screen, down to:")
                enabled: guard.checked
                setting: "guardScreenDim"
                accessibleName: i18nd(root.domain, "Brightness of the whole screen when nobody uses the computer")
            }
            QQC2.Label {
                text: i18nd(root.domain, "The whole screen is only dimmed when no application keeps it on, as a video player does.")
                font: Kirigami.Theme.smallFont
                color: Kirigami.Theme.disabledTextColor
                wrapMode: Text.Wrap
                Layout.maximumWidth: Kirigami.Units.gridUnit * 22
            }

            Kirigami.Separator {
                Kirigami.FormData.isSection: true
                Kirigami.FormData.label: i18nd(root.domain, "Pause")
            }
            SectionHint {
                id: pauseHint
                text: i18nd(root.domain, "Turns protection off for a while and shows everything at its normal brightness, for example to edit photos.")
            }

            RowLayout {
                Kirigami.FormData.label: i18nd(root.domain, "Pause:")
                spacing: Kirigami.Units.smallSpacing
                enabled: root.canPause
                QQC2.Button {
                    text: i18nd(root.domain, "15 minutes")
                    Accessible.name: i18nd(root.domain, "Pause for 15 minutes")
                    Accessible.description: pauseHint.text
                    onClicked: root.daemon.pause(15 * 60)
                }
                QQC2.Button {
                    text: i18nd(root.domain, "1 hour")
                    Accessible.name: i18nd(root.domain, "Pause for 1 hour")
                    onClicked: root.daemon.pause(60 * 60)
                }
                QQC2.Button {
                    text: i18nd(root.domain, "Until resumed")
                    Accessible.name: i18nd(root.domain, "Pause until resumed")
                    onClicked: root.daemon.pause(0)
                }
            }
            KQuickControls.KeySequenceItem {
                id: shortcut
                Kirigami.FormData.label: i18nd(root.domain, "Keyboard shortcut:")
                keySequence: kcm.pauseShortcut
                onKeySequenceModified: kcm.pauseShortcut = keySequence
                // The focus goes to its first button, whose text is only the shortcut, or "None".
                function name() {
                    const button = children[0];
                    button.Accessible.name = i18nd(root.domain, "Shortcut to pause or resume protection: %1", button.text.trim());
                }
                Component.onCompleted: name()
                onKeySequenceChanged: Qt.callLater(name)
            }

            Kirigami.Separator {
                Kirigami.FormData.isSection: true
                Kirigami.FormData.label: i18nd(root.domain, "Other Settings")
            }
            SectionHint {
                id: auditHint
                text: i18nd(root.domain, "Other settings of the system matter as much, such as when the screen turns off. This checks them and proposes changes. Nothing changes until you accept it.")
            }

            QQC2.Button {
                text: i18nd(root.domain, "Check Other Settings…")
                icon.name: "view-list-details"
                enabled: root.daemon.running
                Accessible.description: auditHint.text
                onClicked: kcm.push("AuditPage.qml")
            }
        }
    }
}
