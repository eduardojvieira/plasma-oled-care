/*
    SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
    SPDX-License-Identifier: GPL-2.0-or-later
*/

"use strict";

// Applies the parameters of kwinrc [Effect-oledcare], described in docs/SPEC.md. It decides no policy.
// There are no timers here: the shift advances when something from outside calls reconfigureEffect.
//
// refresh() compares what every window should look like with what it looks like now, and only touches the
// differences. It is therefore safe to call it on any event, and costs no frames when nothing changed.
// An animation that is not needed is cancelled, never kept at 1.0: live animations block direct scanout.

const MAX_AMPLITUDE = 8; // The clickable area does not move with the panel.

let config = {};
// window -> { hovered, dim: { id, factor, startsAt } or null, shift: { id, x, y, scale } or null }
const managed = new Map();

function clamp(value, low, high) {
    return Math.min(high, Math.max(low, value));
}

function load() {
    config = {
        outputs: effect.readConfig("Outputs", "").split(",").map(name => name.trim()).filter(Boolean),
        panelDim: clamp(effect.readConfig("PanelDim", 0.6), 0, 1),
        hoverRestore: effect.readConfig("HoverRestore", true),
        hoverLeaveDelay: Math.max(0, effect.readConfig("HoverLeaveDelayMs", 1500)),
        fade: Math.max(1, effect.readConfig("FadeMs", 150)), // KWin ignores an animation that lasts 0 ms.
        shiftEnabled: effect.readConfig("ShiftEnabled", true),
        shiftAmplitude: clamp(effect.readConfig("ShiftAmplitude", 4), 0, MAX_AMPLITUDE),
        shiftInterval: Math.max(1, effect.readConfig("ShiftIntervalSec", 180)),
        shiftStepOverride: effect.readConfig("ShiftStepOverride", -1),
        targetMode: effect.readConfig("TargetMode", false),
        targetDim: clamp(effect.readConfig("TargetDim", 0.5), 0, 1),
        prioritizeFullScreen: effect.readConfig("PrioritizeFullScreen", false),
    };
    refresh();
}

// ---- What each window should look like ----

function isShown(window) {
    return window.visible && !window.deleted && !window.hiddenByShowDesktop;
}

// Outputs where a fullscreen window hides the panels. KWin puts a fullscreen window that loses the focus below
// the panels: they are visible again then, so they need their protection back.
function coveredOutputs(windows) {
    const covered = new Set();
    for (const window of windows) { // From bottom to top.
        if (!window.screen || !isShown(window)) {
            continue;
        }
        if (window.fullScreen) {
            covered.add(window.screen.name);
        } else if (window.dock) {
            covered.delete(window.screen.name);
        }
    }
    return covered;
}

function belongsToActiveWindow(window) {
    for (let w = window; w; w = w.transientFor()) {
        if (w === effects.activeWindow) {
            return true;
        }
    }
    return false;
}

function contains(window, pos) {
    return pos.x >= window.x && pos.x < window.x + window.width
        && pos.y >= window.y && pos.y < window.y + window.height;
}

// Walks a grid of columns x rows in serpentine and comes back the same way, one cell per step.
function serpentine(step, columns, rows) {
    const last = columns * rows - 1;
    if (last === 0) {
        return { column: 0, row: 0 };
    }
    let cell = step % (2 * last);
    if (cell > last) {
        cell = 2 * last - cell;
    }
    const row = Math.floor(cell / columns);
    const column = cell % columns;
    return { column: row % 2 ? columns - 1 - column : column, row: row };
}

// How far a panel can go towards one side of its output without showing up on a neighbouring output.
function roomTowards(side, window, screens) {
    const output = window.screen.geometry;
    const gap = {
        left: window.x - output.x,
        right: output.x + output.width - window.x - window.width,
        top: window.y - output.y,
        bottom: output.y + output.height - window.y - window.height,
    }[side];
    const beyond = {
        left: g => g.x + g.width === output.x,
        right: g => g.x === output.x + output.width,
        top: g => g.y + g.height === output.y,
        bottom: g => g.y === output.y + output.height,
    }[side];
    const overlaps = side === "left" || side === "right"
        ? g => g.y < window.y + window.height && window.y < g.y + g.height
        : g => g.x < window.x + window.width && window.x < g.x + g.width;
    const blocked = screens.some(screen => beyond(screen.geometry) && overlaps(screen.geometry));
    return blocked ? clamp(Math.floor(gap * window.screen.devicePixelRatio), 0, config.shiftAmplitude) : config.shiftAmplitude;
}

// In device pixels. Across its edge the panel only moves outwards: inwards would uncover a strip of background.
function shiftOf(window, screens) {
    if (!config.shiftEnabled || config.shiftAmplitude === 0) {
        return { x: 0, y: 0 };
    }
    const output = window.screen.geometry;
    const horizontal = window.width >= window.height;
    const toFirst = horizontal ? window.y - output.y : window.x - output.x;
    const toLast = horizontal ? output.height - window.height - toFirst : output.width - window.width - toFirst;
    const atFirst = toFirst < toLast; // The nearest edge: top or left, rather than bottom or right.
    const [before, after] = horizontal ? ["left", "right"] : ["top", "bottom"];
    const outside = horizontal ? (atFirst ? "top" : "bottom") : (atFirst ? "left" : "right");

    const back = roomTowards(before, window, screens);
    const step = config.shiftStepOverride >= 0 ? config.shiftStepOverride : Math.floor(Date.now() / 1000 / config.shiftInterval);
    const cell = serpentine(step, back + roomTowards(after, window, screens) + 1, roomTowards(outside, window, screens) + 1);
    const along = cell.column - back;
    const outwards = atFirst ? -cell.row : cell.row;
    return horizontal ? { x: along, y: outwards } : { x: outwards, y: along };
}

