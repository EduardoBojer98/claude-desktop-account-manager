import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "." as S

// Scrolling page body with a readable maximum width.
ScrollView {
    id: p
    default property alias content: col.data
    property int maxWidth: 900
    readonly property bool narrow: col.width < 720     // near the minimum window size: pages drop their least useful column
    contentWidth: availableWidth
    contentHeight: col.implicitHeight       // not worked out by itself with more than one child
    clip: true
    ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
    S.FollowFocus { view: p.contentItem }
    ColumnLayout {
        id: col
        x: 32
        width: Math.min(p.availableWidth - 56, p.maxWidth)
        spacing: 22
        Item { implicitHeight: 2 }
    }
}
