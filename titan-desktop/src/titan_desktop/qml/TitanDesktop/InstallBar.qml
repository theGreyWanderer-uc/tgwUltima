import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import TitanDesktop

// The game's install as titan sees it (titan._meta.configured_install): a one-line bar at
// the bottom of every page that rolls up to show each resource. Starts rolled up; the chip
// flags missing paths. titan says only install files and folders must exist. A missing save,
// save folder or working folder (extracted data a command creates) shows neutrally and isn't
// counted. Paths titan found in the install, rather than read from titan.toml, say so.
Rectangle {
    id: bar
    property var status: ({})
    property color accent: Theme.titan

    readonly property var paths: status.paths || []
    readonly property int missing: status.missing || 0
    readonly property string problem: status.problem || ""
    readonly property string gone: status.gone || ""  // the game isn't in its folder at all
    property bool expanded: false


    implicitHeight: header.height + (expanded ? Math.min(list.contentHeight + 12, maxListHeight) : 0)
    property real maxListHeight: 240
    Behavior on implicitHeight { NumberAnimation { duration: 180; easing.type: Easing.OutCubic } }
    clip: true
    color: Theme.layer

    Rectangle { width: parent.width; height: 1; color: Theme.strokeSubtle }

    // Path list, revealed above the header row as the bar grows.
    ListView {
        id: list
        anchors { left: parent.left; right: parent.right; top: parent.top; bottom: header.top
                  leftMargin: 44; rightMargin: 16; topMargin: 8; bottomMargin: 4 }
        model: bar.paths
        interactive: contentHeight > height
        boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: ScrollBar {}
        delegate: RowLayout {
            width: ListView.view.width
            height: 24
            spacing: 10
            readonly property bool optional: modelData.required === false
            readonly property color tone: modelData.exists ? Theme.success : optional ? Theme.textTertiary : Theme.critical
            Rectangle { width: 7; height: 7; radius: 4; color: parent.tone }
            Label { text: modelData.key; color: Theme.text; Layout.preferredWidth: 120; elide: Text.ElideRight }
            Label {
                Layout.fillWidth: true
                text: modelData.path
                font.family: Theme.monoFont
                font.pixelSize: 12
                color: modelData.exists || parent.optional ? Theme.textSecondary : Theme.critical
                elide: Text.ElideMiddle
            }
            Label {
                visible: text !== ""
                text: modelData.state === "not-extracted" ? "not extracted yet"
                    : modelData.state === "invalid" ? modelData.detail
                    : modelData.state === "not-found" && modelData.kind === "save-dir" ? "no saves yet"
                    : modelData.state === "not-found" && modelData.kind === "save" ? "no save yet"
                    : modelData.state === "not-found" ? "not found"
                    : modelData.detected ? "detected" : ""
                font.pixelSize: 12
                color: modelData.exists || parent.optional ? Theme.textTertiary : Theme.critical
                elide: Text.ElideRight
                Layout.maximumWidth: 260
            }
        }
    }

    Item {
        id: header
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
        height: 44

        Rectangle {
            anchors.fill: parent
            color: headerHover.hovered ? Theme.alpha("#ffffff", 0.03) : "transparent"
            HoverHandler { id: headerHover; cursorShape: Qt.PointingHandCursor }
            TapHandler { onTapped: bar.expanded = !bar.expanded }
        }

        RowLayout {
            anchors { fill: parent; leftMargin: 16; rightMargin: 12 }
            spacing: 10

            Label {
                text: "›"
                font.pixelSize: 16
                color: Theme.textSecondary
                rotation: bar.expanded ? 90 : -90
                Behavior on rotation { NumberAnimation { duration: 180 } }
                Layout.preferredWidth: 14
                horizontalAlignment: Text.AlignHCenter
            }
            Label { text: "Install"; font.weight: Font.DemiBold; color: Theme.text }
            Chip {
                text: bar.problem ? "titan problem"
                    : bar.gone ? bar.gone
                    : bar.missing > 0 ? bar.missing + (bar.missing === 1 ? " path missing" : " paths missing")
                    : "from titan"
                tone: bar.gone ? Theme.critical : bar.problem || bar.missing > 0 ? Theme.caution : Theme.success
                dot: true
            }
            Label {
                Layout.fillWidth: true
                text: bar.problem || bar.status.base || ""
                font.family: bar.problem ? Theme.uiFont : Theme.monoFont
                font.pixelSize: 12
                color: bar.problem ? Theme.caution : Theme.textSecondary
                elide: Text.ElideMiddle
            }
            // Not for a missing game: opening a folder creates it when it isn't there.
            Button { text: "Open folder"; flat: true; visible: !bar.gone && !!bar.status.base; onClicked: app.openPath(bar.status.base) }
            Button { text: "Change folder…"; flat: true; visible: app.error.length === 0; onClicked: app.openSetup(app.workspace.game.id) }
        }
    }
}
