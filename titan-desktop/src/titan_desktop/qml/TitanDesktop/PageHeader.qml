import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import TitanDesktop

// The pinned title row of a page with a screen of its own: the chosen item's name, the flavor,
// and at the far right the page's action buttons (its children), in reach however far the page
// scrolls. A run shows its spinner and Cancel here.
RowLayout {
    id: root
    property var ws
    property string title
    property color accent: Theme.titan
    property Flickable flick: null  // what the page scrolls
    default property alias actions: buttons.data

    Layout.fillWidth: true
    Layout.margins: 28
    Layout.bottomMargin: 14
    spacing: 10

    Label {
        objectName: "screenTitle"
        Layout.fillWidth: true
        Layout.maximumWidth: implicitWidth  // a long name gives way to the buttons
        elide: Text.ElideRight
        text: root.title
        font.family: Theme.displayFont
        font.pixelSize: 26
        font.weight: Font.DemiBold
        color: Theme.text
    }
    Chip { visible: !!(root.ws && root.ws.heading); text: root.ws ? root.ws.heading : ""; tone: root.accent }
    Item { Layout.fillWidth: true }
    Button {
        // Back to the top: shown once the page has scrolled at all; styled like the
        // action button beside it, as a square.
        visible: !!root.flick && root.flick.contentY > 0
        text: "↑"
        font.pixelSize: 16
        highlighted: true
        implicitWidth: implicitHeight
        onClicked: topScroll.start()
        ToolTip.visible: hovered
        ToolTip.text: "Back to the top"
        NumberAnimation {
            id: topScroll
            target: root.flick
            property: "contentY"
            to: 0
            duration: 200
            easing.type: Easing.OutCubic
        }
    }
    BusyIndicator { running: !!root.ws && root.ws.job.running; visible: running; implicitWidth: 28; implicitHeight: 28 }
    Button {
        text: "Cancel"
        visible: !!root.ws && root.ws.job.running
        onClicked: root.ws.job.cancel()
    }
    RowLayout { id: buttons; spacing: 10 }
}
