import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import TitanDesktop

// Sprites, Tiles & textures, Gumps, and Story pictures: the flavor's sets of pictures
// (titan._meta.list_pictures) as thumbnails, and one picture with its frames. Looking needs no run;
// Export runs titan's sprite-export, tileset-export, gumpset-export or sceneset-export for the
// selected ones, Export all for the whole set.
//
// Fonts is the same page: its sets are fonts and their pictures the characters (fontset-export). On top is
// a text written in the open one.
SplitView {
    id: page
    property var ws
    property color accent: Theme.titan
    property var source  // the backend's PictureScreen, or FontScreen
    readonly property bool ofFonts: !!source && source.ofFonts
    property bool fill: false  // tiles are small and all of one size: they fill their boxes
    readonly property var opened: source ? source.pictureSet : ({})
    readonly property var palettes: source ? source.palettes : []
    readonly property string setKey: opened.key || ""
    readonly property string images: opened.images || ""
    // What the set calls its pictures: a sprite, tile, texture, button.
    readonly property string noun: opened.entryNoun || "picture"
    readonly property string nouns: opened.entryNouns || "pictures"
    onSetKeyChanged: { form.dropPaths(); filter.clear() }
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

    PickList {
        SplitView.preferredWidth: 230
        SplitView.minimumWidth: 180
        // A game with one set (U8, UO, U9) has nothing to pick: the pictures get the room.
        visible: !!page.source && (page.source.loading || page.source.items.length !== 1)
        source: page.source
        filterable: false
        accent: page.accent
    }

    ColumnLayout {
        SplitView.fillWidth: true
        spacing: 0

        PageHeader {
            ws: page.ws
            accent: page.accent
            title: page.opened.title || (page.ws ? page.ws.pageInfo.label || "" : "")
            flick: detail.contentItem
            Button {
                objectName: "exportAll"
                visible: !!page.source && page.source.entries.total > 1
                text: "Export all"
                enabled: !!page.ws && !page.ws.job.running
                onClicked: page.ws.runAll(form.values)
                ToolTip.visible: hovered
                ToolTip.text: page.source ? "Export all " + page.source.entries.total.toLocaleString(Qt.locale(), "f", 0) + " " + page.nouns : ""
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
                }
                InfoBar {
                    objectName: "setError"
                    Layout.fillWidth: true
                    Layout.leftMargin: 28; Layout.rightMargin: 28
                    visible: !!page.opened.error
                    severity: "critical"
                    title: "titan can't read " + (page.ofFonts ? "this font" : "these " + page.nouns)
                    message: page.opened.error || ""
                }
                ColumnLayout {
                    Layout.fillWidth: true
                    Layout.leftMargin: 28; Layout.rightMargin: 28
                    visible: page.setKey.length > 0
                    spacing: 2
                    Label {
                        objectName: "setFacts"
                        Layout.fillWidth: true
                        elide: Text.ElideRight
                        text: [...(page.opened.facts || []), ...(page.opened.notes || [])].join("  ·  ")
                        color: Theme.textSecondary
                    }
                    Label {
                        Layout.fillWidth: true
                        elide: Text.ElideMiddle
                        text: page.opened.path || ""
                        color: Theme.textTertiary
                        font.pixelSize: 12
                    }
                }

                FontSample {
                    id: sample
                    objectName: "fontCard"
                    Layout.fillWidth: true
                    Layout.leftMargin: 28; Layout.rightMargin: 28
                    visible: page.ofFonts && page.setKey.length > 0 && !page.opened.error
                    ws: page.ws
                    source: page.ofFonts ? page.source : null
                    formValues: form.values
                }

                // The thumbnails, and the current one: beside them, or in a narrow window below.
                Rectangle {
                    id: card
                    readonly property bool beside: width > 620
                    Layout.fillWidth: true
                    Layout.leftMargin: 28; Layout.rightMargin: 28
                    Layout.preferredHeight: beside ? Math.max(page.ofFonts ? 380 : 440, detail.height - 80) : 760
                    visible: page.setKey.length > 0 && !page.opened.error
                    radius: Theme.radiusCard
                    color: Theme.card
                    border.color: Theme.strokeSubtle

                    GridLayout {
                        anchors { fill: parent; margins: 14 }
                        columns: card.beside ? 2 : 1
                        columnSpacing: 16; rowSpacing: 14

                        ColumnLayout {
                            Layout.fillWidth: true
                            Layout.fillHeight: true
                            spacing: 8
                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 8
                                FilterBox {
                                    id: filter
                                    objectName: "pictureFilter"
                                    Layout.fillWidth: true
                                    enabled: !!page.source && page.source.entries.total > 1
                                    placeholderText: page.source && page.source.entries.named
                                                     ? "Filter by name, number or 100-200" : "Filter by number or 100-200"
                                    clearTip: "Show every " + page.noun + " (Esc)"
                                    onTextChanged: if (page.source) page.source.entries.setFilter(text)
                                    Component.onCompleted: if (page.source) text = page.source.entries.filter
                                    Keys.onDownPressed: grid.forceActiveFocus()
                                }
                                ComboBox {
                                    objectName: "picturePalette"
                                    Layout.preferredWidth: 150
                                    visible: page.palettes.length > 1
                                    model: page.palettes
                                    textRole: "title"
                                    valueRole: "key"
                                    // Read again with the list: a new model starts at its first row.
                                    currentIndex: page.palettes.findIndex(p => p.key === page.source.palette)
                                    onActivated: page.source.setPalette(currentValue)
                                    ToolTip.visible: hovered && !popup.visible
                                    ToolTip.delay: 600
                                    ToolTip.text: "The palette the " + page.nouns + " are shown and exported in"
                                }
                            }
                            PictureGrid {
                                id: grid
                                objectName: "pictureGrid"
                                Layout.fillWidth: true
                                Layout.fillHeight: true
                                source: page.source ? page.source.entries : null
                                images: page.images
                                reading: !!page.opened.reading
                                accent: page.accent
                                maxZoom: page.fill ? 8 : 3
                                emptyText: filter.text.trim() ? "No " + page.noun + " matches “" + filter.text.trim() + "”"
                                                              : "This set is empty"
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
                        PicturePreview {
                            objectName: "picturePreview"
                            Layout.fillWidth: !card.beside
                            Layout.fillHeight: card.beside
                            Layout.preferredWidth: 300
                            Layout.maximumWidth: card.beside ? 300 : Number.POSITIVE_INFINITY
                            Layout.preferredHeight: card.beside ? -1 : 340
                            picture: page.source ? page.source.preview : ({})
                            noun: page.noun
                            fill: page.fill
                            accent: page.accent
                        }
                    }
                }

                ScreenOptions {
                    id: form
                    Layout.fillWidth: true
                    Layout.leftMargin: 28; Layout.rightMargin: 28
                    visible: page.setKey.length > 0 && !page.opened.error
                    ws: page.ws
                    accent: page.accent
                    formName: "pictureForm"
                    itemKey: page.setKey + (page.source ? page.source.selectionText + page.source.palette : "")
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
