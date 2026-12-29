import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import TitanDesktop

// A box to write in, and what it looks like in the open font; while nothing is written, the font
// shows itself. `source` is the backend's FontScreen, which has titan draw the text.
Rectangle {
    id: root
    property var ws
    property var source
    readonly property var sample: source ? source.sample : ({})
    property var formValues: ({})  // what the page's form says, for the export

    implicitHeight: column.implicitHeight + 28
    radius: Theme.radiusCard
    color: Theme.card
    border.color: Theme.strokeSubtle

    ColumnLayout {
        id: column
        anchors { left: parent.left; right: parent.right; top: parent.top; margins: 14 }
        spacing: 10

        RowLayout {
            Layout.fillWidth: true
            spacing: 8
            ScrollView {
                Layout.fillWidth: true
                Layout.preferredHeight: Math.min(110, Math.max(34, box.implicitHeight))
                TextArea {
                    id: box
                    objectName: "fontText"
                    placeholderText: "Write something in this font"
                    wrapMode: TextArea.NoWrap
                    textFormat: TextArea.PlainText
                    selectByMouse: true
                    KeyNavigation.priority: KeyNavigation.BeforeItem  // Tab goes on; no font has one
                    KeyNavigation.tab: exportText
                    onTextChanged: if (root.source) root.source.setText(text)
                    Component.onCompleted: if (root.source) text = root.source.text  // the page was open before
                    // As in FilterBox: Esc clears the text before it closes the game.
                    Keys.onShortcutOverride: (event) => event.accepted = event.key === Qt.Key_Escape && text.length > 0
                    Keys.onEscapePressed: (event) => { event.accepted = text.length > 0; clear() }
                }
            }
            Button {
                id: exportText
                objectName: "exportText"
                Layout.alignment: Qt.AlignTop
                text: "Export text"
                enabled: !!root.ws && !root.ws.job.running && box.text.trim().length > 0 && !!root.sample.image
                onClicked: root.ws.runText(root.formValues)
                ToolTip.visible: hovered
                ToolTip.text: "Export the text as a picture, on a transparent ground"
            }
        }
        Rectangle {
            Layout.fillWidth: true
            // The text's own height, where it fits; enlarged as far as there is room.
            Layout.preferredHeight: Math.max(72, Math.min(240, 24 + (root.sample.height || 0) * Math.max(1, picture.steps)))
            visible: !root.sample.error
            radius: Theme.radius
            color: Theme.pictureBg
            clip: true
            PictureImage {
                id: picture
                objectName: "fontSample"
                // How far the width lets it grow: the height follows.
                readonly property int steps: Math.min(3, Math.floor(width / Math.max(1, root.sample.width || 1)))
                anchors { fill: parent; margins: 12 }
                source: root.sample.image || ""
            }
        }
        Label {
            objectName: "fontMissing"
            Layout.fillWidth: true
            visible: text.length > 0
            text: root.sample.missing ? "This font has no " + root.sample.missing : ""
            textFormat: Text.PlainText
            elide: Text.ElideRight
            color: Theme.textTertiary
            font.pixelSize: 12
        }
        Label {
            objectName: "fontError"
            Layout.fillWidth: true
            visible: text.length > 0
            text: root.sample.error || ""
            textFormat: Text.PlainText
            wrapMode: Text.Wrap
            color: Theme.critical
        }
    }
}
