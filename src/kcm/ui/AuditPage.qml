// SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
// SPDX-License-Identifier: GPL-2.0-or-later

// The audit of other settings (RF6). The daemon reviews them and applies a fix only when its button is pressed.

import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts
import org.kde.kcmutils as KCM
import org.kde.kirigami as Kirigami

KCM.SimpleKCM {
    id: page

    readonly property string domain: "plasma_oled_care"
    readonly property var daemon: kcm.daemon

    title: i18nd(domain, "Other Settings")

    Component.onCompleted: daemon.refreshAudit()

    // After how long the screen turns off: 0 is never.
    function timeout(seconds) {
        return seconds > 0 ? duration(seconds) : i18ndc(domain, "@label the screen never turns off", "never");
    }

    function duration(seconds) {
        const minutes = Math.round(seconds / 60);
        if (minutes < 60) {
            return i18ndp(domain, "%1 min", "%1 min", minutes);
        }
        const hours = Math.floor(minutes / 60);
        return minutes % 60 === 0 ? i18ndp(domain, "%1 h", "%1 h", hours)
                                  : i18ndc(domain, "@label hours and minutes", "%1 h %2 min", hours, minutes % 60);
    }

    function hidingText(mode) {
        switch (mode) {
        case "autohide": return i18nd(domain, "hides automatically");
        case "dodgewindows": return i18nd(domain, "dodges windows");
        case "windowsgobelow": return i18nd(domain, "windows go below");
        default: return i18nd(domain, "always visible");
        }
    }

    function profileText(profile) {
        switch (profile) {
        case "AC": return i18nd(domain, "Turn off the screen, on AC power");
        case "Battery": return i18nd(domain, "Turn off the screen, on battery");
        case "LowBattery": return i18nd(domain, "Turn off the screen, on low battery");
        default: return profile;
        }
    }

    function time(epoch) {
        return new Date(epoch * 1000).toLocaleString(Qt.locale(), Locale.ShortFormat);
    }

    // Title, explanation, current and proposed value, and the fixes of an entry, as text.
    function describe(entry) {
        switch (entry.check) {
        case "screen-off":
            return {
                title: profileText(entry.target),
                detail: entry.ok ? "" : i18nd(domain, "A screen left on with a still picture wears unevenly. Power Management can turn it off when nobody uses the computer."),
                current: timeout(entry.current), proposed: entry.ok ? "" : timeout(entry.proposed),
                fixes: entry.ok ? [] : [{ choice: "", text: i18nd(domain, "Apply") }],
                previous: entry.undoable ? timeout(entry.previous) : "",
            };
        case "panel-autohide":
            return {
                title: i18nd(domain, "Taskbar or panel on %1", entry.target),
                detail: entry.ok ? "" : i18nd(domain, "A taskbar or panel that is always visible is the part of the screen that changes least, and the first to leave a mark."),
                current: hidingText(entry.current), proposed: "",
                fixes: entry.ok ? [] : [
                    { choice: "autohide", text: i18nd(domain, "Hide Automatically") },
                    { choice: "dodgewindows", text: i18nd(domain, "Dodge Windows") },
                ],
                previous: entry.undoable ? hidingText(entry.previous) : "",
            };
        case "dark-theme":
            return {
                title: entry.ok ? i18nd(domain, "Dark color scheme") : i18nd(domain, "Light color scheme"),
                detail: entry.ok ? "" : i18nd(domain, "On OLED, light backgrounds make every pixel emit, and wear faster."),
                current: entry.currentName, proposed: entry.ok ? "" : entry.proposedName,
                fixes: entry.ok || !entry.proposed ? [] : [{ choice: "", text: i18nd(domain, "Apply") }],
                previous: entry.undoable ? entry.previousName : "",
            };
        case "brightness":
            return {
                title: i18nd(domain, "Brightness"),
                detail: entry.available === false ? i18nd(domain, "The brightness of this screen cannot be read.")
                      : entry.current < 0 ? i18nd(domain, "There is no data yet.")
                      : entry.ok ? "" : i18nd(domain, "Lowering it is the most effective way to slow down wear."),
                currentLabel: entry.complete ? i18nd(domain, "Average of the last day:") : i18nd(domain, "Average since %1:", time(entry.since)),
                current: entry.available === false || entry.current < 0 ? "" : i18ndc(domain, "@label percentage", "%1%", entry.current),
                proposed: "", fixes: [], previous: "",
            };
        case "panel-rest":
            return {
                title: i18nd(domain, "Rest of the display"),
                detail: i18nd(domain, "Many OLED displays even out their wear by themselves while they stay off for 10 minutes. This program cannot do it for them: it can only turn them off."),
                currentLabel: i18nd(domain, "On since it last rested:"),
                current: duration(entry.current), proposed: "",
                // KWin turns off every screen together.
                fixes: [{ choice: "", text: entry.everyScreen ? i18nd(domain, "Turn Off All Screens") : i18nd(domain, "Turn Off Screen") }],
                previous: "",
            };
        }
        return { title: entry.id, detail: "", current: "", proposed: "", fixes: [], previous: "" };
    }

    ColumnLayout {
        spacing: Kirigami.Units.largeSpacing

        QQC2.Label {
            Layout.fillWidth: true
            text: i18nd(page.domain, "Nothing changes until you press its button, and every change can be undone.")
            wrapMode: Text.Wrap
        }

        Repeater {
            model: page.daemon.audit
            delegate: ColumnLayout {
                id: item
                required property var modelData
                required property int index
                readonly property var text: page.describe(modelData)
                readonly property bool advice: modelData.check === "brightness" || modelData.check === "panel-rest"
                Layout.fillWidth: true
                spacing: Kirigami.Units.smallSpacing

                Kirigami.Separator {
                    Layout.fillWidth: true
                    visible: item.index > 0
                }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: Kirigami.Units.largeSpacing

                    Kirigami.Icon {
                        Layout.alignment: Qt.AlignTop
                        implicitWidth: Kirigami.Units.iconSizes.smallMedium
                        implicitHeight: implicitWidth
                        source: item.modelData.ok ? "data-success" : item.advice ? "data-information" : "data-warning"
                        Accessible.ignored: true
                    }

                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: Kirigami.Units.smallSpacing

                        Kirigami.Heading {
                            Layout.fillWidth: true
                            level: 4
                            text: item.text.title
                            wrapMode: Text.Wrap
                        }
                        QQC2.Label {
                            Layout.fillWidth: true
                            visible: text !== ""
                            text: item.text.detail
                            wrapMode: Text.Wrap
                        }
                        RowLayout {
                            visible: item.text.current !== ""
                            spacing: Kirigami.Units.smallSpacing
                            QQC2.Label {
                                text: item.text.currentLabel || i18ndc(page.domain, "@label current value", "Now:")
                                color: Kirigami.Theme.disabledTextColor
                            }
                            QQC2.Label {
                                text: item.text.current
                                font: Kirigami.Theme.fixedWidthFont
                            }
                            Kirigami.Icon {
                                visible: item.text.proposed !== ""
                                implicitWidth: Kirigami.Units.iconSizes.small
                                implicitHeight: implicitWidth
                                source: "arrow-right"
                                Accessible.ignored: true
                            }
                            QQC2.Label {
                                visible: item.text.proposed !== ""
                                text: i18ndc(page.domain, "@label proposed value", "Proposed:")
                                color: Kirigami.Theme.disabledTextColor
                            }
                            QQC2.Label {
                                visible: item.text.proposed !== ""
                                text: item.text.proposed
                                font: Kirigami.Theme.fixedWidthFont
                            }
                        }
                        RowLayout {
                            visible: item.text.previous !== "" || item.modelData.undoBlocked === true
                            spacing: Kirigami.Units.smallSpacing
                            QQC2.Label {
                                visible: item.text.previous !== ""
                                text: i18ndc(page.domain, "@label value before the fix", "Before:")
                                color: Kirigami.Theme.disabledTextColor
                            }
                            QQC2.Label {
                                visible: item.text.previous !== ""
                                text: item.text.previous
                                font: Kirigami.Theme.fixedWidthFont
                            }
                            QQC2.Label {
                                visible: item.modelData.undoBlocked === true
                                text: i18nd(page.domain, "It was changed afterwards, so it cannot be undone from here.")
                                color: Kirigami.Theme.disabledTextColor
                                wrapMode: Text.Wrap
                            }
                        }
                        Flow {
                            Layout.fillWidth: true
                            spacing: Kirigami.Units.smallSpacing
                            visible: children.length > 1

                            Repeater {
                                model: item.text.fixes
                                delegate: QQC2.Button {
                                    required property var modelData
                                    text: modelData.text
                                    Accessible.name: item.text.title + ": " + modelData.text
                                    onClicked: page.daemon.applyFix(item.modelData.id, modelData.choice)
                                }
                            }
                            QQC2.Button {
                                visible: item.modelData.undoable === true || item.modelData.undoBlocked === true
                                enabled: item.modelData.undoable === true
                                text: i18nd(page.domain, "Undo")
                                icon.name: "edit-undo"
                                Accessible.name: item.text.title + ": " + text
                                onClicked: page.daemon.undoFix(item.modelData.id)
                            }
                        }
                    }
                }
            }
        }
    }
}