// ---- Animations ----

// KWin repaints by itself when an animation starts, but not when one is cancelled or turned around.
function repaint(window) {
    const area = window.expandedGeometry;
    effects.addRepaint(Math.floor(area.x) - MAX_AMPLITUDE, Math.floor(area.y) - MAX_AMPLITUDE,
                       Math.ceil(area.width) + 2 * MAX_AMPLITUDE + 1, Math.ceil(area.height) + 2 * MAX_AMPLITUDE + 1);
}

// Sets the brightness with a fade. Several brightness animations on a window multiply each other, so letting the
// old one play backwards while the new one starts from 1.0 gives a continuous fade, whatever state it was in.
function dim(window, state, factor, delay) {
    if ((state.dim ? state.dim.factor : 1) === factor) {
        return;
    }
    if (state.dim) {
        if (Date.now() < state.dim.startsAt || !redirect(state.dim.id, Effect.Backward)) {
            cancel(state.dim.id);
        }
        state.dim = null; // Once back at 1.0, KWin removes it.
        repaint(window);
    }
    if (factor !== 1) {
        const id = set({
            window: window,
            duration: config.fade,
            delay: delay,
            keepAlive: false,
            animations: [{ type: Effect.Brightness, to: factor }],
        });
        state.dim = { id: id, factor: factor, startsAt: Date.now() + delay };
    }
}

// x and y are whole device pixels, so that the text stays sharp, but KWin expects logical ones.
// Jumps without a transition: one pixel goes unnoticed, and the positions in between would be blurred.
function shift(window, state, x, y) {
    const scale = window.screen.devicePixelRatio;
    const now = state.shift || { x: 0, y: 0, scale: scale };
    if (now.x === x && now.y === y && now.scale === scale) {
        return;
    }
    if (state.shift) {
        cancel(state.shift.id);
        state.shift = null;
        repaint(window);
    }
    if (x !== 0 || y !== 0) {
        const offset = { value1: x / scale, value2: y / scale };
        const id = set({
            window: window,
            duration: 1,
            keepAlive: false,
            animations: [{ type: Effect.Translation, from: offset, to: offset }],
        });
        state.shift = { id: id, x: x, y: y, scale: scale };
    }
}

function release(window, state) {
    state.hovered = false;
    if (state.dim) {
        cancel(state.dim.id);
        state.dim = null;
        repaint(window);
    }
    shift(window, state, 0, 0);
}

function updateHover(window, state, pos) {
    const hovered = config.hoverRestore && contains(window, pos);
    const left = state.hovered && !hovered;
    state.hovered = hovered;
    dim(window, state, hovered ? 1 : config.panelDim, left && config.hoverRestore ? config.hoverLeaveDelay : 0);
}

function refresh() {
    const windows = effects.stackingOrder;
    const covered = coveredOutputs(windows);
    // Scripts cannot list the outputs, but the desktop gives each one at least a window.
    const screens = windows.map(window => window.screen).filter(Boolean);
    for (const window of windows) {
        const state = managed.get(window);
        if (!state || !window.screen) {
            continue;
        }
        const name = window.screen.name;
        const listed = config.outputs.includes(name);
        if (listed && (config.prioritizeFullScreen ? covered.size > 0 : covered.has(name))) {
            release(window, state);
        } else if (window.dock && listed && isShown(window)) {
            updateHover(window, state, effects.cursorPos);
            const offset = shiftOf(window, screens);
            shift(window, state, offset.x, offset.y);
        } else {
            state.hovered = false;
            const unfocused = config.targetMode && listed && isShown(window) && window.normalWindow
                && !window.fullScreen && !belongsToActiveWindow(window);
            dim(window, state, unfocused ? config.targetDim : 1, 0);
            shift(window, state, 0, 0);
        }
    }
}

// ---- Events ----

function manage(window) {
    if (!window.dock && !window.normalWindow) {
        return; // Menus, tooltips, notifications and the desktop.
    }
    managed.set(window, { hovered: false, dim: null, shift: null });
    window.windowFrameGeometryChanged.connect(refresh);
    window.windowFullScreenChanged.connect(refresh);
    window.windowDesktopsChanged.connect(refresh);
    window.minimizedChanged.connect(refresh);
}

effects.stackingOrder.forEach(manage);
effects.windowAdded.connect(window => {
    manage(window);
    refresh();
});
effects.windowClosed.connect(window => {
    managed.delete(window); // Its animations end by themselves, because of keepAlive: false.
    refresh();
});
effects.mouseChanged.connect(pos => {
    for (const [window, state] of managed) {
        // refresh() looks after everything else. This runs on every movement of the pointer, so keep it short.
        if ((window.dock && state.dim) || state.hovered) {
            updateHover(window, state, pos);
        }
    }
});
effects.windowActivated.connect(refresh);
effects.stackingOrderChanged.connect(refresh);
effects.desktopChanged.connect(refresh);
effects.showingDesktopChanged.connect(refresh);
effects.virtualScreenGeometryChanged.connect(refresh);
effects.screenAdded.connect(refresh);
effects.screenRemoved.connect(refresh);
effect.configChanged.connect(load);
load();
