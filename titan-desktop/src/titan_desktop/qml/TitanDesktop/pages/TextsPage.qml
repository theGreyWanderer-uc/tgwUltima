import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import TitanDesktop

// Conversations, Books & signs, Names & game text, and Scripts: the flavor's sets of them
// (titan._meta.list_texts), the texts in the chosen one, and what is written in the current one. The
// filter looks through the texts too, not only their names. Reading needs no run; Export runs titan's
// talkset-export, bookset-export, textset-export or scriptset-export for the selected ones, Export
// all for the whole set.
SplitView {
    id: page
    property var ws
    property color accent: Theme.titan
    property var source  // the backend's TextScreen
    readonly property var opened: source ? source.textSet : ({})
    readonly property var preview: source ? source.preview : ({})
    readonly property string setKey: opened.key || ""
    // Names and messages: the list has each one whole.
    readonly property bool brief: !!opened.short
    // What the set calls its texts: a book, sign, name, conversation, script.
    readonly property string noun: opened.entryNoun || "text"
    readonly property string nouns: opened.entryNouns || "texts"
    onSetKeyChanged: { form.dropPaths(); entries.clearFilter() }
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
        SplitView.preferredWidth: 220
        SplitView.minimumWidth: 170
        // With one set there is nothing to pick: the texts get the room.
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
                    namesFiles: page.brief  // one table; the others go into a folder
                }
                InfoBar {
                    objectName: "textSetError"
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
                        objectName: "textSetFacts"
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

                // The texts, and what the current one says.
                Rectangle {
                    Layout.fillWidth: true
                    Layout.leftMargin: 28; Layout.rightMargin: 28
                    Layout.preferredHeight: Math.max(340, detail.height - 80)
                    visible: page.setKey.length > 0 && !page.opened.error
                    radius: Theme.radiusCard
                    color: Theme.card
                    border.color: Theme.strokeSubtle

                    RowLayout {
                        id: halves
                        anchors { fill: parent; margins: 14 }
                        spacing: 16

                        ColumnLayout {
                            Layout.fillHeight: true
                            Layout.preferredWidth: page.brief ? halves.width : Math.min(460, Math.round(halves.width * 0.4))
                            Layout.maximumWidth: Layout.preferredWidth
                            spacing: 8
                            EntryList {
                                id: entries
                                Layout.fillWidth: true
                                Layout.fillHeight: true
                                source: page.source ? page.source.entries : null
                                reading: !!page.opened.reading
                                accent: page.accent
                                noun: page.noun
                                hint: page.brief ? "Filter by words or number" : "Filter by name or what is in it"
                                emptyText: "There are no " + page.nouns + " here"
                                noteWidth: Math.max(0, width - 110) * (page.brief ? 0.35 : 0.55)  // 110: the numbers
                                nameElide: Text.ElideRight
                                noteColor: Theme.textSecondary
                            }
                            Label {
                                objectName: "searching"
                                Layout.fillWidth: true
                                visible: !!page.source && page.source.searching
                                text: "Looking through the " + page.nouns + "…"
                                color: Theme.textSecondary
                                font.pixelSize: 11
                            }
                            // A message is often longer than its line in the list.
                            ScrollView {
                                Layout.fillWidth: true
                                Layout.preferredHeight: 96
                                visible: page.brief && !!page.source && page.source.entries.total > 0
                                contentWidth: availableWidth
                                TextArea {
                                    objectName: "wholeText"
                                    readOnly: true
                                    selectByMouse: true
                                    wrapMode: TextArea.Wrap
                                    textFormat: TextArea.PlainText
                                    text: [page.preview.text, page.preview.note].filter(t => t).join("\n\n")
                                    font.pixelSize: 13
                                    verticalAlignment: TextArea.AlignTop
                                }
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
                        Rectangle {
                            visible: !page.brief
                            Layout.fillHeight: true
                            implicitWidth: 1
                            color: Theme.stroke
                        }
                        TextView {
                            visible: !page.brief
                            Layout.fillWidth: true
                            Layout.fillHeight: true
                            text: page.preview
                            lines: page.source ? page.source.lines : null
                            accent: page.accent
                            noun: page.noun
                            onCopy: page.source.copyText()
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
                    formName: "textForm"
                    itemKey: page.setKey + (page.source ? page.source.selectionText : "")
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
