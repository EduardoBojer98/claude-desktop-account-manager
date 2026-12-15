import QtQuick
import QtQuick.Controls.Basic
import "." as S

// Hover hint for icon-only buttons.
ToolTip {
    id: tip
    visible: parent.hovered === true
    delay: 500
    contentItem: Text { text: tip.text; color: S.Theme.text; font.pixelSize: S.Theme.fontCaption + 1 }
    background: Rectangle { color: S.Theme.raised; radius: S.Theme.radiusSmall; border.width: 1; border.color: S.Theme.borderStrong }
}
