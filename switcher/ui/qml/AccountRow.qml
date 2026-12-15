import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "." as S

// One account in a compact list: appearance, name, state, and the one action that fits.
Rectangle {
    id: r
    property var row: ({})
    property bool showSwitch: true
    objectName: "accountRow:" + (row.key || "")
    Layout.fillWidth: true
    implicitHeight: S.Theme.rowHeight
    radius: S.Theme.radius
    color: ma.containsMouse ? S.Theme.hover : "transparent"
    Behavior on color { ColorAnimation { duration: S.Theme.durFast } }
    MouseArea { id: ma; anchors.fill: parent; hoverEnabled: true; acceptedButtons: Qt.NoButton }

    RowLayout {
        anchors { fill: parent; leftMargin: 10; rightMargin: 10 }
        spacing: 12
        S.Avatar { size: 30; tone: r.row.color || S.Theme.muted; icon: r.row.icon || ""; initials: r.row.initials || "?"; ring: !!r.row.active }
        ColumnLayout {
            Layout.fillWidth: true
            spacing: 1
            RowLayout {
                spacing: 6
                Text { text: r.row.id ? r.row.name : "Unnamed account"; color: r.row.id ? S.Theme.text : S.Theme.textSecondary
                       font.pixelSize: S.Theme.fontBody; font.weight: Font.DemiBold; elide: Text.ElideRight; Layout.maximumWidth: 260 }
                S.Icon { visible: !!r.row.isDefault; name: "star"; size: 12; color: S.Theme.warning
                         Accessible.name: "Default account" }
            }
            Text {
                Layout.fillWidth: true
                elide: Text.ElideRight
                color: S.Theme.muted
                font.pixelSize: S.Theme.fontSmall
                text: [r.row.email || "", r.row.id ? (r.row.description || "") : "UUID " + (r.row.shortUuid || "")].filter(x => x.length).join("  ·  ")
            }
        }
        Text { visible: (r.row.sessions || 0) > 0; text: r.row.sessions + (r.row.sessions === 1 ? " session" : " sessions")
               color: S.Theme.muted; font.pixelSize: S.Theme.fontSmall; Layout.preferredWidth: 80; horizontalAlignment: Text.AlignRight }
        S.StatusPill { status: r.row.state || "pending"; label: r.row.stateLabel || ""; confirmed: !!r.row.confirmed
                       Layout.preferredWidth: 140 }
        Item {
            Layout.preferredWidth: 96
            implicitHeight: 30
            S.Btn {
                anchors.right: parent.right
                visible: r.showSwitch && !!r.row.id && !r.row.active && r.row.state !== "pending"
                text: "Switch"; compact: true
                enabled: !backend.busy
                onClicked: { const e = backend.switchTo(r.row.key); if (e) ApplicationWindow.window.toast(e, "error") }
                Accessible.name: "Switch to " + r.row.name
            }
            S.Btn {
                anchors.right: parent.right
                visible: !r.row.id
                text: "Name…"; compact: true
                onClicked: ApplicationWindow.window.nameDetected(r.row)
            }
        }
    }
}
