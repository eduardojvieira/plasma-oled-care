// SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
// SPDX-License-Identifier: GPL-2.0-or-later

// What each state of the daemon means for the user. Shared by the module of System Settings and the applet, which only
// differ in where the data comes from. Not a library: i18nd() comes from the QML context that imports it.
//
// A state is an object with the properties of the daemon (see Daemon1.xml) plus:
//   running  whether the daemon is on the bus
//   service  the state of its systemd unit, as ServiceControl tells it, or "" where it is not known

const DOMAIN = "plasma_oled_care";

function oledOutputs(state) {
    return (state.outputs || []).filter(output => output.type === "oled");
}

function pausedText(pausedUntil) {
    if (pausedUntil < 0) {
        return i18nd(DOMAIN, "Protection is paused until you resume it.");
    }
    const end = new Date(pausedUntil * 1000);
    return i18nd(DOMAIN, "Protection is paused until %1.", end.toLocaleTimeString(Qt.locale(), Locale.ShortFormat));
}

function effectName(id) {
    const names = {
        diminactive: i18nd(DOMAIN, "Dim Inactive"), // As KWin names it in Desktop Effects, also when translated.
    };
    return names[id] || id;
}

// The messages to show, the most serious first. kind is a Kirigami.MessageType name; action, what its button does.
function messages(state) {
    if (!state.running) {
        switch (state.service) {
        case "missing":
            return [{ kind: "Error", text: i18nd(DOMAIN, "The protection service is not installed. Reinstall Plasma OLED Care."), action: "" }];
        case "failed":
        case "start-limit-hit":
            return [{
                kind: "Error",
                text: i18nd(DOMAIN, "The protection service stopped after failing. The reason is in “journalctl --user -u oledcared”."),
                action: "start", actionText: i18nd(DOMAIN, "Try Again"),
            }];
        case "starting":
            return [{ kind: "Information", text: i18nd(DOMAIN, "The protection service is starting…"), action: "" }];
        case "unknown":
            return [{ kind: "Warning", text: i18nd(DOMAIN, "The protection service is not running, and systemd cannot be reached to start it."), action: "" }];
        default:
            return [{
                kind: "Warning",
                text: i18nd(DOMAIN, "The protection service is not running: the displays are not protected."),
                action: "start", actionText: i18nd(DOMAIN, "Start"),
            }];
        }
    }
    const list = [];
    switch (state.effectState) {
    case "not-installed":
        list.push({ kind: "Error", text: i18nd(DOMAIN, "The desktop effect that dims and moves is missing. Reinstall Plasma OLED Care."), action: "" });
        break;
    case "unsupported":
        list.push({
            kind: "Error",
            text: i18nd(DOMAIN, "This session draws without graphics acceleration, and then the desktop effect that dims and moves does not work. Protection cannot act in this session."),
            action: "",
        });
        break;
    case "not-loaded":
        list.push({
            kind: "Warning", text: i18nd(DOMAIN, "The desktop effect that dims and moves is turned off, so nothing is protected."),
            action: "enable-effect", actionText: i18nd(DOMAIN, "Turn On"),
        });
        break;
    case "unknown":
        list.push({ kind: "Warning", text: i18nd(DOMAIN, "The window manager does not answer. It will be asked again when it comes back."), action: "" });
        break;
    }
    if (!state.enabled) {
        list.push({ kind: "Information", text: i18nd(DOMAIN, "Protection is turned off: displays are neither dimmed nor moved."), action: "" });
    } else if (state.pausedUntil !== 0) {
        list.push({ kind: "Information", text: pausedText(state.pausedUntil), action: "resume", actionText: i18nd(DOMAIN, "Resume") });
    } else if ((state.outputs || []).length > 0 && oledOutputs(state).length === 0) {
        list.push({
            kind: "Information",
            text: i18nd(DOMAIN, "None of the connected displays is OLED, so there is nothing to protect. If one is, say so under “Displays”."),
            action: "",
        });
    }
    for (const id of state.otherDimmingEffects || []) {
        list.push({
            kind: "Warning",
            text: i18nd(DOMAIN, "The desktop effect “%1” also changes the brightness, and adds to this one.", effectName(id)),
            action: "",
        });
    }
    return list;
}

// One line for the applet and its tooltip. status is "passive" when nothing needs the user.
function summary(state) {
    const problem = messages(state).find(message => message.kind === "Error" || message.kind === "Warning");
    if (problem) {
        return { status: "active", icon: "dialog-warning", title: i18nd(DOMAIN, "Displays not protected"), detail: problem.text };
    }
    if (!state.enabled) {
        return { status: "passive", icon: "monitor-symbolic", title: i18nd(DOMAIN, "Protection turned off"), detail: "" };
    }
    if (state.pausedUntil !== 0) {
        return { status: "active", icon: "media-playback-paused-symbolic", title: i18nd(DOMAIN, "Protection paused"), detail: pausedText(state.pausedUntil) };
    }
    const oled = oledOutputs(state);
    if (oled.length === 0) {
        return { status: "passive", icon: "monitor-symbolic", title: i18nd(DOMAIN, "No OLED display"), detail: "" };
    }
    return {
        status: "passive", icon: "monitor-symbolic", title: i18nd(DOMAIN, "Protecting OLED displays"),
        detail: oled.map(output => output.connector).join(", "),
    };
}

// What is known of a display, in a few words.
function typeText(output) {
    switch (output.type) {
    case "oled":
        return output.confirmed ? i18nd(DOMAIN, "OLED") : i18nd(DOMAIN, "OLED (probable)");
    case "lcd":
        return i18nd(DOMAIN, "Not OLED");
    default:
        return i18nd(DOMAIN, "Unknown");
    }
}

// Why the display is what it is.
function sourceText(output) {
    switch (output.source) {
    case "user":
        return output.type === "oled" ? i18nd(DOMAIN, "You said it is OLED.") : i18nd(DOMAIN, "You said it is not OLED.");
    case "drm":
        return i18nd(DOMAIN, "The graphics driver says so.");
    case "displayid":
        return i18nd(DOMAIN, "The display itself says so.");
    case "database":
        return i18nd(DOMAIN, "Its model name suggests it. It is protected until you say otherwise.");
    default:
        return i18nd(DOMAIN, "Nothing says whether it is OLED, so it is not protected.");
    }
}
