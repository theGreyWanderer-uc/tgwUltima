import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import TitanDesktop

// Archives: the flavor's container files (titan._meta.list_archives), the entries in the chosen
// one, and what an entry holds. Looking needs no run; Export runs titan's archive-extract for
// the selected entries, Export all for the whole archive.
SplitView {
    id: page
    property var ws
    property color accent: Theme.titan
    readonly property var source: ws ? ws.archives : null
    readonly property var archive: source ? source.archive : ({})
    readonly property var preview: source ? source.preview : ({})
    readonly property string archiveKey: archive.key || ""
    onArchiveKeyChanged: { form.dropPaths(); entries.clearFilter() }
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
        SplitView.preferredWidth: 260
        SplitView.minimumWidth: 200
        source: page.source
        noun: "archive"
        accent: page.accent
    }

    ColumnLayout {
        SplitView.fillWidth: true
        spacing: 0

        PageHeader {
            ws: page.ws
            accent: page.accent
            title: page.archive.title || "Archives"
            flick: detail.contentItem
            Button {
                objectName: "exportAll"
                visible: !!page.source && page.source.entries.total > 1
                text: "Export all"
                enabled: !!page.ws && !page.ws.job.running
                onClicked: page.ws.runAll(form.values)
                ToolTip.visible: hovered
                ToolTip.text: "Export every entry of " + (page.archive.title || "")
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
                    screen: "archives"
                }
                InfoBar {
                    objectName: "archiveError"
                    Layout.fillWidth: true
                    Layout.leftMargin: 28; Layout.rightMargin: 28
                    visible: !!page.archive.error
                    severity: "critical"
                    title: "titan can't read this archive"
                    message: page.archive.error || ""
                }

                // What the archive is, and where.
                ColumnLayout {
                    Layout.fillWidth: true
                    Layout.leftMargin: 28; Layout.rightMargin: 28
                    visible: page.archiveKey.length > 0
                    spacing: 2
                    Label {
                        objectName: "archiveFacts"
                        Layout.fillWidth: true
                        elide: Text.ElideRight
                        text: [...(page.archive.notes || []), ...(page.archive.facts || [])].join("  ·  ")
                        color: Theme.textSecondary
                    }
                    Label {
                        Layout.fillWidth: true
                        elide: Text.ElideMiddle
                        text: page.archive.path || ""
                        color: Theme.textTertiary
                        font.pixelSize: 12
                    }
                }

                // The entries, and what the current one holds.
                Rectangle {
                    Layout.fillWidth: true
                    Layout.leftMargin: 28; Layout.rightMargin: 28
                    Layout.preferredHeight: Math.max(340, detail.height - 150)
                    visible: page.archiveKey.length > 0 && !page.archive.error
                    radius: Theme.radiusCard
                    color: Theme.card
                    border.color: Theme.strokeSubtle

                    RowLayout {
                        anchors { fill: parent; margins: 14 }
                        spacing: 16

                        ColumnLayout {
                            Layout.fillHeight: true
                            Layout.preferredWidth: page.source && page.source.entries.named ? 320 : 210
                            Layout.maximumWidth: Layout.preferredWidth
                            spacing: 8
                            EntryList {
                                id: entries
                                Layout.fillWidth: true
                                Layout.fillHeight: true
                                source: page.source ? page.source.entries : null
                                reading: !!page.archive.reading
                                accent: page.accent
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

                        ColumnLayout {
                            Layout.fillWidth: true
                            Layout.fillHeight: true
                            visible: page.preview.number !== undefined
                            spacing: 4
                            RowLayout {
                                spacing: 10
                                Label {
                                    objectName: "entryTitle"
                                    text: "Entry " + page.preview.number
                                    font.pixelSize: 16
                                    font.weight: Font.DemiBold
                                    color: Theme.text
                                }
                                Chip { objectName: "entryLabel"; visible: text.length > 0; text: page.preview.label || ""; tone: page.accent }
                                Label { text: page.preview.size || ""; color: Theme.textSecondary }
                                Item { Layout.fillWidth: true }
                            }
                            Label {
                                Layout.fillWidth: true
                                visible: text.length > 0
                                text: page.preview.name || ""
                                elide: Text.ElideMiddle
                                color: Theme.textSecondary
                                font.pixelSize: 12
                            }
                            Label {
                                objectName: "entryError"
                                Layout.fillWidth: true
                                visible: text.length > 0
                                text: page.preview.error || ""
                                wrapMode: Text.Wrap
                                color: Theme.critical
                            }
                            Rectangle {
                                id: body
                                Layout.fillWidth: true
                                Layout.fillHeight: true
                                Layout.topMargin: 4
                                visible: !page.preview.error
                                radius: Theme.radius
                                color: Theme.bgDeep
                                border.color: Theme.strokeSubtle
                                TextMetrics {  // a line of 16 bytes
                                    id: fullLine
                                    font.family: Theme.monoFont
                                    font.pixelSize: 11
                                    text: "0".repeat(73)
                                }
                                ScrollView {
                                    anchors { fill: parent; margins: 1 }
                                    TextArea {
                                        id: bytes
                                        objectName: "entryBody"
                                        readOnly: true
                                        selectByMouse: true
                                        // Beside a list with names, or in a small window, only 8 bytes a line fit.
                                        readonly property bool narrow: body.width < fullLine.advanceWidth + leftPadding + rightPadding
                                        text: (narrow && page.preview.narrow) || page.preview.body || ""
                                        verticalAlignment: TextEdit.AlignTop
                                        textFormat: TextEdit.PlainText
                                        wrapMode: page.preview.isText ? TextEdit.Wrap : TextEdit.NoWrap
                                        font.family: page.preview.isText ? Theme.uiFont : Theme.monoFont
                                        font.pixelSize: page.preview.isText ? 13 : 11
                                        color: Theme.textSecondary
                                        background: null
                                        onTextChanged: cursorPosition = 0  // another entry: from its start
                                    }
                                }
                            }
                            Label {
                                visible: text.length > 0
                                text: page.preview.cut ? page.preview.cut + " of it. Export it to see the rest." : ""
                                color: Theme.textTertiary
                                font.pixelSize: 11
                            }
                        }
                        Item { visible: page.preview.number === undefined; Layout.fillWidth: true }
                    }
                }

                ScreenOptions {
                    id: form
                    Layout.fillWidth: true
                    Layout.leftMargin: 28; Layout.rightMargin: 28
                    visible: page.archiveKey.length > 0 && !page.archive.error
                    ws: page.ws
                    accent: page.accent
                    formName: "archiveForm"
                    itemKey: page.archiveKey + (page.source ? page.source.selectionText : "")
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
