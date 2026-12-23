import QtQuick

// Scrolls `view` so the control that has keyboard focus stays visible.
Item {
    id: f
    property Flickable view
    readonly property Item focused: Window.activeFocusItem
    onFocusedChanged: {
        let p = focused
        while (p && p !== view.contentItem) p = p.parent
        if (!p || focused.height > view.height) return
        const y = focused.mapToItem(view.contentItem, 0, 0).y
        if (y < view.contentY) view.contentY = Math.max(0, y - 16)
        else if (y + focused.height > view.contentY + view.height)
            view.contentY = Math.min(Math.max(0, view.contentHeight - view.height), y + focused.height + 16 - view.height)
    }
}
