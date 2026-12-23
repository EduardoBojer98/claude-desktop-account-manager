import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "." as S

S.Page {
    id: page
    objectName: "historyPage"
    readonly property var items: backend.historyItems
    property var selected: null
    function show(h) { selected = h; detail.open() }
    function tone(state) {
        return state === "COMPLETED" ? S.Theme.accentStrong : state === "FAILED" ? S.Theme.danger
             : state === "INCONCLUSIVE" ? S.Theme.warning : S.Theme.muted
    }
    function glyph(state) {
        return state === "COMPLETED" ? "check" : state === "FAILED" ? "x" : state === "INCONCLUSIVE" ? "question" : "minus"
    }

    ColumnLayout {
        Layout.fillWidth: true
        spacing: 0
        RowLayout {
            visible: page.items.length > 0
            Layout.fillWidth: true
            Layout.leftMargin: 10; Layout.rightMargin: 10; Layout.bottomMargin: 8
            spacing: 12
            component H: Text { color: S.Theme.muted; font.pixelSize: S.Theme.fontSmall }
            H { text: "Switch"; Layout.fillWidth: true; Layout.leftMargin: 34 }
            H { text: "Result"; Layout.preferredWidth: 120 }
            H { text: "Session sync"; Layout.preferredWidth: 150; visible: !page.narrow }
            H { text: "When"; Layout.preferredWidth: 120 }
            H { text: "Duration"; Layout.preferredWidth: 70 }
        }
        Rectangle { visible: page.items.length > 0; Layout.fillWidth: true; height: 1; color: S.Theme.border }
        Repeater {
            model: page.items
            delegate: Rectangle {
                required property var modelData
                Layout.fillWidth: true
                implicitHeight: 50
                radius: S.Theme.radius
                color: ma.containsMouse ? S.Theme.hover : "transparent"
                activeFocusOnTab: true
                Keys.onReturnPressed: page.show(modelData)
                Keys.onSpacePressed: page.show(modelData)
                Accessible.focusable: true
                Accessible.onPressAction: page.show(modelData)
                Accessible.role: Accessible.Button
                Accessible.name: modelData.from + " to " + modelData.to + ", " + modelData.result
                Rectangle { anchors.fill: parent; radius: parent.radius; color: "transparent"
                            border.width: parent.activeFocus ? 1.5 : 0; border.color: S.Theme.accent }
                MouseArea { id: ma; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                            onClicked: page.show(modelData) }
                RowLayout {
                    anchors { fill: parent; leftMargin: 10; rightMargin: 10 }
                    spacing: 12
                    Rectangle {
                        width: 22; height: 22; radius: 11
                        color: S.Theme.tint(page.tone(modelData.state), 0.15)
                        S.Icon { anchors.centerIn: parent; name: page.glyph(modelData.state); size: 13; stroke: 2
                                 color: page.tone(modelData.state) }
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 8
                        Text { text: modelData.from; color: S.Theme.textSecondary; font.pixelSize: S.Theme.fontBody; elide: Text.ElideRight
                               Layout.maximumWidth: 180 }
                        S.Icon { name: "chevron-right"; size: 13; color: S.Theme.muted }
                        Text { text: modelData.to; color: S.Theme.text; font.pixelSize: S.Theme.fontBody; font.weight: Font.DemiBold
                               elide: Text.ElideRight; Layout.fillWidth: true }
                    }
                    Text { text: modelData.result; color: page.tone(modelData.state); font.pixelSize: S.Theme.fontSmall
                           font.weight: Font.DemiBold; Layout.preferredWidth: 120 }
                    Text { text: modelData.syncText; color: S.Theme.muted; font.pixelSize: S.Theme.fontSmall
                           elide: Text.ElideRight; Layout.preferredWidth: 150; visible: !page.narrow }
                    Text { text: modelData.when; color: S.Theme.muted; font.pixelSize: S.Theme.fontSmall; Layout.preferredWidth: 120 }
                    Text { text: modelData.duration; color: S.Theme.muted; font.pixelSize: S.Theme.fontSmall; Layout.preferredWidth: 70 }
                }
            }
        }
        S.EmptyState {
            visible: page.items.length === 0
            glyph: "history"
            title: "No switches yet"
            text: "Each switch is recorded here with its result, the session sync and, if something went wrong, what to do."
        }
    }
    Item { implicitHeight: 16 }

    S.Modal {
        id: detail
        objectName: "historyDetail"
        readonly property var h: page.selected || ({})
        title: (h.from || "") + "  →  " + (h.to || "")
        subtitle: (h.when || "") + (h.duration ? "  ·  " + h.duration : "") + "  ·  " + (h.result || "")
        width: Math.min(600, (parent ? parent.width : 600) - 48)

        S.InlineMessage {
            visible: (detail.h.state || "") !== "COMPLETED"
            kind: detail.h.state === "FAILED" ? "danger" : "warning"
            title: detail.h.failedStage ? "Stopped at: " + detail.h.failedStage : (detail.h.result || "")
            text: [detail.h.message, detail.h.recovery].filter(x => x).join("\n")      // what happened, then what to do
        }
        GridLayout {
            Layout.fillWidth: true
            columns: 2; columnSpacing: 20; rowSpacing: 10
            S.KeyValue { Layout.fillWidth: true; label: "From account"; mono: true; value: detail.h.from_uuid || ""; placeholder: "None" }
            S.KeyValue { Layout.fillWidth: true; label: "To account"; mono: true; value: detail.h.to_uuid || "" }
            S.KeyValue { Layout.fillWidth: true; label: "Session sync"; value: detail.h.syncText || "" }
            S.KeyValue { Layout.fillWidth: true; label: "Backup"; mono: true; copyable: true
                         value: detail.h.sync ? (detail.h.sync.backup || "") : ""; placeholder: "No backup made" }
        }
        Text { text: "Steps"; color: S.Theme.muted; font.pixelSize: S.Theme.fontCaption; font.weight: Font.Medium }
        ScrollView {
            Layout.fillWidth: true
            Layout.preferredHeight: Math.min(steps.implicitHeight, 220)
            clip: true
            ColumnLayout {
                id: steps
                width: parent.width
                spacing: 6
                Repeater {
                    model: detail.h.steps || []
                    delegate: RowLayout {
                        required property var modelData
                        Layout.fillWidth: true
                        spacing: 10
                        Text { text: modelData.when; color: S.Theme.muted; font.pixelSize: S.Theme.fontCaption + 1
                               Layout.preferredWidth: 90; font.family: S.Theme.monoFamily }
                        Text { text: modelData.label; color: S.Theme.text; font.pixelSize: S.Theme.fontSmall; font.weight: Font.Medium
                               Layout.preferredWidth: 170 }
                        Text { text: modelData.message; color: S.Theme.textSecondary; font.pixelSize: S.Theme.fontSmall
                               Layout.fillWidth: true; wrapMode: Text.Wrap }
                    }
                }
            }
        }
        footerItems: [ Item { Layout.fillWidth: true }, S.Btn { text: "Close"; onClicked: detail.close() } ]
    }
}
