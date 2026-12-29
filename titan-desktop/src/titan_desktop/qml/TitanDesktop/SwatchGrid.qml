import QtQuick
import QtQuick.Controls
import TitanDesktop

// A palette as a grid of its colours, 16 to a row. Click one (or use the arrow keys) to choose
// it; a dot marks an entry with a job of its own, a bar one the game cycles.
Item {
    id: root
    property var colors: []
    property var frame: ({})   // {index: colour} shown instead, while the colours cycle
    property var marked: ({})  // {index: true}: entries that aren't plain colours
    property var cycles: []    // [{start, end, name}]
    property int current: 0
    property int columns: 16
    readonly property int rows: Math.ceil(colors.length / columns)
    readonly property int cell: Math.floor(width / columns)

    implicitHeight: rows * cell
    activeFocusOnTab: true

    function cycling(index) { return cycles.some(c => index >= c.start && index <= c.end) }
    function ink(color) {  // black or white, whichever reads on *color*
        const c = Qt.color(color)
        return c.r * 0.299 + c.g * 0.587 + c.b * 0.114 > 0.5 ? "#000000" : "#ffffff"
    }
    function indexAt(x, y) {
        const column = Math.floor(x / cell), index = Math.floor(y / cell) * columns + column
        return cell > 0 && column < columns && index < colors.length ? index : -1
    }
    function move(event, by) {
        const next = current + by
        if (next >= 0 && next < colors.length) current = next
        event.accepted = true
    }
    Keys.onLeftPressed: (event) => move(event, -1)
    Keys.onRightPressed: (event) => move(event, 1)
    Keys.onUpPressed: (event) => move(event, -columns)
    Keys.onDownPressed: (event) => move(event, columns)

    Grid {
        columns: root.columns
        Repeater {
            model: root.colors
            Rectangle {
                id: swatch
                required property int index
                required property var modelData
                width: root.cell; height: root.cell
                color: root.frame[index] || modelData
                Rectangle {
                    visible: !!root.marked[swatch.index]
                    anchors { right: parent.right; top: parent.top; margins: 4 }
                    width: 5; height: 5; radius: 3
                    color: root.ink(swatch.color)
                }
                Rectangle {
                    visible: root.cycling(swatch.index)
                    anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: 3 }
                    height: 2
                    color: root.ink(swatch.color)
                }
            }
        }
    }
    Rectangle {  // the chosen colour: white in black, so it shows on any
        visible: root.current < root.colors.length
        x: root.current % root.columns * root.cell - 1
        y: Math.floor(root.current / root.columns) * root.cell - 1
        width: root.cell + 2; height: root.cell + 2
        color: "transparent"
        border { color: "#000000"; width: 1 }
        Rectangle {
            anchors { fill: parent; margins: 1 }
            color: "transparent"
            border { color: "#ffffff"; width: root.activeFocus ? 3 : 2 }
        }
    }
    MouseArea {
        id: mouse
        anchors.fill: parent
        hoverEnabled: true
        readonly property int over: containsMouse ? root.indexAt(mouseX, mouseY) : -1
        onPressed: (event) => {  // a touch presses without hovering first
            root.forceActiveFocus()
            const index = root.indexAt(event.x, event.y)
            if (index >= 0) root.current = index
        }
        ToolTip {
            visible: mouse.over >= 0
            delay: 300
            x: mouse.mouseX + 14; y: mouse.mouseY + 18
            text: mouse.over >= 0 ? mouse.over + " · " + (root.colors[mouse.over] || "").toUpperCase() : ""
        }
    }
}
