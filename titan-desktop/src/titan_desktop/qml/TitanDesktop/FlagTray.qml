import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import TitanDesktop

// What is switched on the Flags page, and the button that writes it into a new save. Nothing is written
// without it, and the save that is open never changes. `source` is the backend's FlagsScreen.
Rectangle {
    id: root
    property var source
    property color accent: Theme.titan
    property bool saves: false  // there are saves to choose from
    readonly property var changes: source ? source.changes : []
    readonly property var differing: source ? source.differing : []
    readonly property var copy: source ? source.copy : ({})
    readonly property var news: source ? source.news : ({})
    readonly property var story: source ? source.story : ({})
    readonly property bool switchable: !!source && source.switchable

    visible: switchable || !!news.file || !!source && source.writes && saves && !source.save
    color: Theme.cardHover
    implicitHeight: column.implicitHeight + 24
    Rectangle { width: parent.width; height: 1; color: Theme.stroke }

    function listed(names) {
        return names.length < 4 ? names.join(", ").replace(/, ([^,]*)$/, " and $1")
                                : names.slice(0, 3).join(", ") + " and " + (names.length - 3) + " others"
    }

    ColumnLayout {
        id: column
        anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; leftMargin: 28; rightMargin: 28 }
        spacing: 8

        RowLayout {  // what became of the last one
            Layout.fillWidth: true
            visible: !!root.news.file || !!root.news.error
            spacing: 14
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 1
                Label {
                    objectName: "flagsWritten"
                    Layout.fillWidth: true
                    wrapMode: Text.Wrap
                    text: root.news.file ? root.news.file + " is written, and open here now" : "The save could not be written"
                    font.weight: Font.DemiBold
                    color: root.news.file ? Theme.success : Theme.critical
                }
                Label {
                    objectName: "flagsThen"
                    Layout.fillWidth: true
                    wrapMode: Text.Wrap
                    textFormat: Text.PlainText
                    text: root.news.file ? (root.news.title ? "It is called “" + root.news.title + "”. " : "") + root.news.then : root.news.error || ""
                    color: Theme.textSecondary
                }
            }
            Button { objectName: "flagsDismiss"; text: "OK"; onClicked: root.source.dismiss() }
        }
        Label {
            objectName: "flagsIdle"
            Layout.fillWidth: true
            Layout.preferredHeight: 32
            verticalAlignment: Text.AlignVCenter
            visible: !root.changes.length && !root.news.file && !root.news.error
            elide: Text.ElideRight
            text: root.switchable ? "Nothing is switched yet. Your save stays as it is: what you switch goes into a new one."
                                  : "This is how a new game starts. Choose a save above to switch its flags."
            color: Theme.textSecondary
        }
        RowLayout {
            Layout.fillWidth: true
            visible: root.changes.length > 0
            spacing: 20
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 4
                RowLayout {
                    Layout.fillWidth: true
                    spacing: 6
                    Label {
                        objectName: "flagsSwitched"
                        text: root.changes.length === 1 ? "1 change" : root.changes.length + " changes"
                        font.weight: Font.DemiBold
                        color: Theme.text
                    }
                    Label {
                        objectName: "flagsConcern"
                        Layout.fillWidth: true
                        visible: root.differing.length > 0
                        elide: Text.ElideRight
                        text: "·  " + root.listed(root.differing) + (root.differing.length === 1 ? " talks" : " talk") + " differently"
                        color: Theme.textSecondary
                    }
                    Item { Layout.fillWidth: true; visible: !root.differing.length }
                    Button {
                        objectName: "flagsUndo"
                        flat: true
                        text: "Undo"
                        enabled: !!root.source && root.source.canUndo && !root.copy.writing
                        onClicked: root.source.undo()
                    }
                    Button {
                        objectName: "flagsStartOver"
                        flat: true
                        text: "Start over"
                        enabled: !root.copy.writing
                        onClicked: root.source.startOver()
                    }
                }
                Label {
                    objectName: "flagsStory"
                    Layout.fillWidth: true
                    visible: text.length > 0
                    wrapMode: Text.Wrap
                    textFormat: Text.PlainText
                    text: !root.story.titles ? "" : "Story up to: " + root.story.titles.join("  +  ")
                          + (root.story.playable ? "" : ".  Only to see what people say: the game can't be finished from there.")
                    color: root.story.playable ? Theme.textSecondary : Theme.caution
                    font.pixelSize: 12
                }
                Flickable {
                    Layout.fillWidth: true
                    Layout.preferredHeight: Math.min(chips.implicitHeight, 62)  // two rows of them
                    contentHeight: chips.implicitHeight
                    clip: true
                    boundsBehavior: Flickable.StopAtBounds
                    ScrollBar.vertical: ListBar {}
                    Flow {
                        id: chips
                        width: parent.width
                        spacing: 6
                        Repeater {
                            model: root.changes
                            Chip {
                                required property var modelData
                                objectName: "flagsChange"
                                text: modelData.name + (modelData.on ? "  on" : "  off") + "  ×"
                                tone: root.accent
                                fontSize: 13
                                clickable: true
                                onClicked: root.source.flip(modelData.number)
                                ToolTip.visible: hovered
                                ToolTip.delay: 600
                                ToolTip.text: "Take this back"
                            }
                        }
                    }
                }
                Label {
                    objectName: "flagsCaution"
                    Layout.fillWidth: true
                    visible: text.length > 0
                    wrapMode: Text.Wrap
                    text: root.copy.error || root.copy.caution || ""
                    color: root.copy.error ? Theme.critical : Theme.caution
                    font.pixelSize: 12
                }
            }
            ColumnLayout {
                Layout.preferredWidth: 240
                Layout.maximumWidth: 240
                Layout.alignment: Qt.AlignBottom
                visible: root.copy.longest !== 0  // the saves of some games have no names
                spacing: 3
                Label { text: "Name in the game's list"; color: Theme.textSecondary; font.pixelSize: 12 }
                TextField {
                    objectName: "flagsTitle"
                    Layout.fillWidth: true
                    enabled: !root.copy.writing
                    maximumLength: root.copy.longest || 32767
                    text: root.copy.title || ""
                    onTextEdited: root.source.setTitle(text)
                }
            }
            Button {
                objectName: "flagsWrite"
                Layout.alignment: Qt.AlignBottom
                highlighted: true
                enabled: !!root.copy.file && !root.copy.writing
                text: root.copy.writing ? "Writing…" : "Write " + (root.copy.file || "a new save")
                onClicked: root.source.write()
            }
        }
    }
}
