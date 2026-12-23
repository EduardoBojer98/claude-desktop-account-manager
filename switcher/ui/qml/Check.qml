import QtQuick
import QtQuick.Controls.Basic
import "." as S

// A checkbox bound to `value`; a click emits picked(). `partial`: some, not all.
CheckBox {
    id: c
    property bool value: false
    property bool partial: false
    signal picked(bool on)
    padding: 0
    implicitWidth: 26
    implicitHeight: 26
    checked: value
    onToggled: { const on = checked; c.picked(on); checked = Qt.binding(() => c.value) }
    Keys.onReturnPressed: c.click()
    indicator: Rectangle {
        anchors.centerIn: parent
        width: 18; height: 18; radius: S.Theme.radiusSmall
        color: c.checked || c.partial ? S.Theme.accent : S.Theme.field
        border.width: c.checked || c.partial ? 0 : 1
        border.color: c.hovered ? S.Theme.text : S.Theme.muted
        S.Icon { anchors.centerIn: parent; visible: c.checked || c.partial; name: c.checked ? "check" : "minus"; size: 14; stroke: 2.2
                 color: S.Theme.accentText }
        Rectangle { anchors.fill: parent; anchors.margins: -3; radius: S.Theme.radiusSmall + 3; color: "transparent"
                    visible: c.visualFocus; border.width: 1.5; border.color: S.Theme.accent }
    }
    contentItem: Item {}
}
