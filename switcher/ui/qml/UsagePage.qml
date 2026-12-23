import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "." as S

// What Claude Desktop recorded, with its time. Nothing here is estimated.
S.Page {
    id: page
    readonly property var rows: backend.usage
    readonly property int colW: narrow ? 110 : 170
    readonly property int timeW: 110

    ColumnLayout {
        Layout.fillWidth: true
        spacing: 0
        RowLayout {
            visible: page.rows.length > 0
            Layout.fillWidth: true
            Layout.leftMargin: 12; Layout.rightMargin: 12; Layout.bottomMargin: 8
            spacing: 24
            component H: Text { color: S.Theme.muted; font.pixelSize: S.Theme.fontSmall }
            H { text: "Account"; Layout.fillWidth: true }
            H { text: "5-hour limit"; Layout.preferredWidth: page.colW }
            H { text: "7-day limit"; Layout.preferredWidth: page.colW }
            H { text: "Updated"; Layout.preferredWidth: page.timeW }
        }
        Rectangle { visible: page.rows.length > 0; Layout.fillWidth: true; height: 1; color: S.Theme.border }
        Repeater {
            model: page.rows
            delegate: Item {
                required property var modelData
                Layout.fillWidth: true
                Layout.preferredHeight: 64
                Accessible.role: Accessible.Row
                Accessible.name: modelData.name + ": 5-hour limit " + modelData.fiveHour.label + ", 7-day limit "
                                 + modelData.sevenDay.label + ", updated " + modelData.updated
                // one cell per limit; without a value there is no bar: an empty one would read as 0%
                component Limit: ColumnLayout {
                    id: cell
                    required property var limit
                    Layout.fillWidth: false          // nested layouts fill by default; keep the column fixed
                    Layout.preferredWidth: page.colW
                    Layout.alignment: Qt.AlignVCenter
                    spacing: 6
                    Rectangle {
                        visible: cell.limit.percent >= 0
                        Layout.fillWidth: true; height: 4; radius: 2; color: S.Theme.border
                        Rectangle {
                            height: parent.height; radius: 2
                            width: parent.width * Math.max(0, Math.min(100, cell.limit.percent)) / 100
                            color: cell.limit.percent >= 90 ? S.Theme.danger : cell.limit.percent >= 75 ? S.Theme.warning : S.Theme.accent
                        }
                    }
                    Text { text: cell.limit.label; color: cell.limit.percent < 0 ? S.Theme.muted : S.Theme.text
                           font.pixelSize: S.Theme.fontSmall }
                }
                RowLayout {
                    anchors { fill: parent; leftMargin: 12; rightMargin: 12 }
                    spacing: 24
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 12
                        S.Avatar { size: 30; tone: modelData.color; icon: modelData.icon; initials: modelData.initials
                                   ring: modelData.active }
                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 2
                            Text { text: modelData.name; color: S.Theme.text; font.pixelSize: S.Theme.fontBody
                                   font.weight: Font.DemiBold; elide: Text.ElideRight; Layout.fillWidth: true }
                            Text { text: modelData.active ? "Active in Claude Desktop" : "Not active"
                                   color: modelData.active ? S.Theme.accentStrong : S.Theme.muted
                                   font.pixelSize: S.Theme.fontSmall; Layout.fillWidth: true; elide: Text.ElideRight }
                        }
                    }
                    Limit { limit: modelData.fiveHour }
                    Limit { limit: modelData.sevenDay }
                    Text { Layout.preferredWidth: page.timeW; text: modelData.updated; color: S.Theme.muted
                           font.pixelSize: S.Theme.fontSmall }
                }
                Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: S.Theme.border }
            }
        }
        S.EmptyState {
            visible: page.rows.length === 0
            glyph: "usage"
            title: "No accounts to show"
            text: "Usage is listed per account once you have added accounts."
            S.Btn { text: "Add account"; kind: "primary"; glyph: "plus"; onClicked: ApplicationWindow.window.addAccount() }
        }
    }
    Text {
        visible: page.rows.length > 0
        Layout.fillWidth: true
        Layout.maximumWidth: 720
        wrapMode: Text.Wrap; lineHeight: 1.25
        color: S.Theme.muted; font.pixelSize: S.Theme.fontSmall
        text: "Claude Desktop records usage only for the account in use, about every 15 minutes. The other accounts show "
              + "their last value: use on another device since then is not included. Reset times are not recorded."
    }
    Item { implicitHeight: 16 }
}
