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
const SLIDE_OUT = 250; // ms. A little more than what KWin's slidingpopups takes to slide a panel out.
const GUARD_FADE = 100; // ms, at most: any input has to restore the screen in less than 200 ms in all.

const Stage = { Active: 0, Guard: 1, Paused: 2 };

let config = {};
let guarding = false; // Whether the static guard is dimming the screen. It may be over with the stage still at Guard.
let guardChanges = false; // Only while setGuarding() runs.
// window -> {
//     shown: whether it was on the screen the last time that refresh() looked,
//     hovered,
//     dim: { id, factor, startsAt } or null,
//     shift: { id, x, y, scale } or null,
//     leaving: { ids, until } of the animations that go with a panel while it slides out, or null,
//     forcesBlur: whether this effect has set WindowForceBlurRole,
// }
const managed = new Map();

function clamp(value, low, high) {
    return Math.min(high, Math.max(low, value));
}

function load() {
    const previous = config.stage;
    const stage = effect.readConfig("Stage", Stage.Active);
    const outputs = effect.readConfig("Outputs", "").split(",").map(name => name.trim()).filter(Boolean);
    config = {
        stage: stage,
        outputs: stage === Stage.Paused ? [] : outputs,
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
        guardPanelDim: clamp(effect.readConfig("GuardPanelDim", 0.2), 0, 1),
        guardScreenDim: clamp(effect.readConfig("GuardScreenDim", 0.7), 0, 1),
    };
    // Only a step that this effect has seen starts the guard. The stage may still be Guard after the pointer ended it,
    // when something else makes KWin read the configuration, or since before a crash when the effect is loaded.
    const starts = stage === Stage.Guard && previous !== undefined && previous !== Stage.Guard;
    setGuarding(starts || (guarding && stage === Stage.Guard));
}

function setGuarding(on) {
    guardChanges = guarding !== on;
    guarding = on;
    refresh();
    guardChanges = false;
}

// ---- What each window should look like ----

function isShown(window) {
    return window.visible && !window.deleted && !window.hiddenByShowDesktop;
}

// What is left of a rectangle behind a window, as a list of rectangles.
function subtract(rect, window) {
    const left = Math.max(rect.left, window.x);
    const right = Math.min(rect.right, window.x + window.width);
    const top = Math.max(rect.top, window.y);
    const bottom = Math.min(rect.bottom, window.y + window.height);
    if (left >= right || top >= bottom) {
        return [rect];
    }
    return [
        { left: rect.left, right: rect.right, top: rect.top, bottom: top },
        { left: rect.left, right: rect.right, top: bottom, bottom: rect.bottom },
        { left: rect.left, right: left, top: top, bottom: bottom },
        { left: right, right: rect.right, top: top, bottom: bottom },
    ].filter(part => part.left < part.right && part.top < part.bottom);
}

// Outputs where a fullscreen window can be seen and hides the panels. KWin puts a fullscreen window that loses the focus
// below the panels: they are visible again then, so they need their protection back. Others may also hide it.
function coveredOutputs(windows) {
    const seen = new Map(); // Output -> what can be seen of its fullscreen window.
    for (const window of windows) { // From bottom to top.
        if (!window.screen || !isShown(window)) {
            continue;
        }
        if (window.fullScreen) {
            const { x, y, width, height } = window;
            seen.set(window.screen.name, [{ left: x, right: x + width, top: y, bottom: y + height }]);
        } else if (window.dock) {
            seen.delete(window.screen.name);
        } else {
            for (const [name, parts] of seen) {
                seen.set(name, [].concat(...parts.map(part => subtract(part, window))));
            }
        }
    }
    return new Set([...seen.keys()].filter(name => seen.get(name).length > 0));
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
// A window that has just appeared is dimmed at once: with a fade, it would show itself at full brightness first.
function dim(window, state, factor, delay, atOnce) {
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
            duration: guarding || guardChanges ? Math.min(config.fade, GUARD_FADE) : config.fade,
            delay: delay,
            keepAlive: false,
            animations: [{ type: Effect.Brightness, to: factor }],
        });
        if (atOnce) {
            complete(id);
        }
        state.dim = { id: id, factor: factor, startsAt: Date.now() + delay };
    }
}

// KWin does not blur what is behind a window that is being moved, unless this role is set.
function forceBlur(window, state, force) {
    if (state.forcesBlur !== force) {
        state.forcesBlur = force;
        window.setData(Effect.WindowForceBlurRole, force ? true : null);
    }
}

// x and y are whole device pixels, so that the text stays sharp, but KWin expects logical ones.
// Jumps without a transition: one pixel goes unnoticed, and the positions in between would be blurred.
function shift(window, state, x, y) {
    forceBlur(window, state, x !== 0 || y !== 0);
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
    endLeaving(window, state);
    if (state.dim) {
        cancel(state.dim.id);
        state.dim = null;
        repaint(window);
    }
    shift(window, state, 0, 0);
}

// KWin goes on drawing a hidden window while it has animations, so a panel that hides cannot keep its own. But
// slidingpopups is still sliding it out, and without them it would do so at full brightness. These ones replace them, and
// end when slidingpopups does, which is when it clears the blur role, or by themselves if it is not animating the panel.
function leave(window, state) {
    const animations = [];
    if (state.dim && Date.now() >= state.dim.startsAt) {
        animations.push({ type: Effect.Brightness, from: state.dim.factor, to: state.dim.factor });
    }
    if (state.shift) {
        const offset = { value1: state.shift.x / state.shift.scale, value2: state.shift.y / state.shift.scale };
        animations.push({ type: Effect.Translation, from: offset, to: offset });
    }
    for (const animation of [state.dim, state.shift]) {
        if (animation) {
            cancel(animation.id);
        }
    }
    state.dim = null;
    state.shift = null;
    if (animations.length > 0) {
        const duration = Math.max(1, animationTime(SLIDE_OUT));
        const ids = animate({ window: window, duration: duration, keepAlive: false, animations: animations });
        state.leaving = { ids: ids, until: Date.now() + duration };
    }
    repaint(window);
}

