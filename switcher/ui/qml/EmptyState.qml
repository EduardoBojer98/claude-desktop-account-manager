import QtQuick
import QtQuick.Layouts
import "." as S

ColumnLayout {
    property string glyph: "info"
    property string title: ""
    property string text: ""
    default property alias actions: tail.data
    Layout.fillWidth: true
    spacing: 8
    Item { implicitHeight: 12 }
    Rectangle {
        Layout.alignment: Qt.AlignHCenter
        width: 40; height: 40; radius: 8
        color: S.Theme.surface; border.width: 1; border.color: S.Theme.border
        S.Icon { anchors.centerIn: parent; name: parent.parent.glyph; size: 18; color: S.Theme.muted }
    }
    Text { Layout.alignment: Qt.AlignHCenter; text: parent.title; color: S.Theme.text
           font.pixelSize: S.Theme.fontBody + 1; font.weight: Font.DemiBold }
    Text { Layout.alignment: Qt.AlignHCenter; Layout.maximumWidth: 420; horizontalAlignment: Text.AlignHCenter
           text: parent.text; color: S.Theme.muted; font.pixelSize: S.Theme.fontSmall; wrapMode: Text.Wrap }
    Row { id: tail; Layout.alignment: Qt.AlignHCenter; Layout.topMargin: 4; spacing: 8 }
    Item { implicitHeight: 12 }
}
