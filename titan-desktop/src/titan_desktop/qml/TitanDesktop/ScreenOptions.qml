import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import TitanDesktop

// The options of a screen's titan command: titan's first options lead, grouped options open
// under their switch, and paths titan fills sit behind overrides. What the chosen item and the
// flavor set isn't shown. In Advanced, the command line a run would use is below.
ColumnLayout {
    id: root
    property var ws
    property color accent: Theme.titan
    property string formName: ""  // the form's objectName
    property string itemKey: ""   // the chosen item; another one re-reads the command line
    readonly property alias values: form.values
    function dropPaths() { form.dropPaths() }

    spacing: 10
    Label { text: "Options"; font.weight: Font.DemiBold; color: Theme.text; font.pixelSize: 15 }
    CommandForm {
        id: form
        objectName: root.formName
        Layout.fillWidth: true
        ws: root.ws
        accent: root.accent
        hideFixed: true
    }
    Label {
        visible: app.advanced
        Layout.fillWidth: true
        text: (form.revision, root.itemKey, root.ws ? root.ws.formPreview(form.values) : "")
        font.family: Theme.monoFont
        font.pixelSize: 12
        color: Theme.textTertiary
        elide: Text.ElideMiddle
    }
}
