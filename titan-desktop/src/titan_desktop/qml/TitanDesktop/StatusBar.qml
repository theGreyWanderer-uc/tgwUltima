import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import TitanDesktop

Rectangle {
    id: bar
    property var ws
    property string message: ""
    readonly property var job: ws ? ws.job : null

    implicitHeight: 32
    color: Theme.bg

    Rectangle { width: parent.width; height: 1; color: Theme.strokeSubtle }

    RowLayout {
        anchors { fill: parent; leftMargin: 16; rightMargin: 16 }
        spacing: 12

        BusyIndicator {
            visible: bar.job && bar.job.running
            running: visible
            implicitWidth: 18; implicitHeight: 18
        }
        Label {
            Layout.fillWidth: true
            elide: Text.ElideRight
            color: Theme.textSecondary
            font.pixelSize: 12
            text: bar.job && bar.job.running ? bar.job.commandLine
                : bar.message.length ? bar.message
                : (bar.ws && bar.ws.loading ? "Reading titan's commands…" : "Ready")
        }
        Label {
            text: "env " + app.pythonEnv
            color: Theme.textTertiary
            font.pixelSize: 12
        }
    }
}
