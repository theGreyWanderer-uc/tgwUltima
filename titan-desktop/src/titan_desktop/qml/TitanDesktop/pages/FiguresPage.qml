import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import TitanDesktop

// 3D models, and Animations: the flavor's sets of them (titan._meta.list_models, list_animations), what is
// in the chosen one as thumbnails, what the current figure does and from where it can be seen, and the
// stage that shows it. Looking needs no run; Export runs titan's modelset-export or animset-export for the
// selected ones (of a figure, the selected moves), Export all for the whole set.
SplitView {
    id: page
    property var ws
    property color accent: Theme.titan
    property var source  // the backend's ModelScreen or AnimationScreen
    readonly property var opened: source ? source.figureSet : ({})
    readonly property var preview: source ? source.preview : ({})
    readonly property string setKey: opened.key || ""
    readonly property bool moving: !!source && !!source.moves  // the Animations page
    readonly property var sides: moving ? source.sides : []
    // What the set calls them: a model, piece, figure, creature, cutscene.
    readonly property string noun: opened.entryNoun || "model"
    readonly property string nouns: opened.entryNouns || "models"
    onSetKeyChanged: { form.dropPaths(); filter.clear(); moves.clearFilter() }
    Component.onCompleted: if (source) source.open()

    function written(n) { return n.toLocaleString(Qt.locale(), "f", 0) }
    // Export, or first ask: a whole set can be tens of thousands of animations.
    function start(everything) {
        const many = moving ? source.tooManyToWrite(everything) : 0
        if (many) { ask.everything = everything; ask.many = many; ask.open() }
        else run(everything)
    }
    function run(everything) { if (everything) ws.runAll(form.values); else ws.runForm(form.values) }

    Connections {
        target: page.moving ? page.source : null
        function onMovesListed() { moves.clearFilter() }  // it fits none of the new figure's moves
    }
    Dialog {
        id: ask
        objectName: "askMany"
        property bool everything: false
        property int many: 0
        parent: Overlay.overlay
        anchors.centerIn: parent
        width: Math.min(440, parent ? parent.width - 40 : 440)
        modal: true
        title: "Export " + page.written(many) + " animations?"
        standardButtons: Dialog.Ok | Dialog.Cancel
        onAccepted: page.run(everything)
        contentItem: ColumnLayout {  // a bare wrapped Label and the title keep changing the height
            Label {
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                text: "That takes titan a long time and writes as many files. You can cancel it on the way.\n\n"
                      + "To export fewer, select some " + page.nouns + " and moves, and use Export."
            }
        }
    }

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
        SplitView.preferredWidth: 200
        SplitView.minimumWidth: 160
        // With one set there is nothing to pick: what is in it gets the room.
        visible: !!page.source && (page.source.loading || page.source.items.length !== 1)
        source: page.source
        noun: "set"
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
                onClicked: page.start(true)
                ToolTip.visible: hovered
                ToolTip.text: page.source ? "Export all " + page.written(page.source.entries.total) + " " + page.nouns
                                            + (page.moving && page.opened.moves ? " with all their moves" : "") : ""
            }
            Button {
                objectName: "export"
                text: "Export"
                highlighted: true
                enabled: !!page.ws && !page.ws.job.running && !!page.source && page.source.canExport
                onClicked: page.start(false)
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
                    title: "titan can't read these " + page.nouns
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

                // The thumbnails, the moves and the stage: side by side, or in a narrow window the
                // thumbnails above the others.
                Rectangle {
                    id: card
                    readonly property bool withMoves: !!page.opened.moves
                    readonly property bool beside: width > (withMoves ? 700 : 560)
                    readonly property real room: width - 28
                    Layout.fillWidth: true
                    Layout.leftMargin: 28; Layout.rightMargin: 28
                    Layout.preferredHeight: beside ? Math.max(440, detail.height - 80) : 800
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
                            Layout.minimumWidth: 100
                            spacing: 8
                            FilterBox {
                                id: filter
                                objectName: "figureFilter"
                                Layout.fillWidth: true
                                enabled: !!page.source && page.source.entries.total > 1
                                placeholderText: page.source && page.source.entries.named
                                                 ? "Filter by name, number or 100-200" : "Filter by number or 100-200"
                                clearTip: "Show every " + page.noun + " (Esc)"
                                onTextChanged: if (page.source) page.source.entries.setFilter(text)
                                Component.onCompleted: if (page.source) text = page.source.entries.filter
                                Keys.onDownPressed: grid.forceActiveFocus()
                            }
                            PictureGrid {
                                id: grid
                                objectName: "figureGrid"
                                Layout.fillWidth: true
                                Layout.fillHeight: true
                                source: page.source ? page.source.entries : null
                                images: page.opened.images || ""
                                reading: !!page.opened.reading
                                accent: page.accent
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
                        RowLayout {
                            Layout.fillWidth: !card.beside
                            Layout.fillHeight: card.beside
                            // Room for two columns of thumbnails, at least, is left.
                            Layout.preferredWidth: card.withMoves ? Math.max(480, card.room * 0.66) : Math.max(300, card.room * 0.55)
                            Layout.maximumWidth: card.beside ? Layout.preferredWidth : Number.POSITIVE_INFINITY
                            Layout.preferredHeight: card.beside ? -1 : 420
                            spacing: 16
                            EntryList {
                                id: moves
                                name: "move"
                                Layout.preferredWidth: Math.max(170, Math.min(280, card.room * 0.24))
                                Layout.maximumWidth: Layout.preferredWidth
                                Layout.fillHeight: true
                                visible: card.withMoves
                                source: page.moving ? page.source.moves : null
                                accent: page.accent
                                noun: "move"
                                numberWidth: 22
                                noteWidth: 0  // they are long, and beside the stage's title anyway
                                nameElide: Text.ElideRight
                                hint: "Filter moves"
                                emptyText: ""
                            }
                            ColumnLayout {
                                Layout.fillWidth: true
                                Layout.fillHeight: true
                                spacing: 8
                                StageView {
                                    objectName: "stageView"
                                    Layout.fillWidth: true
                                    Layout.fillHeight: true
                                    stage: page.source ? page.source.stage : null
                                    soundtrack: page.moving ? page.source.soundtrack : null
                                    preview: page.preview
                                    noun: page.noun
                                    sided: page.sides.length > 1
                                    accent: page.accent
                                    onSideTurned: (right) => page.source.turnSide(right)
                                }
                                RowLayout {
                                    Layout.fillWidth: true
                                    visible: page.sides.length > 1
                                    spacing: 8
                                    Label { text: "From"; color: Theme.textSecondary; font.pixelSize: 12 }
                                    ComboBox {
                                        objectName: "side"
                                        Layout.fillWidth: true
                                        Layout.maximumWidth: 150
                                        model: page.sides
                                        // Read again with the list: a new model starts at its first row.
                                        currentIndex: page.moving ? page.sides.indexOf(page.source.side) : -1
                                        onActivated: page.source.setSide(currentText)
                                    }
                                    CheckBox {
                                        objectName: "everySide"
                                        text: "Export every side"
                                        checked: page.moving && page.source.everySide
                                        onToggled: page.source.setEverySide(checked)
                                        ToolTip.visible: hovered
                                        ToolTip.delay: 600
                                        ToolTip.text: "Write each move once for every side, rather than only from this one"
                                    }
                                    Item { Layout.fillWidth: true }
                                }
                            }
                        }
                    }
                }

                // The rest titan knows of the current one.
                ColumnLayout {
                    Layout.fillWidth: true
                    Layout.leftMargin: 28; Layout.rightMargin: 28
                    visible: details.count > 0 && !page.opened.error
                    spacing: 4
                    Label { text: "Details"; font.weight: Font.DemiBold; color: Theme.text; font.pixelSize: 15; Layout.bottomMargin: 2 }
                    Repeater {
                        id: details
                        model: page.preview.details || []
                        RowLayout {
                            required property var modelData
                            Layout.fillWidth: true
                            spacing: 12
                            Label {
                                Layout.preferredWidth: 140
                                Layout.alignment: Qt.AlignTop
                                text: modelData.name
                                color: Theme.textTertiary
                                font.pixelSize: 12
                            }
                            Label {
                                objectName: "detail"
                                Layout.fillWidth: true
                                text: modelData.value
                                textFormat: Text.PlainText
                                wrapMode: Text.Wrap
                                color: Theme.textSecondary
                                font.pixelSize: 12
                            }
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
                    formName: "figureForm"
                    itemKey: page.setKey + (page.source ? page.source.selectionText + page.source.stage.turn + "|" + page.source.stage.tilt : "")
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
