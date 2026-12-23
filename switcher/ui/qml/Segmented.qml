import QtQuick
import QtQuick.Layouts
import "." as S

// One choice out of a few: [{value, label}]
Rectangle {
    id: s
    property var options: []
    property string value: ""
    property string label: ""        // what the choice is about, for screen readers
    signal picked(string v)
    Accessible.role: Accessible.Grouping
    Accessible.name: label
    implicitWidth: row.implicitWidth + 4
    implicitHeight: 30
    radius: S.Theme.radius
    color: S.Theme.field
    border.width: 1
    border.color: S.Theme.border
    Row {
        id: row
        anchors.centerIn: parent
        spacing: 2
        Repeater {
            model: s.options
            delegate: Rectangle {
                required property var modelData
                readonly property bool on: modelData.value === s.value
                width: label.implicitWidth + 24; height: 26
                radius: S.Theme.radiusSmall
                color: on ? S.Theme.selected : ma.containsMouse ? S.Theme.hover : "transparent"
                border.width: on ? 1 : 0
                border.color: S.Theme.borderStrong
                Behavior on color { ColorAnimation { duration: S.Theme.durFast } }
                activeFocusOnTab: true
                function pick() { if (!on) s.picked(modelData.value) }
                Keys.onReturnPressed: pick()
                Keys.onSpacePressed: pick()
                Rectangle { anchors.fill: parent; radius: parent.radius; color: "transparent"
                            border.width: parent.activeFocus ? 1.5 : 0; border.color: S.Theme.accent }
                Text {
                    id: label
                    anchors.centerIn: parent
                    text: modelData.label
                    color: parent.on ? S.Theme.text : S.Theme.textSecondary
                    font.pixelSize: S.Theme.fontSmall
                    font.weight: parent.on ? Font.DemiBold : Font.Medium
                }
                MouseArea { id: ma; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                            onClicked: parent.pick() }
                Accessible.role: Accessible.RadioButton
                Accessible.focusable: true
                Accessible.onPressAction: pick()
                Accessible.name: modelData.label
                Accessible.checked: on
            }
        }
    }
}
