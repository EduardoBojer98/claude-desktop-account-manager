import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Dialogs
import QtQuick.Layouts
import "." as S

// Add or edit an account's custom profile. The identity (UUIDs, verification) is shown, never edited.
S.Modal {
    id: ed
    property string mode: "add"        // add (before sign-in) | name (a detected account) | edit
    property var account: null         // row from backend.accounts / backend.detected
    property string error: ""
    property string autoColor: "#5A8F7B"
    // working copy
    property string fName: ""
    property string fEmail: ""
    property string fDescription: ""
    property string fColor: ""
    property string fIcon: ""
    readonly property color shownColor: fColor.length ? fColor : autoColor

    function openFor(mode, account) {
        ed.mode = mode; ed.account = account; ed.error = ""
        const editing = mode === "edit"
        fName = editing ? account.name : ""
        fEmail = editing ? account.email : ""
        fDescription = editing ? account.description : ""
        fColor = editing ? account.customColor : ""
        fIcon = editing ? account.icon : ""
        autoColor = editing ? account.color : backend.palette[backend.accounts.length % backend.palette.length]
        open()
        nameField.forceActiveFocus()
    }
    function save() {
        if (!fName.trim().length) { error = "Give the account a name."; return }
        const err = mode === "edit"
            ? backend.updateProfile(account.id, fName, fEmail, fDescription, fColor, fIcon)
            : backend.addAccount(fName, fEmail, fDescription, fColor, fIcon, mode === "name" ? account.uuid : "")
        if (err) { error = err; return }
        close()
        ApplicationWindow.window.toast(mode === "edit" ? "Saved " + fName.trim() : "Added " + fName.trim(), "success")
    }

    title: mode === "edit" ? "Edit account" : mode === "name" ? "Name this account" : "Add account"
    subtitle: mode === "add" ? "Create the profile now. It is linked to the real account once Claude Desktop reports that account."
            : "The name, colour, icon and description are only how this app shows the account."
    width: Math.min(560, (parent ? parent.width : 560) - 48)

    component Label2: Text {
        color: S.Theme.textSecondary; font.pixelSize: S.Theme.fontSmall; font.weight: Font.Medium
    }

    // live preview
    Rectangle {
        Layout.fillWidth: true
        implicitHeight: 64
        radius: S.Theme.radius
        color: S.Theme.surface
        border.width: 1; border.color: S.Theme.border
        RowLayout {
            anchors { fill: parent; leftMargin: 14; rightMargin: 14 }
            spacing: 12
            S.Avatar { tone: ed.shownColor; icon: ed.fIcon; size: 38
                       initials: (ed.fName.trim().split(/\s+/).filter(w => w.length).slice(0, 2).map(w => w[0]).join("") || "?").toUpperCase() }
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 1
                Text { text: ed.fName.trim().length ? ed.fName : "Account name"; color: ed.fName.trim().length ? S.Theme.text : S.Theme.placeholder
                       font.pixelSize: S.Theme.fontBody + 1; font.weight: Font.DemiBold; elide: Text.ElideRight; Layout.fillWidth: true }
                Text { text: [ed.fEmail.trim(), ed.fDescription.trim()].filter(x => x.length).join("  ·  ") || "No email label or description"
                       color: S.Theme.muted; font.pixelSize: S.Theme.fontSmall; elide: Text.ElideRight; Layout.fillWidth: true }
            }
            S.StatusPill {
                status: ed.mode === "add" ? "pending" : ed.account ? ed.account.state : "pending"
                label: ed.mode === "add" ? "Pending verification" : ed.account ? ed.account.stateLabel : ""
                confirmed: ed.account ? !!ed.account.confirmed : false
            }
        }
    }

    GridLayout {
        Layout.fillWidth: true
        columns: 2
        columnSpacing: 12
        rowSpacing: 6
        Label2 { text: "Display name" }
        Label2 { text: "Email label  (optional)" }
        S.Field { id: nameField; Layout.fillWidth: true; text: ed.fName; maximumLength: 40; placeholderText: "Personal, Work, Backup…"
                  onTextEdited: ed.fName = text; onAccepted: ed.save(); Accessible.name: "Display name" }
        S.Field { Layout.fillWidth: true; text: ed.fEmail; placeholderText: "you@example.com"
                  onTextEdited: ed.fEmail = text; onAccepted: ed.save(); Accessible.name: "Email label" }
    }
    Label2 { text: "Description  (optional)" }
    S.Field { Layout.fillWidth: true; text: ed.fDescription; maximumLength: 200; placeholderText: "What you use this account for"
              onTextEdited: ed.fDescription = text; onAccepted: ed.save(); Accessible.name: "Description" }

    RowLayout {
        Layout.fillWidth: true
        Label2 { text: "Colour"; Layout.fillWidth: true }
        Text { text: ed.fColor.length ? ed.fColor : "Automatic"; color: S.Theme.muted; font.pixelSize: S.Theme.fontCaption
               font.family: S.Theme.monoFamily }
    }
    Flow {
        Layout.fillWidth: true
        spacing: 8
        Repeater {
            model: [""].concat(backend.palette).concat(["custom"])
            delegate: Rectangle {
                required property string modelData
                readonly property bool isAuto: modelData === ""
                readonly property bool isCustom: modelData === "custom"
                readonly property bool on: isCustom ? (ed.fColor.length > 0 && backend.palette.indexOf(ed.fColor) < 0)
                                                    : ed.fColor.toUpperCase() === modelData.toUpperCase()
                width: 26; height: 26; radius: 13
                color: isAuto || isCustom ? "transparent" : modelData
                border.width: isAuto || isCustom ? 1 : 0
                border.color: S.Theme.borderStrong
                Text { visible: parent.isAuto; anchors.centerIn: parent; text: "A"; color: S.Theme.muted
                       font.pixelSize: S.Theme.fontCaption; font.weight: Font.DemiBold }
                S.Icon { visible: parent.isCustom; anchors.centerIn: parent; name: "plus"; size: 13; color: S.Theme.muted }
                Rectangle { anchors.fill: parent; anchors.margins: -3; radius: width / 2; color: "transparent"
                            border.width: 2; border.color: S.Theme.text; visible: parent.on }
                function pick() { if (isCustom) colorDialog.open(); else ed.fColor = modelData }
                activeFocusOnTab: true
                Keys.onReturnPressed: pick()
                Keys.onSpacePressed: pick()
                Rectangle { anchors.fill: parent; anchors.margins: -5; radius: width / 2; color: "transparent"
                            border.width: 1.5; border.color: S.Theme.accent; visible: parent.activeFocus }
                MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: parent.pick() }
                Accessible.focusable: true
                Accessible.onPressAction: pick()
                Accessible.role: Accessible.RadioButton
                Accessible.name: isAuto ? "Automatic colour" : isCustom ? "Custom colour" : modelData
                Accessible.checked: on
            }
        }
    }

    RowLayout {
        Layout.fillWidth: true
        Layout.topMargin: 2
        Label2 { text: "Icon"; Layout.fillWidth: true }
    }
    Flow {
        Layout.fillWidth: true
        spacing: 6
        Repeater {
            model: [""].concat(backend.icons)
            delegate: Rectangle {
                required property string modelData
                readonly property bool on: ed.fIcon === modelData
                width: 34; height: 34; radius: S.Theme.radius
                color: on ? S.Theme.tint(ed.shownColor, 0.2) : iconMa.containsMouse ? S.Theme.hover : "transparent"
                border.width: 1
                border.color: on ? S.Theme.tint(ed.shownColor, 0.7) : S.Theme.border
                S.Icon { visible: parent.modelData.length > 0; anchors.centerIn: parent; name: parent.modelData; size: 17
                         color: parent.on ? S.Theme.text : S.Theme.textSecondary }
                Text { visible: parent.modelData.length === 0; anchors.centerIn: parent; text: "Aa"; color: S.Theme.textSecondary
                       font.pixelSize: S.Theme.fontSmall; font.weight: Font.DemiBold }
                MouseArea { id: iconMa; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                            onClicked: parent.pick() }
                function pick() { ed.fIcon = modelData }
                activeFocusOnTab: true
                Keys.onReturnPressed: pick()
                Keys.onSpacePressed: pick()
                Rectangle { anchors.fill: parent; anchors.margins: -2; radius: S.Theme.radius + 2; color: "transparent"
                            border.width: 1.5; border.color: S.Theme.accent; visible: parent.activeFocus }
                Accessible.focusable: true
                Accessible.onPressAction: pick()
                Accessible.role: Accessible.RadioButton
                Accessible.name: modelData.length ? modelData : "Initials"
                Accessible.checked: on
            }
        }
    }

    // identity: read-only
    Rectangle { Layout.fillWidth: true; Layout.topMargin: 4; height: 1; color: S.Theme.border; visible: ed.mode !== "add" }
    GridLayout {
        visible: ed.mode !== "add" && ed.account !== null
        Layout.fillWidth: true
        columns: 2
        columnSpacing: 16; rowSpacing: 8
        S.KeyValue { Layout.fillWidth: true; label: "Account UUID"; mono: true; copyable: true
                     value: ed.account ? ed.account.uuid : ""; placeholder: "Not linked yet" }
        S.KeyValue { Layout.fillWidth: true; label: "Organization UUID"; mono: true; copyable: true
                     value: ed.account ? ed.account.orgUuid : ""; placeholder: "Not reported yet" }
    }
    Text {
        Layout.fillWidth: true
        wrapMode: Text.Wrap
        color: S.Theme.muted
        font.pixelSize: S.Theme.fontCaption + 1
        text: ed.mode === "add"
              ? "Email is a label only. After saving, sign in to this account in Claude Desktop, then link it from Accounts."
              : "Changing the profile never changes the account's identity, sign-in or sessions."
    }
    Text { visible: ed.error.length > 0; text: ed.error; color: S.Theme.danger; font.pixelSize: S.Theme.fontSmall
           Layout.fillWidth: true; wrapMode: Text.Wrap; Accessible.role: Accessible.AlertMessage }

    footerItems: [
        S.Btn { text: "Reset appearance"; kind: "ghost"; enabled: ed.fColor.length > 0 || ed.fIcon.length > 0
                onClicked: { ed.fColor = ""; ed.fIcon = "" } },
        Item { Layout.fillWidth: true },
        S.Btn { text: "Cancel"; onClicked: ed.close() },
        S.Btn { text: ed.mode === "edit" ? "Save" : "Add account"; kind: "primary"; enabled: ed.fName.trim().length > 0
                onClicked: ed.save() }
    ]

    ColorDialog {
        id: colorDialog
        title: "Account colour"
        selectedColor: ed.shownColor
        onAccepted: {
            const c = selectedColor
            const hex = v => ("0" + Math.round(v * 255).toString(16)).slice(-2)
            ed.fColor = ("#" + hex(c.r) + hex(c.g) + hex(c.b)).toUpperCase()
        }
    }
}
