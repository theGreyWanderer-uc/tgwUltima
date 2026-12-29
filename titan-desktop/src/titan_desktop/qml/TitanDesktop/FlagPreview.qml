import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import TitanDesktop

// All that is known of one story flag: what it is about, its switch, what people say while it is off and
// once it is on, what one can ask them about then, and which of the game's scripts use it. `source` is
// the backend's FlagsScreen.
Flickable {
    id: root
    property var source
    property color accent: Theme.titan
    property string portraits: ""  // the address the portraits are under
    readonly property var line: source ? source.preview : ({})
    readonly property var current: source ? source.current : ({})
    readonly property var reactions: source ? source.reactions : ({ lines: [], topics: [] })
    readonly property bool on: !!current.on
    readonly property bool there: line.number !== undefined
    property bool all: false  // show each of many reactions
    readonly property int few: 5
    onLineChanged: { all = false; contentY = 0 }

    clip: true
    contentWidth: width
    contentHeight: column.implicitHeight
    boundsBehavior: Flickable.StopAtBounds
    ScrollBar.vertical: ListBar {}

    // What is said on one side of a flag; `live` = it is on that side now.
    component Bubble: Rectangle {
        property var said: ({})
        property bool live: false
        Layout.fillWidth: true
        Layout.fillHeight: true
        Layout.preferredWidth: 1  // both sides the same
        implicitHeight: words.implicitHeight + 24
        radius: 12
        bottomLeftRadius: 2
        color: live ? Theme.alpha(root.accent, 0.24) : Theme.layer
        border.color: live ? Theme.alpha(root.accent, 0.45) : Theme.strokeSubtle
        Column {
            id: words
            anchors { left: parent.left; right: parent.right; top: parent.top; margins: 12 }
            spacing: 5
            Label {
                width: parent.width
                visible: text.length > 0
                text: parent.parent.said.says || (parent.parent.said.does ? "" : "Nothing about it")
                textFormat: Text.PlainText
                wrapMode: Text.Wrap
                font.italic: !parent.parent.said.says
                color: parent.parent.live ? Theme.text : Theme.textSecondary
            }
            Label {
                width: parent.width
                visible: text.length > 0
                text: parent.parent.said.does || ""
                textFormat: Text.PlainText
                wrapMode: Text.Wrap
                font.pixelSize: 12
                font.italic: true
                color: parent.parent.live ? Theme.textSecondary : Theme.textTertiary
            }
        }
    }
    component Heading: Label {
        Layout.fillWidth: true
        Layout.topMargin: 14
        wrapMode: Text.Wrap
        color: Theme.text
        font.weight: Font.DemiBold
    }
    // Who it is with, and what it takes besides the flag.
    component Speaker: RowLayout {
        property var found: ({})
        spacing: 10
        Face {
            size: 30
            name: found.who || ""
            address: root.portraits && found.portrait ? root.portraits + "/" + found.portrait : ""
            accent: root.accent
        }
        Label {
            Layout.fillWidth: true
            text: found.who || ""
            textFormat: Text.PlainText
            elide: Text.ElideRight
            color: Theme.text
        }
    }

    ColumnLayout {
        id: column
        width: root.width - 16
        spacing: 8
        visible: root.there

        RowLayout {
            Layout.fillWidth: true
            spacing: 14
            Label {
                objectName: "flagTitle"
                Layout.fillWidth: true
                text: root.there ? root.line.name || "Flag " + root.line.number : ""
                textFormat: Text.PlainText
                wrapMode: Text.Wrap
                font.family: Theme.displayFont
                font.pixelSize: 21
                font.weight: Font.DemiBold
                color: Theme.text
            }
            Button {
                objectName: "flip"
                Layout.alignment: Qt.AlignTop
                Layout.minimumWidth: 104
                visible: !!root.current.switch
                highlighted: !root.on
                text: root.on ? "Turn it off" : "Turn it on"
                onClicked: root.source.flip(root.current.number)
            }
            Chip {
                Layout.alignment: Qt.AlignTop
                visible: !root.current.switch && !!root.current.known
                text: root.on ? "on" : "off"
                tone: root.on ? root.accent : Theme.textSecondary
            }
        }
        Label {
            objectName: "flagAbout"
            Layout.fillWidth: true
            visible: text.length > 0
            text: root.line.about || ""
            textFormat: Text.PlainText
            wrapMode: Text.Wrap
            color: Theme.textSecondary
        }
        Label {
            objectName: "flagError"
            Layout.fillWidth: true
            visible: text.length > 0
            text: root.line.error || (root.source ? root.source.talk.error || "" : "")
            textFormat: Text.PlainText
            wrapMode: Text.Wrap
            color: Theme.critical
        }
        RowLayout {
            objectName: "hearing"
            Layout.topMargin: 10
            visible: !!root.source && root.source.talk.reading
            spacing: 10
            BusyIndicator { running: parent.visible; implicitWidth: 24; implicitHeight: 24 }
            Label { text: "Reading what people say…"; color: Theme.textSecondary }
        }

        RowLayout {
            Layout.fillWidth: true
            Layout.topMargin: 12
            visible: lines.count > 0
            spacing: 10
            Repeater {
                model: ["While it's off", "Once it's on"]
                Label {
                    required property string modelData
                    required property int index
                    Layout.fillWidth: true
                    Layout.preferredWidth: 1
                    text: modelData
                    font.weight: Font.DemiBold
                    color: !!index === root.on ? Theme.text : Theme.textTertiary
                }
            }
        }
        Repeater {
            id: lines
            objectName: "flagLines"
            model: root.all ? root.reactions.lines : root.reactions.lines.slice(0, root.few)
            ColumnLayout {
                id: pair
                required property var modelData  // who, portrait, note, off, on
                Layout.fillWidth: true
                Layout.bottomMargin: 8
                spacing: 6
                RowLayout {
                    Layout.fillWidth: true
                    spacing: 10
                    Bubble { said: pair.modelData.off; live: !root.on }
                    Bubble { said: pair.modelData.on; live: root.on }
                }
                Speaker { Layout.fillWidth: true; found: pair.modelData }
                Label {
                    Layout.fillWidth: true
                    visible: text.length > 0
                    text: pair.modelData.note
                    textFormat: Text.PlainText
                    wrapMode: Text.Wrap
                    font.pixelSize: 12
                    color: Theme.textTertiary
                }
            }
        }
        Button {
            objectName: "allLines"
            visible: !root.all && root.reactions.lines.length > root.few
            flat: true
            text: "Show all " + root.reactions.lines.length
            onClicked: root.all = true
        }

        Repeater {
            model: [true, false]
            ColumnLayout {
                id: group
                required property bool modelData  // with the flag on, or off
                readonly property var rows: root.reactions.topics.filter(row => row.on === modelData)
                readonly property bool live: modelData === root.on
                Layout.fillWidth: true
                visible: rows.length > 0
                spacing: 8
                Heading {
                    text: group.modelData ? (group.live ? "Now you can ask about" : "Once it's on, you can ask about")
                                          : (group.live ? "Only while it's off, you can ask about" : "You can no longer ask about")
                }
                Repeater {
                    objectName: "flagTopics"
                    model: group.rows
                    ColumnLayout {
                        id: asked
                        required property var modelData  // who, portrait, note, topics
                        Layout.fillWidth: true
                        spacing: 3
                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 10
                            Speaker { Layout.preferredWidth: 140; Layout.maximumWidth: 140; found: asked.modelData }
                            Flow {
                                Layout.fillWidth: true
                                spacing: 6
                                Repeater {
                                    model: asked.modelData.topics
                                    Chip {
                                        required property string modelData
                                        text: modelData
                                        fontSize: 13
                                        tone: group.live ? root.accent : Theme.textSecondary
                                    }
                                }
                            }
                        }
                        Label {
                            Layout.fillWidth: true
                            Layout.leftMargin: 40
                            visible: text.length > 0
                            text: asked.modelData.note
                            textFormat: Text.PlainText
                            wrapMode: Text.Wrap
                            font.pixelSize: 12
                            color: Theme.textTertiary
                        }
                    }
                }
            }
        }

        Flow {
            Layout.fillWidth: true
            Layout.topMargin: 14
            visible: facts.count > 0
            spacing: 16
            Repeater {
                id: facts
                objectName: "flagFacts"
                model: root.there ? [{ name: "Number", value: root.line.number }].concat(root.line.facts || []) : []
                Column {
                    required property var modelData
                    spacing: 1
                    Label { text: modelData.name; color: Theme.textTertiary; font.pixelSize: 11 }
                    Label {
                        width: Math.min(implicitWidth, column.width)
                        text: modelData.value
                        textFormat: Text.PlainText
                        wrapMode: Text.Wrap
                        color: Theme.text
                        font.pixelSize: 12
                    }
                }
            }
        }
        Heading {
            objectName: "rowsTitle"
            visible: text.length > 0
            text: root.line.rowsTitle || ""
        }
        Repeater {
            objectName: "flagUses"
            model: root.source ? root.source.rows : null
            RowLayout {
                required property var row  // title, text
                Layout.fillWidth: true
                spacing: 10
                Label {
                    Layout.preferredWidth: 150
                    Layout.maximumWidth: 150
                    Layout.alignment: Qt.AlignTop
                    text: row.title
                    textFormat: Text.PlainText
                    elide: Text.ElideRight
                    color: Theme.text
                    font.pixelSize: 12
                }
                Label {
                    Layout.fillWidth: true
                    text: row.text
                    textFormat: Text.PlainText
                    wrapMode: Text.Wrap
                    color: Theme.textTertiary
                    font.pixelSize: 12
                }
            }
        }
        Item { implicitHeight: 6 }
    }
}
