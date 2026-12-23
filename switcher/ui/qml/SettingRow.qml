import QtQuick
import QtQuick.Layouts
import "." as S

// Label and help on the left, the control on the right, a hairline below.
Item {
    id: r
    property string title: ""
    property string description: ""
    property bool last: false
    default property alias control: slot.data
    Layout.fillWidth: true
    implicitHeight: Math.max(text.implicitHeight, slot.childrenRect.height) + 22
    opacity: enabled ? 1 : 0.5
    Component.onCompleted: {        // screen readers: the control is called what the row is called
        for (const c of slot.children) if (c.label !== undefined) c.label = Qt.binding(() => r.title)
    }

    RowLayout {
        anchors.fill: parent
        anchors.topMargin: 11; anchors.bottomMargin: 11
        spacing: 24
        ColumnLayout {
            id: text
            Layout.fillWidth: true
            Layout.alignment: Qt.AlignVCenter
            spacing: 2
            Text { text: r.title; color: S.Theme.text; font.pixelSize: S.Theme.fontBody; font.weight: Font.Medium
                   Layout.fillWidth: true; wrapMode: Text.Wrap }
            Text { visible: r.description.length > 0; text: r.description; color: S.Theme.muted
                   font.pixelSize: S.Theme.fontSmall; Layout.fillWidth: true; wrapMode: Text.Wrap; lineHeight: 1.15 }
        }
        Item {
            id: slot
            Layout.alignment: Qt.AlignVCenter | Qt.AlignRight
            implicitWidth: childrenRect.width
            implicitHeight: childrenRect.height
        }
    }
    Rectangle { visible: !r.last; anchors.bottom: parent.bottom; width: parent.width; height: 1; color: S.Theme.border }
}
