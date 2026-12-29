import QtQuick
import QtQuick.Controls
import TitanDesktop

// The scroll bar of a list: always there when the list is longer than its place, plain to see, and never too
// short to grab. (FluentWinUI3 has no scroll bar. Qt then takes Fusion's, which is thin, nearly as dark as the
// cards, and a dot beside a long list.) It fits the 14 pixels that rows leave free.
ScrollBar {
    id: bar
    readonly property bool lively: hovered || pressed
    readonly property real along: orientation === Qt.Vertical ? height : width

    policy: size < 1 ? ScrollBar.AlwaysOn : ScrollBar.AlwaysOff
    minimumSize: along > 0 ? Math.min(1, 44 / along) : 0
    padding: 3
    contentItem: Rectangle {
        objectName: "listBarGrip"
        implicitWidth: 8; implicitHeight: 8
        radius: 4
        color: bar.pressed ? Theme.text : bar.hovered ? Theme.textSecondary : Theme.textTertiary
    }
    background: Rectangle {
        radius: 7
        color: Theme.alpha("#ffffff", bar.lively ? 0.10 : 0.05)
    }
}
