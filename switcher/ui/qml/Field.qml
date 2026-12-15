import QtQuick
import QtQuick.Controls.Basic
import "." as S

TextField {
    id: f
    property bool mono: false
    property bool invalid: false
    implicitHeight: S.Theme.fieldHeight
    color: S.Theme.text
    placeholderTextColor: S.Theme.placeholder
    selectionColor: S.Theme.accent
    selectedTextColor: S.Theme.accentText
    font.pixelSize: S.Theme.fontBody
    font.family: mono ? S.Theme.monoFamily : S.Theme.fontFamily
    leftPadding: 10; rightPadding: 10
    background: Rectangle {
        implicitWidth: 200
        radius: S.Theme.radius
        color: S.Theme.field
        border.width: 1
        border.color: f.invalid ? S.Theme.danger : f.activeFocus ? S.Theme.borderFocus : S.Theme.border
        opacity: f.enabled ? 1 : 0.5
        Behavior on border.color { ColorAnimation { duration: S.Theme.durFast } }
    }
}
