import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import TitanDesktop

// How far the story is to be: the stages titan knows (PlacedSet.stages), and what is to be known of the
// chosen one before its flags are switched. That changes the page's draft alone, as one step that Undo
// takes back. `source` is the backend's FlagsScreen.
Popup {
    id: dialog
    property var source
    property color accent: Theme.titan
    property var stages: []  // as they are when it opens: nothing is switched while it is
    readonly property var stage: stages[list.currentIndex] || ({ leftOff: [], missing: [] })
    readonly property int firstToRead: stages.findIndex(s => !s.playable)

    // The two halves of the list: a band across it, so that nobody takes a stage from below it by mistake.
    component Part: Rectangle {
        id: part
        property string title
        property string note
        property color tone
        width: parent ? parent.width : 0
        height: partText.implicitHeight + 16
        radius: Theme.radius
        color: Theme.alpha(tone, 0.12)
        Rectangle {
            width: 3; radius: 2
            anchors { left: parent.left; top: parent.top; bottom: parent.bottom }
            color: part.tone
        }
        ColumnLayout {
            id: partText
            anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; leftMargin: 12; rightMargin: 10 }
            spacing: 1
            Label {
                objectName: "storyPart"
                Layout.fillWidth: true
                text: part.title
                font.pixelSize: 15
                font.weight: Font.DemiBold
                color: part.tone
                wrapMode: Text.Wrap
            }
            Label {
                Layout.fillWidth: true
                text: part.note
                font.pixelSize: 12
                color: Theme.textSecondary
                wrapMode: Text.Wrap
            }
        }
    }

    function flags(count) { return count === 1 ? "1 flag" : count + " flags" }
    function bring() {
        if (!stage.switches) return
        source.bringTo(list.currentIndex)
        close()
    }
    onAboutToShow: {
        stages = source.stages
        const main = stages.map((s, n) => n).filter(n => !stages[n].optional)
        const next = main.reduce((next, n, i) => stages[n].reached ? i + 1 : next, 0)
        list.currentIndex = main[Math.min(next, main.length - 1)]  // where the story goes on
    }
    onOpened: { list.forceActiveFocus(); list.positionViewAtIndex(list.currentIndex, ListView.Center) }

    objectName: "storyDialog"
    parent: Overlay.overlay
    anchors.centerIn: parent
    width: Math.min(860, parent ? parent.width - 64 : 860)
    height: Math.min(620, parent ? parent.height - 64 : 620)
    modal: true
    focus: true
    padding: 24
    palette.active.accent: accent  // by group, as in Main.qml
    palette.inactive.accent: accent
    palette.disabled.accent: Theme.disabledAccent
    background: Rectangle { color: Theme.layer; radius: Theme.radiusLarge; border.color: Theme.stroke }
    Overlay.modal: Rectangle { color: Theme.alpha("#000000", 0.55) }

    contentItem: ColumnLayout {
        spacing: 16

        ColumnLayout {
            spacing: 2
            Label {
                text: "Story up to…"
                font.family: Theme.displayFont
                font.pixelSize: 24
                font.weight: Font.DemiBold
                color: Theme.text
            }
            Label {
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                text: "Switches the flags the story has set by then. You can look at them and undo it before you write a new save."
                color: Theme.textSecondary
            }
        }

        RowLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 20

            ListView {
                id: list
                objectName: "storyStages"
                Layout.fillHeight: true
                Layout.preferredWidth: Math.round(dialog.availableWidth * 0.48)
                clip: true
                model: dialog.stages.length
                activeFocusOnTab: true
                boundsBehavior: Flickable.StopAtBounds
                ScrollBar.vertical: ListBar {}
                Keys.onReturnPressed: dialog.bring()
                Keys.onEnterPressed: dialog.bring()
                delegate: Column {
                    id: row
                    required property int index
                    readonly property var stage: dialog.stages[index] || ({})
                    readonly property bool chosen: ListView.isCurrentItem
                    width: ListView.view.width - 16  // the scroll bar has its own strip
                    Item { visible: row.index > 0 && row.index === dialog.firstToRead; width: 1; height: 18 }
                    Part {
                        visible: row.index === 0 && dialog.firstToRead !== 0
                        title: "Play on from here"
                        note: "Whoever has something for you still gives it to you."
                        tone: dialog.accent
                    }
                    Part {
                        visible: row.index === dialog.firstToRead
                        title: "Only to see what people say"
                        note: "The game can't be finished from these: things and events are missing."
                        tone: Theme.caution
                    }
                    Item { visible: row.index === 0 || row.index === dialog.firstToRead; width: 1; height: 6 }
                    Rectangle {
                        width: parent.width
                        height: 36
                        radius: Theme.radius
                        color: row.chosen ? Theme.alpha(dialog.accent, 0.22) : mouse.containsMouse ? Theme.alpha("#ffffff", 0.04) : "transparent"
                        border.color: row.chosen && list.activeFocus ? Theme.alpha(dialog.accent, 0.8) : "transparent"
                        MouseArea {
                            id: mouse
                            anchors.fill: parent
                            hoverEnabled: true
                            onClicked: { list.forceActiveFocus(); list.currentIndex = row.index }
                            onDoubleClicked: dialog.bring()
                        }
                        RowLayout {
                            anchors { fill: parent; leftMargin: row.stage.optional ? 28 : 10; rightMargin: 10 }
                            spacing: 8
                            Label {
                                objectName: "storyTitle"
                                Layout.fillWidth: true
                                text: row.stage.title || ""
                                textFormat: Text.PlainText
                                elide: Text.ElideRight
                                color: row.chosen || row.stage.reached ? Theme.text : Theme.textSecondary
                            }
                            Label {
                                visible: !!row.stage.optional
                                text: "optional"
                                font.pixelSize: 12
                                color: Theme.textTertiary
                            }
                            Label {
                                visible: !!row.stage.reached
                                text: "✓"
                                color: dialog.accent
                                Accessible.name: "The flags are so"
                            }
                        }
                    }
                }
            }
            Rectangle { Layout.fillHeight: true; implicitWidth: 1; color: Theme.stroke }
            ScrollView {
                id: details
                Layout.fillWidth: true
                Layout.fillHeight: true
                contentWidth: availableWidth
                clip: true
                ColumnLayout {
                    width: details.availableWidth
                    spacing: 6
                    component Heading: Label {
                        Layout.fillWidth: true
                        Layout.topMargin: 10
                        wrapMode: Text.Wrap
                        font.weight: Font.DemiBold
                        color: Theme.text
                    }
                    component Said: Label {
                        Layout.fillWidth: true
                        wrapMode: Text.Wrap
                        textFormat: Text.PlainText
                        color: Theme.textSecondary
                    }
                    Label {
                        objectName: "stageTitle"
                        Layout.fillWidth: true
                        wrapMode: Text.Wrap
                        textFormat: Text.PlainText
                        text: dialog.stage.title || ""
                        font.pixelSize: 17
                        font.weight: Font.DemiBold
                        color: Theme.text
                    }
                    Said { objectName: "stageAbout"; text: dialog.stage.about || "" }
                    Said {
                        objectName: "stageOptional"
                        visible: !!dialog.stage.optional
                        text: "The story goes on without this, so the stages after it don't include it. You can have it together with any of them."
                    }
                    Heading { visible: dialog.stage.leftOff.length > 0; text: "Still to come" }
                    Repeater {
                        model: dialog.stage.leftOff
                        Said { required property string modelData; objectName: "stageLeftOff"; text: "•  " + modelData }
                    }
                    Heading { visible: dialog.stage.missing.length > 0; text: "What flags don't bring" }
                    Repeater {
                        model: dialog.stage.missing
                        Said { required property string modelData; objectName: "stageMissing"; text: "•  " + modelData }
                    }
                }
            }
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: 10
            Label {
                objectName: "storyNothing"
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                text: dialog.stage.switches ? "" : "There is nothing to switch: all its flags are so already."
                color: Theme.textSecondary
            }
            Button { objectName: "storyCancel"; text: "Cancel"; onClicked: dialog.close() }
            Button {
                objectName: "storyBring"
                highlighted: true
                enabled: !!dialog.stage.switches
                // One before the stage chosen last: what that one switched is taken back.
                text: !dialog.stage.switches ? "Switch flags" : (dialog.stage.reached ? "Take back " : "Switch ") + dialog.flags(dialog.stage.switches)
                onClicked: dialog.bring()
            }
        }
    }
}
