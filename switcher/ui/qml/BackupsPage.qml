import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "." as S

// Verified copies of Claude Desktop's session list: see, inspect, restore, delete. Every action is confirmed.
S.Page {
    id: page
    objectName: "backupsPage"
    readonly property var items: backend.backups
    readonly property var ov: backend.overview
    property var selected: null
    function tone(b) {
        return b.status === "verified" ? S.Theme.accent : b.status === "checked" ? S.Theme.info
             : b.status === "incomplete" ? S.Theme.warning : S.Theme.danger
    }
    function glyph(b) { return b.usable ? "verified" : "alert" }
    function accountsText(b) {
        return (b.accounts || []).map(a => a.name + " (" + a.entries + ")").join(", ") || "No sidebar entries"
    }
    function restore(b) {
        ApplicationWindow.window.confirm(
            "Restore the session list from " + b.when + "?",
            "Claude Desktop's sidebar goes back to exactly how it was then. Sessions added to the sidebar since "
            + "then disappear from the list only: their conversations stay in ~/.claude and can still be resumed. "
            + "Sign-in and settings are not affected.\n\nBefore anything changes, the current list is saved as a "
            + "new verified backup; if that fails, nothing happens. Claude Desktop must be completely closed.",
            "Restore", false,
            () => { const e = backend.restoreBackup(b.id)
                    detail.close()
                    ApplicationWindow.window.toast(e || "Restored. The previous list was saved as a backup first.",
                                                   e ? "error" : "success") })
    }
    function remove(b) {
        ApplicationWindow.window.confirm(
            "Delete this backup?",
            "The backup from " + b.when + " (" + b.kind.toLowerCase() + ") is deleted permanently. Your current "
            + "session list, conversations and other backups are not affected." + (b.recommended
            ? "\n\nThis is the recommended backup: the newest one made before a sync." : ""),
            "Delete backup", true,
            () => { const e = backend.deleteBackup(b.id)
                    detail.close()
                    ApplicationWindow.window.toast(e || "Backup deleted", e ? "error" : "success") })
    }

    Text {
        Layout.fillWidth: true
        wrapMode: Text.Wrap
        color: S.Theme.textSecondary
        font.pixelSize: S.Theme.fontBody
        lineHeight: 1.2
        text: "Before the app adds sessions to Claude Desktop's sidebar, it saves the whole session list here and checks "
            + "the copy file by file. Conversations in ~/.claude are never changed, so they are not part of a backup. "
            + "Backups are kept until you delete them."
    }

    S.InlineMessage {
        visible: !!page.ov.interruptedRestore
        Layout.fillWidth: true
        kind: "warning"
        title: "A restore did not finish"
        text: page.ov.interruptedRestore || ""
        S.Btn { text: "Finish recovery"; compact: true
                onClicked: ApplicationWindow.window.confirm("Finish the recovery?",
                    "If the restored session list is fully in place, it is kept and only the leftover temporary folder "
                    + "is removed. Otherwise your previous session list (the one from before the restore) is put back. "
                    + "Backups are not changed. Claude Desktop must be completely closed.",
                    "Finish recovery", false, () => ApplicationWindow.window.toast(backend.finishRecovery(), "info")) }
    }

    ColumnLayout {
        Layout.fillWidth: true
        spacing: 0
        RowLayout {
            visible: page.items.length > 0
            Layout.fillWidth: true
            Layout.leftMargin: 10; Layout.rightMargin: 10; Layout.bottomMargin: 8
            spacing: 12
            component H: Text { color: S.Theme.muted; font.pixelSize: S.Theme.fontCaption; font.weight: Font.Medium }
            H { text: "Backup"; Layout.fillWidth: true; Layout.leftMargin: 34 }
            H { text: "Status"; Layout.preferredWidth: 150 }
            H { text: "Files"; Layout.preferredWidth: 60 }
            H { text: "Size"; Layout.preferredWidth: 70 }
        }
        Rectangle { visible: page.items.length > 0; Layout.fillWidth: true; height: 1; color: S.Theme.border }
        Repeater {
            model: page.items
            delegate: Rectangle {
                required property var modelData
                Layout.fillWidth: true
                implicitHeight: 56
                radius: S.Theme.radius
                color: ma.containsMouse ? S.Theme.hover : "transparent"
                activeFocusOnTab: true
                Keys.onReturnPressed: { page.selected = modelData; detail.open() }
                Accessible.role: Accessible.Button
                Accessible.name: "Backup " + modelData.when + ", " + modelData.statusLabel
                Rectangle { anchors.fill: parent; radius: parent.radius; color: "transparent"
                            border.width: parent.activeFocus ? 1.5 : 0; border.color: S.Theme.accent }
                MouseArea { id: ma; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                            onClicked: { page.selected = modelData; detail.open() } }
                RowLayout {
                    anchors { fill: parent; leftMargin: 10; rightMargin: 10 }
                    spacing: 12
                    Rectangle {
                        width: 22; height: 22; radius: 11
                        color: S.Theme.tint(page.tone(modelData), 0.15)
                        S.Icon { anchors.centerIn: parent; name: page.glyph(modelData); size: 13; stroke: 2
                                 color: page.tone(modelData) }
                    }
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 2
                        RowLayout {
                            spacing: 8
                            Text { text: modelData.when; color: S.Theme.text; font.pixelSize: S.Theme.fontBody
                                   font.weight: Font.DemiBold }
                            Rectangle {
                                visible: modelData.recommended
                                implicitWidth: rl.implicitWidth + 12; implicitHeight: 18; radius: 9
                                color: S.Theme.tint(S.Theme.accent, 0.16)
                                Text { id: rl; anchors.centerIn: parent; text: "Recommended"; color: S.Theme.accentStrong
                                       font.pixelSize: S.Theme.fontCaption; font.weight: Font.Medium }
                                S.ToolTipText { text: "The newest verified backup made before a sync: the session list as it was before the app last changed it." }
                            }
                        }
                        Text { text: modelData.kind + (modelData.switch ? "  ·  " + modelData.switch : "")
                               color: S.Theme.muted; font.pixelSize: S.Theme.fontSmall; elide: Text.ElideRight
                               Layout.fillWidth: true }
                    }
                    Text { text: modelData.statusLabel; color: page.tone(modelData); font.pixelSize: S.Theme.fontSmall
                           font.weight: Font.DemiBold; Layout.preferredWidth: 150; elide: Text.ElideRight }
                    Text { text: modelData.files; color: S.Theme.muted; font.pixelSize: S.Theme.fontSmall; Layout.preferredWidth: 60 }
                    Text { text: modelData.size; color: S.Theme.muted; font.pixelSize: S.Theme.fontSmall; Layout.preferredWidth: 70 }
                }
            }
        }
        S.EmptyState {
            visible: page.items.length === 0
            glyph: "backup"
            title: "No backups yet"
            text: "A backup is made automatically before the first session sync. You can also make one now."
            S.Btn { text: "Back up now"; glyph: "backup"
                    onClicked: { const e = backend.backupNow(); ApplicationWindow.window.toast(e || "Backup made and verified", e ? "error" : "success") } }
        }
    }

    S.Modal {
        id: detail
        objectName: "backupDetail"
        readonly property var b: page.selected || ({})
        title: "Backup from " + (b.when || "")
        subtitle: b.kind || ""
        width: Math.min(560, (parent ? parent.width : 560) - 48)
        S.InlineMessage {
            Layout.fillWidth: true
            kind: detail.b.usable ? (detail.b.status === "checked" ? "info" : "success") : "danger"
            title: detail.b.statusLabel || ""
            text: detail.b.usable
                  ? (detail.b.problem || "Every file in the archive matches the checksum recorded when it was made.")
                  : (detail.b.problem || "") + " This backup can't be restored."
        }
        GridLayout {
            Layout.fillWidth: true
            columns: 2; columnSpacing: 24; rowSpacing: 14
            S.KeyValue { Layout.fillWidth: true; label: "MADE BY"; value: detail.b.switch || detail.b.note || detail.b.kind || "" }
            S.KeyValue { Layout.fillWidth: true; label: "SIZE"; value: (detail.b.size || "") + ", " + (detail.b.files || 0) + " files" }
            S.KeyValue { Layout.fillWidth: true; Layout.columnSpan: 2; label: "SIDEBAR ENTRIES PER ACCOUNT"
                         value: page.accountsText(detail.b) }
            S.KeyValue { Layout.fillWidth: true; Layout.columnSpan: 2; label: "LOCATION"; mono: true; copyable: true
                         value: detail.b.path || "" }
        }
        footerItems: [
            S.Btn { text: "Delete…"; glyph: "trash"; kind: "ghost"; onClicked: page.remove(detail.b) },
            Item { Layout.fillWidth: true },
            S.Btn { text: "Close"; onClicked: detail.close() },
            S.Btn { text: "Restore…"; kind: "primary"; enabled: !!detail.b.usable && !backend.busy
                    onClicked: page.restore(detail.b) }
        ]
    }
}
