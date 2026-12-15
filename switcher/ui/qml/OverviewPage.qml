import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "." as S

S.Page {
    id: page
    readonly property var ov: backend.overview
    readonly property var active: ov.active || null
    readonly property var all: (ov.accounts || []).concat(ov.detected || [])

    // the account Claude Desktop reports (evidence, not proof of sign-in)
    ColumnLayout {
        Layout.fillWidth: true
        spacing: 12
        Text { text: page.ov.desktop === "closed" ? "LAST ACTIVE IN CLAUDE DESKTOP" : "ACTIVE IN CLAUDE DESKTOP"; color: S.Theme.muted; font.pixelSize: S.Theme.fontCaption
               font.weight: Font.DemiBold; font.letterSpacing: 0.6 }
        RowLayout {
            visible: !!page.active
            Layout.fillWidth: true
            spacing: 16
            S.Avatar { size: 52; tone: page.active ? page.active.color : S.Theme.muted
                       icon: page.active ? page.active.icon : ""; initials: page.active ? page.active.initials : "?" }
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 4
                RowLayout {
                    spacing: 10
                    Text { text: page.active ? (page.active.id ? page.active.name : "Unnamed account") : ""
                           color: S.Theme.text; font.pixelSize: 22; font.weight: Font.DemiBold }
                    S.StatusPill { status: "active"; label: page.active ? page.active.stateLabel : ""
                                   confirmed: page.active ? page.active.confirmed : false }
                }
                Text {
                    Layout.fillWidth: true
                    elide: Text.ElideRight
                    color: S.Theme.textSecondary
                    font.pixelSize: S.Theme.fontBody
                    text: page.active ? [page.active.email ? page.active.email + (page.active.emailSource === "cli" ? "" : "  (label)") : "No email label",
                                         page.active.orgName || ""].filter(x => x.length).join("  ·  ") : ""
                }
                Text {
                    Layout.fillWidth: true
                    wrapMode: Text.Wrap
                    font.pixelSize: S.Theme.fontSmall
                    color: page.active && page.active.confirmed ? S.Theme.textSecondary : S.Theme.muted
                    text: page.active ? "Sign-in: " + page.active.signIn + (page.active.confirmed ? ""
                          : ". This shows the account Claude Desktop last recorded; the app can't see its login screen. "
                            + "You confirm the sign-in at the end of each switch.") : ""
                }
                Text { text: page.active ? "Account " + page.active.uuid : ""; color: S.Theme.muted
                       font.pixelSize: S.Theme.fontCaption + 1; font.family: S.Theme.monoFamily; elide: Text.ElideRight; Layout.fillWidth: true }
            }
            S.Btn { visible: !!page.active && !page.active.id; text: "Name this account"; kind: "primary"
                    onClicked: ApplicationWindow.window.nameDetected(page.active) }
            S.Btn { visible: !!page.active && !!page.active.id; text: "Edit"; glyph: "edit"
                    onClicked: ApplicationWindow.window.editAccount(page.active) }
        }
        S.InlineMessage {
            visible: !page.active
            kind: page.ov.desktop === "running" ? "warning" : "info"
            title: page.ov.desktop === "running" ? "Claude Desktop reports no account" : "Claude Desktop is closed"
            text: page.ov.desktop === "running" ? "Sign in to Claude Desktop. The account appears here as soon as Desktop records it."
                                                : "The account Claude Desktop last recorded shows here."
        }
        S.InlineMessage {
            visible: !!page.ov.linkOffer
            kind: "info"
            title: "New account in Claude Desktop"
            text: "Claude Desktop reports account " + (page.ov.linkOffer ? page.ov.linkOffer.shortUuid : "")
                  + ", which has no profile. Link it to a profile you created, or name it."
            S.Btn { text: "Link to profile…"; compact: true; onClicked: linkMenu.open() }
        }
    }

    // facts strip: four numbers that are all real, separated by hairlines
    Rectangle {
        Layout.fillWidth: true
        implicitHeight: facts.implicitHeight + 28
        radius: S.Theme.radius
        color: S.Theme.surface
        border.width: 1; border.color: S.Theme.border
        RowLayout {
            id: facts
            anchors { fill: parent; leftMargin: 18; rightMargin: 18 }
            spacing: 0
            component Fact: ColumnLayout {
                property string label; property string value; property string detail; property color tone: S.Theme.text
                Layout.fillWidth: true; Layout.preferredWidth: 1
                spacing: 3
                Text { text: parent.label; color: S.Theme.muted; font.pixelSize: S.Theme.fontCaption; font.weight: Font.Medium }
                Text { text: parent.value; color: parent.tone; font.pixelSize: S.Theme.fontBody + 1; font.weight: Font.DemiBold
                       elide: Text.ElideRight; Layout.fillWidth: true }
                Text { text: parent.detail; color: S.Theme.muted; font.pixelSize: S.Theme.fontCaption + 1; elide: Text.ElideRight
                       Layout.fillWidth: true; visible: text.length > 0 }
            }
            component Rule: Rectangle { width: 1; Layout.fillHeight: true; Layout.topMargin: 14; Layout.bottomMargin: 14
                                        Layout.leftMargin: 16; Layout.rightMargin: 16; color: S.Theme.border }
            Fact { label: "Claude Desktop"; value: page.ov.desktop === "running" ? "Running" : page.ov.desktop === "closed" ? "Closed" : "Unknown"
                   tone: page.ov.desktop === "running" ? S.Theme.accentStrong : S.Theme.text
                   detail: page.ov.desktop === "unknown" ? (page.ov.desktopDetail || "") : "" }
            Rule {}
            Fact { label: "Accounts"; value: (page.ov.accounts || []).length + " registered"
                   detail: (page.ov.accounts || []).filter(a => a.verified).length + " seen in Desktop" +
                           ((page.ov.detected || []).length ? ", " + page.ov.detected.length + " unnamed" : "") }
            Rule {}
            Fact { label: "Session sync"; value: page.ov.syncOn ? "On" : "Off"
                   detail: page.ov.lastSync ? "Last: " + page.ov.lastSync.when : (page.ov.syncOn ? "Runs after each switch" : "Turned off in Settings") }
            Rule {}
            Fact { label: "Last switch"; value: page.ov.lastSwitch ? page.ov.lastSwitch.to : "None yet"
                   detail: page.ov.lastSwitch ? page.ov.lastSwitch.when : "Completed switches appear here" }
        }
    }

    // quick switch
    ColumnLayout {
        Layout.fillWidth: true
        spacing: 6
        S.SectionTitle {
            text: "Switch account"
            hint: "Closes and reopens Claude Desktop. You confirm each step."
            S.Btn { text: "Manage"; kind: "ghost"; compact: true; onClicked: ApplicationWindow.window.go("accounts") }
        }
        Repeater {
            model: page.all
            delegate: S.AccountRow { required property var modelData; row: modelData }
        }
        S.EmptyState {
            visible: page.all.length === 0
            glyph: "accounts"
            title: "No accounts yet"
            text: "Sign in to Claude Desktop, or add a profile now and link it when you sign in."
            S.Btn { text: "Add account"; kind: "primary"; glyph: "plus"; onClicked: ApplicationWindow.window.addAccount() }
        }
    }
    Item { implicitHeight: 16 }

    Menu {
        id: linkMenu
        Repeater {
            model: (page.ov.accounts || []).filter(a => a.state === "pending")
            delegate: MenuItem {
                required property var modelData
                text: modelData.name
                onTriggered: {
                    const e = backend.linkAccount(modelData.id, page.ov.linkOffer.uuid)
                    ApplicationWindow.window.toast(e || ("Linked " + modelData.name + " to this account"), e ? "error" : "success")
                }
            }
        }
    }
}
