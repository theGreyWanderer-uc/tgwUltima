import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import TitanDesktop

// An archive's entries, a set's sounds or what is on a map, to pick what to look at and what to export. Selecting
// works as in Explorer: click, Ctrl, Shift, Ctrl+A and the arrow keys. `source` is the backend's
// EntryList. With `playable` each row has a play button, and so have double click, Enter and Space.
ColumnLayout {
    id: root
    property var source
    property bool reading: false
    property color accent: Theme.titan
    property string noun: "entry"
    property string emptyText: "This archive is empty"
    property string hint: ""  // what to filter by; "" = names, where there are any, and numbers
    property int noteWidth: 180  // 0 = notes only show in tooltips
    property int numberWidth: 44
    property string name: "entry"  // how tests find the list and its filter
    property color noteColor: Theme.textTertiary
    property color amountColor: Theme.textTertiary
    property int nameElide: playable ? Text.ElideRight : Text.ElideLeft  // a path's end says most
    property bool playable: false
    property int playing: -1  // the number of the one that plays
    property bool held: false  // it is paused
    signal toggled(int number)  // a row's play button
    function clearFilter() { filter.clear() }

    spacing: 8
    FilterBox {
        id: filter
        objectName: root.name + "Filter"
        Layout.fillWidth: true
        visible: !!root.source && root.source.total > 1
        placeholderText: root.hint || (root.source && root.source.named ? "Filter by name, number or 100-200"
                                                                        : "Filter by number or 100-200")
        clearTip: "Show every " + root.noun + " (Esc)"
        onTextChanged: if (root.source) root.source.setFilter(text)
        Component.onCompleted: if (root.source) text = root.source.filter  // the page was open before
        Keys.onDownPressed: list.forceActiveFocus()
    }
    ListView {
        id: list
        objectName: root.name + "List"
        readonly property int rowHeight: 26
        Layout.fillWidth: true
        Layout.fillHeight: true
        clip: true
        model: root.source
        activeFocusOnTab: true
        cacheBuffer: 0  // rows out of sight, still being made when the list changes, make Qt complain
        keyNavigationEnabled: false  // the selection moves, and the list follows it
        boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: ListBar {}
        readonly property int current: root.source ? root.source.currentRow : -1
        onCurrentChanged: if (current >= 0) positionViewAtIndex(current, ListView.Contain)

        Keys.onPressed: (event) => {
            const page = Math.max(1, Math.floor(height / rowHeight) - 1)
            const steps = {
                [Qt.Key_Up]: -1, [Qt.Key_Down]: 1, [Qt.Key_PageUp]: -page, [Qt.Key_PageDown]: page,
                [Qt.Key_Home]: -count, [Qt.Key_End]: count
            }
            if (event.key === Qt.Key_A && event.modifiers & Qt.ControlModifier) root.source.selectAll()
            else if (root.playable && [Qt.Key_Space, Qt.Key_Return, Qt.Key_Enter].includes(event.key)) {
                const entry = itemAtIndex(current)?.entry
                if (entry) root.toggled(entry.number)
            }
            else if (event.key in steps) root.source.move(steps[event.key], !!(event.modifiers & Qt.ShiftModifier))
            else return
            event.accepted = true
        }
        delegate: Rectangle {
            id: row
            required property int index
            required property var entry  // number, name, chosen, amount (how large or long), note
            readonly property bool playing: root.playable && entry.number === root.playing
            readonly property bool current: list.activeFocus && index === list.current
            width: ListView.view.width
            height: list.rowHeight
            radius: Theme.radius
            color: entry.chosen ? Theme.alpha(root.accent, 0.22) : mouse.containsMouse ? Theme.alpha("#ffffff", 0.04) : "transparent"
            border.color: current ? Theme.alpha(root.accent, 0.8) : "transparent"
            RowLayout {
                anchors { fill: parent; leftMargin: 8; rightMargin: 16 }
                spacing: 10
                Item { visible: root.playable; implicitWidth: 14 }  // the play button
                Label {
                    Layout.preferredWidth: Math.max(root.numberWidth, implicitWidth + 6)  // Ultima Online's have seven digits
                    text: row.entry.number
                    font.family: Theme.monoFont
                    font.pixelSize: 12
                    color: row.entry.chosen ? Theme.text : Theme.textSecondary
                }
                Label {
                    Layout.fillWidth: true
                    text: row.entry.name
                    textFormat: Text.PlainText
                    elide: root.nameElide
                    color: row.playing ? root.accent : Theme.text
                    font.pixelSize: 12
                }
                Label {
                    visible: text.length > 0 && root.noteWidth > 0
                    Layout.maximumWidth: root.noteWidth
                    text: row.entry.note || ""
                    textFormat: Text.PlainText
                    elide: Text.ElideRight
                    font.pixelSize: 11
                    color: root.noteColor
                }
                Label {
                    text: row.entry.amount
                    font.pixelSize: 11
                    color: root.amountColor
                }
            }
            MouseArea {
                id: mouse
                anchors.fill: parent
                hoverEnabled: true
                onClicked: (event) => {
                    list.forceActiveFocus()
                    root.source.pick(row.index, !!(event.modifiers & Qt.ControlModifier),
                                     !!(event.modifiers & Qt.ShiftModifier))
                }
                onDoubleClicked: if (root.playable) root.toggled(row.entry.number)
                ToolTip.visible: containsMouse && root.noteWidth === 0
                ToolTip.delay: 600
                ToolTip.text: [row.entry.name || row.entry.number, row.entry.note].filter(line => line).join("\n")
            }
            Item {
                id: button
                objectName: "rowPlay"
                readonly property color tone: row.playing || playMouse.containsMouse ? root.accent
                    : mouse.containsMouse || row.entry.chosen ? Theme.textSecondary : Theme.stroke
                visible: root.playable
                width: 26; height: parent.height
                Label {
                    anchors.centerIn: parent
                    visible: !pauseSign.visible
                    text: "▶"
                    font.pixelSize: 10
                    color: button.tone
                }
                Row {
                    id: pauseSign
                    anchors.centerIn: parent
                    visible: row.playing && !root.held
                    spacing: 3
                    Repeater { model: 2; Rectangle { width: 3; height: 10; color: button.tone } }
                }
                MouseArea {
                    id: playMouse
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: {
                        list.forceActiveFocus()
                        if (!row.entry.chosen) root.source.pick(row.index, false, false)
                        root.toggled(row.entry.number)
                    }
                }
            }
        }
        BusyIndicator { anchors.centerIn: parent; running: root.reading; visible: running }
        Label {
            objectName: "entriesEmpty"
            anchors.centerIn: parent
            width: parent.width - 24
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.Wrap
            visible: list.count === 0 && !root.reading
            text: filter.text.trim() ? "No " + root.noun + " matches “" + filter.text.trim() + "”" : root.emptyText
            color: Theme.textTertiary
        }
    }
}
