import QtQuick
import QtQuick.Controls
import TitanDesktop

// Small rounded label, e.g. "titan 0.7.9 · dev".
Rectangle {
    id: chip
    property alias text: label.text
    property color tone: Theme.textSecondary
    property bool dot: false
    property bool clickable: false
    property int fontSize: 12
    property alias renderType: label.renderType
    readonly property bool hovered: hover.hovered
    signal clicked()

    implicitWidth: row.implicitWidth + 20
    implicitHeight: Math.round(fontSize * 2.15)
    radius: height / 2
    color: Theme.alpha(tone, clickable && (hovered || tap.pressed) ? (tap.pressed ? 0.26 : 0.18) : 0.10)
    border.color: Theme.alpha(tone, clickable && hovered ? 0.55 : 0.28)
    Behavior on color { ColorAnimation { duration: 120 } }

    HoverHandler {
        id: hover
        cursorShape: chip.clickable ? Qt.PointingHandCursor : Qt.ArrowCursor
    }
    TapHandler {
        id: tap
        enabled: chip.clickable
        onTapped: chip.clicked()
    }

    Row {
        id: row
        anchors.centerIn: parent
        spacing: 6
        Rectangle {
            visible: chip.dot
            width: Math.round(chip.fontSize * 0.6); height: width; radius: width / 2
            color: chip.tone
            anchors.verticalCenter: parent.verticalCenter
        }
        Label {
            id: label
            color: chip.tone
            font.pixelSize: chip.fontSize
            elide: Text.ElideMiddle
            width: Math.min(implicitWidth, 420)
        }
    }
}
