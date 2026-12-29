import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import TitanDesktop

// Left navigation, NavigationView-style: titan's subjects under their sections, with the same
// words in every game and the game's own word beside them. A game shows the ones titan has
// commands for.
Item {
    id: rail
    property var ws
    property color accent: Theme.titan

    ColumnLayout {
        anchors { fill: parent; margins: 8; topMargin: 4 }
        spacing: 4

        ListView {
            id: list
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            spacing: 2
            model: rail.ws ? rail.ws.pages : null
            ScrollBar.vertical: ScrollBar {}

            section.property: "section"
            section.delegate: Label {
                required property string section
                width: ListView.view.width
                height: section ? 30 : 0
                visible: section.length > 0
                leftPadding: 14
                bottomPadding: 4
                verticalAlignment: Text.AlignBottom
                text: section
                color: Theme.textTertiary
                font.pixelSize: 11
                font.weight: Font.DemiBold
            }
            boundsBehavior: Flickable.StopAtBounds

            delegate: Item {
                id: row
                width: ListView.view.width
                visible: app.advanced || model.id !== "all"
                height: visible ? 34 : 0
                readonly property bool selected: rail.ws && rail.ws.page === model.id

                Rectangle {
                    anchors.fill: parent
                    radius: Theme.radius
                    color: row.selected ? Theme.alpha("#ffffff", 0.075)
                         : hover.hovered ? Theme.alpha("#ffffff", 0.04) : "transparent"
                }
                Rectangle {  // selection pill
                    x: 0; width: 3; radius: 2
                    height: row.selected ? 16 : 0
                    anchors.verticalCenter: parent.verticalCenter
                    color: rail.accent
                    Behavior on height { NumberAnimation { duration: 160; easing.type: Easing.OutCubic } }
                }
                RowLayout {
                    anchors { fill: parent; leftMargin: 14; rightMargin: 10 }
                    spacing: 12
                    Label {
                        text: Theme.pageIcons[model.id] || "•"
                        Layout.preferredWidth: 16
                        horizontalAlignment: Text.AlignHCenter
                        color: row.selected ? rail.accent : Theme.textSecondary
                        font.pixelSize: 14
                    }
                    Label {
                        text: model.label
                        color: Theme.text
                        font.weight: row.selected ? Font.DemiBold : Font.Normal
                    }
                    Label {  // the game's own word; in Advanced, how many commands
                        Layout.fillWidth: true
                        horizontalAlignment: Text.AlignRight
                        text: app.advanced ? (model.count >= 0 ? model.count : "") : model.term
                        elide: Text.ElideRight
                        color: Theme.textTertiary
                        font.pixelSize: 11
                    }
                }
                HoverHandler { id: hover }
                TapHandler { onTapped: rail.ws.selectPage(model.id) }
            }
        }

        BusyIndicator {
            Layout.alignment: Qt.AlignHCenter
            visible: rail.ws && rail.ws.loading
            running: visible
            implicitWidth: 28; implicitHeight: 28
        }

        Rectangle { Layout.fillWidth: true; height: 1; color: Theme.strokeSubtle }
        ItemDelegate {
            Layout.fillWidth: true
            text: "Open output folder"
            icon.width: 0
            onClicked: app.openPath(rail.ws.outputDir)
            ToolTip.visible: hovered
            ToolTip.text: rail.ws ? rail.ws.outputDir : ""
        }
    }
}
