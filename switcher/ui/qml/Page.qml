import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "." as S

// Scrolling page body with a readable maximum width.
ScrollView {
    id: p
    default property alias content: col.data
    property int maxWidth: 900
    contentWidth: availableWidth
    clip: true
    ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
    ColumnLayout {
        id: col
        x: 32
        width: Math.min(p.availableWidth - 56, p.maxWidth)
        spacing: 22
        Item { implicitHeight: 2 }
    }
}
