import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Shapes
import TitanDesktop

// The towns of a story in its order, each with how many of its flags are on: a ring that fills up.
// Where one row is too narrow for them they take two, and where two are, one that scrolls.
Flickable {
    id: root
    property var towns: []
    property var counts: ({})  // town -> on, all; "" = all flags
    property string town: ""  // the chosen one
    property color accent: Theme.titan
    signal picked(string town)

    readonly property int cellWidth: 76
    readonly property int cells: towns.length + 1
    readonly property int columns: Math.max(1, Math.floor(width / cellWidth))
    readonly property bool scrolls: cells > 2 * columns
    onTownChanged: Qt.callLater(follow)
    onScrollsChanged: Qt.callLater(follow)
    function follow() {
        const x = (towns.indexOf(town) + 1) * cellWidth
        contentX = scrolls ? Math.max(0, Math.min(contentWidth - width, x - (width - cellWidth) / 2)) : 0
    }

    implicitHeight: flow.implicitHeight + (scrolls ? 12 : 0)
    contentWidth: flow.width
    contentHeight: height
    clip: scrolls
    boundsBehavior: Flickable.StopAtBounds
    ScrollBar.horizontal: ListBar {}

    Flow {
        id: flow
        width: root.scrolls ? root.cells * root.cellWidth : root.width

        Repeater {
            model: [""].concat(root.towns)
            AbstractButton {
                id: cell
                required property string modelData
                readonly property var count: root.counts[modelData] || ({ on: 0, all: 0 })
                readonly property bool chosen: root.town === modelData
                objectName: "town"
                width: root.scrolls ? root.cellWidth : Math.floor(root.width / root.columns)
                height: 72
                focusPolicy: Qt.StrongFocus
                text: modelData || "All flags"
                Accessible.name: text + ", " + count.on + " of " + count.all + " on"
                onClicked: root.picked(modelData)
                HoverHandler { cursorShape: Qt.PointingHandCursor }
                ToolTip.visible: hovered
                ToolTip.delay: 600
                ToolTip.text: count.on + " of " + count.all + " are on"
                background: Rectangle {
                    radius: Theme.radius
                    color: cell.hovered && !cell.chosen ? Theme.alpha("#ffffff", 0.04) : "transparent"
                    border.color: cell.visualFocus ? Theme.alpha(root.accent, 0.8) : "transparent"
                }
                contentItem: Item {
                    Rectangle {  // the way from town to town
                        visible: cell.modelData.length > 0
                        y: 20
                        width: parent.width; height: 2
                        color: Theme.stroke
                    }
                    Rectangle {
                        id: core
                        anchors.horizontalCenter: parent.horizontalCenter
                        y: 2
                        width: 38; height: 38; radius: 19
                        color: cell.chosen ? Qt.tint(Theme.layer, Theme.alpha(root.accent, 0.35)) : Theme.layer
                        Shape {
                            // Without a graphics card Qt doesn't clip a shape that is all out of sight.
                            readonly property real from: cell.x + core.x - root.contentX
                            visible: !root.scrolls || from > -width && from < root.width
                            anchors.fill: parent
                            preferredRendererType: Shape.CurveRenderer
                            ShapePath {
                                strokeColor: cell.chosen ? Theme.alpha(root.accent, 0.45) : Theme.stroke
                                strokeWidth: 4
                                fillColor: "transparent"
                                PathAngleArc { centerX: 19; centerY: 19; radiusX: 17; radiusY: 17; startAngle: 0; sweepAngle: 360 }
                            }
                            ShapePath {
                                strokeColor: cell.count.on ? root.accent : "transparent"
                                strokeWidth: 4
                                fillColor: "transparent"
                                capStyle: ShapePath.FlatCap
                                PathAngleArc {
                                    centerX: 19; centerY: 19; radiusX: 17; radiusY: 17
                                    startAngle: -90
                                    sweepAngle: cell.count.all ? 360 * cell.count.on / cell.count.all : 0
                                }
                            }
                        }
                        Label {
                            anchors.centerIn: parent
                            text: cell.count.on
                            font.pixelSize: cell.count.on > 99 ? 11 : 13
                            font.weight: Font.DemiBold
                            color: Theme.text
                        }
                    }
                    Label {
                        anchors { top: core.bottom; topMargin: 3; left: parent.left; right: parent.right }
                        horizontalAlignment: Text.AlignHCenter
                        wrapMode: Text.Wrap
                        maximumLineCount: 2
                        elide: Text.ElideRight
                        lineHeight: 0.9
                        text: cell.text
                        font.pixelSize: 12
                        font.weight: cell.chosen ? Font.DemiBold : Font.Normal
                        color: cell.chosen ? Theme.text : Theme.textSecondary
                    }
                }
            }
        }
    }
}
