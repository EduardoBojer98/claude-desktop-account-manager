import QtQuick
import QtQuick.Controls.Basic
import "." as S

// Button. kind: "secondary" (default), "primary", "danger", "ghost". Optional leading icon.
Button {
    id: b
    property string kind: "secondary"
    property string glyph: ""
    property bool compact: false
    readonly property color fill: kind === "primary" ? S.Theme.accent : kind === "danger" ? S.Theme.danger : "transparent"
    implicitHeight: compact ? 26 : 30
    leftPadding: text.length ? (compact ? 10 : 14) : 7
    rightPadding: text.length ? (compact ? 10 : 14) : 7
    font.pixelSize: compact ? S.Theme.fontSmall : S.Theme.fontBody
    font.weight: kind === "primary" || kind === "danger" ? Font.DemiBold : Font.Medium
    hoverEnabled: true
    focusPolicy: Qt.StrongFocus
    Accessible.name: text.length ? text : glyph
    readonly property color ink: kind === "primary" || kind === "danger" ? S.Theme.accentText
                               : kind === "ghost" ? S.Theme.textSecondary : S.Theme.text

    Keys.onReturnPressed: b.click()      // the Basic style only answers Space
    Keys.onEnterPressed: b.click()

    contentItem: Item {
        implicitWidth: line.implicitWidth
        implicitHeight: line.implicitHeight
        opacity: b.enabled ? 1 : 0.45
        Row {
            id: line
            anchors.centerIn: parent
            spacing: 6
            S.Icon {
                visible: b.glyph.length > 0
                anchors.verticalCenter: parent.verticalCenter
                name: b.glyph
                size: b.compact ? 14 : 15
                color: b.ink
            }
            Text {
                visible: b.text.length > 0
                anchors.verticalCenter: parent.verticalCenter
                text: b.text; font: b.font
                color: b.ink
            }
        }
    }
    background: Rectangle {
        implicitWidth: b.text.length ? 64 : b.implicitHeight
        radius: S.Theme.radius
        color: b.kind === "secondary" || b.kind === "ghost"
               ? (b.down ? S.Theme.selected : b.hovered ? S.Theme.hover : "transparent")
               : (b.down ? Qt.darker(b.fill, 1.15) : b.hovered ? Qt.lighter(b.fill, 1.08) : b.fill)
        border.width: b.kind === "secondary" ? 1 : 0
        border.color: S.Theme.borderStrong
        opacity: b.enabled ? 1 : 0.45
        Behavior on color { ColorAnimation { duration: S.Theme.durFast } }
        Rectangle {   // keyboard focus ring
            visible: b.visualFocus
            anchors.fill: parent; anchors.margins: -2
            radius: S.Theme.radius + 2
            color: "transparent"; border.width: 1.5; border.color: S.Theme.accent
        }
    }
}
