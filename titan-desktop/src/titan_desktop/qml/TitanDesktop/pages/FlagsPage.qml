import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import TitanDesktop

// What the story of a game remembers (titan._meta.list_placed, subject "flags"): its flags by town and
// person, with what people say while one is off and once it is on. Looking needs no run; Export and
// Export all run titan's flagset-export. With a save of a game titan can write, the flags have
// switches, and the tray at the bottom writes what is switched into a new save. Towns, people, talk
// and switches are there where titan gives them; every game has the same page.
ColumnLayout {
    id: page
    property var ws
    property color accent: Theme.titan
    property var source  // the backend's FlagsScreen
    readonly property var placed: source ? source.placedSet : ({})
    readonly property string setKey: placed.key || ""
    readonly property string portraits: placed.portraits || ""
    onSetKeyChanged: form.dropPaths()
    Component.onCompleted: if (source) source.open()

    spacing: 0

    PageHeader {
        ws: page.ws
        accent: page.accent
        title: page.ws ? page.ws.pageInfo.label || "" : ""
        flick: detail.contentItem
        Button {
            objectName: "exportAll"
            visible: !!page.source && page.source.entries.total > 1
            text: "Export all"
            enabled: !!page.ws && !page.ws.job.running
            onClicked: page.ws.runAll(form.values)
            ToolTip.visible: hovered
            ToolTip.text: "Export every flag as a table"
        }
        Button {
            objectName: "export"
            text: "Export"
            enabled: !!page.ws && !page.ws.job.running && !!page.source && page.source.canExport
            onClicked: page.ws.runForm(form.values)
            ToolTip.visible: hovered && !!page.source
            ToolTip.text: page.source ? page.source.selectionText : ""
        }
    }
    Label {
        objectName: "flagsIntro"
        Layout.fillWidth: true
        Layout.leftMargin: 28; Layout.rightMargin: 28; Layout.topMargin: -8; Layout.bottomMargin: 12
        elide: Text.ElideRight
        text: "What the story remembers" + (!page.source || !page.source.takesSave ? "" : page.source.save ? " in this save" : " as a new game starts") + "."
              + (page.source && page.source.switchable && page.source.talk.known ? " Switch one and see who talks differently." : "")
        color: Theme.textSecondary
    }

    ScrollView {
        id: detail
        Layout.fillWidth: true
        Layout.fillHeight: true
        contentWidth: availableWidth
        clip: true

        ColumnLayout {
            width: detail.availableWidth
            spacing: 14

            Flow {  // which save and set, and what of it
                id: controls
                Layout.fillWidth: true
                Layout.leftMargin: 28; Layout.rightMargin: 28
                spacing: 10
                ComboBox {
                    objectName: "savePicker"
                    readonly property var saves: page.ws ? page.ws.saves : []
                    width: 300
                    visible: saves.length > 0 && !!page.source && page.source.takesSave
                    model: ["As a new game starts"].concat(saves.map(s => (s.name ? s.name + "  —  " : "") + s.file))
                    currentIndex: page.source ? 1 + saves.findIndex(s => s.slot === page.source.save) : 0
                    onActivated: (index) => page.source.setSave(index === 0 ? "" : saves[index - 1].slot)
                    ToolTip.visible: hovered && !popup.visible
                    ToolTip.delay: 600
                    ToolTip.text: "Look at the flags as a new game starts, or as they are in a save"
                }
                ComboBox {
                    objectName: "setPicker"
                    readonly property var sets: page.source ? page.source.items : []
                    width: 180
                    visible: sets.length > 1
                    model: sets.map(set => set.title)
                    currentIndex: sets.findIndex(set => set.key === page.setKey)
                    onActivated: (index) => page.source.select(sets[index].key)
                }
                FilterBox {
                    objectName: "entryFilter"
                    width: 260
                    placeholderText: page.source && Object.keys(page.source.sections).length ? "A person, a word or a number" : "A word or a number"
                    clearTip: "Show every flag (Esc)"
                    onTextChanged: if (page.source) page.source.search(text)
                    Component.onCompleted: if (page.source) text = page.source.entries.filter  // the page was open before
                    Keys.onDownPressed: list.forceActiveFocus()
                }
                Row {
                    spacing: 2
                    visible: !!page.source && page.source.valued
                    Repeater {
                        model: [["all", "All"], ["on", "On"], ["changed", "Changed"]]
                        Button {
                            required property var modelData
                            readonly property bool chosen: !!page.source && page.source.showing === modelData[0]
                            objectName: "showing"
                            visible: modelData[0] !== "changed" || !!page.source && page.source.switchable
                            flat: !chosen
                            text: modelData[1]
                            onClicked: page.source.setShowing(modelData[0])
                            Accessible.checked: chosen
                        }
                    }
                }
                Button {
                    objectName: "storyUpTo"
                    visible: !!page.source && page.source.staged
                    text: "Story up to…"
                    enabled: !!page.source && !page.source.copy.writing
                    onClicked: story.open()
                    ToolTip.visible: hovered
                    ToolTip.delay: 600
                    ToolTip.text: "Switch all flags the story has set by a point you choose"
                }
            }
            ExportResult {
                id: result
                Layout.fillWidth: true
                Layout.leftMargin: 28; Layout.rightMargin: 28
                ws: page.ws
                screen: page.ws ? page.ws.screen : ""
                namesFiles: true
            }
            InfoBar {
                objectName: "placedError"
                Layout.fillWidth: true
                Layout.leftMargin: 28; Layout.rightMargin: 28
                visible: !!page.placed.error
                severity: "critical"
                title: "titan can't read these flags"
                message: page.placed.error || ""
            }
            TownRow {
                id: towns
                Layout.fillWidth: true
                Layout.leftMargin: 28; Layout.rightMargin: 28
                visible: !!page.source && page.source.towns.length > 0 && !page.placed.error
                towns: page.source ? page.source.towns : []
                counts: page.source ? page.source.counts : ({})
                town: page.source ? page.source.town : ""
                accent: page.accent
                onPicked: (town) => page.source.setTown(town)
            }

            Rectangle {
                Layout.fillWidth: true
                Layout.leftMargin: 28; Layout.rightMargin: 28
                Layout.preferredHeight: Math.max(360, detail.height - controls.height - (towns.visible ? towns.height + 14 : 0) - 48)
                visible: page.setKey.length > 0 && !page.placed.error
                radius: Theme.radiusCard
                color: Theme.card
                border.color: Theme.strokeSubtle

                RowLayout {
                    id: halves
                    anchors { fill: parent; margins: 10 }
                    spacing: 14

                    ColumnLayout {
                        Layout.fillHeight: true
                        Layout.preferredWidth: Math.min(560, Math.round(halves.width * 0.45))
                        Layout.maximumWidth: Layout.preferredWidth
                        spacing: 6
                        FlagList {
                            id: list
                            Layout.fillWidth: true
                            Layout.fillHeight: true
                            source: page.source
                            accent: page.accent
                            portraits: page.portraits
                            BusyIndicator { anchors.centerIn: parent; running: !!page.placed.reading; visible: running }
                            Label {
                                objectName: "entriesEmpty"
                                readonly property string sought: page.source ? page.source.entries.filter.trim() : ""
                                anchors.centerIn: parent
                                width: parent.width - 24
                                horizontalAlignment: Text.AlignHCenter
                                wrapMode: Text.Wrap
                                visible: list.count === 0 && !page.placed.reading
                                text: sought ? "No flag matches “" + sought + "”" : !page.source ? ""
                                      : (page.source.showing === "on" ? "No flag is on" : page.source.showing === "changed" ? "No flag is switched"
                                         : "There are no flags") + (page.source.town ? " here" : "")
                                color: Theme.textTertiary
                            }
                        }
                        Label {
                            objectName: "selection"
                            Layout.fillWidth: true
                            Layout.leftMargin: 8
                            visible: !!page.source && page.source.entries.chosenCount > 1
                            wrapMode: Text.Wrap
                            text: !page.source ? "" : page.source.tooMany
                                  ? page.source.selectionText + ", in too many separate pieces for one export. Select fewer, or use Export all."
                                  : page.source.selectionText
                            color: page.source && page.source.tooMany ? Theme.critical : Theme.textTertiary
                            font.pixelSize: 11
                        }
                    }
                    Rectangle { Layout.fillHeight: true; implicitWidth: 1; color: Theme.stroke }
                    FlagPreview {
                        objectName: "flagPreview"
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        source: page.source
                        accent: page.accent
                        portraits: page.portraits
                    }
                }
            }
            Label {
                objectName: "placedFacts"
                Layout.fillWidth: true
                Layout.leftMargin: 28; Layout.rightMargin: 28
                visible: page.setKey.length > 0
                elide: Text.ElideMiddle
                text: [...(page.placed.facts || []), page.placed.path || ""].join("  ·  ")
                color: Theme.textTertiary
                font.pixelSize: 12
            }
            ScreenOptions {
                id: form
                Layout.fillWidth: true
                Layout.leftMargin: 28; Layout.rightMargin: 28
                visible: page.setKey.length > 0 && !page.placed.error
                ws: page.ws
                accent: page.accent
                formName: "placedForm"
                itemKey: page.setKey + (page.source ? page.source.save + page.source.selectionText : "")
            }
            OutputCard {
                Layout.fillWidth: true
                Layout.leftMargin: 28; Layout.rightMargin: 28; Layout.bottomMargin: 24
                ws: page.ws
                folder: result.folder
            }
        }
    }

    StoryDialog { id: story; source: page.source; accent: page.accent }

    FlagTray {
        objectName: "flagTray"
        Layout.fillWidth: true
        source: page.source
        accent: page.accent
        saves: !!page.ws && page.ws.saves.length > 0
    }
}
