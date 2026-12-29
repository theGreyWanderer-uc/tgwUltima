import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import TitanDesktop

// WinUI-style InfoBar. severity: "info" | "caution" | "critical" | "success"
// A message taller than maxMessageHeight scrolls, so a long one can't push the page away.
Rectangle {
    id: bar
    property string severity: "info"
    property string title
    property string message
    property real maxMessageHeight: Number.POSITIVE_INFINITY
    default property alias actions: actionRow.data

    readonly property color tone: severity === "caution" ? Theme.caution
                                : severity === "critical" ? Theme.critical
                                : severity === "success" ? Theme.success : "#7FB6FF"

    radius: Theme.radius
    color: severity === "caution" ? Theme.cautionBg
         : severity === "critical" ? Theme.criticalBg : Theme.infoBg
    border.color: Theme.alpha(tone, 0.25)
    implicitHeight: content.implicitHeight + 28

    RowLayout {
        id: content
        anchors.fill: parent
        anchors.margins: 14
        spacing: 12

        Rectangle {
            Layout.alignment: Qt.AlignTop
            Layout.topMargin: 2
            width: 18; height: 18; radius: 9
            color: bar.tone
            Label {
                anchors.centerIn: parent
                text: bar.severity === "success" ? "✓" : bar.severity === "info" ? "i" : "!"
                color: "#111"
                font.bold: true
                font.pixelSize: 12
            }
        }
        ColumnLayout {
            Layout.fillWidth: true
            spacing: 4
            Label { text: bar.title; font.weight: Font.DemiBold; visible: text.length > 0; color: Theme.text }
            Flickable {
                id: scroller
                Layout.fillWidth: true
                Layout.preferredHeight: Math.min(messageLabel.implicitHeight, bar.maxMessageHeight)
                visible: bar.message.length > 0
                contentWidth: width
                contentHeight: messageLabel.implicitHeight
                interactive: contentHeight > height
                clip: interactive
                boundsBehavior: Flickable.StopAtBounds
                ScrollBar.vertical: ScrollBar {
                    policy: scroller.interactive ? ScrollBar.AlwaysOn : ScrollBar.AlwaysOff
                }
                Label {
                    id: messageLabel
                    // Room for the scroll bar wherever one can come up: width can't depend on
                    // whether it does, since that depends on the height.
                    width: scroller.width - (isFinite(bar.maxMessageHeight) ? 14 : 0)
                    text: bar.message
                    wrapMode: Text.Wrap
                    color: Theme.textSecondary
                }
            }
        }
        RowLayout { id: actionRow; spacing: 8; Layout.alignment: Qt.AlignVCenter }
    }
}
