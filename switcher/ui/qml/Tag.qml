import QtQuick
import "." as S

// A short word beside a name: Default, Recommended.
Rectangle {
    id: g
    property string text: ""
    property color tone: S.Theme.textSecondary
    implicitWidth: label.implicitWidth + 12
    implicitHeight: 18
    radius: 9
    color: S.Theme.tint(tone, 0.13)
    Text { id: label; anchors.centerIn: parent; text: g.text; color: g.tone; font.pixelSize: S.Theme.fontCaption; font.weight: Font.Medium }
}
