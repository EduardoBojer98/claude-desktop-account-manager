import QtQuick
import QtQuick.Layouts
import "." as S

// Account state, always as a word plus a mark, never colour alone. Hollow = not confirmed by you.
RowLayout {
    id: p
    property string status: "available"     // active | available | unverified | pending | unregistered
    property string label: ""
    property bool confirmed: false        // filled mark only when you confirmed the sign-in
    spacing: 6
    readonly property color tone: S.Theme.stateColor(status)

    Item {
        implicitWidth: 8; implicitHeight: 8
        Rectangle {   // filled = confirmed by Claude Desktop, hollow = not (yet)
            anchors.fill: parent
            radius: 4
            color: p.confirmed ? p.tone : "transparent"
            border.width: 1.5
            border.color: p.tone
        }
    }
    Text {
        text: p.label
        color: p.status === "active" ? S.Theme.accentStrong : p.status === "available" ? S.Theme.textSecondary : p.tone
        font.pixelSize: S.Theme.fontCaption + 1
        font.weight: p.status === "active" ? Font.DemiBold : Font.Medium
    }
}
