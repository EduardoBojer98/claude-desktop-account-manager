import QtQuick
import QtQuick.Layouts
import "." as S

// One fact: a small label above its value. Optional copy button for identifiers.
ColumnLayout {
    id: kv
    property string label: ""
    property string value: ""
    property string placeholder: "—"
    property bool mono: false
    property bool copyable: false
    property color valueColor: S.Theme.text
    spacing: 0
    Layout.alignment: Qt.AlignTop
    Text { text: kv.label; color: S.Theme.muted; font.pixelSize: S.Theme.fontSmall }
    RowLayout {
        spacing: 4
        Layout.fillWidth: true
        Layout.preferredHeight: 26      // the copy button's height, so rows line up with and without one
        Text {
            Layout.fillWidth: true
            text: kv.value.length ? kv.value : kv.placeholder
            color: kv.value.length ? kv.valueColor : S.Theme.muted
            font.pixelSize: kv.mono ? S.Theme.fontSmall : S.Theme.fontBody
            font.family: kv.mono ? S.Theme.monoFamily : S.Theme.fontFamily
            elide: Text.ElideMiddle
        }
        S.Btn { visible: kv.copyable && kv.value.length > 0; kind: "ghost"; glyph: "copy"; compact: true
                Accessible.name: "Copy " + kv.label
                ToolTipText { text: "Copy" }
                onClicked: backend.copy(kv.value) }
    }
}
