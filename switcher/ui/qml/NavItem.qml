import QtQuick
import QtQuick.Layouts
import "." as S

Rectangle {
    id: n
    property string glyph: ""
    property string label: ""
    property bool current: false
    property bool compact: false
    property string badge: ""
    signal activated()
    Layout.fillWidth: true
    implicitHeight: 34
    radius: S.Theme.radius
    color: current ? S.Theme.selected : ma.containsMouse ? S.Theme.hover : "transparent"
    Behavior on color { ColorAnimation { duration: S.Theme.durFast } }
    activeFocusOnTab: true
    Keys.onReturnPressed: n.activated()
    Keys.onSpacePressed: n.activated()
    Accessible.role: Accessible.PageTab
    Accessible.name: label
    Accessible.selected: current
    Accessible.focusable: true
    Accessible.onPressAction: n.activated()
    S.ToolTipText { text: n.label; visible: n.compact && (ma.containsMouse || n.activeFocus) }   // icons only: say the name

    Rectangle {   // current-page marker
        width: 2; height: 16; radius: 1
        anchors.left: parent.left; anchors.leftMargin: -8
        anchors.verticalCenter: parent.verticalCenter
        color: S.Theme.accent
        opacity: n.current ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: S.Theme.durFast } }
    }
    Rectangle {
        anchors.fill: parent; radius: parent.radius; color: "transparent"
        border.width: n.activeFocus ? 1.5 : 0; border.color: S.Theme.accent
    }
    RowLayout {
        anchors { fill: parent; leftMargin: n.compact ? 0 : 10; rightMargin: n.compact ? 0 : 10 }
        spacing: 10
        S.Icon {
            Layout.alignment: n.compact ? Qt.AlignHCenter : Qt.AlignVCenter
            Layout.fillWidth: n.compact
            name: n.glyph; size: 17
            color: n.current ? S.Theme.text : S.Theme.muted
        }
        Text {
            visible: !n.compact
            Layout.fillWidth: true
            text: n.label
            color: n.current ? S.Theme.text : S.Theme.textSecondary
            font.pixelSize: S.Theme.fontBody
            font.weight: n.current ? Font.DemiBold : Font.Medium
        }
        Text { visible: !n.compact && n.badge.length > 0; text: n.badge; color: S.Theme.muted; font.pixelSize: S.Theme.fontCaption }
    }
    MouseArea { id: ma; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: n.activated() }
}
