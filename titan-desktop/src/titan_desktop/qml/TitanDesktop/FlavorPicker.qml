import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import TitanDesktop

// A game's flavors (titan._meta.list_flavors): which install, engine and content to
// work on. Grouped by the game's parts (U7: Black Gate, Serpent Isle); mods sit
// indented under the engine they run on. A part titan knows no install of has a line that sets it
// up, and one that needs none a line that opens it. Shown only when there is a choice.
Item {
    id: root
    readonly property var game: app.pickingGame
    readonly property color accent: game.accent || Theme.titan

    readonly property var engineNames: ({ exult: "Exult", dos: "DOS", pentagram: "Pentagram", scummvm: "ScummVM" })
    function kindLabel(kind, engine) {
        if (kind === "engine") return engineNames[engine] || engine
        return ({ mod: "Mod", "exult-game": "Exult game", client: "Client", install: "Install" })[kind] || kind
    }
    function open(row) { if (row.id) app.openFlavor(row.id) }

    // The last one used, else titan's default, else the first; one that isn't there only
    // when nothing else is.
    function selectLast() {
        const rows = []
        for (let i = 0; i < list.count; ++i) rows.push(app.flavors.get(i))
        const last = rows.findIndex(r => r.id === app.lastFlavor && !r.gone)
        const usual = rows.findIndex(r => r["default"] && !r.gone)
        const there = rows.findIndex(r => !r.gone && r.offer !== "setup")
        list.currentIndex = last >= 0 ? last : usual >= 0 ? usual : Math.max(0, there)
    }

    Keys.onEscapePressed: app.closeFlavors()
    Keys.onUpPressed: list.decrementCurrentIndex()
    Keys.onDownPressed: list.incrementCurrentIndex()
    Keys.onReturnPressed: open(app.flavors.get(list.currentIndex))
    Keys.onEnterPressed: open(app.flavors.get(list.currentIndex))

    Rectangle { anchors.fill: parent; color: Theme.bgDeep }

    ColumnLayout {
        anchors { fill: parent; leftMargin: 32; rightMargin: 32; topMargin: 24; bottomMargin: 24 }
        spacing: 18

        RowLayout {
            Layout.fillWidth: true
            spacing: 14
            ToolButton {
                text: "←"
                font.pixelSize: 16
                onClicked: app.closeFlavors()
                ToolTip.visible: hovered
                ToolTip.text: "All games (Esc)"
            }
            Rectangle {
                width: 46; height: 46; radius: 11
                gradient: Gradient {
                    GradientStop { position: 0; color: root.accent }
                    GradientStop { position: 1; color: Qt.darker(root.accent, 1.8) }
                }
                Label {
                    anchors.centerIn: parent
                    text: root.game.glyph || ""
                    font.family: Theme.glyphFont
                    font.pixelSize: 17
                    color: "white"
                }
            }
            ColumnLayout {
                spacing: 2
                Label {
                    text: root.game.title || ""
                    font.family: Theme.displayFont
                    font.pixelSize: 24
                    font.weight: Font.DemiBold
                    color: Theme.text
                }
                Label {
                    text: "Choose what to work on: the version, the install, the engine whose saves you use, and any mod."
                    color: Theme.textSecondary
                }
            }
            Item { Layout.fillWidth: true }
            BusyIndicator { running: app.flavorsLoading; visible: running; implicitWidth: 32; implicitHeight: 32 }
        }

        ListView {
            id: list
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.maximumWidth: 980
            clip: true
            spacing: 6
            model: app.flavors
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar {}
            objectName: "flavorList"
            // titan's answer comes in after the page opens: choose then, not only at the start.
            property int before: 0
            onCountChanged: {
                if (count > 0 && (before === 0 || currentIndex < 0 || currentIndex >= count)) root.selectLast()
                before = count
            }
            Component.onCompleted: root.selectLast()

            // Each row draws its part's heading when the part changes. ListView's own
            // `section` repeated a heading mid-part when the list came back with a row
            // further down already current (delegates are then built from that row).
            delegate: Column {
                id: entry
                required property int index
                required property var model
                // (a row on its way out, after the list was read again, has no part any more)
                readonly property bool firstInPart: (entry.model.part || "").length > 0
                    && (entry.index === 0 || app.flavors.get(entry.index - 1).part !== entry.model.part)
                width: ListView.view.width
                spacing: 0

                Label {
                    visible: entry.firstInPart
                    height: visible ? implicitHeight + 18 : 0
                    topPadding: 12
                    text: entry.model.part
                    font.pixelSize: 15
                    font.weight: Font.DemiBold
                    color: Theme.text
                }

            Rectangle {
                id: row
                readonly property int index: entry.index
                readonly property var model: entry.model
                readonly property bool current: entry.index === list.currentIndex
                width: entry.width - row.model.depth * 32
                x: row.model.depth * 32
                height: content.implicitHeight + 22
                radius: Theme.radiusCard
                color: hover.hovered ? Theme.cardHover : Theme.card
                border.color: row.current ? Theme.alpha(root.accent, 0.8)
                            : hover.hovered ? Theme.alpha(root.accent, 0.4) : Theme.strokeSubtle
                Behavior on color { ColorAnimation { duration: 120 } }

                ColumnLayout {
                    id: content
                    anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter
                              leftMargin: 16; rightMargin: 16 }
                    spacing: 4
                    RowLayout {
                        spacing: 8
                        Label {
                            text: row.model.title
                            color: Theme.text
                            font.pixelSize: 14
                            font.weight: Font.DemiBold
                        }
                        Chip {
                            readonly property string label: root.kindLabel(row.model.kind, row.model.engine)
                            visible: label.length > 0 && label !== row.model.title
                            text: label
                            tone: root.accent
                            implicitHeight: 20
                        }
                        Chip { visible: row.model.source.length > 0; text: row.model.source; tone: Theme.textSecondary; implicitHeight: 20 }
                        Chip { visible: row.model["default"]; text: "default"; tone: Theme.success; dot: true; implicitHeight: 20 }
                        Chip { visible: row.model.offer === "setup"; text: "Set up…"; tone: Theme.caution; implicitHeight: 20 }
                        Chip { visible: row.model.gone.length > 0; text: row.model.gone; tone: Theme.critical; dot: true; implicitHeight: 20 }
                        Chip { visible: row.model.problems > 0 && !row.model.gone; text: row.model.problems + " missing"; tone: Theme.caution; dot: true; implicitHeight: 20 }
                    }
                    Label {
                        visible: row.model.notes.length > 0
                        text: row.model.notes.join("  ·  ")
                        color: Theme.textTertiary
                        font.pixelSize: 12
                    }
                    Label {
                        Layout.fillWidth: true
                        visible: row.model.depth === 0 && row.model.root.length > 0
                        text: row.model.root
                        font.family: Theme.monoFont
                        font.pixelSize: 11
                        color: Theme.textTertiary
                        elide: Text.ElideMiddle
                    }
                }
                HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
                TapHandler { onTapped: root.open(row.model) }
            }
            }

            Label {
                anchors.centerIn: parent
                visible: list.count === 0 && !app.flavorsLoading
                text: "titan knows no install of this game yet."
                color: Theme.textTertiary
            }
        }
    }
}
