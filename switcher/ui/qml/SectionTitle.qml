import QtQuick
import QtQuick.Layouts
import "." as S

RowLayout {
    property string text: ""
    property string hint: ""
    default property alias trailing: tail.data
    Layout.fillWidth: true
    spacing: 10
    Text { text: parent.text; color: S.Theme.text; font.pixelSize: S.Theme.fontTitle - 1; font.weight: Font.DemiBold }
    Text { text: parent.hint; color: S.Theme.muted; font.pixelSize: S.Theme.fontSmall; Layout.fillWidth: true; elide: Text.ElideRight }
    Row { id: tail; spacing: 8 }
}
