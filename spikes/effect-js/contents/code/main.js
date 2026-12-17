/*
    SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
    SPDX-License-Identifier: GPL-2.0-or-later
*/

"use strict";

// Minimal proof that an external process can drive dimming and shift in a scripted effect.
// There are no timers here: the outside world calls reconfigureEffect over D-Bus.
let state = {};

function apply(window) {
    if (!window.dock) {
        return;
    }
    const shift = { value1: state.x, value2: state.y }; // Device pixels. Do not divide by the scale.
    if (window.oledCare) {
        retarget(window.oledCare[0], state.dim, 200);
        retarget(window.oledCare[1], shift, 200);
        return;
    }
    window.oledCare = set({
        window: window,
        duration: 200,
        keepAlive: false,
        animations: [
            { type: Effect.Brightness, to: state.dim },
            { type: Effect.Translation, to: shift },
        ],
    });
}

function load() {
    state = {
        dim: effect.readConfig("PanelDim", 1.0),
        x: effect.readConfig("ShiftX", 0),
        y: effect.readConfig("ShiftY", 0),
    };
    effects.stackingOrder.forEach(apply);
}

effects.windowAdded.connect(apply);
effect.configChanged.connect(load);
load();
