import QtQuick
import QtQuick.Controls
import TitanDesktop

// A set's pictures as thumbnails, to pick what to look at and what to export. Selecting works as
// in Explorer: click, Ctrl, Shift, Ctrl+A and the arrow keys. `source` is the backend's EntryList.
GridView {
    id: grid
    property var source
    property string images: ""  // the address the set's pictures are under; "" = none yet
    property bool reading: false
    property string emptyText: ""
    property int maxZoom: 3
    property color accent: Theme.titan

    readonly property int columns: Math.max(1, Math.floor((width - 14) / 88))
    readonly property int current: source ? source.currentRow : -1
    readonly property bool named: !!source && source.named
    onCurrentChanged: if (current >= 0) positionViewAtIndex(current, GridView.Contain)

    clip: true
    model: source
    cellWidth: Math.floor((width - 14) / columns)  // the scroll bar has its own strip
    cellHeight: named ? 110 : 94
    cacheBuffer: 0
    reuseItems: true
    activeFocusOnTab: true
    keyNavigationEnabled: false  // the selection moves, and the grid follows it
    boundsBehavior: Flickable.StopAtBounds
    ScrollBar.vertical: ListBar {}

    Keys.onPressed: (event) => {
        const page = Math.max(1, Math.floor(height / cellHeight) - 1) * columns
        const steps = {
            [Qt.Key_Left]: -1, [Qt.Key_Right]: 1, [Qt.Key_Up]: -columns, [Qt.Key_Down]: columns,
            [Qt.Key_PageUp]: -page, [Qt.Key_PageDown]: page, [Qt.Key_Home]: -count, [Qt.Key_End]: count
        }
        if (event.key === Qt.Key_A && event.modifiers & Qt.ControlModifier) source.selectAll()
        else if (event.key in steps) {
            const step = steps[event.key]
            // Up in the first row and Down in the last stay where they are.
            if (Math.abs(step) !== columns || columns === 1 || (current + step >= 0 && current + step < count))
                source.move(step, !!(event.modifiers & Qt.ShiftModifier))
        } else return
        event.accepted = true
    }

    delegate: Item {
        id: cell
        required property int index
        required property var entry  // number, name, chosen, amount (how many frames), note
        readonly property bool current: grid.activeFocus && index === grid.current
        width: grid.cellWidth
        height: grid.cellHeight
        Rectangle {
            anchors { fill: parent; margins: 2 }
            radius: Theme.radius
            color: cell.entry.chosen ? Theme.alpha(grid.accent, 0.22)
                 : mouse.containsMouse ? Theme.alpha("#ffffff", 0.05) : "transparent"
            border.color: cell.current ? Theme.alpha(grid.accent, 0.8) : "transparent"
            Rectangle {
                id: box
                anchors { top: parent.top; horizontalCenter: parent.horizontalCenter; topMargin: 5 }
                width: 66; height: 66
                radius: 4
                color: Theme.pictureBg
                PictureImage {
                    anchors { fill: parent; margins: 1 }
                    maxZoom: grid.maxZoom
                    source: grid.images ? grid.images + "/" + cell.entry.number + "/first" : ""
                }
            }
            Label {
                anchors { left: parent.left; right: parent.right; top: box.bottom; margins: 4; topMargin: 2 }
                horizontalAlignment: Text.AlignHCenter
                elide: Text.ElideRight
                wrapMode: Text.WrapAnywhere  // without wrapping, Qt cuts only a single line short
                maximumLineCount: grid.named ? 2 : 1
                text: grid.named ? cell.entry.number + "\n" + (cell.entry.name || " ") : cell.entry.number
                font.pixelSize: 11
                color: cell.entry.chosen ? Theme.text : Theme.textSecondary
            }
        }
        MouseArea {
            id: mouse
            anchors.fill: parent
            hoverEnabled: true
            onClicked: (event) => {
                grid.forceActiveFocus()
                grid.source.pick(cell.index, !!(event.modifiers & Qt.ControlModifier),
                                 !!(event.modifiers & Qt.ShiftModifier))
            }
        }
        ToolTip.visible: mouse.containsMouse && cell.entry.name.length > 0
        ToolTip.delay: 600
        ToolTip.text: [cell.entry.number + "  " + cell.entry.name, cell.entry.note, cell.entry.amount]
                      .filter(line => line).join("\n")
    }
    BusyIndicator { anchors.centerIn: parent; running: grid.reading; visible: running }
    Label {
        objectName: "picturesEmpty"
        anchors.centerIn: parent
        width: parent.width - 24
        horizontalAlignment: Text.AlignHCenter
        wrapMode: Text.Wrap
        visible: grid.count === 0 && !grid.reading
        text: grid.emptyText
        color: Theme.textTertiary
    }
}
