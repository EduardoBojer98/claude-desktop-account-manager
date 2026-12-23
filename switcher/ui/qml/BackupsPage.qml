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
    property var selected: null                 // the backup the details dialog shows
    property var ticked: []                     // ids ticked for deletion
    readonly property var chosen: items.filter(b => ticked.indexOf(b.id) >= 0)
    function tone(b) {
        return b.status === "verified" ? S.Theme.accentStrong : b.status === "checked" ? S.Theme.info
             : b.status === "incomplete" ? S.Theme.warning : S.Theme.danger
    }
    function glyph(b) { return b.usable ? "verified" : "alert" }
    function accountsText(b) {
        return (b.accounts || []).map(a => a.name + " (" + a.entries + ")").join(", ") || "No sidebar entries"
    }
    function tick(id, on) { ticked = ticked.filter(x => x !== id).concat(on ? [id] : []) }
    function show(b) { selected = b; detail.open() }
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
    function remove(list) {
        const one = list.length === 1, left = items.filter(b => b.usable && !list.some(x => x.id === b.id)).length
        const ids = list.map(b => b.id)
        ApplicationWindow.window.confirm(
            one ? "Delete this backup?" : "Delete " + list.length + " backups?",
            (one ? "The backup from " + list[0].when + " (" + list[0].kind.toLowerCase() + ") is deleted permanently."
                 : "These " + list.length + " backups (" + backend.sizeText(list.reduce((n, b) => n + b.bytes, 0))
                   + ") are deleted permanently.")
            + " Your current session list and your conversations are not affected."
            + (left === 0 ? "\n\nNo usable backup is left after this: there is nothing to restore until the next one is made."
               : list.some(b => b.recommended) ? "\n\nThis includes the recommended backup, the newest one made before a sync." : ""),
            one ? "Delete backup" : "Delete " + list.length + " backups", true,
            () => { const e = backend.deleteBackups(ids)
                    detail.close()
                    ticked = []
                    ApplicationWindow.window.toast(e || (one ? "Backup deleted" : ids.length + " backups deleted"), e ? "error" : "success") })
    }

    Text {
        Layout.fillWidth: true
        Layout.maximumWidth: 720
        wrapMode: Text.Wrap
        color: S.Theme.textSecondary
        font.pixelSize: S.Theme.fontBody
        lineHeight: 1.25
        text: "The app saves the session list here before it changes it, and checks the copy file by file. Automatic backups "
            + "older than 30 days are deleted, except the 5 newest; the ones you make are kept. Conversations are never "
            + "changed, so they are not part of a backup."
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
            Layout.leftMargin: 8; Layout.rightMargin: 10; Layout.bottomMargin: 4
            Layout.preferredHeight: 30
            spacing: 12
            component H: Text { color: S.Theme.muted; font.pixelSize: S.Theme.fontSmall; visible: page.chosen.length === 0 }
            S.Check {
                objectName: "tickAll"
                value: page.chosen.length === page.items.length
                partial: page.chosen.length > 0 && !value
                Accessible.name: "Select all backups"
                onPicked: (on) => page.ticked = on ? page.items.map(b => b.id) : []
            }
            H { text: "Tick backups to delete them"; Layout.fillWidth: true }
            H { text: "Status"; Layout.preferredWidth: 150 }
            H { text: "Files"; Layout.preferredWidth: 50; horizontalAlignment: Text.AlignRight }
            H { text: "Size"; Layout.preferredWidth: 70; horizontalAlignment: Text.AlignRight }
            Text { visible: page.chosen.length > 0; Layout.fillWidth: true; color: S.Theme.text; font.pixelSize: S.Theme.fontBody
                   font.weight: Font.DemiBold
                   text: page.chosen.length + " selected, " + backend.sizeText(page.chosen.reduce((n, b) => n + b.bytes, 0)) }
            S.Btn { visible: page.chosen.length > 0; text: "Clear"; kind: "ghost"; compact: true; onClicked: page.ticked = [] }
            S.Btn { objectName: "deleteTicked"; visible: page.chosen.length > 0; text: "Delete…"; glyph: "trash"; compact: true
                    enabled: !backend.busy
                    onClicked: page.remove(page.chosen) }
        }
        Rectangle { visible: page.items.length > 0; Layout.fillWidth: true; height: 1; color: S.Theme.border }
        Repeater {
            model: page.items
            delegate: Rectangle {
                id: line
                required property var modelData
                readonly property bool on: page.ticked.indexOf(modelData.id) >= 0
                Layout.fillWidth: true
                implicitHeight: 56
                radius: S.Theme.radius
                color: on ? S.Theme.selected : ma.containsMouse ? S.Theme.hover : "transparent"
                activeFocusOnTab: true
                Keys.onReturnPressed: page.show(modelData)
                Keys.onSpacePressed: page.show(modelData)
                Keys.onDeletePressed: page.remove([modelData])
                Accessible.role: Accessible.Button
                Accessible.name: "Backup " + modelData.when + ", " + modelData.kind + ", " + modelData.statusLabel
                Accessible.focusable: true
                Accessible.onPressAction: page.show(modelData)
                Rectangle { anchors.fill: parent; radius: parent.radius; color: "transparent"
                            border.width: parent.activeFocus ? 1.5 : 0; border.color: S.Theme.accent }
                MouseArea { id: ma; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                            onClicked: page.show(line.modelData) }
                RowLayout {
                    anchors { fill: parent; leftMargin: 8; rightMargin: 10 }
                    spacing: 12
                    S.Check { value: line.on; Accessible.name: "Select backup " + line.modelData.when
                              onPicked: (on) => page.tick(line.modelData.id, on) }
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 2
                        RowLayout {
                            spacing: 8
                            Text { text: line.modelData.when; color: S.Theme.text; font.pixelSize: S.Theme.fontBody
                                   font.weight: Font.DemiBold }
                            S.Tag {
                                visible: line.modelData.recommended
                                text: "Recommended"; tone: S.Theme.accentStrong
                                HoverHandler { id: over }
                                S.ToolTipText { visible: over.hovered
                                                text: "The newest verified backup made before a sync: the session list as it was before the app last changed it." }
                            }
                        }
                        Text { text: line.modelData.kind + (line.modelData.switch ? ": " + line.modelData.switch : "")
                               color: S.Theme.muted; font.pixelSize: S.Theme.fontSmall; elide: Text.ElideRight
                               Layout.fillWidth: true }
                    }
                    RowLayout {
                        Layout.fillWidth: false
                        Layout.preferredWidth: 150
                        spacing: 6
                        S.Icon { name: page.glyph(line.modelData); size: 15; color: page.tone(line.modelData) }
                        Text { text: line.modelData.statusLabel; color: page.tone(line.modelData); font.pixelSize: S.Theme.fontSmall
                               font.weight: Font.Medium; Layout.fillWidth: true; elide: Text.ElideRight }
                    }
                    Text { text: line.modelData.files; color: S.Theme.muted; font.pixelSize: S.Theme.fontSmall; Layout.preferredWidth: 50
                           horizontalAlignment: Text.AlignRight }
                    Text { text: line.modelData.size; color: S.Theme.muted; font.pixelSize: S.Theme.fontSmall; Layout.preferredWidth: 70
                           horizontalAlignment: Text.AlignRight }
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
    Item { implicitHeight: 16 }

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
            columns: 2; columnSpacing: 24; rowSpacing: 10
            S.KeyValue { Layout.fillWidth: true; label: "Made by"; value: detail.b.switch || detail.b.note || detail.b.kind || "" }
            S.KeyValue { Layout.fillWidth: true; label: "Size"; value: (detail.b.size || "") + ", " + (detail.b.files || 0) + " files" }
            S.KeyValue { Layout.fillWidth: true; Layout.columnSpan: 2; label: "Sidebar entries per account"
                         value: page.accountsText(detail.b) }
            S.KeyValue { Layout.fillWidth: true; Layout.columnSpan: 2; label: "Location"; mono: true; copyable: true
                         value: detail.b.path || "" }
        }
        footerItems: [
            S.Btn { text: "Delete…"; glyph: "trash"; kind: "ghost"; enabled: !backend.busy; onClicked: page.remove([detail.b]) },
            Item { Layout.fillWidth: true },
            S.Btn { text: "Close"; onClicked: detail.close() },
            S.Btn { text: "Restore…"; kind: "primary"; enabled: !!detail.b.usable && !backend.busy
                    onClicked: page.restore(detail.b) }
        ]
    }
}
