import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import TitanDesktop

// Palettes: the flavor's palettes (titan._meta.list_palettes) as swatches, with what titan
// knows about each colour, and the game's colour cycling. Looking needs no run; Export runs
// the game's own palette command.
SplitView {
    id: page
    property var ws
    property color accent: Theme.titan
    readonly property var source: ws ? ws.palettes : null
    readonly property var palette_: source ? source.palette : ({})
    readonly property string paletteKey: palette_.key || ""
    readonly property var colors: palette_.colors || []
    readonly property var cycles: palette_.cycles || []
    readonly property var frames: palette_.frames || []
    onPaletteKeyChanged: { form.dropPaths(); if (grid.current >= colors.length) grid.current = 0 }

    // One colour, by its place in the palette.
    readonly property int current: grid.current
    readonly property string hex: colors[current] || ""
    readonly property string role: (palette_.roles || {})[current] || ""
    readonly property var cycle: cycles.find(c => current >= c.start && current <= c.end) || null
    function cycleName(c) {
        return (c.start === c.end ? "" + c.start : c.start + "–" + c.end) + (c.name ? " " + c.name : "")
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
        SplitView.preferredWidth: 260
        SplitView.minimumWidth: 200
        source: page.source
        noun: "palette"
        accent: page.accent
        strips: true
    }

    ColumnLayout {
        SplitView.fillWidth: true
        spacing: 0

        PageHeader {
            ws: page.ws
            accent: page.accent
            title: page.palette_.title || "Palettes"
            flick: detail.contentItem
            Button {
                objectName: "exportAll"
                visible: !!page.source && page.source.hasAll
                text: "Export all"
                enabled: !!page.ws && !page.ws.job.running
                onClicked: page.ws.runAll(form.values)
                ToolTip.visible: hovered
                ToolTip.text: "Export all " + (page.source ? page.source.items.length : 0) + " palettes"
            }
            Button {
                objectName: "export"
                text: "Export"
                highlighted: true
                enabled: !!page.ws && !page.ws.job.running && page.colors.length > 0
                onClicked: page.ws.runForm(form.values)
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
                    screen: "palettes"
                    namesFiles: true
                }
                InfoBar {
                    Layout.fillWidth: true
                    Layout.leftMargin: 28; Layout.rightMargin: 28
                    visible: !!page.palette_.error
                    severity: "critical"
                    title: "titan can't read this palette"
                    message: page.palette_.error || ""
                }

                Rectangle {
                    Layout.fillWidth: true
                    Layout.leftMargin: 28; Layout.rightMargin: 28
                    visible: page.colors.length > 0
                    radius: Theme.radiusCard
                    color: Theme.card
                    border.color: Theme.strokeSubtle
                    implicitHeight: cardGrid.implicitHeight + 32

                    GridLayout {
                        id: cardGrid
                        anchors { left: parent.left; right: parent.right; top: parent.top; margins: 16 }
                        columns: width > 680 ? 2 : 1  // the colour beside the grid, or under it
                        columnSpacing: 24; rowSpacing: 16

                        SwatchGrid {
                            id: grid
                            objectName: "swatches"
                            Layout.alignment: Qt.AlignTop
                            Layout.fillWidth: true
                            Layout.maximumWidth: 608
                            colors: page.colors
                            cycles: page.cycles
                            marked: page.palette_.roles || {}
                            frame: animate.checked ? page.frames[clock.step % page.frames.length] || {} : {}
                        }

                        ColumnLayout {
                            Layout.alignment: Qt.AlignTop
                            Layout.preferredWidth: 230
                            Layout.fillWidth: cardGrid.columns === 1
                            spacing: 10
                            RowLayout {
                                spacing: 12
                                Rectangle {
                                    width: 56; height: 56
                                    radius: Theme.radius
                                    color: page.hex || "transparent"
                                    border.color: Theme.stroke
                                }
                                ColumnLayout {
                                    spacing: 2
                                    Label {
                                        objectName: "colorIndex"
                                        text: "Colour " + page.current
                                        font.pixelSize: 16
                                        font.weight: Font.DemiBold
                                        color: Theme.text
                                    }
                                    Label {
                                        text: "0x" + page.current.toString(16).toUpperCase().padStart(2, "0")
                                        font.family: Theme.monoFont
                                        font.pixelSize: 12
                                        color: Theme.textTertiary
                                    }
                                }
                            }
                            RowLayout {
                                spacing: 8
                                Label {
                                    objectName: "colorHex"
                                    text: page.hex.toUpperCase()
                                    font.family: Theme.monoFont
                                    color: Theme.text
                                }
                                Button {
                                    text: "Copy"
                                    flat: true
                                    onClicked: app.copyText(page.hex.toUpperCase())
                                }
                            }
                            Label {
                                readonly property color shade: page.hex || "#000000"
                                text: "RGB " + [shade.r, shade.g, shade.b].map(v => Math.round(v * 255)).join(", ")
                                color: Theme.textSecondary
                            }
                            Label {
                                objectName: "colorRole"
                                Layout.fillWidth: true
                                visible: text.length > 0
                                wrapMode: Text.Wrap
                                color: Theme.textSecondary
                                text: [page.role ? page.role.charAt(0).toUpperCase() + page.role.slice(1) : "",
                                       page.cycle && page.cycle.start !== page.cycle.end
                                       ? "The game cycles it with " + page.cycleName(page.cycle) : ""]
                                      .filter(t => t).join("\n")
                            }
                        }

                        // What moves, and seeing it move.
                        ColumnLayout {
                            Layout.columnSpan: cardGrid.columns
                            Layout.fillWidth: true
                            visible: page.cycles.length > 0
                            spacing: 4
                            Label {
                                objectName: "cycleText"
                                Layout.fillWidth: true
                                wrapMode: Text.Wrap
                                color: Theme.textSecondary
                                text: "The game cycles the underlined colours: " + page.cycles.map(page.cycleName).join(", ")
                            }
                            Switch {
                                id: animate
                                objectName: "animate"
                                visible: page.frames.length > 0
                                text: "Cycle them here" + (page.palette_.frameMs ? "" : " (titan doesn't know the game's speed)")
                            }
                            Timer {
                                id: clock
                                property int step: 0
                                interval: page.palette_.frameMs || 100
                                repeat: true
                                running: animate.checked && page.visible && page.frames.length > 0
                                onTriggered: step = (step + 1) % page.frames.length
                            }
                        }
                    }
                }

                ScreenOptions {
                    id: form
                    Layout.fillWidth: true
                    Layout.leftMargin: 28; Layout.rightMargin: 28
                    visible: page.colors.length > 0
                    ws: page.ws
                    accent: page.accent
                    formName: "paletteForm"
                    itemKey: page.paletteKey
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
