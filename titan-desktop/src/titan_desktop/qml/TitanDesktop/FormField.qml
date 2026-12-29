import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import TitanDesktop

// One input of a CommandForm: its label, the widget its kind calls for, and its help.
// Flags are switches; a Choice option is a dropdown with titan's default marked; a
// repeatable Choice is a switch opening one toggle per value. Paths titan fills itself
// ("override") are text boxes the form gathers under its Files switch.
ColumnLayout {
    id: field
    required property var owner   // the CommandForm
    required property var info
    property bool showHelp: true
    property bool showTitle: true
    // The form's value for this input (undefined = not set). Controls show this, never a state
    // of their own: the form may rebuild its fields, or keep them for another map or command,
    // and what's on screen has to be what runs.
    readonly property var stored: (owner.revision, info ? owner.values[info.name] : undefined)
    spacing: 4

    RowLayout {
        visible: field.showTitle
        Layout.fillWidth: true
        spacing: 8
        Label { text: field.info.label; color: Theme.text; font.weight: Font.DemiBold }
        Chip { visible: field.info.required; text: "required"; tone: field.owner.accent; implicitHeight: 20 }
        Item { Layout.fillWidth: true }
        Label {
            text: field.info.flag
            font.family: Theme.monoFont
            font.pixelSize: 11
            color: Theme.textTertiary
        }
    }

    Label {
        visible: field.info.fixed.length > 0
        text: "Set by this flavor: " + field.info.fixed
        color: Theme.textSecondary
    }
    Switch {
        visible: field.info.widget === "flag" && field.info.fixed.length === 0
        Layout.fillWidth: true
        text: field.info.help || field.info.label
        checked: typeof field.stored === "boolean" ? field.stored : field.info.checked
        onToggled: field.owner.set(field.info.name, checked)
    }
    ComboBox {
        visible: field.info.widget === "save" && field.info.fixed.length === 0
        Layout.fillWidth: true
        model: ["(" + field.info.hint + ")"].concat(
            (field.owner.ws ? field.owner.ws.saves : []).map(s => (s.name ? s.name + "  —  " : "") + s.file))
        currentIndex: 1 + (field.owner.ws ? field.owner.ws.saves : []).findIndex(s => s.slot === field.stored)
        onActivated: (index) => field.owner.set(field.info.name,
                                               index === 0 ? "" : field.owner.ws.saves[index - 1].slot)
    }
    ComboBox {
        // The real choices only. titan's default is marked and preselected; with no known
        // default, a first "(not set)" entry leaves the option to titan.
        readonly property bool hasDefault: field.info.choices.indexOf(field.info.default) >= 0
        visible: field.info.widget === "choice" && field.info.fixed.length === 0
        Layout.fillWidth: true
        model: (hasDefault ? [] : ["(not set)"]).concat(field.info.choices.map(
            c => c === field.info.default ? c + "  (default)" : c))
        readonly property int picked: field.info.choices.indexOf(field.stored)
        currentIndex: hasDefault ? (picked >= 0 ? picked : field.info.choices.indexOf(field.info.default))
                                 : picked + 1
        onActivated: (index) => field.owner.set(field.info.name,
            hasDefault ? field.info.choices[index] : index === 0 ? "" : field.info.choices[index - 1])
    }
    ColumnLayout {
        // A repeatable Choice: a switch, then one toggle per value in an accent pane.
        id: multi
        readonly property var picked: Array.isArray(field.stored) ? field.stored : []
        visible: field.info.widget === "multi" && field.info.fixed.length === 0
        Layout.fillWidth: true
        spacing: 6
        Switch {
            id: multiSwitch
            Layout.fillWidth: true
            text: field.info.help || field.info.label
            Component.onCompleted: checked = multi.picked.length > 0
            onToggled: if (!checked) field.owner.set(field.info.name, [])
        }
        Rectangle {
            visible: multiSwitch.checked
            Layout.fillWidth: true
            Layout.leftMargin: 12
            implicitHeight: values.implicitHeight + 20
            radius: Theme.radius
            color: Qt.rgba(field.owner.accent.r, field.owner.accent.g, field.owner.accent.b, 0.06)
            border.color: Qt.rgba(field.owner.accent.r, field.owner.accent.g, field.owner.accent.b, 0.25)
            Flow {
                id: values
                anchors { left: parent.left; right: parent.right; top: parent.top; margins: 10; leftMargin: 14 }
                spacing: 4
                Repeater {
                    model: field.info.choices
                    CheckBox {
                        required property string modelData
                        text: modelData
                        checked: multi.picked.indexOf(modelData) >= 0
                        onToggled: {
                            const next = multi.picked.filter(v => v !== modelData)
                            if (checked) next.push(modelData)
                            field.owner.set(field.info.name, field.info.choices.filter(v => next.indexOf(v) >= 0))
                        }
                    }
                }
            }
        }
    }
    RowLayout {
        // A text input; a path titan fills itself (in the form's Files group) shows what an
        // empty box leaves to titan.
        visible: (field.info.widget === "text" || field.info.widget === "override")
                 && field.info.fixed.length === 0
        Layout.fillWidth: true
        spacing: 8
        TextField {
            Layout.fillWidth: true
            text: typeof field.stored === "string" ? field.stored : ""
            placeholderText: field.info.hint.length > 0 ? field.info.hint
                           : field.info.required ? "required" : "optional"
            onTextEdited: field.owner.set(field.info.name, text)
        }
        Button {
            visible: field.info.browse.length > 0
            text: field.info.browse === "folder" ? "Folder…" : "Browse…"
            onClicked: field.owner.browse(field.info)
        }
    }
    Label {
        Layout.fillWidth: true
        visible: field.info.help.length > 0 && field.info.widget !== "flag" && field.info.widget !== "multi"
                 && field.showHelp
        text: field.info.help
        wrapMode: Text.Wrap
        color: Theme.textTertiary
        font.pixelSize: 12
    }
}
