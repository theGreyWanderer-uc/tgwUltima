import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import TitanDesktop

// World objects, Containers, and Eggs & triggers: the flavor's maps (titan._meta.list_placed), what is
// on the chosen one, and where or what each of it is. Looking needs no run; Export runs titan's
// objectset-export, containerset-export or eggset-export for the selected lines, Export all for the
// whole map. The three pages share the map and the save they look at.
//
// NPCs, Schedules and Monsters are the same page, with the game's sets of people in place of maps, and
// npcset-export, scheduleset-export and monsterset-export; so is Saves, with the game's saves and
// saveset-export; and so are Object types and Places & zones, with typeset-export and placeset-export.
SplitView {
    id: page
    property var ws
    property color accent: Theme.titan
    property var source  // the backend's PlacedScreen
    readonly property string subject: source ? source.subject : ""
    readonly property bool ofKinds: subject === "objects"
    readonly property bool ofMaps: !source || source.ofMaps
    readonly property bool ofSaves: subject === "saves"
    readonly property var placed: source ? source.placedSet : ({})
    readonly property var preview: source ? source.preview : ({})
    readonly property string mapKey: placed.key || ""
    // What the map's lines are: kinds of objects, containers, eggs, triggers, people, monsters.
    readonly property string noun: placed.entryNoun || "thing"
    readonly property string nouns: placed.entryNouns || "things"
    // The page that shows the pictures of the kinds of things, or of the houses.
    readonly property string picturesPage: ["types", "places"].includes(subject) && preview.picture ? placed.picturesPage || "" : ""
    // The map to go to: the one that is shown, the one the game was saved on, or the one the person or place is on.
    readonly property string toMap: ofMaps ? mapKey : placed.map || preview.map || ""
    readonly property string toMapTitle: (ws && ws.maps.items.find(map => map.key === toMap) || {}).title || ""
    // What the filter looks through.
    readonly property var hints: ({
        containers: "Filter by what they are or hold", eggs: "Filter by what they are or do",
        npcs: "Filter by who they are or what they carry", schedules: "Filter by who they are or what they do",
        monsters: "Filter by what they are or may have", saves: "Filter by what it is or holds",
        types: "Filter by name or by what is special about them", places: "Filter by name or by what is known of them"
    })
    onMapKeyChanged: { form.dropPaths(); entries.clearFilter() }
    Component.onCompleted: if (source) source.open()

    orientation: Qt.Horizontal
    handle: Item {
        implicitWidth: 7
        Rectangle {
            anchors.horizontalCenter: parent.horizontalCenter
            width: 1; height: parent.height
            color: SplitHandle.pressed || SplitHandle.hovered ? page.accent : Theme.strokeSubtle
        }
    }

    ColumnLayout {
        SplitView.preferredWidth: 250
        SplitView.minimumWidth: 190
        spacing: 0
        ComboBox {
            objectName: "savePicker"
            readonly property var saves: page.ws ? page.ws.saves : []
            Layout.fillWidth: true
            Layout.leftMargin: 12; Layout.rightMargin: 12; Layout.topMargin: 14
            visible: saves.length > 0 && !!page.source && page.source.takesSave
            model: ["As a new game starts"].concat(saves.map(s => (s.name ? s.name + "  —  " : "") + s.file))
            currentIndex: page.source ? 1 + saves.findIndex(s => s.slot === page.source.save) : 0
            onActivated: (index) => page.source.setSave(index === 0 ? "" : saves[index - 1].slot)
            ToolTip.visible: hovered && !popup.visible
            ToolTip.delay: 600
            ToolTip.text: "Look at the " + (page.ofMaps ? "maps" : page.nouns) + " as a new game starts, or as they are in a save"
        }
        PickList {
            Layout.fillWidth: true
            Layout.fillHeight: true
            source: page.source
            noun: page.source ? page.source.noun : "set"
            accent: page.accent
        }
    }

    ColumnLayout {
        SplitView.fillWidth: true
        spacing: 0

        PageHeader {
            ws: page.ws
            accent: page.accent
            title: page.placed.title || (page.ws ? page.ws.pageInfo.label || "" : "")
            flick: detail.contentItem
            Button {
                objectName: "exportAll"
                visible: !!page.source && page.source.entries.total > 1
                text: "Export all"
                enabled: !!page.ws && !page.ws.job.running
                onClicked: page.ws.runAll(form.values)
                ToolTip.visible: hovered
                ToolTip.text: page.ofSaves ? "Export all that is in this save as a table"
                                           : "Export every " + (page.ofKinds ? "object" : page.noun) + (page.ofMaps ? " on this map" : "") + " as a table"
            }
            Button {
                objectName: "export"
                text: "Export"
                highlighted: true
                enabled: !!page.ws && !page.ws.job.running && !!page.source && page.source.canExport
                onClicked: page.ws.runForm(form.values)
                ToolTip.visible: hovered && !!page.source
                ToolTip.text: page.source ? page.source.selectionText : ""
            }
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
                    title: "titan can't read " + (page.ofMaps ? "this map" : page.ofSaves ? "this save" : "these " + page.nouns)
                    message: page.placed.error || ""
                }
                RowLayout {
                    Layout.fillWidth: true
                    Layout.leftMargin: 28; Layout.rightMargin: 28
                    visible: page.mapKey.length > 0
                    spacing: 12
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 2
                        Label {
                            objectName: "placedFacts"
                            Layout.fillWidth: true
                            elide: Text.ElideRight
                            text: [...(page.placed.facts || []), ...(page.placed.notes || [])].join("  ·  ")
                            color: Theme.textSecondary
                        }
                        Label {
                            Layout.fillWidth: true
                            elide: Text.ElideMiddle
                            text: page.placed.path || ""
                            color: Theme.textTertiary
                            font.pixelSize: 12
                        }
                    }
                    // The other pages, for the save that is shown.
                    Repeater {
                        model: page.ofSaves ? [["npcs", "NPCs", "everyone"], ["flags", "Flags", "the flags"]]
                                              .filter(other => page.ws.hasPage(other[0])) : []
                        Button {
                            required property var modelData
                            objectName: "openSave"
                            text: "Open in " + modelData[1]
                            flat: true
                            onClicked: page.ws.openSave(page.mapKey, modelData[0])
                            ToolTip.visible: hovered
                            ToolTip.text: "Go to the " + modelData[1] + " page to see " + modelData[2] + " in this save"
                        }
                    }
                    Button {
                        objectName: "openPicture"
                        visible: page.picturesPage.length > 0
                        text: "Open in " + ({ tiles: "Tiles", gumps: "Gumps" }[page.picturesPage] || "Sprites")
                        flat: true
                        onClicked: page.ws.openPicture(page.picturesPage, page.placed.pictures, parseInt(page.preview.picture))
                        ToolTip.visible: hovered
                        ToolTip.text: "Go to the " + ({ tiles: "Tiles & textures", gumps: "Gumps" }[page.picturesPage] || "Sprites")
                                      + " page to see all frames of this " + page.noun
                    }
                    Button {
                        objectName: "openMap"
                        visible: page.toMapTitle.length > 0
                        text: "Open in Maps"
                        flat: true
                        // The save it is seen in; the places of a map are the same in all of them.
                        readonly property string save: page.ofSaves ? page.mapKey : page.source && page.source.takesSave ? page.source.save : ""
                        onClicked: page.ws.openMap(page.toMap, save)
                        ToolTip.visible: hovered
                        ToolTip.text: "Go to the Maps page to render " + page.toMapTitle
                                      + (save && !page.ws.mapsTakeSave() ? ", as a new game starts" : "")
                    }
                }

                // What is on the map, and all that is known of the current line.
                Rectangle {
                    Layout.fillWidth: true
                    Layout.leftMargin: 28; Layout.rightMargin: 28
                    Layout.preferredHeight: Math.max(340, detail.height - 90)
                    visible: page.mapKey.length > 0 && !page.placed.error
                    radius: Theme.radiusCard
                    color: Theme.card
                    border.color: Theme.strokeSubtle

                    RowLayout {
                        id: halves
                        anchors { fill: parent; margins: 14 }
                        spacing: 16

                        ColumnLayout {
                            Layout.fillHeight: true
                            Layout.preferredWidth: Math.min(600, Math.round(halves.width * 0.5))
                            Layout.maximumWidth: Layout.preferredWidth
                            spacing: 8
                            EntryList {
                                id: entries
                                Layout.fillWidth: true
                                Layout.fillHeight: true
                                source: page.source ? page.source.entries : null
                                reading: !!page.placed.reading
                                accent: page.accent
                                noun: page.ofKinds ? "object" : page.noun
                                hint: page.hints[page.subject] || ""
                                emptyText: page.ofSaves ? "Nothing is in this save" : "There are no " + (page.ofKinds ? "objects" : page.nouns) + (page.ofMaps ? " on this map" : " here")
                                noteWidth: Math.max(0, width - 110) * (page.ofKinds ? 0.4 : 0.6)  // 110: the numbers
                                nameElide: Text.ElideRight
                                noteColor: Theme.textSecondary
                            }
                            Label {
                                objectName: "selection"
                                Layout.fillWidth: true
                                visible: !!page.source && page.source.entries.total > 0
                                wrapMode: Text.Wrap
                                text: !page.source ? "" : page.source.tooMany
                                      ? page.source.selectionText + ", in too many separate pieces for one export. "
                                        + "Select fewer, or use Export all."
                                      : page.source.selectionText
                                color: page.source && page.source.tooMany ? Theme.critical : Theme.textTertiary
                                font.pixelSize: 11
                            }
                        }
                        Rectangle { Layout.fillHeight: true; implicitWidth: 1; color: Theme.stroke }

                        PlacedPreview {
                            Layout.fillWidth: true
                            Layout.fillHeight: true
                            line: page.preview
                            rows: page.source ? page.source.rows : null
                            images: page.placed.images || ""
                            portraits: page.placed.portraits || ""
                            screen: page.placed.screen || ""
                            noun: page.noun
                        }
                    }
                }

                ScreenOptions {
                    id: form
                    Layout.fillWidth: true
                    Layout.leftMargin: 28; Layout.rightMargin: 28
                    visible: page.mapKey.length > 0 && !page.placed.error
                    ws: page.ws
                    accent: page.accent
                    formName: "placedForm"
                    itemKey: page.mapKey + (page.source ? page.source.save + page.source.selectionText : "")
                }

                OutputCard {
                    Layout.fillWidth: true
                    Layout.leftMargin: 28; Layout.rightMargin: 28; Layout.bottomMargin: 24
                    ws: page.ws
                    folder: result.folder
                }
            }
        }
    }
}
