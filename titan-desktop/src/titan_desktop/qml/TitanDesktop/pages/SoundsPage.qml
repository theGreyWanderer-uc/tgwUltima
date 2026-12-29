import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import TitanDesktop

// Sounds & speech, and Music: the flavor's sets of them (titan._meta.list_sounds), the sounds in the
// chosen one, and a player. Listening needs no run; Export runs titan's soundset-export or
// track-export for the selected ones, Export all for the whole set.
SplitView {
    id: page
    property var ws
    property color accent: Theme.titan
    property var source  // the backend's SoundScreen
    readonly property var opened: source ? source.soundSet : ({})
    readonly property string setKey: opened.key || ""
    // What the set calls its sounds: a sound, recording, song.
    readonly property string noun: opened.entryNoun || "sound"
    readonly property string nouns: opened.entryNouns || "sounds"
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
        SplitView.preferredWidth: 250
        SplitView.minimumWidth: 180
        // A game with one set (UO) has nothing to pick: the sounds get the room.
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

                Rectangle {
                    Layout.fillWidth: true
                    Layout.leftMargin: 28; Layout.rightMargin: 28
                    Layout.preferredHeight: Math.max(280, detail.height - 80)
                    visible: page.setKey.length > 0 && !page.opened.error
                    radius: Theme.radiusCard
                    color: Theme.card
                    border.color: Theme.strokeSubtle

                    ColumnLayout {
                        anchors { fill: parent; margins: 14 }
                        spacing: 10
                        EntryList {
                            id: entries
                            Layout.fillWidth: true
                            Layout.fillHeight: true
                            source: page.source ? page.source.entries : null
                            reading: !!page.opened.reading
                            accent: page.accent
                            noun: page.noun
                            emptyText: "This set is empty"
                            playable: true
                            playing: page.source && page.source.player.busy ? page.source.playing : -1
                            held: !!page.source && page.source.player.state === "paused"
                            onToggled: (number) => page.source.toggle(number)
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
                }

                // How music for the MT-32 is exported. Playing it here always takes today's.
                Rectangle {
                    objectName: "instruments"
                    Layout.fillWidth: true
                    Layout.leftMargin: 28; Layout.rightMargin: 28
                    implicitHeight: midiRow.implicitHeight + 24
                    visible: !!page.opened.mt32 && !page.opened.error
                    radius: Theme.radiusCard
                    color: Theme.card
                    border.color: Theme.strokeSubtle
                    RowLayout {
                        id: midiRow
                        anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; margins: 14 }
                        spacing: 12
                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 2
                            Label { text: "Export for today's players"; color: Theme.text }
                            Label {
                                Layout.fillWidth: true
                                wrapMode: Text.Wrap
                                text: "With the instrument numbers of General MIDI. Off: as the game has them, "
                                      + "for an MT-32 or a program that acts as one."
                                color: Theme.textTertiary
                                font.pixelSize: 12
                            }
                        }
                        Switch {
                            objectName: "generalMidi"
                            checked: !!page.source && page.source.generalMidi
                            onToggled: page.source.setGeneralMidi(checked)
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
                    formName: "soundForm"
                    itemKey: page.setKey + (page.source ? page.source.selectionText + page.source.generalMidi : "")
                }

                OutputCard {
                    Layout.fillWidth: true
                    Layout.leftMargin: 28; Layout.rightMargin: 28; Layout.bottomMargin: 24
                    ws: page.ws
                    folder: result.folder
                }
            }
        }

        // Below the scrolling part, so it stays in sight.
        Rectangle {
            Layout.fillWidth: true
            implicitHeight: player.implicitHeight + 24
            visible: page.setKey.length > 0 && !page.opened.error
            color: Theme.card
            Rectangle { width: parent.width; height: 1; color: Theme.stroke }
            PlayerBar {
                id: player
                objectName: "playerBar"
                anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter
                          leftMargin: 28; rightMargin: 28 }
                source: page.source
                noun: page.noun
                accent: page.accent
                about: page.opened.mt32 ? "Written for an MT-32, played with your system's instruments" : ""
            }
        }
    }
}
