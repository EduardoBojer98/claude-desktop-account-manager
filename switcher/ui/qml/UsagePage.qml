import QtQuick
import QtQuick.Layouts
import "." as S

// Real numbers or "Unavailable". Nothing here is estimated.
S.Page {
    id: page
    readonly property var rows: backend.usage
    readonly property int colW: 170
    readonly property int timeW: 110

    S.InlineMessage {
        kind: "info"
        title: "Usage monitoring is not set up yet"
        text: "Claude Desktop does not report plan usage. Five-hour and seven-day limits can be read from Claude Code "
              + "sessions on Pro and Max plans; that comes in a later version. Until then every account shows "
              + "\"Unavailable\": no value is guessed or simulated."
    }

    ColumnLayout {
        Layout.fillWidth: true
        spacing: 0
        RowLayout {
            visible: page.rows.length > 0
            Layout.fillWidth: true
            Layout.leftMargin: 12; Layout.rightMargin: 12; Layout.bottomMargin: 8
            spacing: 24
            component H: Text { color: S.Theme.muted; font.pixelSize: S.Theme.fontCaption; font.weight: Font.Medium }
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
                Accessible.name: modelData.name + ": usage unavailable"
                // one cell per limit: an empty track, so the column reads as "no value" rather than broken
                component Limit: ColumnLayout {
                    Layout.fillWidth: false          // nested layouts fill by default; keep the column fixed
                    Layout.preferredWidth: page.colW
                    Layout.alignment: Qt.AlignVCenter
                    spacing: 6
                    Rectangle { Layout.fillWidth: true; height: 4; radius: 2; color: S.Theme.border }
                    Text { text: "Unavailable"; color: S.Theme.muted; font.pixelSize: S.Theme.fontSmall }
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
                                   color: modelData.active ? S.Theme.accent : S.Theme.muted
                                   font.pixelSize: S.Theme.fontCaption; Layout.fillWidth: true; elide: Text.ElideRight }
                        }
                    }
                    Limit {}
                    Limit {}
                    Text { Layout.preferredWidth: page.timeW; text: "Never"; color: S.Theme.muted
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
        }
    }
    Item { implicitHeight: 16 }
}
