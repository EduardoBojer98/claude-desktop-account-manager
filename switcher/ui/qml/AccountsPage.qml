import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import QtQml.Models
import "." as S

S.Page {
    id: page
    objectName: "accountsPage"
    readonly property var ov: backend.overview
    readonly property var list: backend.accounts
    property string expanded: ""
    function err(e, ok) { ApplicationWindow.window.toast(e || ok, e ? "error" : "success") }

    S.InlineMessage {
        visible: !!page.ov.linkOffer && page.list.some(a => a.state === "pending")
        kind: "info"
        title: "Claude Desktop reports a new account (" + (page.ov.linkOffer ? page.ov.linkOffer.shortUuid : "") + ")"
        text: "Use Link on the profile it belongs to. Only the account Claude Desktop reports now can be linked."
    }

    ColumnLayout {
        Layout.fillWidth: true
        spacing: 6
        S.SectionTitle { text: "Your accounts"; hint: page.list.length > 1 ? "Drag the handle to reorder. The order is used in the tray menu too." : "" }

        // column headings
        RowLayout {
            visible: page.list.length > 0
            Layout.fillWidth: true
            Layout.leftMargin: 40; Layout.rightMargin: 10
            spacing: 12
            component H: Text { color: S.Theme.muted; font.pixelSize: S.Theme.fontCaption; font.weight: Font.Medium }
            H { text: "Account"; Layout.fillWidth: true; Layout.leftMargin: 44 }
            H { text: "Status"; Layout.preferredWidth: 150 }
            H { text: "Last active"; Layout.preferredWidth: 110 }
            Item { Layout.preferredWidth: 104 }
        }
        Rectangle { visible: page.list.length > 0; Layout.fillWidth: true; height: 1; color: S.Theme.border }

        ListView {
            id: lv
            Layout.fillWidth: true
            implicitHeight: contentHeight
            interactive: false
            spacing: 0
            model: DelegateModel {
                id: visual
                model: page.list
                delegate: DropArea {
                    id: slot
                    required property var modelData
                    required property int index
                    readonly property int visualIndex: DelegateModel.itemsIndex
                    width: lv.width
                    height: card.height
                    keys: ["account"]
                    onEntered: (drag) => visual.items.move(drag.source.visualIndex, slot.visualIndex)

                    Rectangle {
                        id: card
                        readonly property int visualIndex: slot.visualIndex
                        readonly property var row: slot.modelData
                        readonly property bool open: page.expanded === row.id
                        width: slot.width
                        height: rowLine.height + (open ? details.implicitHeight + 12 : 0)
                        Behavior on height { NumberAnimation { duration: S.Theme.durBase; easing.type: Easing.OutCubic } }
                        clip: true
                        radius: S.Theme.radius
                        color: handle.drag.active ? S.Theme.raised : open ? S.Theme.surface : rowMa.containsMouse ? S.Theme.hover : "transparent"
                        border.width: handle.drag.active ? 1 : 0
                        border.color: S.Theme.borderStrong
                        anchors.horizontalCenter: parent.horizontalCenter
                        anchors.verticalCenter: parent.verticalCenter
                        Drag.active: handle.drag.active
                        Drag.source: card
                        Drag.keys: ["account"]
                        Drag.hotSpot.x: 16
                        Drag.hotSpot.y: 26
                        states: State {
                            when: handle.drag.active
                            ParentChange { target: card; parent: lv }
                            AnchorChanges { target: card; anchors.horizontalCenter: undefined; anchors.verticalCenter: undefined }
                        }
                        MouseArea { id: rowMa; anchors.fill: parent; hoverEnabled: true
                                    onClicked: page.expanded = card.open ? "" : card.row.id }

                        Item {
                            id: rowLine
                            width: parent.width; height: 60
                            RowLayout {
                                anchors { fill: parent; leftMargin: 4; rightMargin: 10 }
                                spacing: 12
                                Item {   // drag handle
                                    implicitWidth: 28; implicitHeight: 40
                                    S.Icon { anchors.centerIn: parent; name: "grip"; size: 16; stroke: 2.6
                                             color: handle.containsMouse || handle.drag.active ? S.Theme.textSecondary : S.Theme.placeholder }
                                    MouseArea {
                                        id: handle
                                        anchors.fill: parent
                                        hoverEnabled: true
                                        cursorShape: drag.active ? Qt.ClosedHandCursor : Qt.OpenHandCursor
                                        drag.target: card
                                        drag.axis: Drag.YAxis
                                        onReleased: {
                                            const to = slot.visualIndex
                                            if (to !== slot.index) {
                                                const e = backend.moveAccount(card.row.id, to)
                                                if (e) ApplicationWindow.window.toast(e, "error")
                                            }
                                        }
                                    }
                                    Accessible.role: Accessible.Grip
                                    Accessible.name: "Reorder " + card.row.name
                                }
                                S.Avatar { size: 36; tone: card.row.color; icon: card.row.icon; initials: card.row.initials; ring: card.row.active }
                                ColumnLayout {
                                    Layout.fillWidth: true
                                    spacing: 2
                                    RowLayout {
                                        spacing: 6
                                        Text { text: card.row.name; color: S.Theme.text; font.pixelSize: S.Theme.fontBody + 1
                                               font.weight: Font.DemiBold; elide: Text.ElideRight; Layout.maximumWidth: 240 }
                                        Rectangle {
                                            visible: card.row.isDefault
                                            implicitWidth: dl.implicitWidth + 12; implicitHeight: 18; radius: 9
                                            color: S.Theme.tint(S.Theme.warning, 0.12)
                                            Text { id: dl; anchors.centerIn: parent; text: "Default"; color: S.Theme.warning
                                                   font.pixelSize: S.Theme.fontCaption; font.weight: Font.DemiBold }
                                        }
                                    }
                                    Text { Layout.fillWidth: true; elide: Text.ElideRight; color: S.Theme.muted; font.pixelSize: S.Theme.fontSmall
                                           text: [card.row.email, card.row.description].filter(x => x && x.length).join("  ·  ")
                                                 || (card.row.uuid ? "UUID " + card.row.shortUuid : "Not linked to a Claude account yet") }
                                }
                                S.StatusPill { status: card.row.state; label: card.row.stateLabel; confirmed: card.row.confirmed; Layout.preferredWidth: 150 }
                                Text { text: card.row.lastActive || "Never"; color: S.Theme.muted; font.pixelSize: S.Theme.fontSmall
                                       Layout.preferredWidth: 110; elide: Text.ElideRight }
                                Row {
                                    Layout.preferredWidth: 104
                                    layoutDirection: Qt.RightToLeft
                                    spacing: 2
                                    S.Btn { kind: "ghost"; glyph: card.open ? "chevron-down" : "chevron-right"; compact: true
                                            Accessible.name: (card.open ? "Hide" : "Show") + " details for " + card.row.name
                                            onClicked: page.expanded = card.open ? "" : card.row.id }
                                    S.Btn { kind: "ghost"; glyph: "edit"; compact: true; S.ToolTipText { text: "Edit" }
                                            Accessible.name: "Edit " + card.row.name
                                            onClicked: ApplicationWindow.window.editAccount(card.row) }
                                    S.Btn { visible: card.row.state === "pending" && !!page.ov.linkOffer; text: "Link"; compact: true
                                            onClicked: page.err(backend.linkAccount(card.row.id, page.ov.linkOffer.uuid), "Linked " + card.row.name) }
                                }
                            }
                        }

                        // details: identity (read-only) and profile actions
                        ColumnLayout {
                            id: details
                            visible: card.open
                            anchors { top: rowLine.bottom; left: parent.left; right: parent.right; leftMargin: 84; rightMargin: 14 }
                            spacing: 14
                            GridLayout {
                                Layout.fillWidth: true
                                columns: 3
                                columnSpacing: 24; rowSpacing: 12
                                S.KeyValue { Layout.fillWidth: true; Layout.preferredWidth: 2; label: "ACCOUNT UUID"; mono: true; copyable: true
                                             value: card.row.uuid; placeholder: "Not linked yet" }
                                S.KeyValue { Layout.fillWidth: true; Layout.preferredWidth: 2; label: "ORGANIZATION UUID"; mono: true; copyable: true
                                             value: card.row.orgUuid; placeholder: "Not reported yet" }
                                S.KeyValue { Layout.fillWidth: true; Layout.preferredWidth: 1; label: "SESSIONS"; value: String(card.row.sessions) }
                                S.KeyValue { Layout.fillWidth: true; label: "SEEN IN CLAUDE DESKTOP"
                                             value: card.row.verified ? "Last seen " + card.row.seenAt : card.row.state === "pending"
                                                    ? "Not linked yet" : "Never"
                                             valueColor: card.row.verified ? S.Theme.text : S.Theme.warning }
                                S.KeyValue { Layout.fillWidth: true; label: "SIGN-IN"; value: card.row.signIn
                                             valueColor: card.row.confirmed ? S.Theme.text : S.Theme.muted }
                                S.KeyValue { Layout.fillWidth: true; label: "EMAIL"
                                             value: card.row.email ? card.row.email + (card.row.emailSource === "cli" ? "  (from Claude Code)" : "  (label)") : "" }
                                S.KeyValue { Layout.fillWidth: true; label: "ADDED"; value: card.row.addedAt }
                            }
                            RowLayout {
                                spacing: 8
                                S.Btn { text: card.row.isDefault ? "Unset default" : "Set as default"; glyph: "star"; compact: true
                                        onClicked: page.err(backend.setDefault(card.row.isDefault ? "" : card.row.id),
                                                            card.row.isDefault ? "No default account" : card.row.name + " is the default account") }
                                S.Btn { text: "Move up"; compact: true; enabled: slot.index > 0
                                        onClicked: page.err(backend.moveAccount(card.row.id, slot.index - 1), "Moved " + card.row.name) }
                                S.Btn { text: "Move down"; compact: true; enabled: slot.index < page.list.length - 1
                                        onClicked: page.err(backend.moveAccount(card.row.id, slot.index + 1), "Moved " + card.row.name) }
                                Item { Layout.fillWidth: true }
                                S.Btn {
                                    text: "Remove…"; glyph: "trash"; compact: true; kind: "ghost"
                                    onClicked: ApplicationWindow.window.confirm(
                                        "Remove " + card.row.name + "?",
                                        "Only this app's profile (name, colour, icon, description) is removed. Your Claude sign-in, "
                                        + "session history and Claude Desktop's sidebar are not touched"
                                        + (card.row.uuid ? ", and the account shows up again as an unnamed account." : "."),
                                        "Remove profile", true,
                                        () => page.err(backend.removeAccount(card.row.id), "Removed " + card.row.name))
                                }
                            }
                            Item { implicitHeight: 2 }
                        }
                    }
                }
            }
            displaced: Transition { NumberAnimation { properties: "y"; duration: S.Theme.durBase; easing.type: Easing.OutCubic } }
        }

        S.EmptyState {
            visible: page.list.length === 0
            glyph: "accounts"
            title: "No accounts yet"
            text: "Create a profile for each Claude account: a name like Personal or Work, a colour and an icon."
            S.Btn { text: "Add account"; kind: "primary"; glyph: "plus"; onClicked: ApplicationWindow.window.addAccount() }
        }
    }

    ColumnLayout {
        visible: (backend.detected || []).length > 0
        Layout.fillWidth: true
        spacing: 6
        S.SectionTitle { text: "Found on this computer"; hint: "Claude Desktop has sessions for these accounts. Name them to switch to them." }
        Repeater {
            model: backend.detected
            delegate: S.AccountRow { required property var modelData; row: modelData; showSwitch: false }
        }
    }
    Item { implicitHeight: 16 }
}
