import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import TitanDesktop

// The layout every game shares: title bar · nav rail · content layer · status bar.
Item {
    id: root
    property var ws                    // backend Workspace
    property string statusMessage: ""
    readonly property color accent: ws ? ws.game.accent : Theme.titan

    function focusSearch() { search.forceActiveFocus(); search.selectAll() }

    Shortcut { sequences: ["Ctrl+K", "Ctrl+F"]; enabled: app.advanced; onActivated: root.focusSearch() }
    Shortcut {
        sequence: "Esc"
        onActivated: search.text.length ? (search.text = "") : app.closeGame()
    }

    Rectangle { anchors.fill: parent; color: Theme.bg }

    ColumnLayout {
        anchors.fill: parent
        spacing: 0

        // ── Title bar ───────────────────────────────────────────────────────
        Item {
            Layout.fillWidth: true
            Layout.preferredHeight: 60
            RowLayout {
                anchors { fill: parent; leftMargin: 10; rightMargin: 16 }
                spacing: 12

                ToolButton {
                    text: "←"
                    font.pixelSize: 16
                    onClicked: app.closeGame()
                    ToolTip.visible: hovered
                    ToolTip.text: app.flavors.count > 1 ? "Other flavors (Esc)" : "All games (Esc)"
                }
                Rectangle {
                    width: 38; height: 38; radius: 9
                    gradient: Gradient {
                        GradientStop { position: 0; color: root.accent }
                        GradientStop { position: 1; color: Qt.darker(root.accent, 1.8) }
                    }
                    Label {
                        anchors.centerIn: parent
                        text: root.ws ? root.ws.game.glyph : ""
                        font.family: Theme.glyphFont
                        font.pixelSize: text.length > 3 ? 12 : 15
                        color: "white"
                    }
                }
                ColumnLayout {
                    spacing: 0
                    Label {
                        text: root.ws ? root.ws.game.title : ""
                        font.family: Theme.displayFont
                        font.pixelSize: 16
                        font.weight: Font.DemiBold
                        color: Theme.text
                    }
                    Label {
                        text: root.ws ? root.ws.heading : ""
                        font.pixelSize: 12
                        color: Theme.textSecondary
                    }
                }
                Item { Layout.fillWidth: true }
                TextField {
                    id: search
                    visible: app.advanced
                    Layout.preferredWidth: Math.min(420, root.width * 0.34)
                    placeholderText: "Search titan commands   Ctrl+K"
                    onTextChanged: root.ws.setQuery(text)
                }
                Item { Layout.fillWidth: true }
                Switch {
                    text: "Advanced"
                    checked: app.advanced
                    onToggled: app.setAdvanced(checked)
                    ToolTip.visible: hovered
                    ToolTip.text: "Show titan's commands, search and free-text arguments"
                }
                Chip {
                    text: "titan " + app.titanVersion + (app.titanIsDevBuild ? " · dev" : "")
                    tone: app.titanIsDevBuild ? Theme.titan : Theme.textSecondary
                    dot: true
                }
            }
        }

        RowLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 0

            NavRail {
                Layout.fillHeight: true
                Layout.preferredWidth: 236
                ws: root.ws
                accent: root.accent
            }

            // Content layer with WinUI's rounded top-left corner.
            Item {
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                Rectangle {
                    anchors { fill: parent; rightMargin: -radius; bottomMargin: -radius }
                    radius: 10
                    color: Theme.layer
                    border.color: Theme.strokeSubtle
                }
                ColumnLayout {
                    anchors.fill: parent
                    spacing: 0
                    // A page with a screen of its own keeps titan's other commands beside it.
                    TabBar {
                        id: halves
                        objectName: "pageHalves"
                        Layout.leftMargin: 20
                        Layout.topMargin: 6
                        visible: !!root.ws && root.ws.hasScreen && !root.ws.loading
                        // A click sets currentIndex itself, which would end a plain binding.
                        Binding {
                            target: halves
                            property: "currentIndex"
                            value: root.ws && root.ws.screen ? 0 : 1
                            restoreMode: Binding.RestoreNone
                        }
                        TabButton {
                            // A single & would mark a shortcut key: "Tiles & textures".
                            text: root.ws ? (root.ws.pageInfo.label || "").replace(/&/g, "&&") : ""
                            width: implicitWidth
                            onClicked: root.ws.showScreen(true)
                        }
                        TabButton {
                            text: "titan's commands"
                            width: implicitWidth
                            onClicked: root.ws.showScreen(false)
                        }
                    }
                    Loader {
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        // A subject's page, by its id; the others are forms for titan's commands.
                        readonly property var screens: ({
                            maps: mapsPage, palettes: palettesPage, archives: archivesPage,
                            sprites: spritesPage, tiles: tilesPage, gumps: gumpsPage, scenes: scenesPage, fonts: fontsPage,
                            models: modelsPage, animations: animationsPage,
                            sounds: soundsPage, music: musicPage,
                            objects: objectsPage, containers: containersPage, eggs: eggsPage,
                            npcs: npcsPage, schedules: schedulesPage, monsters: monstersPage,
                            saves: savesPage, flags: flagsPage, types: typesPage, places: placesPage,
                            conversations: conversationsPage, books: booksPage, text: textPage, scripts: scriptsPage
                        })
                        sourceComponent: !root.ws ? null
                                       : root.ws.page === "overview" ? overviewPage
                                       : screens[root.ws.screen] || commandsPage
                    }
                    // Lives here, not in a page, so every page shows it and it keeps its roll state.
                    InstallBar {
                        Layout.fillWidth: true
                        Layout.preferredHeight: implicitHeight
                        visible: !!status.configured && !!status.needsInstall
                        status: root.ws ? root.ws.status : ({})
                        accent: root.accent
                        maxListHeight: Math.max(96, parent.height * 0.4)
                    }
                }
            }
        }

        StatusBar {
            Layout.fillWidth: true
            ws: root.ws
            message: root.statusMessage
        }
    }

    Component { id: overviewPage; OverviewPage { ws: root.ws; accent: root.accent } }
    Component { id: commandsPage; CommandsPage { ws: root.ws; accent: root.accent } }
    Component { id: mapsPage; MapsPage { ws: root.ws; accent: root.accent } }
    Component { id: palettesPage; PalettesPage { ws: root.ws; accent: root.accent } }
    Component { id: archivesPage; ArchivesPage { ws: root.ws; accent: root.accent } }
    Component {
        id: spritesPage
        PicturesPage { ws: root.ws; accent: root.accent; source: root.ws ? root.ws.sprites : null }
    }
    Component {
        id: tilesPage
        PicturesPage { ws: root.ws; accent: root.accent; source: root.ws ? root.ws.tiles : null; fill: true }
    }
    Component {
        id: gumpsPage
        PicturesPage { ws: root.ws; accent: root.accent; source: root.ws ? root.ws.gumps : null }
    }
    Component {
        id: scenesPage
        PicturesPage { ws: root.ws; accent: root.accent; source: root.ws ? root.ws.scenes : null }
    }
    Component {
        id: fontsPage
        PicturesPage { ws: root.ws; accent: root.accent; source: root.ws ? root.ws.fonts : null }
    }
    Component {
        id: modelsPage
        FiguresPage { ws: root.ws; accent: root.accent; source: root.ws ? root.ws.models : null }
    }
    Component {
        id: animationsPage
        FiguresPage { ws: root.ws; accent: root.accent; source: root.ws ? root.ws.animations : null }
    }
    Component {
        id: soundsPage
        SoundsPage { ws: root.ws; accent: root.accent; source: root.ws ? root.ws.sounds : null }
    }
    Component {
        id: musicPage
        SoundsPage { ws: root.ws; accent: root.accent; source: root.ws ? root.ws.music : null }
    }
    Component {
        id: objectsPage
        PlacedPage { ws: root.ws; accent: root.accent; source: root.ws ? root.ws.objects : null }
    }
    Component {
        id: containersPage
        PlacedPage { ws: root.ws; accent: root.accent; source: root.ws ? root.ws.containers : null }
    }
    Component {
        id: eggsPage
        PlacedPage { ws: root.ws; accent: root.accent; source: root.ws ? root.ws.eggs : null }
    }
    Component {
        id: npcsPage
        PlacedPage { ws: root.ws; accent: root.accent; source: root.ws ? root.ws.npcs : null }
    }
    Component {
        id: schedulesPage
        PlacedPage { ws: root.ws; accent: root.accent; source: root.ws ? root.ws.schedules : null }
    }
    Component {
        id: monstersPage
        PlacedPage { ws: root.ws; accent: root.accent; source: root.ws ? root.ws.monsters : null }
    }
    Component {
        id: savesPage
        PlacedPage { ws: root.ws; accent: root.accent; source: root.ws ? root.ws.saved : null }
    }
    Component {
        id: flagsPage
        FlagsPage { ws: root.ws; accent: root.accent; source: root.ws ? root.ws.flags : null }
    }
    Component {
        id: typesPage
        PlacedPage { ws: root.ws; accent: root.accent; source: root.ws ? root.ws.types : null }
    }
    Component {
        id: placesPage
        PlacedPage { ws: root.ws; accent: root.accent; source: root.ws ? root.ws.places : null }
    }
    Component {
        id: conversationsPage
        TextsPage { ws: root.ws; accent: root.accent; source: root.ws ? root.ws.conversations : null }
    }
    Component {
        id: booksPage
        TextsPage { ws: root.ws; accent: root.accent; source: root.ws ? root.ws.books : null }
    }
    Component {
        id: textPage
        TextsPage { ws: root.ws; accent: root.accent; source: root.ws ? root.ws.text : null }
    }
    Component {
        id: scriptsPage
        TextsPage { ws: root.ws; accent: root.accent; source: root.ws ? root.ws.scripts : null }
    }
}
