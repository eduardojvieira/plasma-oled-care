/*
    SPDX-FileCopyrightText: 2026 eduardojvieira <11748124+eduardojvieira@users.noreply.github.com>
    SPDX-License-Identifier: GPL-2.0-or-later
*/

// Lets a test change a client while it runs: polls the JSON file given as last argument into `props`.
// Reading it repaints nothing, so the idle checks stay valid.
import QtQuick

Timer {
    property var props: null
    property string text
    interval: 50
    repeat: true
    running: true
    triggeredOnStart: true
    onTriggered: {
        const request = new XMLHttpRequest();
        request.onreadystatechange = () => {
            if (request.readyState === XMLHttpRequest.DONE && request.responseText && request.responseText !== text) {
                text = request.responseText;
                props = JSON.parse(text);
            }
        };
        request.open("GET", "file://" + Qt.application.arguments[Qt.application.arguments.length - 1]);
        request.send();
    }
}
