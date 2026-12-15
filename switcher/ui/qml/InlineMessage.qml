import QtQuick
import QtQuick.Layouts
import "." as S

// A message strip inside a page: kind info | warning | danger | success. Optional actions on the right.
Rectangle {
    id: m
    property string kind: "info"
    property string title: ""
    property string text: ""
    default property alias actions: tail.data
    readonly property color tone: kind === "warning" ? S.Theme.warning : kind === "danger" ? S.Theme.danger
                                : kind === "success" ? S.Theme.accent : S.Theme.info
    Layout.fillWidth: true
    implicitHeight: row.implicitHeight + 20
    radius: S.Theme.radius
    color: S.Theme.tint(tone, S.Theme.dark ? 0.09 : 0.08)
    border.width: 1
    border.color: S.Theme.tint(tone, 0.35)
    RowLayout {
        id: row
        anchors { fill: parent; leftMargin: 12; rightMargin: 10; topMargin: 10; bottomMargin: 10 }
        spacing: 10
        S.Icon {
            Layout.alignment: Qt.AlignTop
            Layout.topMargin: 1
            name: m.kind === "success" ? "check" : m.kind === "info" ? "info" : "alert"
            color: m.tone
            size: 16
        }
        ColumnLayout {
            Layout.fillWidth: true
            spacing: 2
            Text { visible: m.title.length > 0; text: m.title; color: S.Theme.text; font.pixelSize: S.Theme.fontBody
                   font.weight: Font.DemiBold; Layout.fillWidth: true; wrapMode: Text.Wrap }
            Text { visible: m.text.length > 0; text: m.text; color: S.Theme.textSecondary; font.pixelSize: S.Theme.fontSmall
                   Layout.fillWidth: true; wrapMode: Text.Wrap; lineHeight: 1.15 }
        }
        Row { id: tail; spacing: 8; Layout.alignment: Qt.AlignVCenter }
    }
}
