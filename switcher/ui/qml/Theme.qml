pragma Singleton
import QtQuick

// Design tokens for every window. One accent, two palettes; "system" follows the desktop colour scheme.
QtObject {
    id: t
    property string mode: "dark"             // dark | light | system
    readonly property bool dark: mode === "dark" || (mode === "system" && Qt.styleHints.colorScheme !== Qt.ColorScheme.Light)

    // surfaces
    readonly property color bg: dark ? "#16171A" : "#F7F7F5"
    readonly property color sidebar: dark ? "#111214" : "#EEEEEB"
    readonly property color surface: dark ? "#1C1D21" : "#FFFFFF"
    readonly property color raised: dark ? "#212328" : "#FFFFFF"
    readonly property color field: dark ? "#24262B" : "#FFFFFF"
    readonly property color hover: dark ? "#23252A" : "#E9E9E5"
    readonly property color selected: dark ? "#26292E" : "#E3E4DF"
    readonly property color border: dark ? "#2B2D33" : "#DDDDD8"
    readonly property color borderStrong: dark ? "#3A3D44" : "#C9C9C3"
    readonly property color borderFocus: accent
    readonly property color scrim: dark ? "#99000000" : "#55000000"
    // text
    readonly property color text: dark ? "#ECEDEE" : "#1B1C1E"
    readonly property color textSecondary: dark ? "#B0B3B9" : "#4C5056"
    readonly property color muted: dark ? "#959AA2" : "#5F636B"          // 4.5:1 or more, also on hover and selected
    readonly property color placeholder: dark ? "#8A8E96" : "#6E727A"
    // status
    readonly property color accent: dark ? "#5A8F7B" : "#3E7A63"
    readonly property color accentStrong: dark ? "#7DB59D" : "#2F6852"   // accent as text
    readonly property color accentText: dark ? "#0F1311" : "#FFFFFF"   // text on accent fill
    readonly property color danger: dark ? "#E5534B" : "#C4382E"
    readonly property color warning: dark ? "#E0A23A" : "#9A6400"
    readonly property color info: dark ? "#7FA6E6" : "#3B66B5"

    // layout
    readonly property int unit: 4
    readonly property int radius: 6
    readonly property int radiusSmall: 4
    readonly property int fieldHeight: 32
    readonly property int rowHeight: 52

    // type
    readonly property string fontFamily: Qt.application.font.family   // bundled Inter (app.load_fonts)
    readonly property string monoFamily: "Noto Sans Mono"
    readonly property int fontDisplay: 20
    readonly property int fontTitle: 15
    readonly property int fontBody: 13
    readonly property int fontSmall: 12
    readonly property int fontCaption: 11

    // motion
    readonly property int durFast: 120
    readonly property int durBase: 180

    function tint(c, a) { return Qt.rgba(c.r, c.g, c.b, a) }
    function stateColor(state) {
        return state === "active" ? accent : state === "available" ? textSecondary
             : state === "unregistered" ? muted : warning
    }
}
