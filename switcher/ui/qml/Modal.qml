import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "." as S

// Centered dialog over a scrim. Content goes in the body; buttons in `footer` (a RowLayout).
Popup {
    id: d
    property string title: ""
    property string subtitle: ""
    default property alias body: content.data
    property alias footerItems: foot.data
    parent: Overlay.overlay
    anchors.centerIn: parent
    width: Math.min(520, (parent ? parent.width : 520) - 48)
    modal: true
    focus: true
    padding: 0
    closePolicy: Popup.CloseOnEscape
    Overlay.modal: Rectangle { color: S.Theme.scrim; Behavior on opacity { NumberAnimation { duration: S.Theme.durBase } } }
    enter: Transition { ParallelAnimation {
        NumberAnimation { property: "opacity"; from: 0; to: 1; duration: S.Theme.durBase; easing.type: Easing.OutCubic }
        NumberAnimation { property: "scale"; from: 0.98; to: 1; duration: S.Theme.durBase; easing.type: Easing.OutCubic } } }
    exit: Transition { NumberAnimation { property: "opacity"; from: 1; to: 0; duration: S.Theme.durFast } }
    background: Rectangle { color: S.Theme.raised; radius: 8; border.width: 1; border.color: S.Theme.borderStrong }

    height: Math.min(implicitHeight, (parent ? parent.height : implicitHeight) - 32)   // the body scrolls; the buttons stay

    contentItem: ColumnLayout {
        spacing: 0
        Accessible.role: Accessible.Dialog
        Accessible.name: d.title
        ColumnLayout {
            Layout.fillWidth: true
            Layout.margins: 20
            Layout.bottomMargin: 10
            spacing: 4
            Text { text: d.title; color: S.Theme.text; font.pixelSize: S.Theme.fontTitle + 1; font.weight: Font.DemiBold
                   Layout.fillWidth: true; wrapMode: Text.Wrap; Accessible.role: Accessible.Heading }
            Text { visible: d.subtitle.length > 0; text: d.subtitle; color: S.Theme.muted; font.pixelSize: S.Theme.fontSmall
                   Layout.fillWidth: true; wrapMode: Text.Wrap }
        }
        Flickable {
            id: view
            Layout.fillWidth: true
            Layout.fillHeight: true
            implicitHeight: content.implicitHeight + 8
            contentHeight: content.implicitHeight + 8
            boundsBehavior: Flickable.StopAtBounds
            clip: contentHeight > height
            ScrollBar.vertical: ScrollBar { policy: view.contentHeight > view.height ? ScrollBar.AlwaysOn : ScrollBar.AlwaysOff }
            S.FollowFocus { view: view }
            ColumnLayout { id: content; x: 20; y: 4; width: view.width - 40; spacing: 12 }
        }
        Rectangle { Layout.fillWidth: true; Layout.topMargin: 14; height: 1; color: S.Theme.border }
        RowLayout { id: foot; Layout.fillWidth: true; Layout.margins: 14; Layout.leftMargin: 20; spacing: 8 }
    }
}
