import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import TitanDesktop

// A game's story flags under the people they are about, each with a switch, or with what it holds where
// titan can't write the save. `source` is the backend's FlagsScreen. Selecting works as in EntryList:
// click, Ctrl, Shift, Ctrl+A and the arrow keys. Space switches the current flag.
ListView {
    id: list
    property var source
    property color accent: Theme.titan
    property string portraits: ""  // the address the portraits are under
    readonly property var entries: source ? source.entries : null
    readonly property var headings: source ? source.sections : ({})
    readonly property var jobs: source ? source.talk.jobs || ({}) : ({})
    readonly property var differing: source ? source.differing : []
    readonly property int current: entries ? entries.currentRow : -1
    readonly property int rowHeight: 34
    readonly property bool grouped: Object.keys(headings).length > 0

    objectName: "flagList"
    clip: true
    model: entries
    activeFocusOnTab: true
    cacheBuffer: 0  // as in EntryList
    keyNavigationEnabled: false  // the selection moves, and the list follows it
    boundsBehavior: Flickable.StopAtBounds
    ScrollBar.vertical: ListBar {}
    function follow() { if (current >= 0) positionViewAtIndex(current, ListView.Contain) }
    onCurrentChanged: follow()
    onHeightChanged: follow()  // the tray below takes more or less room

    Keys.onPressed: (event) => {
        const page = Math.max(1, Math.floor(height / rowHeight) - 1)
        const steps = {
            [Qt.Key_Up]: -1, [Qt.Key_Down]: 1, [Qt.Key_PageUp]: -page, [Qt.Key_PageDown]: page,
            [Qt.Key_Home]: -count, [Qt.Key_End]: count
        }
        if (event.key === Qt.Key_A && event.modifiers & Qt.ControlModifier) entries.selectAll()
        else if (event.key === Qt.Key_Space && source.current.switch) source.flip(source.current.number)
        else if (event.key in steps) entries.move(steps[event.key], !!(event.modifiers & Qt.ShiftModifier))
        else return
        event.accepted = true
    }

    section.property: "section"
    section.delegate: Item {
        id: heading
        // Not a required property: Qt doesn't set those again when it uses a heading for another section.
        readonly property var whose: list.headings[section] || ({})
        // What is nobody's goes by the town it is in.
        readonly property string name: whose.name || whose.town || "The world"
        width: ListView.view.width
        height: list.grouped ? 62 : 0
        visible: list.grouped
        RowLayout {
            anchors { fill: parent; leftMargin: 8; rightMargin: 16; topMargin: 12; bottomMargin: 4 }
            spacing: 12
            Face {
                name: heading.whose.name ? heading.name : Theme.pageIcons.places
                address: list.portraits && heading.whose.portrait ? list.portraits + "/" + heading.whose.portrait : ""
                accent: list.accent
            }
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 1
                Label {
                    objectName: "flagPerson"
                    Layout.fillWidth: true
                    text: heading.name
                    textFormat: Text.PlainText
                    elide: Text.ElideRight
                    color: Theme.text
                    font.weight: Font.DemiBold
                }
                Label {
                    objectName: "flagJob"
                    Layout.fillWidth: true
                    visible: text.length > 0
                    // Among the flags of all towns it helps to know whose town it is.
                    readonly property string town: list.source && !list.source.town && heading.whose.name ? heading.whose.town || "" : ""
                    text: [town, heading.whose.name ? list.jobs[heading.whose.name] || ""
                                                    : "What no one person has to do with"].filter(part => part).join("  ·  ")
                    textFormat: Text.PlainText
                    elide: Text.ElideRight
                    color: Theme.textSecondary
                    font.pixelSize: 12
                }
            }
            Chip {
                objectName: "talksDifferently"
                visible: !!heading.whose.name && list.differing.includes(heading.whose.name)
                text: "talks differently"
                tone: list.accent
            }
        }
    }

    delegate: Rectangle {
        id: row
        required property int index
        required property var entry  // number, name, chosen, on, was, switch, amount, note
        width: ListView.view.width - 16  // the scroll bar has its own strip
        height: list.rowHeight
        radius: Theme.radius
        color: entry.chosen ? Theme.alpha(list.accent, 0.22) : mouse.containsMouse ? Theme.alpha("#ffffff", 0.04) : "transparent"
        border.color: list.activeFocus && index === list.current ? Theme.alpha(list.accent, 0.8) : "transparent"

        MouseArea {
            id: mouse
            anchors.fill: parent
            hoverEnabled: true
            onClicked: (event) => {
                list.forceActiveFocus()
                list.entries.pick(row.index, !!(event.modifiers & Qt.ControlModifier), !!(event.modifiers & Qt.ShiftModifier))
            }
        }
        RowLayout {
            anchors { fill: parent; leftMargin: list.grouped ? 62 : 10; rightMargin: 8 }
            spacing: 8
            Label {
                Layout.fillWidth: true
                Layout.maximumWidth: implicitWidth
                text: row.entry.name || "Flag " + row.entry.number
                textFormat: Text.PlainText
                elide: Text.ElideRight
                color: row.entry.on || row.entry.chosen ? Theme.text : Theme.textSecondary
            }
            Label {
                text: row.entry.number
                font.family: Theme.monoFont
                font.pixelSize: 11
                color: Theme.textTertiary
            }
            Item { Layout.fillWidth: true }
            Label {
                objectName: "flagWas"
                visible: text.length > 0
                text: row.entry.was || row.entry.amount
                font.pixelSize: 12
                color: list.accent
            }
            Switch {
                objectName: "flagSwitch"
                visible: row.entry.switch
                focusPolicy: Qt.NoFocus  // Space in the list does it
                checked: row.entry.on
                Accessible.name: row.entry.name
                onToggled: {
                    list.forceActiveFocus()
                    if (!row.entry.chosen) list.entries.pick(row.index, false, false)
                    list.source.flip(row.entry.number)
                }
            }
        }
    }
}
