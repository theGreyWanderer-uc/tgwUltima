import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import TitanDesktop

// The list at the left of a page with a screen of its own: titan's maps, palettes, archives. A count,
// a filter box, and the items with their notes. `source` is the backend's Screen.
Item {
    id: root
    property var source
    property string noun: source ? source.noun : ""
    property color accent: Theme.titan
    property bool filterable: true  // false for a list that is always short
    property bool strips: false  // draw a short palette's colours under its title (source.strip)

    readonly property var all: source ? source.items : []
    readonly property bool loading: !!source && source.loading
    readonly property string plural: noun + "s"
    // Every word typed has to be in the title or notes. A number has to match whole, so "9"
    // finds region 9 and not 19 or 90.
    readonly property var words: filterField.text.toLowerCase().split(/\s+/).filter(w => w)
    readonly property var shown: words.length ? filtered() : all
    function filtered() {
        const tests = words.map(w => {
            if (!/^\d+$/.test(w)) return text => text.includes(w)
            const number = new RegExp("(^|\\D)0*" + w.replace(/^0+(?=\d)/, "") + "(\\D|$)")
            return text => number.test(text)
        })
        return all.filter(item => {
            const text = [item.title, ...item.notes].join(" ").toLowerCase()
            return tests.every(test => test(text))
        })
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: 0
        Label {
            Layout.margins: 16
            Layout.bottomMargin: 8
            objectName: root.noun + "Count"
            text: root.loading ? "Reading " + root.plural + "…"
                : (root.words.length ? root.shown.length + " of " : "")
                  + root.all.length + " " + (root.all.length === 1 ? root.noun : root.plural)
            color: Theme.textTertiary
            font.pixelSize: 12
        }
        FilterBox {
            id: filterField
            objectName: root.noun + "Filter"
            Layout.fillWidth: true
            Layout.leftMargin: 12; Layout.rightMargin: 12; Layout.bottomMargin: 8
            visible: root.filterable && root.all.length > 1
            clearTip: "Show every " + root.noun + " (Esc)"
        }
        ListView {
            id: list
            objectName: root.noun + "List"
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            model: root.shown
            // A new list starts at its top: bring the chosen item back into view.
            onModelChanged: Qt.callLater(() => {
                const chosen = root.shown.findIndex(i => i.key === root.source?.key)
                if (chosen >= 0) list.positionViewAtIndex(chosen, ListView.Contain)
            })
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ListBar {}
            delegate: Item {
                id: row
                required property var modelData
                readonly property bool selected: !!root.source && root.source.key === modelData.key
                readonly property var strip: root.strips ? root.source.strip(modelData.key) : []
                width: ListView.view.width
                height: Math.max(38, rowText.implicitHeight + 14)  // a long note wraps
                Rectangle {
                    anchors { fill: parent; leftMargin: 8; rightMargin: 8; topMargin: 1; bottomMargin: 1 }
                    radius: Theme.radius
                    color: row.selected ? Theme.alpha("#ffffff", 0.075)
                         : hover.hovered ? Theme.alpha("#ffffff", 0.04) : "transparent"
                    Rectangle {
                        width: 3; radius: 2
                        height: row.selected ? 18 : 0
                        anchors.verticalCenter: parent.verticalCenter
                        color: root.accent
                    }
                }
                ColumnLayout {
                    id: rowText
                    anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter
                              leftMargin: 22; rightMargin: 16 }
                    spacing: 1
                    Label {
                        text: row.modelData.title
                        Layout.fillWidth: true
                        elide: Text.ElideRight  // U9 has names longer than the list is wide
                        color: Theme.text
                        font.weight: row.selected ? Font.DemiBold : Font.Normal
                    }
                    Label {
                        visible: row.modelData.notes.length > 0
                        text: row.modelData.notes.join(" · ")
                        Layout.fillWidth: true
                        wrapMode: Text.Wrap
                        color: Theme.textTertiary
                        font.pixelSize: 11
                    }
                    Label {
                        visible: !!row.modelData.error
                        text: "Can't be read"
                        color: Theme.critical
                        font.pixelSize: 11
                    }
                    Row {
                        id: stripRow
                        visible: row.strip.length > 0
                        Layout.fillWidth: true
                        Layout.topMargin: 3
                        Layout.preferredHeight: 10
                        Repeater {
                            model: row.strip
                            Rectangle {
                                required property var modelData
                                width: stripRow.width / row.strip.length; height: 10
                                color: modelData
                            }
                        }
                    }
                }
                HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
                TapHandler { onTapped: root.source.select(row.modelData.key) }
            }
            BusyIndicator { anchors.centerIn: parent; running: root.loading; visible: running }
            Label {
                objectName: root.noun + "Empty"
                anchors.centerIn: parent
                width: parent.width - 32
                horizontalAlignment: Text.AlignHCenter
                wrapMode: Text.Wrap
                visible: list.count === 0 && !!root.source && !root.loading
                text: root.all.length ? "No " + root.noun + " matches “" + filterField.text.trim() + "”"
                                      : "titan found no " + root.plural + " for this flavor"
                color: Theme.textTertiary
            }
        }
    }
}
