import QtQuick
import QtQuick.Layouts
import "." as S

// Account state, always as a word plus a mark, never colour alone. Hollow = no sign-in known.
RowLayout {
    id: p
    property string status: "available"     // active | available | unverified | pending | unregistered
    property string label: ""
    property bool confirmed: false        // signed in, or a saved login
    spacing: 6
    Layout.fillWidth: false               // nested layouts fill by default; that moves the dots out of line
    readonly property color tone: S.Theme.stateColor(status)

    Item {
        implicitWidth: 8; implicitHeight: 8
        Rectangle {   // filled = signed in or saved login, hollow = not known
            anchors.fill: parent
            radius: 4
            color: p.confirmed ? p.tone : "transparent"
            border.width: 1.5
            border.color: p.tone
        }
    }
    Text {
        Layout.fillWidth: true
        elide: Text.ElideRight
        text: p.label
        color: p.status === "active" ? S.Theme.accentStrong : p.status === "available" ? S.Theme.textSecondary : p.tone
        font.pixelSize: S.Theme.fontCaption + 1
        font.weight: p.status === "active" ? Font.DemiBold : Font.Medium
    }
}
