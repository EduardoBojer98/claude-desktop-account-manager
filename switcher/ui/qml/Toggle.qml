import QtQuick
import QtQuick.Controls.Basic
import "." as S

// A switch bound to `value`. The user's click emits toggledTo(); the binding is restored afterwards so the
// control always shows what was actually saved.
Switch {
    id: t
    property bool value: false
    property string label: ""
    Accessible.name: label
    Keys.onReturnPressed: t.click()
    signal toggledTo(bool on)
    checked: value
    padding: 0
    implicitWidth: 34
    implicitHeight: 20
    focusPolicy: Qt.StrongFocus
    onToggled: { const on = checked; t.toggledTo(on); checked = Qt.binding(() => t.value) }
    indicator: Rectangle {
        x: 0; y: 0
        implicitWidth: 34; implicitHeight: 20
        radius: 10
        color: t.checked ? S.Theme.accent : S.Theme.dark ? "#6B6F76" : "#8A8D92"     // off: still 3:1 on the page
        Rectangle { anchors.fill: parent; anchors.margins: -3; radius: 13; color: "transparent"
                    visible: t.visualFocus; border.width: 1.5; border.color: S.Theme.accent }
        Behavior on color { ColorAnimation { duration: S.Theme.durFast } }
        Rectangle {
            width: 14; height: 14; radius: 7
            y: 3
            x: t.checked ? parent.width - width - 3 : 3
            color: t.checked ? S.Theme.accentText : (S.Theme.dark ? "#D9DADC" : "#FFFFFF")
            Behavior on x { NumberAnimation { duration: S.Theme.durFast; easing.type: Easing.OutCubic } }
        }
    }
    contentItem: Item {}
}
