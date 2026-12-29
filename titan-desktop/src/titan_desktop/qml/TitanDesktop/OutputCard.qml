import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import TitanDesktop

// titan's output, for when something needs explaining: a card like the options, closed until
// asked for, with the folder the files go to.
Rectangle {
    id: root
    property var ws
    property string folder: ""  // where the last run wrote; "" = titan's folder for this command

    Connections {
        target: root.ws
        function onPageLeft() { showLog.checked = false }  // the output was cleared too
    }

    radius: Theme.radiusCard
    color: Theme.card
    border.color: Theme.strokeSubtle
    implicitHeight: column.implicitHeight + 28

    ColumnLayout {
        id: column
        anchors { left: parent.left; right: parent.right; top: parent.top; margins: 14 }
        spacing: 8
        RowLayout {
            Layout.fillWidth: true
            Label { text: "Output"; font.weight: Font.DemiBold; color: Theme.text }
            Item { Layout.fillWidth: true }
            // Always there, run or not: where this command's files go.
            Button {
                text: "Open folder"
                flat: true
                onClicked: app.openPath(root.folder || (root.ws ? root.ws.exportFolder() : ""))
                ToolTip.visible: hovered
                ToolTip.text: root.folder || "titan's export folder for this command"
            }
        }
        Switch { id: showLog; text: "Show titan's output" }
        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 200
            visible: showLog.checked
            radius: Theme.radius
            color: Theme.bgDeep
            border.color: Theme.strokeSubtle
            ScrollView {
                anchors { fill: parent; margins: 1 }
                TextArea {
                    readOnly: true
                    text: root.ws ? root.ws.job.log : ""
                    font.family: Theme.monoFont
                    font.pixelSize: 12
                    color: Theme.textSecondary
                    wrapMode: TextEdit.NoWrap
                    background: null
                    onTextChanged: cursorPosition = length
                }
            }
        }
    }
}