function endLeaving(window, state) {
    if (state.leaving) {
        const ids = state.leaving.ids;
        state.leaving = null;
        ids.forEach(id => cancel(id));
        forceBlur(window, state, false);
        repaint(window);
    }
}

function updateHover(window, state, pos, appears) {
    const hovered = config.hoverRestore && contains(window, pos);
    const left = state.hovered && !hovered;
    state.hovered = hovered;
    let factor = hovered ? 1 : config.panelDim;
    if (guarding) {
        factor = Math.min(factor, config.guardPanelDim, config.guardScreenDim);
    }
    dim(window, state, factor, left && config.hoverRestore ? config.hoverLeaveDelay : 0, appears);
}

// Scripts cannot list the outputs, but the desktop gives each one at least a window.
function screensOf(windows) {
    return windows.map(window => window.screen).filter(Boolean);
}

function refresh() {
    const windows = effects.stackingOrder;
    const covered = coveredOutputs(windows);
    const screens = screensOf(windows);
    for (const window of windows) {
        const state = managed.get(window);
        if (!state || !window.screen) {
            continue;
        }
        const name = window.screen.name;
        const listed = config.outputs.includes(name);
        // KWin does not paint a window of another activity even if it is animated, so a fade would never end there.
        const released = !window.onCurrentActivity
            || (listed && (config.prioritizeFullScreen ? covered.size > 0 : covered.has(name)));
        const shown = isShown(window) && !released;
        const appears = shown && !state.shown;
        state.shown = shown;
        if (released || (!shown && !window.dock)) {
            release(window, state); // Not with a fade, because KWin would go on drawing a hidden window until its end.
        } else if (window.dock && !shown) {
            state.hovered = false;
            if (state.dim || state.shift) {
                leave(window, state);
            }
        } else if (window.dock && listed) {
            endLeaving(window, state);
            updateHover(window, state, effects.cursorPos, appears);
            const offset = shiftOf(window, screens);
            shift(window, state, offset.x, offset.y);
        } else {
            endLeaving(window, state);
            state.hovered = false;
            const unfocused = config.targetMode && listed && window.normalWindow
                && !window.fullScreen && !belongsToActiveWindow(window);
            const factor = unfocused ? config.targetDim : 1;
            dim(window, state, guarding && listed ? Math.min(factor, config.guardScreenDim) : factor, 0, appears);
            shift(window, state, 0, 0);
        }
    }
}

// ---- Events ----

function manage(window, isNew) {
    managed.set(window, {
        shown: !isNew && isShown(window),
        hovered: false,
        dim: null,
        shift: null,
        leaving: null,
        // A script cannot clean up when it is unloaded: this may be left from the last time.
        forcesBlur: !isNew && window.dock && Boolean(window.data(Effect.WindowForceBlurRole)),
    });
    // The rest, which are menus, notifications, the desktop and so on, only matter during the guard. The icon of a drag
    // moves with the pointer.
    if (window.dock || window.normalWindow) {
        window.windowFrameGeometryChanged.connect(refresh);
        window.windowFullScreenChanged.connect(refresh);
    }
    // Together with the global signals below, everything that isShown() depends on.
    window.windowHiddenChanged.connect(refresh);
    window.windowDesktopsChanged.connect(refresh);
    window.minimizedChanged.connect(refresh);
}

effects.stackingOrder.forEach(window => manage(window, false));
effects.windowAdded.connect(window => {
    manage(window, true);
    refresh();
});
effects.windowClosed.connect(window => {
    managed.delete(window); // Its animations end by themselves, because of keepAlive: false.
    refresh();
});
effects.mouseChanged.connect((pos, before) => {
    if (guarding) {
        // KWin moves the pointer by itself when the monitor where it was goes away: nobody has touched it.
        if (screensOf(effects.stackingOrder).some(screen => contains(screen.geometry, before))) {
            setGuarding(false); // Without waiting for the daemon, which looks after the keyboard.
        }
        return;
    }
    for (const [window, state] of managed) {
        // refresh() looks after everything else. This runs on every movement of the pointer, so keep it short.
        if ((window.dock && state.dim) || state.hovered) {
            updateHover(window, state, pos, false);
        }
    }
});
// Other effects set the role while they move a window and clear it at the end, without looking who else needs it.
effects.windowDataChanged.connect((window, role) => {
    const state = managed.get(window);
    if (role !== Effect.WindowForceBlurRole || !state || window.data(role)) {
        return;
    }
    if (state.leaving) {
        endLeaving(window, state);
    } else if (state.forcesBlur) {
        window.setData(role, true);
    }
});
effect.animationEnded.connect(window => {
    const state = managed.get(window);
    // KWin does not tell which animation it was: it may also be the fade of the pointer.
    if (state && state.leaving && Date.now() >= state.leaving.until) {
        state.leaving = null;
        forceBlur(window, state, false);
    }
});
effects.windowActivated.connect(refresh);
effects.stackingOrderChanged.connect(refresh);
effects.desktopChanged.connect(refresh);
effects.currentActivityChanged.connect(refresh);
effects.showingDesktopChanged.connect(refresh);
effects.virtualScreenGeometryChanged.connect(refresh);
effects.screenAdded.connect(refresh);
effects.screenRemoved.connect(refresh);
effect.configChanged.connect(load);
load();
