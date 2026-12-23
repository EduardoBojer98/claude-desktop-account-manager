import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "." as S

// Whole number with a unit. Commits on Enter, focus loss or the step buttons; shows the saved value after.
RowLayout {
    id: n
    property int value: 0
    property int from: 0
    property int to: 100000
    property int step: 1
    property string unit: ""
    property string label: ""
    signal committed(int v)
    spacing: 6

    function commit(v) {
        v = Math.max(n.from, Math.min(n.to, v))
        if (v !== n.value) n.committed(v)
        input.text = Qt.binding(() => String(n.value))
    }
    S.Btn { glyph: "minus"; compact: true; enabled: n.enabled && n.value > n.from; onClicked: n.commit(n.value - n.step)
            Accessible.name: "Decrease " + n.label }
    S.Field {
        id: input
        Accessible.name: n.label + (n.unit.length ? ", " + n.unit : "")
        Layout.preferredWidth: 72
        horizontalAlignment: Text.AlignRight
        text: String(n.value)
        validator: IntValidator { bottom: 0; top: 1000000 }
        onEditingFinished: n.commit(parseInt(text) || n.from)
    }
    S.Btn { glyph: "plus"; compact: true; enabled: n.enabled && n.value < n.to; onClicked: n.commit(n.value + n.step)
            Accessible.name: "Increase " + n.label }
    Text { visible: n.unit.length > 0; text: n.unit; color: S.Theme.muted; font.pixelSize: S.Theme.fontSmall }
}
