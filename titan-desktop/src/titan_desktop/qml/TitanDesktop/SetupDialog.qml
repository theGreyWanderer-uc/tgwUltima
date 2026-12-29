import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts
import TitanDesktop

// Where one game is installed: titan's answer (the folder in use, the others it finds) and a
// folder of your own. titan checks the folder and saves it (titan._meta.configure_install);
// the desktop only asks. Open it with app.openSetup(gameId).
Popup {
    id: dialog
    readonly property var game: app.setupGame
    readonly property var parts: app.setupParts
    readonly property color accent: game.accent || Theme.titan
    property string choosingFor: ""  // titan's id of the part a folder is being chosen for

    Connections {
        target: app
        function onSetupChanged() {
            if (app.setupGame.id && !dialog.opened) dialog.open()
            else if (!app.setupGame.id && dialog.opened) dialog.close()
        }
    }
    onClosed: if (app.setupGame.id) app.closeSetup()

    objectName: "setupDialog"
    parent: Overlay.overlay
    anchors.centerIn: parent
    width: Math.min(720, parent ? parent.width - 64 : 720)
    height: Math.min(implicitHeight, parent ? parent.height - 64 : implicitHeight)
    modal: true
    focus: true
    padding: 24
    palette.active.accent: accent  // by group, as in Main.qml
    palette.inactive.accent: accent
    palette.disabled.accent: Theme.disabledAccent
    background: Rectangle { color: Theme.layer; radius: Theme.radiusLarge; border.color: Theme.stroke }
    Overlay.modal: Rectangle { color: Theme.alpha("#000000", 0.55) }

    FolderDialog {
        id: folderDialog
        title: "Folder with " + (dialog.game.title || "the game")
        onAccepted: app.useInstall(dialog.choosingFor, app.localPath(selectedFolder))
    }

    contentItem: ColumnLayout {
        spacing: 16

        ColumnLayout {
            spacing: 2
            Label {
                text: "Set up " + (dialog.game.title || "")
                font.family: Theme.displayFont
                font.pixelSize: 24
                font.weight: Font.DemiBold
                color: Theme.text
            }
            Label { text: "Choose the folder the game is installed in."; color: Theme.textSecondary }
        }

        InfoBar {
            objectName: "setupError"
            Layout.fillWidth: true
            visible: app.setupError.length > 0
            severity: "critical"
            message: app.setupError
            maxMessageHeight: 120
        }

        BusyIndicator {
            Layout.alignment: Qt.AlignHCenter
            visible: app.setupBusy && dialog.parts.length === 0
            running: visible
        }

        ScrollView {
            id: scroller
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.preferredHeight: partsColumn.implicitHeight
            visible: dialog.parts.length > 0
            contentWidth: availableWidth
            clip: true

            ColumnLayout {
                id: partsColumn
                width: scroller.availableWidth
                spacing: 18

                Repeater {
                    model: dialog.parts
                    ColumnLayout {
                        id: part
                        required property var modelData
                        Layout.fillWidth: true
                        spacing: 6

                        RowLayout {
                            spacing: 8
                            Label {
                                text: part.modelData.title
                                font.pixelSize: 15
                                font.weight: Font.DemiBold
                                color: Theme.text
                            }
                            Chip {
                                visible: !part.modelData.current
                                text: part.modelData.options.length > 0 ? "not in titan's config" : "not found"
                                tone: Theme.caution
                                implicitHeight: 20
                            }
                        }

                        FolderRow {
                            Layout.fillWidth: true
                            visible: part.modelData.current.length > 0
                            folder: part.modelData.current
                            note: part.modelData.gone || "in use"
                            tone: part.modelData.gone ? Theme.critical : Theme.success
                        }
                        Repeater {
                            model: part.modelData.options
                            FolderRow {
                                required property var modelData
                                Layout.fillWidth: true
                                folder: modelData.root
                                note: modelData.used ? "in use through Exult" : modelData.source || "usual folder"
                                tone: modelData.used ? Theme.success : Theme.textSecondary
                                usable: true
                                onUse: app.useInstall(part.modelData.gameId, modelData.root)
                            }
                        }
                        Button {
                            text: "Choose folder…"
                            enabled: !app.setupBusy
                            onClicked: {
                                dialog.choosingFor = part.modelData.gameId
                                const start = app.folderUrl(part.modelData.gone ? "" : part.modelData.current)
                                if (start.toString()) folderDialog.currentFolder = start
                                folderDialog.open()
                            }
                        }
                    }
                }
            }
        }

        Label {
            Layout.fillWidth: true
            text: "titan checks the folder and saves it in " + app.setupTarget + "."
                + (app.setupTargetExists ? " A backup of that file is kept beside it." : "")
            wrapMode: Text.Wrap
            font.pixelSize: 12
            color: Theme.textTertiary
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: 8
            Button {
                text: "Set up all games in a terminal"
                flat: true
                onClicked: { app.closeSetup(); app.runTitanSetup() }
                ToolTip.visible: hovered
                ToolTip.text: "Runs titan setup, which asks about every game"
            }
            Item { Layout.fillWidth: true }
            BusyIndicator {  // saving can take a while: titan extracts U8's map data
                visible: app.setupBusy && dialog.parts.length > 0
                running: visible
                implicitWidth: 24
                implicitHeight: 24
            }
            Button { text: "Close"; onClicked: app.closeSetup() }
        }
    }

    component FolderRow: Rectangle {
        id: row
        property string folder
        property string note
        property color tone: Theme.textSecondary
        property bool usable: false
        signal use()

        implicitHeight: 46
        radius: Theme.radius
        color: Theme.card
        border.color: Theme.strokeSubtle
        RowLayout {
            anchors { fill: parent; leftMargin: 14; rightMargin: 8 }
            spacing: 10
            Label {
                Layout.fillWidth: true
                text: row.folder
                font.family: Theme.monoFont
                font.pixelSize: 12
                color: Theme.text
                elide: Text.ElideMiddle
                ToolTip.visible: truncated && folderHover.hovered
                ToolTip.text: row.folder
                HoverHandler { id: folderHover }
            }
            Chip { text: row.note; tone: row.tone; dot: !row.usable; implicitHeight: 20 }
            Button {
                visible: row.usable
                text: "Use this folder"
                highlighted: true
                enabled: !app.setupBusy
                onClicked: row.use()
            }
        }
    }
}
