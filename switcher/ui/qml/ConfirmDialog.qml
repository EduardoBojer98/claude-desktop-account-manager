import QtQuick
import QtQuick.Layouts
import "." as S

S.Modal {
    id: c
    property string text: ""
    property string confirmText: "Confirm"
    property bool danger: false
    property var onConfirm: null
    function ask(title, text, confirmText, danger, fn) {
        c.title = title; c.text = text; c.confirmText = confirmText; c.danger = danger; c.onConfirm = fn; c.open()
        ;(danger ? cancel : ok).forceActiveFocus(Qt.TabFocusReason)      // Enter never deletes by accident
    }
    width: Math.min(440, (parent ? parent.width : 440) - 48)
    Text { text: c.text; color: S.Theme.textSecondary; font.pixelSize: S.Theme.fontBody; wrapMode: Text.Wrap
           Layout.fillWidth: true; lineHeight: 1.2 }
    footerItems: [
        Item { Layout.fillWidth: true },
        S.Btn { id: cancel; text: "Cancel"; onClicked: c.close() },
        S.Btn { id: ok; text: c.confirmText; kind: c.danger ? "danger" : "primary"
                onClicked: { c.close(); if (c.onConfirm) c.onConfirm() } }
    ]
}
