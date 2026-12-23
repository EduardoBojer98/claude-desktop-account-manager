import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "." as S

// The application window: sidebar navigation, a page header and one page at a time.
ApplicationWindow {
    id: win
    readonly property var ov: backend.overview
    readonly property var st: backend.settings
    property string page: "overview"
    readonly property bool compact: width < 900
    readonly property var pages: [
        { key: "overview", label: "Overview", glyph: "overview", sub: "Your accounts and Claude Desktop at a glance" },
        { key: "accounts", label: "Accounts", glyph: "accounts", sub: "Names, colours and order. Identity always comes from Claude Desktop." },
        { key: "usage", label: "Usage", glyph: "usage", sub: "Plan limits per account, as Claude Desktop last recorded them" },
        { key: "history", label: "History", glyph: "history", sub: "Every switch, with its result and recovery steps" },
        { key: "backups", label: "Backups", glyph: "backup", sub: "Verified copies of Claude Desktop's session list: inspect, restore, delete" },
        { key: "settings", label: "Settings", glyph: "settings", sub: "Startup, tray, switching, notifications and updates" }
    ]
    readonly property var current: pages.find(p => p.key === page) || pages[0]

    title: "Claude Desktop Account Manager"
    width: 1040; height: 680
    minimumWidth: 720; minimumHeight: 480
    color: S.Theme.bg
    font.family: S.Theme.fontFamily
    Binding { target: S.Theme; property: "mode"; value: win.st.theme || "dark" }

    function go(key) {
        if (!pages.find(p => p.key === key)) return
        page = key
        backend.pageShown(key)
    }
    function toast(text, kind) { toastBox.show(text, kind || "info") }
    function editAccount(row) { editor.openFor("edit", row) }
    function nameDetected(row) { editor.openFor("name", row) }
    function addAccount() { editor.openFor("add", null) }
    function confirm(title, text, confirmText, danger, fn) { confirmDialog.ask(title, text, confirmText, danger, fn) }
    function showIntro() { onboarding.show() }

    Component.onCompleted: {
        page = backend.start_page_name
        if (!st.onboarding_done) Qt.callLater(onboarding.show)
    }
    onClosing: (close) => {
        close.accepted = false
        if (backend.closeHides) win.hide()
        else backend.requestQuit()
    }
    Connections {
        target: backend
        function onRequest(kind, arg) {
            if (kind === "page") win.go(arg)
            else if (kind === "name") {
                const row = backend.detected.find(r => r.key === arg)
                if (row) win.nameDetected(row)
            } else if (kind === "confirm_exit") {
                win.confirm("Quit " + win.title + "?",
                            arg ? "A switch is running. Quitting cancels it; nothing is rolled back." :
                                  "The tray icon goes away and account changes are no longer watched.",
                            "Quit", !!arg, () => backend.quitNow())
            }
        }
    }
    Shortcut { sequences: ["Ctrl+1"]; onActivated: win.go("overview") }
    Shortcut { sequences: ["Ctrl+2"]; onActivated: win.go("accounts") }
    Shortcut { sequences: ["Ctrl+3"]; onActivated: win.go("usage") }
    Shortcut { sequences: ["Ctrl+4"]; onActivated: win.go("history") }
    Shortcut { sequences: ["Ctrl+5"]; onActivated: win.go("backups") }
    Shortcut { sequences: [StandardKey.Preferences, "Ctrl+,"]; onActivated: win.go("settings") }
    Shortcut { sequences: [StandardKey.Close]; onActivated: win.close() }
    Shortcut { sequences: [StandardKey.Quit]; onActivated: backend.requestQuit() }
    Shortcut { sequences: [StandardKey.Refresh]; onActivated: backend.refresh() }

    RowLayout {
        anchors.fill: parent
        spacing: 0

        // ---------------------------------------------------------------- sidebar
        Rectangle {
            Layout.fillHeight: true
            Layout.preferredWidth: win.compact ? 60 : 220
            color: S.Theme.sidebar
            Behavior on Layout.preferredWidth { NumberAnimation { duration: S.Theme.durBase; easing.type: Easing.OutCubic } }
            Rectangle { anchors.right: parent.right; width: 1; height: parent.height; color: S.Theme.border }

            ColumnLayout {
                anchors { fill: parent; margins: 12; topMargin: 16 }
                spacing: 2

                RowLayout {   // app mark
                    Layout.fillWidth: true
                    Layout.leftMargin: win.compact ? 0 : 6
                    Layout.bottomMargin: 18
                    spacing: 10
                    Image {
                        Layout.alignment: win.compact ? Qt.AlignHCenter : Qt.AlignVCenter
                        Layout.fillWidth: win.compact
                        source: "images/app-icon.svg"
                        sourceSize: Qt.size(56, 56)
                        fillMode: Image.PreserveAspectFit
                        Layout.preferredWidth: 28; Layout.preferredHeight: 28
                        Accessible.ignored: true
                    }
                    ColumnLayout {
                        visible: !win.compact
                        Layout.fillWidth: true
                        spacing: 0
                        Text { text: "Account Manager"; color: S.Theme.text; font.pixelSize: S.Theme.fontBody; font.weight: Font.DemiBold
                               Layout.fillWidth: true; elide: Text.ElideRight }
                        Text { text: "for Claude Desktop"; color: S.Theme.muted; font.pixelSize: S.Theme.fontCaption }
                    }
                }

                Repeater {
                    model: win.pages.slice(0, 5)
                    delegate: S.NavItem {
                        required property var modelData
                        glyph: modelData.glyph; label: modelData.label; compact: win.compact
                        current: win.page === modelData.key
                        badge: modelData.key === "accounts" && win.ov.accounts ? String(win.ov.accounts.length) : ""
                        onActivated: win.go(modelData.key)
                    }
                }
                Item { Layout.fillHeight: true }

                // status footer: what the app sees right now
                ColumnLayout {
                    visible: !win.compact
                    Layout.fillWidth: true
                    Layout.leftMargin: 6; Layout.bottomMargin: 10
                    spacing: 8
                    RowLayout {
                        spacing: 8
                        Rectangle { width: 7; height: 7; radius: 3.5
                                    color: win.ov.desktop === "running" ? S.Theme.accent : win.ov.desktop === "closed" ? S.Theme.muted : S.Theme.warning }
                        Text { text: "Claude Desktop " + (win.ov.desktop || ""); color: S.Theme.textSecondary; font.pixelSize: S.Theme.fontSmall }
                    }
                    RowLayout {
                        visible: !!win.ov.active
                        spacing: 8
                        Layout.fillWidth: true
                        S.Avatar { size: 20; tone: win.ov.active ? win.ov.active.color : S.Theme.muted
                                   icon: win.ov.active ? win.ov.active.icon : ""; initials: win.ov.active ? win.ov.active.initials : "" }
                        Text { Layout.fillWidth: true; elide: Text.ElideRight
                               text: win.ov.active ? (win.ov.active.id ? win.ov.active.name : "Unnamed " + win.ov.active.shortUuid) : ""
                               color: S.Theme.text; font.pixelSize: S.Theme.fontSmall; font.weight: Font.Medium }
                    }
                }
                Rectangle { Layout.fillWidth: true; height: 1; color: S.Theme.border; Layout.bottomMargin: 6 }
                S.NavItem {
                    glyph: "settings"; label: "Settings"; compact: win.compact
                    current: win.page === "settings"
                    onActivated: win.go("settings")
                }
            }
        }

        // ---------------------------------------------------------------- content
        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 0

            // header
            RowLayout {
                Layout.fillWidth: true
                Layout.maximumWidth: 900        // Page.maxWidth: the buttons end where the content ends
                Layout.leftMargin: 32; Layout.rightMargin: 24; Layout.topMargin: 22; Layout.bottomMargin: 14
                spacing: 12
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 3
                    Text { text: win.current.label; color: S.Theme.text; font.pixelSize: S.Theme.fontDisplay; font.weight: Font.DemiBold
                           Accessible.role: Accessible.Heading }
                    Text { text: win.current.sub; color: S.Theme.muted; font.pixelSize: S.Theme.fontSmall
                           Layout.fillWidth: true; elide: Text.ElideRight }
                }
                S.Btn { visible: win.page === "accounts"; text: "Add account"; glyph: "plus"; kind: "primary"; onClicked: win.addAccount() }
                S.Btn { visible: win.page === "backups"; text: "Back up now"; glyph: "backup"
                        S.ToolTipText { text: "Save and verify a copy of Claude Desktop's session list now" }
                        onClicked: { const e = backend.backupNow(); win.toast(e || "Backup made and verified", e ? "error" : "success") } }
                S.Btn { visible: win.page === "overview" || win.page === "usage"; glyph: "refresh"; kind: "ghost"
                        S.ToolTipText { text: "Refresh (Ctrl+R)" }
                        Accessible.name: "Refresh"
                        onClicked: { backend.refresh(); win.toast("Refreshed", "info") } }
            }

            // global banners
            ColumnLayout {
                Layout.fillWidth: true
                Layout.maximumWidth: 900
                Layout.leftMargin: 32; Layout.rightMargin: 24
                Layout.bottomMargin: visible ? 12 : 0
                visible: backend.busy || (win.ov.problems || []).length > 0 || (!!win.ov.interruptedRestore && win.page !== "backups")
                spacing: 8
                S.InlineMessage {
                    visible: backend.busy
                    kind: "info"
                    title: "Switch in progress"
                    text: win.ov.switching || ""
                    S.Btn { text: "Show progress"; compact: true; onClicked: backend.showProgress() }
                    S.Btn { text: "Cancel switch"; compact: true; onClicked: backend.cancelSwitch() }
                }
                S.InlineMessage {
                    visible: !!win.ov.interruptedRestore && win.page !== "backups"
                    kind: "warning"
                    title: "A restore did not finish"
                    text: "Your session list may need attention. Nothing else is changed until you act."
                    S.Btn { text: "Open Backups"; compact: true; onClicked: win.go("backups") }
                }
                Repeater {
                    model: win.ov.problems || []
                    delegate: S.InlineMessage { required property string modelData; kind: "warning"; title: modelData }
                }
            }
            Rectangle { Layout.fillWidth: true; height: 1; color: S.Theme.border }

            StackLayout {
                id: stack
                Layout.fillWidth: true
                Layout.fillHeight: true
                currentIndex: ["overview", "accounts", "usage", "history", "backups", "settings"].indexOf(win.page)
                onCurrentIndexChanged: { fade.restart() }
                S.OverviewPage {}
                S.AccountsPage {}
                S.UsagePage {}
                S.HistoryPage {}
                S.BackupsPage {}
                S.SettingsPage {}
                NumberAnimation { id: fade; target: stack; property: "opacity"; from: 0.4; to: 1
                                  duration: S.Theme.durBase; easing.type: Easing.OutCubic }
            }
        }
    }

    S.AccountEditor { id: editor; objectName: "accountEditor" }
    S.ConfirmDialog { id: confirmDialog; objectName: "confirmDialog" }
    S.Onboarding { id: onboarding }

    // toast: short confirmations and errors, bottom right
    Rectangle {
        id: toastBox
        property string kind: "info"
        function show(text, kind) { label.text = text; toastBox.kind = kind; opacity = 1; hideTimer.restart() }
        anchors { right: parent.right; bottom: parent.bottom; margins: 20 }
        width: Math.min(row.implicitWidth + 28, 420); height: row.implicitHeight + 18
        radius: S.Theme.radius
        color: S.Theme.raised
        border.width: 1
        border.color: kind === "error" ? S.Theme.danger : S.Theme.borderStrong
        opacity: 0
        visible: opacity > 0
        Behavior on opacity { NumberAnimation { duration: S.Theme.durBase } }
        Accessible.role: Accessible.AlertMessage
        Accessible.name: label.text
        RowLayout {
            id: row
            anchors.centerIn: parent
            width: parent.width - 28
            spacing: 8
            S.Icon { name: toastBox.kind === "error" ? "alert" : toastBox.kind === "success" ? "check" : "info"; size: 15
                     color: toastBox.kind === "error" ? S.Theme.danger : toastBox.kind === "success" ? S.Theme.accent : S.Theme.info }
            Text { id: label; Layout.fillWidth: true; color: S.Theme.text; font.pixelSize: S.Theme.fontSmall; wrapMode: Text.Wrap }
        }
        Timer { id: hideTimer; interval: toastBox.kind === "error" ? 9000 : 3600; onTriggered: toastBox.opacity = 0 }
    }
}
