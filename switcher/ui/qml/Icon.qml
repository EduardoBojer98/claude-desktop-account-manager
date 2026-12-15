import QtQuick
import QtQuick.Shapes
import "." as S

// Line icons on a 24-unit grid, drawn as paths so they stay crisp at any size and take any colour.
Item {
    id: root
    property string name: ""
    property color color: S.Theme.textSecondary
    property real size: 16
    property real stroke: 1.6
    implicitWidth: size
    implicitHeight: size

    readonly property var paths: ({
        "overview": "M4 4h7v7H4z M13 4h7v4h-7z M13 10h7v10h-7z M4 13h7v7H4z",
        "accounts": "M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8z M2.5 21v-.5a6 6 0 0 1 6-6h1a6 6 0 0 1 6 6v.5 M16 3.6a4 4 0 0 1 0 7.3 M21.5 21v-.5a6 6 0 0 0-3.5-5.4",
        "usage": "M5 20v-7 M12 20V5 M19 20v-10",
        "history": "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z M12 7.5V12l3 2",
        "settings": "M4 6h9 M17 6h3 M15 4v4 M4 12h3 M11 12h9 M9 10v4 M4 18h11 M19 18h1 M17 16v4",
        "plus": "M12 5v14 M5 12h14",
        "check": "M5 12.5l4.5 4.5L19 7",
        "x": "M6.5 6.5l11 11 M17.5 6.5l-11 11",
        "alert": "M12 3.5l9 16H3z M12 10v4 M12 17h.01",
        "info": "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z M12 11v5.5 M12 7.5h.01",
        "question": "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z M9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.6.3-1 .9-1 1.6v.6 M12 17h.01",
        "minus": "M6 12h12",
        "chevron-right": "M9.5 6l6 6-6 6",
        "chevron-down": "M6 9.5l6 6 6-6",
        "grip": "M9 6h.01 M15 6h.01 M9 12h.01 M15 12h.01 M9 18h.01 M15 18h.01",
        "star": "M12 3.8l2.5 5.1 5.6.8-4 4 .9 5.6-5-2.6-5 2.6.9-5.6-4-4 5.6-.8z",
        "trash": "M4.5 7h15 M10 11v6 M14 11v6 M6.5 7l1 13h9l1-13 M9.5 7V4h5v3",
        "edit": "M4 20h4.5L19 9.5 14.5 5 4 15.5z M12.5 7l4.5 4.5",
        "refresh": "M19.5 10.5A7.5 7.5 0 0 0 5.6 7.5 M4.5 3.5v4h4 M4.5 13.5a7.5 7.5 0 0 0 13.9 3 M19.5 20.5v-4h-4",
        "swap": "M7 7.5h13 M16.5 4l3.5 3.5-3.5 3.5 M17 16.5H4 M7.5 13L4 16.5 7.5 20",
        "copy": "M9 9h11v11H9z M5 15H4V4h11v1",
        "folder": "M3.5 6.5h6l2 2h9v10.5h-17z",
        "link": "M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1 M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1",
        "desktop": "M3.5 4.5h17v11h-17z M8.5 19.5h7 M12 15.5v4",
        "external": "M14 4h6v6 M20 4l-9 9 M18 14v6H4V6h6",
        "power": "M12 3.5v8 M7 6.5a7.5 7.5 0 1 0 10 0",
        "download": "M12 4v11 M7.5 10.5L12 15l4.5-4.5 M5 19.5h14",
        "upload": "M12 15V4 M7.5 8.5L12 4l4.5 4.5 M5 19.5h14",
        "backup": "M4 5h16v4H4z M5.5 9v10h13V9 M10 13h4",
        "verified": "M12 3l7.5 3v5.5c0 4.4-3.2 8-7.5 9.5-4.3-1.5-7.5-5.1-7.5-9.5V6z M8.8 12l2.3 2.3 4.2-4.3",
        // profile icons
        "person": "M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8z M4.5 20.5a7.5 7.5 0 0 1 15 0",
        "briefcase": "M3.5 8h17v11.5h-17z M8.5 8V5h7v3 M3.5 13h17",
        "code": "M8 7.5L3.5 12 8 16.5 M16 7.5l4.5 4.5-4.5 4.5 M13.5 5l-3 14",
        "home": "M3.5 11L12 3.8l8.5 7.2 M5.5 9.5v10h13v-10 M10 19.5v-5h4v5",
        "shield": "M12 3l7.5 3v5.5c0 4.4-3.2 8-7.5 9.5-4.3-1.5-7.5-5.1-7.5-9.5V6z",
        "flask": "M9 3.5h6 M10 3.5v6L5 18.2a1.8 1.8 0 0 0 1.6 2.3h10.8a1.8 1.8 0 0 0 1.6-2.3L14 9.5v-6 M7.2 14.5h9.6",
        "rocket": "M9 15l-3-3c1.5-4.5 5-8 11-8.5-.5 6-4 9.5-8 11.5z M6 12H3.5l2-3.5H9 M12 18v2.5l3.5-2V15 M5.5 16c-1 1-1.5 3-1.5 4 1 0 3-.5 4-1.5 M14.5 9.5h.01",
        "book": "M4.5 5.5A2 2 0 0 1 6.5 3.5h13v14h-13a2 2 0 0 0-2 2z M4.5 19.5a2 2 0 0 0 2 2h13v-4",
        "heart": "M12 20s-7.5-4.6-7.5-10.2A4.3 4.3 0 0 1 12 7.2a4.3 4.3 0 0 1 7.5 2.6C19.5 15.4 12 20 12 20z",
        "bolt": "M13 3L5.5 13H11l-1 8 7.5-10H12z",
        "globe": "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z M3 12h18 M12 3c2.4 2.5 3.5 5.5 3.5 9s-1.1 6.5-3.5 9 M12 3C9.6 5.5 8.5 8.5 8.5 12s1.1 6.5 3.5 9"
    })

    Shape {
        width: 24; height: 24
        anchors.centerIn: parent
        scale: root.size / 24
        preferredRendererType: Shape.CurveRenderer
        ShapePath {
            strokeColor: root.color
            strokeWidth: root.stroke * 24 / root.size
            fillColor: "transparent"
            capStyle: ShapePath.RoundCap
            joinStyle: ShapePath.RoundJoin
            PathSvg { path: root.paths[root.name] || "" }
        }
    }
}
