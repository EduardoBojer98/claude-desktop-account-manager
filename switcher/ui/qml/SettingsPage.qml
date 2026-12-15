import QtCore
import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Dialogs
import QtQuick.Layouts
import "." as S

S.Page {
    id: page
    objectName: "settingsPage"
    readonly property var s: backend.settings
    readonly property var ov: backend.overview
    readonly property var lim: backend.limits
    property string section: "general"
    property string diagResult: ""
    readonly property var sections: [
        { key: "general", label: "General" }, { key: "startup", label: "Startup" }, { key: "tray", label: "Tray" },
        { key: "switching", label: "Switching" }, { key: "notifications", label: "Notifications" },
        { key: "integration", label: "Claude Desktop" }, { key: "advanced", label: "Advanced" }, { key: "updates", label: "Updates" },
        { key: "about", label: "About" }
    ]
    function set(key, value) {
        const e = backend.setSetting(key, value)
        if (e) ApplicationWindow.window.toast(e, "error")
    }

    // section tabs
    Row {
        Layout.fillWidth: true
        spacing: 2
        Repeater {
            model: page.sections
            delegate: Rectangle {
                required property var modelData
                readonly property bool on: page.section === modelData.key
                width: t.implicitWidth + 22; height: 32
                radius: S.Theme.radius
                color: on ? S.Theme.selected : tma.containsMouse ? S.Theme.hover : "transparent"
                activeFocusOnTab: true
                Keys.onReturnPressed: page.section = modelData.key
                Accessible.role: Accessible.PageTab
                Accessible.name: modelData.label
                Accessible.selected: on
                Rectangle { anchors.fill: parent; radius: parent.radius; color: "transparent"
                            border.width: parent.activeFocus ? 1.5 : 0; border.color: S.Theme.accent }
                Text { id: t; anchors.centerIn: parent; text: modelData.label
                       color: parent.on ? S.Theme.text : S.Theme.textSecondary
                       font.pixelSize: S.Theme.fontBody; font.weight: parent.on ? Font.DemiBold : Font.Medium }
                MouseArea { id: tma; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                            onClicked: page.section = modelData.key }
            }
        }
    }

    // ---------------------------------------------------------------- general
    ColumnLayout {
        visible: page.section === "general"
        Layout.fillWidth: true
        spacing: 0
        S.SettingRow {
            title: "Theme"
            description: "System follows your desktop's light or dark setting."
            S.Segmented { value: page.s.theme
                          options: [{ value: "dark", label: "Dark" }, { value: "light", label: "Light" }, { value: "system", label: "System" }]
                          onPicked: (v) => page.set("theme", v) }
        }
        S.SettingRow {
            title: "Confirm before quitting"
            description: "Ask before the app quits completely."
            S.Toggle { value: page.s.confirm_exit; onToggledTo: (on) => page.set("confirm_exit", on) }
        }
        S.SettingRow {
            title: "Language"
            description: "Only English is available until the interface is translated."
            last: true
            enabled: false
            S.Segmented { value: "en"; options: [{ value: "en", label: "English" }] }
        }
    }

    // ---------------------------------------------------------------- startup
    ColumnLayout {
        visible: page.section === "startup"
        Layout.fillWidth: true
        spacing: 0
        S.InlineMessage {
            Layout.bottomMargin: 8
            kind: page.ov.startup && page.ov.startup.enabled ? "success" : "info"
            title: page.ov.startup && page.ov.startup.supported
                   ? (page.ov.startup.enabled ? "Starts at login" : "Does not start at login")
                   : "Start at login is not available here yet"
            text: page.ov.startup ? page.ov.startup.method : ""
        }
        S.SettingRow {
            title: "Start at login"
            description: "Start Account Manager when you log in to your desktop."
            enabled: !!(page.ov.startup && page.ov.startup.supported)
            S.Toggle { value: !!(page.ov.startup && page.ov.startup.enabled)
                       onToggledTo: (on) => { const e = backend.setStartup(on); if (e) ApplicationWindow.window.toast(e, "error") } }
        }
        S.SettingRow {
            title: "Launch minimized to the tray"
            description: "At login, start in the tray without opening this window."
            S.Toggle { value: page.s.launch_minimized; onToggledTo: (on) => page.set("launch_minimized", on) }
        }
        S.SettingRow {
            title: "Open the window when started by hand"
            description: "Off: starting the app from the launcher or a terminal only adds the tray icon."
            S.Toggle { value: page.s.show_window_on_startup; onToggledTo: (on) => page.set("show_window_on_startup", on) }
        }
        S.SettingRow {
            title: "Remember the last page"
            description: "Off: the window always opens on Overview."
            S.Toggle { value: page.s.remember_last_page; onToggledTo: (on) => page.set("remember_last_page", on) }
        }
        S.SettingRow {
            title: "Keep running in the tray when the window is closed"
            description: page.s.tray_enabled ? "Off: closing the window quits the app."
                                              : "Needs the tray icon (Tray settings). Without it, closing the window quits."
            S.Toggle { value: page.s.close_to_tray; enabled: page.s.tray_enabled; onToggledTo: (on) => page.set("close_to_tray", on) }
        }
        S.SettingRow {
            title: "Quit completely"
            description: "Stops the app and removes the tray icon until you start it again."
            last: true
            S.Btn { text: "Quit"; glyph: "power"; onClicked: backend.requestQuit() }
        }
    }

    // ---------------------------------------------------------------- tray
    ColumnLayout {
        visible: page.section === "tray"
        Layout.fillWidth: true
        spacing: 0
        S.SettingRow {
            title: "Show the tray icon"
            description: "Off: there is no tray icon, and closing the window quits the app."
            S.Toggle { value: page.s.tray_enabled; onToggledTo: (on) => page.set("tray_enabled", on) }
        }
        S.SettingRow {
            title: "Icon colour"
            description: "Your bar's colour can't be detected: pick the glyph that stands out on it."
            enabled: page.s.tray_enabled
            S.Segmented { value: page.s.tray_icon_color
                          options: [{ value: "light", label: "Light (dark bar)" }, { value: "dark", label: "Dark (light bar)" }]
                          onPicked: (v) => page.set("tray_icon_color", v) }
        }
        S.SettingRow {
            title: "Show the active account in the tooltip"
            enabled: page.s.tray_enabled
            S.Toggle { value: page.s.tray_tooltip_account; onToggledTo: (on) => page.set("tray_tooltip_account", on) }
        }
        S.SettingRow {
            title: "Show account status in the menu"
            description: "Claude Desktop's state and its active account at the top of the tray menu."
            enabled: page.s.tray_enabled
            S.Toggle { value: page.s.tray_show_account_info; onToggledTo: (on) => page.set("tray_show_account_info", on) }
        }
        S.SettingRow {
            title: "Tray notifications"
            description: "Turns all notifications on or off. Choose individual ones under Notifications."
            S.Toggle { value: page.s.notifications_enabled; onToggledTo: (on) => page.set("notifications_enabled", on) }
        }
        S.SettingRow {
            title: "Clicking the icon"
            description: "Left-click opens or restores this window. Right-click opens the menu with quick switching."
            last: true
            Text { text: "Fixed"; color: S.Theme.muted; font.pixelSize: S.Theme.fontSmall }
        }
    }

    // ---------------------------------------------------------------- switching
    ColumnLayout {
        visible: page.section === "switching"
        Layout.fillWidth: true
        spacing: 0
        S.InlineMessage {
            visible: backend.busy
            Layout.bottomMargin: 8
            kind: "warning"
            title: "A switch is running"
            text: "Timeouts can't be changed until it ends."
        }
        S.SettingRow {
            title: "Confirm before switching"
            description: "Show what will happen and wait for Continue before anything changes."
            S.Toggle { value: page.s.confirm_before_switch; onToggledTo: (on) => page.set("confirm_before_switch", on) }
        }
        S.SettingRow {
            title: "Warn about active Claude Desktop sessions"
            description: "Remind you that every Code-tab session stops when Claude Desktop closes."
            S.Toggle { value: page.s.warn_active_work; onToggledTo: (on) => page.set("warn_active_work", on) }
        }
        S.SettingRow {
            title: "Sync sessions after switching"
            description: "Show the other account's Code-tab sessions in the sidebar of the account you switch to. The sidebar folder is backed up first; transcripts are never changed."
            S.Toggle { value: page.s.sync_sessions; onToggledTo: (on) => page.set("sync_sessions", on) }
        }
        S.SettingRow {
            title: "Reopen Claude Desktop after switching"
            S.Toggle { value: page.s.open_desktop_after_switch; onToggledTo: (on) => page.set("open_desktop_after_switch", on) }
        }
        S.SettingRow {
            title: "Offer Force close"
            description: "If Claude Desktop doesn't close in time, offer Force close… It always needs a second confirmation and never happens on its own."
            S.Toggle { value: page.s.allow_force_close; onToggledTo: (on) => page.set("allow_force_close", on) }
        }
        S.SettingRow {
            title: "Graceful shutdown timeout"
            description: "How long to wait for Claude Desktop to close before asking you what to do."
            enabled: !backend.busy
            S.NumberField { value: page.s.graceful_timeout_s; from: page.lim.graceful_timeout_s[0]; to: page.lim.graceful_timeout_s[1]
                            step: 5; unit: "s"; onCommitted: (v) => page.set("graceful_timeout_s", v) }
        }
        S.SettingRow {
            title: "Sign-in timeout"
            description: "How long to wait for you to sign in to the other account."
            enabled: !backend.busy
            S.NumberField { value: page.s.sign_in_timeout_s; from: page.lim.sign_in_timeout_s[0]; to: page.lim.sign_in_timeout_s[1]
                            step: 60; unit: "s"; onCommitted: (v) => page.set("sign_in_timeout_s", v) }
        }
        S.SettingRow {
            title: "Restart timeout"
            description: "How long Claude Desktop may take to start again."
            enabled: !backend.busy
            S.NumberField { value: page.s.launch_timeout_s; from: page.lim.launch_timeout_s[0]; to: page.lim.launch_timeout_s[1]
                            step: 10; unit: "s"; onCommitted: (v) => page.set("launch_timeout_s", v) }
        }
        S.SettingRow {
            title: "Final confirmation timeout"
            description: "Without your answer in this time, the switch ends as \"not confirmed\"."
            enabled: !backend.busy
            S.NumberField { value: page.s.final_confirm_timeout_s; from: page.lim.final_confirm_timeout_s[0]
                            to: page.lim.final_confirm_timeout_s[1]; step: 60; unit: "s"
                            onCommitted: (v) => page.set("final_confirm_timeout_s", v) }
        }
        S.SettingRow {
            title: "Claude Desktop command"
            description: "Empty: claude-desktop. Arguments are split on spaces; the path itself can't contain spaces."
            last: true
            enabled: !backend.busy
            S.Field { width: 260; mono: true; text: page.s.desktop_command; placeholderText: "claude-desktop"
                      onEditingFinished: if (text !== page.s.desktop_command) page.set("desktop_command", text) }
        }
    }

    // ---------------------------------------------------------------- notifications
    ColumnLayout {
        visible: page.section === "notifications"
        Layout.fillWidth: true
        spacing: 0
        S.InlineMessage {
            visible: !page.s.notifications_enabled
            Layout.bottomMargin: 8
            kind: "info"
            title: "Notifications are off"
            text: "Turn on Tray notifications under Tray to get any of these."
        }
        Repeater {
            model: [
                { key: "switch_started", title: "Switch started", text: "After you press Continue." },
                { key: "auth_required", title: "Sign-in required", text: "When it's time to sign in to the other account." },
                { key: "sync_completed", title: "Sessions synced", text: "With the number of sessions copied and the backup path." },
                { key: "switch_completed", title: "Switch completed", text: "Also when it ends as not confirmed." },
                { key: "switch_failed", title: "Switch failed", text: "With the stage it stopped at." },
                { key: "account_changed", title: "Active account changed", text: "When Claude Desktop reports another account." },
                { key: "usage_warning", title: "Usage warning", text: "When usage monitoring is available." },
                { key: "usage_reset", title: "Usage reset", text: "When usage monitoring is available." }
            ]
            delegate: S.SettingRow {
                required property var modelData
                required property int index
                title: modelData.title
                description: modelData.text
                last: index === 7
                enabled: page.s.notifications_enabled
                S.Toggle { value: page.s["notify_" + modelData.key]; onToggledTo: (on) => page.set("notify_" + modelData.key, on) }
            }
        }
    }

    // ---------------------------------------------------------------- integration
    ColumnLayout {
        visible: page.section === "integration"
        Layout.fillWidth: true
        spacing: 0
        GridLayout {
            Layout.fillWidth: true
            Layout.topMargin: 16
            columns: 2
            columnSpacing: 24; rowSpacing: 16
            S.KeyValue { Layout.fillWidth: true; label: "LAST SUCCESSFUL SYNC"
                         value: page.ov.lastSync ? page.ov.lastSync.when + ", " + page.ov.lastSync.summary : ""; placeholder: "None yet" }
            S.KeyValue { Layout.fillWidth: true; label: "CLAUDE DESKTOP"; mono: true; copyable: true
                         value: page.ov.paths ? page.ov.paths.desktop : "" }
            S.KeyValue { Layout.fillWidth: true; label: "CLAUDE DESKTOP DATA"; mono: true; copyable: true
                         value: page.ov.paths ? page.ov.paths.claudeData : ""; placeholder: "Not found" }
            RowLayout {
                Layout.fillWidth: true
                S.KeyValue { Layout.fillWidth: true; label: "CONFIGURATION"; mono: true; value: page.ov.paths ? page.ov.paths.config : "" }
                S.Btn { glyph: "folder"; kind: "ghost"; compact: true; Accessible.name: "Open the configuration folder"
                        onClicked: backend.openFolder("config") }
            }
            RowLayout {
                Layout.fillWidth: true
                S.KeyValue { Layout.fillWidth: true; label: "LOGS"; mono: true; value: page.ov.paths ? page.ov.paths.logs : "" }
                S.Btn { glyph: "folder"; kind: "ghost"; compact: true; Accessible.name: "Open the log folder"
                        onClicked: backend.openFolder("logs") }
            }
        }
    }

    // ---------------------------------------------------------------- advanced
    ColumnLayout {
        visible: page.section === "advanced"
        Layout.fillWidth: true
        spacing: 0
        S.SettingRow {
            title: "Debug logging"
            description: "More detail in the log. Secrets are masked either way."
            S.Toggle { value: page.s.debug_logging; onToggledTo: (on) => page.set("debug_logging", on) }
        }
        S.SettingRow {
            title: "Log retention"
            description: "Older log files kept after the current one fills up (512 KB each)."
            S.NumberField { value: page.s.log_retention; from: page.lim.log_retention[0]; to: page.lim.log_retention[1]
                            unit: "files"; onCommitted: (v) => page.set("log_retention", v) }
        }
        S.SettingRow {
            title: "Backup folder"
            description: "A verified copy of the sidebar folder is saved here before every sync and every restore. Manage them on the Backups page."
            RowLayout {
                spacing: 6
                Text { text: page.ov.paths ? page.ov.paths.backups : ""; color: S.Theme.textSecondary; font.pixelSize: S.Theme.fontSmall
                       font.family: S.Theme.monoFamily; elide: Text.ElideMiddle; Layout.maximumWidth: 240 }
                S.Btn { text: "Open"; compact: true; onClicked: backend.openFolder("backups") }
            }
        }
        S.SettingRow {
            title: "Export profiles and settings"
            description: "Names, descriptions, colours, icons, order, default, email labels and the preferences on these pages, as a JSON file. Never sign-in data or session contents."
            S.Btn { text: "Export…"; glyph: "download"; onClicked: exportDialog.open() }
        }
        S.SettingRow {
            title: "Import profiles and settings"
            description: "Shows what would change before anything does, and saves your current settings first. An import never links a profile to an account Claude Desktop hasn't reported on this computer."
            S.Btn { text: "Import…"; glyph: "upload"; onClicked: importDialog.open() }
        }
        S.SettingRow {
            title: "Export diagnostics"
            description: page.diagResult.length ? page.diagResult
                       : "Status, settings, recent switches and the log tail, for a bug report. No credentials; emails are masked and your home folder is shown as ~."
            S.Btn { text: "Review and export…"; glyph: "download"
                    onClicked: { diagPreview.text = backend.diagnosticsPreview(); diagModal.open() } }
        }
        S.SettingRow {
            title: "Reset preferences"
            description: "Every setting on this page back to its default. Accounts, history and start at login are kept."
            last: true
            S.Btn {
                text: "Reset…"; kind: "ghost"
                onClicked: ApplicationWindow.window.confirm("Reset all preferences?",
                    "Every setting goes back to its default. Your accounts, their profiles and the switch history are kept.",
                    "Reset", true, () => { backend.resetPreferences(); ApplicationWindow.window.toast("Preferences reset", "success") })
            }
        }
    }
    // ---------------------------------------------------------------- updates
    ColumnLayout {
        id: upd
        visible: page.section === "updates"
        objectName: "updatesSection"
        readonly property var u: backend.updateInfo
        readonly property bool busy: ["checking", "downloading", "installing"].indexOf(u.status) >= 0
        readonly property var statusText: ({
            never: "Not checked yet", checking: "Checking GitHub…", up_to_date: "Up to date",
            available: "Update available", no_release: "No release published yet", failed: "Check failed",
            downloading: "Downloading…", downloaded: "Downloaded and verified", installing: "Installing…",
            installed: "Installed: restart to use it", error: "Update failed" })
        readonly property color tone: u.status === "available" || u.status === "downloaded" || u.status === "installed"
                                      ? S.Theme.accent : u.status === "failed" || u.status === "error" ? S.Theme.danger
                                      : S.Theme.muted
        function act(e, ok) { if (e) ApplicationWindow.window.toast(e, "error"); else if (ok) ApplicationWindow.window.toast(ok, "info") }
        Layout.fillWidth: true
        spacing: 0
        S.SettingRow {
            title: "Claude Desktop Account Manager " + upd.u.current
            description: upd.u.message + (upd.u.checked ? "  ·  Last checked " + upd.u.checked : "")
            RowLayout {
                spacing: 8
                Rectangle { width: 8; height: 8; radius: 4; color: upd.tone }
                Text { text: upd.statusText[upd.u.status] || ""; color: upd.tone; font.pixelSize: S.Theme.fontSmall
                       font.weight: Font.DemiBold }
                S.Btn { text: "Check now"; glyph: "refresh"; enabled: !upd.busy; onClicked: upd.act(backend.checkForUpdates()) }
            }
        }
        S.SettingRow {
            visible: !!upd.u.latest
            title: "Latest release: " + upd.u.latest
            description: (upd.u.published ? "Published " + upd.u.published : "")
                       + (upd.u.size ? "  ·  AppImage, " + upd.u.size : "  ·  no Linux AppImage in this release")
            RowLayout {
                spacing: 8
                S.Btn { text: "Release notes"; kind: "ghost"; enabled: !!upd.u.notes; onClicked: notesModal.open() }
                S.Btn { text: "Open on GitHub"; glyph: "external"; kind: "ghost"; onClicked: backend.openUrl(upd.u.page) }
            }
        }
        S.SettingRow {
            visible: upd.u.status === "available" || upd.u.status === "downloading" || upd.u.status === "downloaded"
                     || upd.u.status === "installing" || upd.u.status === "installed" || (upd.u.status === "error" && !!upd.u.latest)
            title: upd.u.status === "installed" ? "Ready" : upd.u.status === "downloaded" ? "Verified download" : "Get the update"
            description: upd.u.status === "downloading" ? Math.round(upd.u.progress * 100) + "% downloaded"
                       : upd.u.status === "installed" ? "Account Manager " + upd.u.installed + " replaced the AppImage; the previous one is kept next to it. Restart to use it."
                       : upd.u.status === "downloaded" ? (upd.u.appimage
                            ? "Saved to " + upd.u.downloaded + ". Its checksum matches the release."
                            : "Saved to " + upd.u.downloaded + ". Its checksum matches the release. This copy of Account Manager doesn't run from an AppImage, so install it yourself: see the release page.")
                       : !upd.u.hasAsset ? "This release has no verifiable Linux AppImage. Download it from the release page."
                       : "Downloads the " + upd.u.size + " AppImage to your Downloads folder and checks it against the release's SHA-256 checksum."
            last: true
            RowLayout {
                spacing: 8
                S.Btn { visible: upd.u.status === "downloaded"; text: "Show file"; kind: "ghost"; onClicked: backend.showDownloaded(upd.u.downloaded) }
                S.Btn { visible: upd.u.status === "available" || upd.u.status === "error" || upd.u.status === "downloading"
                        text: "Download"; glyph: "download"; kind: "primary"; enabled: upd.u.hasAsset && !upd.busy
                        onClicked: upd.act(backend.downloadUpdate()) }
                S.Btn { visible: upd.u.status === "downloaded" && upd.u.appimage; text: "Install…"; kind: "primary"
                        onClicked: ApplicationWindow.window.confirm("Install Account Manager " + upd.u.latest + "?",
                            "The AppImage you are running is replaced by the verified download; the current version is kept "
                            + "next to it with \".previous\" added to its name. Your settings, profiles and backups are not touched. "
                            + "Account Manager keeps running until you restart it.", "Install", false,
                            () => upd.act(backend.installUpdate())) }
                S.Btn { visible: upd.u.status === "installed"; text: "Restart now"; kind: "primary"
                        onClicked: upd.act(backend.restartAfterUpdate()) }
            }
        }
        S.SectionTitle { text: "Automatic checks"; Layout.topMargin: 18 }
        S.SettingRow {
            title: "Check for updates once a day"
            description: "Asks GitHub for the list of Account Manager releases. Nothing about you or your accounts is sent, and nothing is downloaded until you choose to."
            S.Toggle { value: page.s.update_check; onToggledTo: (on) => page.set("update_check", on) }
        }
        S.SettingRow {
            title: "Include test versions"
            description: "Also offer prereleases. They may have bugs."
            last: true
            S.Toggle { value: page.s.update_prereleases; onToggledTo: (on) => page.set("update_prereleases", on) }
        }
    }
    S.Modal {
        id: notesModal
        objectName: "notesModal"
        title: "What's new in Account Manager " + (backend.updateInfo.latest || "")
        subtitle: backend.updateInfo.published ? "Published " + backend.updateInfo.published : ""
        width: Math.min(620, (parent ? parent.width : 620) - 48)
        ScrollView {
            Layout.fillWidth: true
            Layout.preferredHeight: Math.min(360, notesText.implicitHeight + 8)
            clip: true
            Text { id: notesText; width: parent.width; text: backend.updateInfo.notes || ""; textFormat: Text.MarkdownText
                   wrapMode: Text.Wrap; color: S.Theme.textSecondary; font.pixelSize: S.Theme.fontBody
                   onLinkActivated: (link) => backend.openUrl(link) }
        }
        footerItems: [
            S.Btn { text: "Open on GitHub"; glyph: "external"; kind: "ghost"; onClicked: backend.openUrl(backend.updateInfo.page) },
            Item { Layout.fillWidth: true },
            S.Btn { text: "Close"; kind: "primary"; onClicked: notesModal.close() }
        ]
    }

    // ---------------------------------------------------------------- about
    ColumnLayout {
        visible: page.section === "about"
        objectName: "aboutSection"
        Layout.fillWidth: true
        spacing: 18
        RowLayout {
            Layout.topMargin: 8
            spacing: 16
            Image { source: "images/app-icon.svg"; sourceSize: Qt.size(128, 128); Layout.preferredWidth: 64
                    Layout.preferredHeight: 64; Accessible.name: "Claude Desktop Account Manager icon" }
            ColumnLayout {
                spacing: 3
                Text { text: "Claude Desktop Account Manager"; color: S.Theme.text; font.pixelSize: S.Theme.fontDisplay
                       font.weight: Font.DemiBold }
                Text { text: "Profiles, switching and backups for Claude Desktop  ·  version " + (page.ov.about ? page.ov.about.version : ""); color: S.Theme.muted
                       font.pixelSize: S.Theme.fontSmall }
            }
        }
        Text {
            Layout.fillWidth: true; wrapMode: Text.Wrap; lineHeight: 1.25
            color: S.Theme.textSecondary; font.pixelSize: S.Theme.fontBody
            text: "Keeps profiles for your Claude Desktop accounts and walks you through switching between them: you "
                + "sign in, it checks the account, restarts Claude Desktop and brings your sessions along, with a verified "
                + "backup before anything in Desktop's session list changes."
        }
        Text {
            Layout.fillWidth: true; wrapMode: Text.Wrap
            color: S.Theme.muted; font.pixelSize: S.Theme.fontSmall
            text: "An independent, unofficial tool. Not affiliated with, endorsed by or supported by Anthropic. "
                + "Claude is a trademark of Anthropic, used here only to say which app this works with."
        }
        GridLayout {
            Layout.fillWidth: true
            columns: 2; columnSpacing: 24; rowSpacing: 14
            S.KeyValue { Layout.fillWidth: true; label: "SUPPORTED"; value: "Linux (tested on Arch with Hyprland). Windows and macOS: not yet" }
            S.KeyValue { Layout.fillWidth: true; label: "RUNNING ON"; value: page.ov.about ? page.ov.about.platform : "" }
            S.KeyValue { Layout.fillWidth: true; label: "BUILT WITH"
                         value: page.ov.about ? "Python " + page.ov.about.python + ", Qt for Python (PySide6) " + page.ov.about.qt : "" }
            S.KeyValue { Layout.fillWidth: true; label: "LICENSE"; value: "No license chosen yet" }
            S.KeyValue { Layout.fillWidth: true; label: "FONTS"; value: "Inter and Noto Sans Mono (SIL Open Font License 1.1)" }
            S.KeyValue { Layout.fillWidth: true; label: "PROJECT"; value: "Not published yet" }
        }
        RowLayout {
            spacing: 8
            S.Btn { text: "Show introduction"; onClicked: ApplicationWindow.window.showIntro() }
            S.Btn { text: "Open log folder"; glyph: "folder"; kind: "ghost"; onClicked: backend.openFolder("logs") }
        }
    }
    Item { implicitHeight: 16 }

    FileDialog {
        id: exportDialog
        title: "Export profiles and settings"
        fileMode: FileDialog.SaveFile
        nameFilters: ["JSON files (*.json)"]
        defaultSuffix: "json"
        currentFolder: StandardPaths.standardLocations(StandardPaths.DocumentsLocation)[0]
        selectedFile: currentFolder + "/claude-desktop-account-manager-profiles.json"
        onAccepted: { const e = backend.exportProfiles(selectedFile.toString())
                      ApplicationWindow.window.toast(e || "Profiles and settings exported", e ? "error" : "success") }
    }
    FileDialog {
        id: importDialog
        title: "Import profiles and settings"
        fileMode: FileDialog.OpenFile
        nameFilters: ["JSON files (*.json)"]
        currentFolder: StandardPaths.standardLocations(StandardPaths.DocumentsLocation)[0]
        onAccepted: { importModal.preview = backend.previewImport(selectedFile.toString()); importModal.open() }
    }
    S.Modal {
        id: importModal
        objectName: "importModal"
        property var preview: ({ error: "", lines: [] })
        title: "Import profiles and settings"
        subtitle: preview.error ? "" : "This is what would change. Your current settings are saved first."
        S.InlineMessage { visible: !!importModal.preview.error; Layout.fillWidth: true; kind: "danger"
                          title: importModal.preview.error || "" }
        Repeater {
            model: importModal.preview.lines || []
            delegate: Text { required property string modelData; text: "•  " + modelData; color: S.Theme.textSecondary
                             font.pixelSize: S.Theme.fontSmall; wrapMode: Text.Wrap; Layout.fillWidth: true }
        }
        footerItems: [
            Item { Layout.fillWidth: true },
            S.Btn { text: "Cancel"; onClicked: importModal.close() },
            S.Btn { text: "Import"; kind: "primary"; enabled: !importModal.preview.error && !!importModal.preview.changes
                    onClicked: { const e = backend.applyImport(); importModal.close()
                                 ApplicationWindow.window.toast(e ? "Imported, with problems: " + e : "Imported", e ? "error" : "success") } }
        ]
    }
    S.Modal {
        id: diagModal
        objectName: "diagModal"
        title: "Diagnostics report"
        subtitle: "This is the whole file. Nothing is sent anywhere; it is saved in the app's folder for you to share."
        width: Math.min(720, (parent ? parent.width : 720) - 48)
        ScrollView {
            Layout.fillWidth: true
            Layout.preferredHeight: 320
            clip: true
            TextArea { id: diagPreview; readOnly: true; wrapMode: TextEdit.NoWrap; font.family: S.Theme.monoFamily
                       font.pixelSize: S.Theme.fontCaption; color: S.Theme.textSecondary
                       background: Rectangle { color: S.Theme.field; radius: S.Theme.radiusSmall } }
        }
        footerItems: [
            Item { Layout.fillWidth: true },
            S.Btn { text: "Cancel"; onClicked: diagModal.close() },
            S.Btn { text: "Save"; kind: "primary"; onClicked: { page.diagResult = backend.exportDiagnostics(); diagModal.close() } }
        ]
    }
}
