import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "." as S

// First run: three short pages on what the app does and what it can't do. Skippable; reopened from About.
S.Modal {
    id: o
    objectName: "onboarding"
    property int step: 0
    readonly property var steps: [
        { glyph: "accounts", title: "One place for your Claude Desktop accounts",
          text: "Give each account a name, colour and icon. The app recognises which account Claude Desktop is "
              + "using from Desktop's own local files, so a profile is linked to the real account only when Desktop reports it.",
          points: ["Profiles are yours to change; the account identity always comes from Claude Desktop.",
                   "Usage is shown only when a reliable source exists. Nothing is estimated."] },
        { glyph: "swap", title: "You sign in, the app does the rest",
          text: "Claude Desktop has no supported way for another app to change its account, so you sign out and "
              + "sign in yourself. The app waits, checks it is the account you chose, then closes and reopens Desktop.",
          points: ["Closing Claude Desktop ends the Code-tab sessions open in it.",
                   "Nothing is forced: you are asked before Desktop is ever force-closed.",
                   "At the end you confirm what Desktop shows. The app never claims a sign-in it can't see."] },
        { glyph: "backup", title: "Your sessions stay safe",
          text: "After a switch, the other account's sessions are added to Desktop's sidebar. Before that, the whole "
              + "session list is saved and checked file by file.",
          points: ["Existing entries are never changed or deleted; conversations in ~/.claude are never touched.",
                   "Every backup can be inspected and restored from the Backups page."] }
    ]
    readonly property var cur: steps[step]
    function finish() { backend.setSetting("onboarding_done", true); o.close() }
    function show() { o.step = 0; o.open() }

    title: cur.title
    width: Math.min(540, (parent ? parent.width : 540) - 48)
    closePolicy: Popup.CloseOnEscape
    onClosed: if (!backend.settings.onboarding_done) backend.setSetting("onboarding_done", true)

    RowLayout {
        Layout.fillWidth: true
        spacing: 16
        Rectangle {
            Layout.alignment: Qt.AlignTop
            width: 44; height: 44; radius: 10
            color: S.Theme.tint(S.Theme.accent, 0.14)
            S.Icon { anchors.centerIn: parent; name: o.cur.glyph; size: 22; color: S.Theme.accentStrong }
        }
        ColumnLayout {
            Layout.fillWidth: true
            spacing: 10
            Text { text: o.cur.text; color: S.Theme.textSecondary; font.pixelSize: S.Theme.fontBody; wrapMode: Text.Wrap
                   Layout.fillWidth: true; lineHeight: 1.25 }
            Repeater {
                model: o.cur.points
                delegate: RowLayout {
                    required property string modelData
                    Layout.fillWidth: true
                    spacing: 8
                    S.Icon { Layout.alignment: Qt.AlignTop; Layout.topMargin: 2; name: "check"; size: 14; stroke: 2
                             color: S.Theme.accent }
                    Text { text: modelData; color: S.Theme.text; font.pixelSize: S.Theme.fontSmall; wrapMode: Text.Wrap
                           Layout.fillWidth: true; lineHeight: 1.2 }
                }
            }
        }
    }

    footerItems: [
        Row {
            spacing: 6
            Layout.alignment: Qt.AlignVCenter
            Repeater {
                model: o.steps.length
                delegate: Rectangle { required property int index; width: index === o.step ? 16 : 6; height: 6; radius: 3
                                      color: index === o.step ? S.Theme.accent : S.Theme.borderStrong
                                      Behavior on width { NumberAnimation { duration: S.Theme.durFast } } }
            }
            Accessible.name: "Page " + (o.step + 1) + " of " + o.steps.length
        },
        Item { Layout.fillWidth: true },
        S.Btn { text: "Skip"; kind: "ghost"; visible: o.step < o.steps.length - 1; onClicked: o.finish() },
        S.Btn { text: "Back"; visible: o.step > 0; onClicked: o.step-- },
        S.Btn { text: o.step < o.steps.length - 1 ? "Next" : "Get started"; kind: "primary"; focus: true
                onClicked: o.step < o.steps.length - 1 ? o.step++ : o.finish() }
    ]
}
