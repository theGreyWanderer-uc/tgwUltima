import QtQuick
import QtQuick.Controls
import TitanDesktop

// How the last export of a page with a screen of its own went, and the folder it wrote to.
InfoBar {
    id: root
    property var ws
    property string screen  // the page's id: a run started elsewhere isn't this page's
    property bool namesFiles: false  // titan names the files; otherwise their folder comes first
    readonly property var outcome: ws && ws.jobScreen === screen ? ws.job.outcome : ({})
    readonly property bool ok: outcome.category === "ok"
    readonly property string output: (outcome.outputs || [])[0] || ""
    property string folder: ""  // where the last one that wrote something went
    onOutputChanged: if (output) folder = namesFiles ? output.replace(/[\\/][^\\/]*\.[^\\/.]+$/, "") : output

    objectName: "exportResult"
    visible: !!outcome.category && !ws.job.running
    severity: outcome.severity || "info"
    title: !ws ? "" : ok ? "Exported: " + ws.jobItem : ws.jobItem + ": " + (outcome.title || "")
    message: ok ? folder : outcome.hint || ""
    Button { visible: !!root.output; text: "Open folder"; onClicked: app.openPath(root.folder) }
    Button { visible: root.outcome.category === "config"; text: "Re-run titan setup"; onClicked: app.runTitanSetup() }
}
