import QtQuick
import "." as S

// An account's custom appearance: its colour with its icon, or initials when no icon is chosen.
Rectangle {
    id: a
    property color tone: S.Theme.muted
    property string icon: ""
    property string initials: "?"
    property int size: 32
    property bool ring: false          // marks the signed-in account
    width: size; height: size
    radius: Math.round(size * 0.22)
    color: S.Theme.tint(tone, S.Theme.dark ? 0.18 : 0.14)
    border.width: 1
    border.color: S.Theme.tint(tone, 0.45)
    Behavior on color { ColorAnimation { duration: S.Theme.durBase } }

    S.Icon {
        visible: a.icon.length > 0
        anchors.centerIn: parent
        name: a.icon
        size: Math.round(a.size * 0.56)
        stroke: a.size >= 40 ? 1.6 : 1.8
        color: S.Theme.dark ? Qt.lighter(a.tone, 1.25) : Qt.darker(a.tone, 1.25)
    }
    Text {
        visible: a.icon.length === 0
        anchors.centerIn: parent
        text: a.initials
        color: S.Theme.dark ? Qt.lighter(a.tone, 1.3) : Qt.darker(a.tone, 1.3)
        font.pixelSize: Math.round(a.size * 0.38)
        font.weight: Font.DemiBold
    }
    Rectangle {
        visible: a.ring
        anchors.fill: parent
        anchors.margins: -3
        radius: a.radius + 3
        color: "transparent"
        border.width: 1.5
        border.color: S.Theme.accent
    }
}
