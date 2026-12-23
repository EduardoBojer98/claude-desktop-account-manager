import QtQuick
import QtQuick.Layouts
import "." as S

// Live view of one switch. Python sets the properties; every button sends action(name).
Window {
    id: win
    property string target: ""
    property string stateName: "PREPARING"     // engine State value
    property string stateLabel: ""
    property var steps: []                      // [{label, status: done|current|pending|failed|stopped|unconfirmed}]
    property string message: ""
    property var warnings: []
    property string recovery: ""
    property string needs: ""                   // "" | confirm_start | confirm_force
    property bool allowForce: true              // setting: offer Force close… (still two clicks)
    property string themeMode: "dark"
    Component.onCompleted: S.Theme.mode = themeMode
    onThemeModeChanged: S.Theme.mode = themeMode
    property var checks: []                     // final evidence [{name, value, ok: true|false|null}]
    property bool terminal: false
    property bool desktopClosed: false
    property bool forceArmed: false
    signal action(string name)

    title: "Switch account"
    width: 420
    height: col.implicitHeight + 40
    minimumWidth: 360
    color: S.Theme.bg
    visible: true
    onNeedsChanged: forceArmed = false
    Shortcut { sequences: [StandardKey.Cancel]; enabled: win.terminal; onActivated: win.action("close") }

    readonly property bool failed: stateName === "FAILED"
    readonly property bool done: stateName === "COMPLETED"
    readonly property bool unconfirmed: stateName === "INCONCLUSIVE"
    readonly property var marks: ({ done: "check", failed: "x", stopped: "minus", unconfirmed: "question" })
    readonly property var spoken: ({ done: "done", current: "in progress", pending: "not started", failed: "failed",
                                     stopped: "stopped", unconfirmed: "not confirmed" })

    ColumnLayout {
        id: col
        anchors { left: parent.left; right: parent.right; top: parent.top; margins: 20 }
        spacing: S.Theme.unit * 4

        Text {
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            text: win.done ? "Switched to " + win.target : win.failed ? "Could not switch to " + win.target
                  : win.unconfirmed ? "Switch to " + win.target + " not confirmed"
                  : win.stateName === "CANCELLED" ? "Switch to " + win.target + " cancelled" : "Switching to " + win.target
            color: S.Theme.text; font.pixelSize: S.Theme.fontTitle + 1; font.weight: Font.DemiBold
            Accessible.role: Accessible.Heading
            Accessible.description: win.stateLabel
        }

        // Steps
        ColumnLayout {
            Layout.fillWidth: true
            spacing: 0
            Repeater {
                model: win.steps
                RowLayout {
                    id: step
                    required property var modelData
                    readonly property string status: modelData.status
                    readonly property color tone: status === "failed" ? S.Theme.danger : status === "unconfirmed" ? S.Theme.warning
                                                : status === "current" ? S.Theme.text : S.Theme.muted
                    Layout.fillWidth: true
                    Layout.preferredHeight: 26
                    spacing: S.Theme.unit * 3
                    Accessible.role: Accessible.ListItem
                    Accessible.name: modelData.label + ", " + win.spoken[status]
                    Item {
                        Layout.preferredWidth: 16; Layout.preferredHeight: 16
                        Rectangle {   // pending or current
                            anchors.centerIn: parent
                            width: 10; height: 10; radius: 5
                            visible: !win.marks[step.status]
                            color: "transparent"
                            border.width: 1.5
                            border.color: step.status === "current" ? S.Theme.text : S.Theme.borderStrong
                            SequentialAnimation on opacity {
                                running: step.status === "current" && !win.terminal
                                loops: Animation.Infinite
                                NumberAnimation { to: 0.35; duration: 700; easing.type: Easing.InOutSine }
                                NumberAnimation { to: 1.0; duration: 700; easing.type: Easing.InOutSine }
                            }
                        }
                        S.Icon {
                            anchors.centerIn: parent
                            visible: !!win.marks[step.status]
                            name: win.marks[step.status] || ""; size: 16; stroke: 2
                            color: step.status === "done" ? S.Theme.accent : step.tone
                        }
                    }
                    Text {
                        Layout.fillWidth: true
                        text: step.modelData.label
                        font.pixelSize: S.Theme.fontBody
                        font.weight: ["current", "failed", "unconfirmed"].indexOf(step.status) >= 0 ? Font.DemiBold : Font.Normal
                        color: step.tone
                        Behavior on color { ColorAnimation { duration: S.Theme.durFast } }
                        Accessible.ignored: true
                    }
                }
            }
        }

        // Final evidence: what was checked, and what was not
        ColumnLayout {
            visible: win.checks.length > 0
            Layout.fillWidth: true
            spacing: S.Theme.unit + 2
            Rectangle { Layout.fillWidth: true; Layout.bottomMargin: S.Theme.unit; height: 1; color: S.Theme.border }
            Repeater {
                model: win.checks
                delegate: RowLayout {
                    id: check
                    required property var modelData
                    readonly property color tone: modelData.ok === true ? S.Theme.text : modelData.ok === false ? S.Theme.danger : S.Theme.warning
                    Layout.fillWidth: true
                    spacing: S.Theme.unit * 3
                    S.Icon { Layout.alignment: Qt.AlignTop; size: 16; stroke: 2
                             name: check.modelData.ok === true ? "check" : check.modelData.ok === false ? "x" : "question"
                             color: check.modelData.ok === true ? S.Theme.accent : check.tone }
                    Text { Layout.alignment: Qt.AlignTop; Layout.preferredWidth: 100; text: check.modelData.name; color: S.Theme.muted
                           font.pixelSize: S.Theme.fontSmall; elide: Text.ElideRight }
                    Text { Layout.fillWidth: true; wrapMode: Text.Wrap; text: check.modelData.value; color: check.tone
                           font.pixelSize: S.Theme.fontSmall }
                }
            }
        }

        // What is happening, and what to do about it
        Rectangle {
            readonly property color tone: win.failed || win.forceArmed ? S.Theme.danger : win.unconfirmed ? S.Theme.warning : S.Theme.border
            readonly property bool plain: !win.failed && !win.forceArmed && !win.unconfirmed
            Layout.fillWidth: true
            implicitHeight: msg.implicitHeight + 24
            radius: S.Theme.radius
            color: plain ? S.Theme.surface : S.Theme.tint(tone, 0.08)
            border.width: 1
            border.color: plain ? tone : S.Theme.tint(tone, 0.45)
            ColumnLayout {
                id: msg
                anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; margins: 12 }
                spacing: 6
                Text {
                    Layout.fillWidth: true
                    wrapMode: Text.Wrap
                    text: win.forceArmed ? "Force close ends Claude Desktop immediately. Anything not yet saved in it is lost. Force close now?"
                                         : win.message
                    color: S.Theme.text
                    font.pixelSize: S.Theme.fontBody
                    lineHeight: 1.2
                    Accessible.role: Accessible.AlertMessage
                    Accessible.name: text
                }
                Text {
                    visible: win.recovery.length > 0 && win.terminal
                    Layout.fillWidth: true
                    wrapMode: Text.Wrap
                    text: win.recovery
                    color: S.Theme.textSecondary
                    font.pixelSize: S.Theme.fontBody
                    lineHeight: 1.2
                }
            }
        }

        Repeater {
            model: win.warnings
            delegate: S.InlineMessage { required property string modelData; kind: "warning"; text: modelData }
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: S.Theme.unit * 2
            Item { Layout.fillWidth: true }

            // terminal
            S.Btn { visible: win.terminal && win.desktopClosed; text: "Open Claude Desktop"; onClicked: win.action("open_desktop") }
            S.Btn { visible: win.terminal; text: "Close"; kind: win.done ? "primary" : "secondary"; onClicked: win.action("close") }

            // force confirmation (two steps, never one click)
            S.Btn { visible: win.forceArmed; text: "Back"; onClicked: win.forceArmed = false }
            S.Btn { visible: win.forceArmed; text: "Force close"; kind: "danger"; onClicked: win.action("force") }

            // running
            S.Btn { visible: !win.terminal && !win.forceArmed
                    text: win.needs === "confirm_start" ? "Cancel" : "Cancel switch"
                    onClicked: win.action("cancel") }
            S.Btn { visible: win.allowForce && win.needs === "confirm_force" && !win.forceArmed; text: "Force close…"; onClicked: win.forceArmed = true }
            S.Btn { visible: win.needs === "confirm_force" && !win.forceArmed; text: "Wait longer"; kind: "primary"; onClicked: win.action("wait") }
            S.Btn { visible: win.needs === "confirm_start"; text: "Continue"; kind: "primary"; onClicked: win.action("confirm") }
        }
    }
}
