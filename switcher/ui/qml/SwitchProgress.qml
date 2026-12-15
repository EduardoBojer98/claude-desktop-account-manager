import QtQuick
import QtQuick.Layouts
import "." as S

// Live view of one switch. Python sets the properties; every button sends action(name).
Window {
    id: win
    property string target: ""
    property string stateName: "PREPARING"     // engine State value
    property string stateLabel: ""
    property var steps: []                      // [{label, status: done|current|pending|failed|stopped}]
    property string message: ""
    property var warnings: []
    property string recovery: ""
    property string needs: ""                   // "" | confirm_start | confirm_force | confirm_final
    property bool allowForce: true              // setting: offer Force close… (still two clicks)
    property string themeMode: "dark"
    Component.onCompleted: S.Theme.mode = themeMode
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

    readonly property bool failed: stateName === "FAILED"
    readonly property bool done: stateName === "COMPLETED"
    readonly property bool unconfirmed: stateName === "INCONCLUSIVE"

    ColumnLayout {
        id: col
        anchors { left: parent.left; right: parent.right; top: parent.top; margins: 20 }
        spacing: S.Theme.unit * 3

        ColumnLayout {
            spacing: 2
            Text {
                text: (win.done ? "Switched to " : win.failed ? "Switch failed: " : win.unconfirmed ? "Switch not confirmed: "
                       : win.stateName === "CANCELLED" ? "Switch cancelled: " : "Switching to ") + win.target
                color: S.Theme.text; font.pixelSize: S.Theme.fontTitle; font.weight: Font.DemiBold
            }
            Text {
                text: win.stateLabel
                color: win.failed ? S.Theme.danger : win.unconfirmed ? S.Theme.warning : win.done ? S.Theme.accent : S.Theme.muted
                font.pixelSize: S.Theme.fontCaption + 1
            }
        }

        // Steps
        ColumnLayout {
            Layout.fillWidth: true
            spacing: 0
            Repeater {
                model: win.steps
                RowLayout {
                    required property var modelData
                    Layout.fillWidth: true
                    Layout.preferredHeight: 24
                    spacing: S.Theme.unit * 3
                    Item {
                        Layout.preferredWidth: 14; Layout.preferredHeight: 14
                        Rectangle {   // pending / current ring, done dot
                            anchors.centerIn: parent
                            width: modelData.status === "done" ? 8 : 10; height: width; radius: width / 2
                            visible: ["failed", "stopped", "unconfirmed", "asking"].indexOf(modelData.status) < 0
                            color: modelData.status === "done" ? S.Theme.accent : "transparent"
                            border.width: modelData.status === "done" ? 0 : 1.5
                            border.color: modelData.status === "current" ? S.Theme.text : S.Theme.border
                            SequentialAnimation on opacity {
                                running: modelData.status === "current" && !win.terminal
                                loops: Animation.Infinite
                                NumberAnimation { to: 0.35; duration: 700; easing.type: Easing.InOutSine }
                                NumberAnimation { to: 1.0; duration: 700; easing.type: Easing.InOutSine }
                            }
                        }
                        Text {
                            anchors.centerIn: parent
                            visible: ["failed", "stopped", "unconfirmed", "asking"].indexOf(modelData.status) >= 0
                            text: modelData.status === "failed" ? "✕" : modelData.status === "stopped" ? "–" : "?"
                            color: modelData.status === "failed" ? S.Theme.danger
                                 : modelData.status === "stopped" ? S.Theme.muted : S.Theme.warning
                            font.pixelSize: 12; font.weight: Font.Bold
                        }
                    }
                    Text {
                        Layout.fillWidth: true
                        text: modelData.label
                        font.pixelSize: S.Theme.fontBody
                        font.weight: ["current", "failed", "asking"].indexOf(modelData.status) >= 0 ? Font.DemiBold : Font.Normal
                        color: modelData.status === "pending" ? "#5E6268"
                             : modelData.status === "failed" ? S.Theme.danger
                             : modelData.status === "current" || modelData.status === "asking" ? S.Theme.text
                             : modelData.status === "unconfirmed" ? S.Theme.warning : S.Theme.muted
                        Behavior on color { ColorAnimation { duration: S.Theme.durFast } }
                    }
                }
            }
        }

        // Final evidence: what was checked, and what was not
        GridLayout {
            visible: win.checks.length > 0
            Layout.fillWidth: true
            columns: 2
            columnSpacing: S.Theme.unit * 3
            rowSpacing: S.Theme.unit
            Repeater {
                model: win.checks
                delegate: Text {
                    required property var modelData
                    required property int index
                    Layout.row: index; Layout.column: 0
                    text: modelData.name
                    color: S.Theme.muted
                    font.pixelSize: S.Theme.fontCaption + 1
                }
            }
            Repeater {
                model: win.checks
                delegate: Text {
                    required property var modelData
                    required property int index
                    Layout.row: index; Layout.column: 1
                    Layout.fillWidth: true
                    wrapMode: Text.Wrap
                    text: (modelData.ok === true ? "✓  " : modelData.ok === false ? "✕  " : "?  ") + modelData.value
                    color: modelData.ok === true ? S.Theme.text : modelData.ok === false ? S.Theme.danger : S.Theme.warning
                    font.pixelSize: S.Theme.fontCaption + 1
                }
            }
        }

        // What is happening / what to do
        Rectangle {
            Layout.fillWidth: true
            implicitHeight: msg.implicitHeight + 20
            radius: S.Theme.radius
            color: S.Theme.surface
            border.width: 1
            border.color: win.failed ? Qt.rgba(0.9, 0.33, 0.29, 0.5) : S.Theme.border
            Text {
                id: msg
                anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; margins: 10 }
                wrapMode: Text.Wrap
                text: win.forceArmed ? "Force close ends Claude Desktop immediately. Anything not yet saved in it is lost. Force close now?"
                                     : win.message
                color: S.Theme.text
                font.pixelSize: S.Theme.fontBody
                lineHeight: 1.15
            }
        }

        Repeater {
            model: win.warnings
            Text {
                required property string modelData
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                text: "⚠  " + modelData
                color: S.Theme.warning
                font.pixelSize: S.Theme.fontCaption + 1
            }
        }

        Text {
            visible: win.recovery.length > 0 && win.terminal
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            text: win.recovery
            color: S.Theme.muted
            font.pixelSize: S.Theme.fontCaption + 1
            lineHeight: 1.15
        }

        RowLayout {
            Layout.fillWidth: true
            Layout.topMargin: S.Theme.unit
            spacing: S.Theme.unit * 2
            Item { Layout.fillWidth: true }

            // terminal
            S.Btn { visible: win.terminal && win.desktopClosed; text: "Open Claude Desktop"; onClicked: win.action("open_desktop") }
            S.Btn { visible: win.terminal; text: "Close"; kind: win.done ? "primary" : "secondary"; onClicked: win.action("close") }

            // force confirmation (two steps, never one click)
            S.Btn { visible: win.forceArmed; text: "Back"; onClicked: win.forceArmed = false }
            S.Btn { visible: win.forceArmed; text: "Force close"; kind: "danger"; onClicked: win.action("force") }

            // running
            S.Btn { visible: !win.terminal && !win.forceArmed && win.needs !== "confirm_final"
                    text: win.needs === "confirm_start" ? "Cancel" : "Cancel switch"
                    onClicked: win.action("cancel") }
            S.Btn { visible: win.needs === "confirm_final"; text: "Not sure"; onClicked: win.action("cancel") }
            S.Btn { visible: win.needs === "confirm_final"; text: "No"; onClicked: win.action("final_no") }
            S.Btn { visible: win.needs === "confirm_final"; text: "Yes, it shows " + win.target; kind: "primary"
                    onClicked: win.action("final_yes") }
            S.Btn { visible: win.needs === "confirm_force" && !win.forceArmed; text: "Wait longer"; onClicked: win.action("wait") }
            S.Btn { visible: win.allowForce && win.needs === "confirm_force" && !win.forceArmed; text: "Force close…"; onClicked: win.forceArmed = true }
            S.Btn { visible: win.needs === "confirm_start"; text: "Continue"; kind: "primary"; onClicked: win.action("confirm") }
        }
    }
}
