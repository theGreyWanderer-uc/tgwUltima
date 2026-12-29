import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts
import TitanDesktop

// A titan command's inputs as a form (Workspace.formFields). An empty field leaves the
// input to titan: what it fills from the flavor, its export folder, or the default,
// as each field's placeholder says. Values the flavor sets (--game, --mod) are shown.
ColumnLayout {
    id: form
    property var ws
    property color accent: Theme.titan
    property var values: ({})
    property int revision: 0   // bumps on every edit, so bindings re-read `values`
    property bool primaryOnly: false   // show only fields titan offers first (map options)…
    property bool showRest: true       // …unless this is on ("More options")
    property bool hideFixed: false     // leave out fields the flavor or map sets

    function set(name, value) { values[name] = value; revision++ }
    function reset() { values = ({}); revision++ }
    // Whether any of these options is set: a rebuilt form opens the groups that hold values.
    function given(names) {
        return names.some(n => values[n] !== undefined && values[n] !== ""
                               && !(Array.isArray(values[n]) && values[n].length === 0))
    }
    // Leave every path to titan again: an output or input file chosen for one map isn't the next's.
    function dropPaths() {
        clear(allFields.filter(f => f.widget === "override").map(f => f.name))
        filesSwitch.checked = false
    }

    // One file and one folder dialog per form; `browseTarget` is the field being filled.
    property var browseTarget: null
    function browse(fieldInfo) {
        browseTarget = fieldInfo
        const start = app.folderUrl(values[fieldInfo.name] || fieldInfo.start)
        if (fieldInfo.browse === "folder") {
            folderDialog.title = fieldInfo.label
            if (start.toString()) folderDialog.currentFolder = start
            folderDialog.open()
        } else {
            fileDialog.title = fieldInfo.label
            fileDialog.fileMode = fieldInfo.browse === "save-file" ? FileDialog.SaveFile : FileDialog.OpenFile
            if (start.toString()) fileDialog.currentFolder = start
            fileDialog.open()
        }
    }
    function chosen(url) {
        if (browseTarget) set(browseTarget.name, app.localPath(url))
    }
    FileDialog { id: fileDialog; onAccepted: form.chosen(selectedFile) }
    FolderDialog { id: folderDialog; onAccepted: form.chosen(selectedFolder) }

    spacing: 6   // between topic cards

    Connections {
        target: form.ws
        function onSelectedChanged() { form.reset() }  // another command; a new map keeps the values
        function onFill(name, value) { form.set(name, value) }
    }
    // The saves came in and a path box became a picker: a path typed until then isn't one of them.
    onAllFieldsChanged: {
        const slots = (ws ? ws.saves : []).map(s => s.slot)
        const stale = allFields.filter(f => f.widget === "save" && given([f.name])
                                            && slots.indexOf(values[f.name]) < 0)
        if (stale.length > 0) clear(stale.map(f => f.name))
    }

    // Names of the fields to show now: options titan groups under another (grid size under
    // the grid, the area under "full" while it's off) follow that option's state.
    readonly property var shownNames: (revision, allFields, ws ? ws.shownFields(values) : [])
    readonly property var allFields: ws ? ws.formFields : []

    // Paths titan fills itself (install inputs, palette, output) gather under one Files switch.
    readonly property var fileFields: allFields.filter(f => f.widget === "override" && f.set === ""
                                                       && !(hideFixed && f.fixed.length > 0))
    // titan's option sets (U8's type-flag exclusions, UW2's geometry): one titled switch each.
    readonly property var optionSets: {
        const sets = []
        for (const f of allFields) {
            if (!f.set || (hideFixed && f.fixed.length > 0)) continue
            let entry = sets.find(e => e.title === f.set)
            if (!entry) { entry = { title: f.set, members: [] }; sets.push(entry) }
            entry.members.push(f)
        }
        return sets
    }
    function clear(names) {
        for (const name of names) delete values[name]
        revision++
    }

    // A pane edged with the accent: what's inside belongs to the switch above it.
    component AccentPane: Rectangle {
        default property alias content: inner.data
        Layout.fillWidth: true
        Layout.leftMargin: 12
        implicitHeight: inner.implicitHeight + 24
        radius: Theme.radius
        color: Qt.rgba(form.accent.r, form.accent.g, form.accent.b, 0.06)
        border.color: Qt.rgba(form.accent.r, form.accent.g, form.accent.b, 0.25)
        Rectangle {
            width: 3
            radius: 1.5
            color: form.accent
            anchors { left: parent.left; top: parent.top; bottom: parent.bottom; margins: 6 }
        }
        ColumnLayout {
            id: inner
            anchors { left: parent.left; right: parent.right; top: parent.top
                      leftMargin: 20; rightMargin: 12; topMargin: 12 }
            spacing: 12
        }
    }

    // The title row a group switch carries, like a field's.
    component GroupTitle: RowLayout {
        property string label
        property string flag
        Layout.fillWidth: true
        spacing: 8
        Label { text: parent.label; color: Theme.text; font.weight: Font.DemiBold }
        Item { Layout.fillWidth: true }
        Label { text: parent.flag; font.family: Theme.monoFont; font.pixelSize: 11; color: Theme.textTertiary }
    }

    // Each topic (a top-level option with its pane) is its own rounded card, as in
    // Windows 11 Settings.
    component TopicCard: Rectangle {
        default property alias content: body.data
        Layout.fillWidth: true
        implicitHeight: body.implicitHeight + 28
        radius: Theme.radiusCard
        color: Theme.card
        border.color: Theme.strokeSubtle
        ColumnLayout {
            id: body
            anchors { left: parent.left; right: parent.right; top: parent.top; margins: 14 }
            spacing: 8
        }
    }

    Repeater {
        // Only the top-level options this form shows, so a divider never leads the list.
        model: form.allFields.filter(f => f.parent === "" && f.widget !== "override" && f.set === ""
                                     && !(form.hideFixed && f.fixed.length > 0)
                                     && (!form.primaryOnly || f.primary || form.showRest))
        delegate: TopicCard {
            id: top
            required property var modelData
            readonly property var children_: form.allFields.filter(f => f.parent === top.modelData.name)
            readonly property bool anyChildShown: children_.some(c => form.shownNames.indexOf(c.name) >= 0)

            // A plain option (a flag is its own switch).
            FormField { visible: !top.modelData.switched; owner: form; info: top.modelData; Layout.fillWidth: true }

            // A value option with options of its own: one switch; its pane holds it and them.
            GroupTitle { visible: top.modelData.switched; label: top.modelData.label; flag: top.modelData.flag }
            Switch {
                id: groupSwitch
                visible: top.modelData.switched
                Layout.fillWidth: true
                text: top.modelData.help || top.modelData.label
                readonly property var names: [top.modelData.name].concat(top.children_.map(c => c.name))
                Component.onCompleted: checked = top.modelData.switched && form.given(names)
                onToggled: if (!checked) form.clear(names)
            }

            AccentPane {
                visible: top.modelData.switched ? groupSwitch.checked : top.anyChildShown
                Repeater {
                    // Rebuilt each time the group opens, so a closed group starts empty again.
                    model: top.modelData.switched
                        ? (groupSwitch.checked ? [top.modelData].concat(top.children_) : [])
                        : top.children_
                    delegate: FormField {
                        required property var modelData
                        // a switched group's own input (its children are never switched)
                        readonly property bool isHead: !!modelData && modelData.switched === true
                        owner: form
                        info: modelData
                        showTitle: !isHead  // the switch above already names and explains it
                        showHelp: !isHead
                        Layout.fillWidth: true
                        visible: !!modelData && (isHead || form.shownNames.indexOf(modelData.name) >= 0)
                                 && !(form.hideFixed && modelData.fixed.length > 0)
                    }
                }
            }
        }
    }

    // Option sets: off sends none of their options; on shows them (checkboxes for flags).
    Repeater {
        model: (!form.primaryOnly || form.showRest) ? form.optionSets : []
        delegate: TopicCard {
            id: setCard
            required property var modelData
            readonly property bool allFlags: modelData.members.every(f => f.widget === "flag")
            GroupTitle { label: setCard.modelData.title }
            Switch {
                id: setSwitch
                Layout.fillWidth: true
                text: checked ? "Choose below" : "Default: titan's"
                readonly property var names: setCard.modelData.members.map(f => f.name)
                Component.onCompleted: checked = form.given(names)
                onToggled: if (!checked) form.clear(names)
            }
            AccentPane {
                visible: setSwitch.checked
                Flow {
                    // all on/off options: compact checkboxes
                    visible: setCard.allFlags
                    Layout.fillWidth: true
                    spacing: 4
                    Repeater {
                        model: setSwitch.checked && setCard.allFlags ? setCard.modelData.members : []
                        delegate: CheckBox {
                            required property var modelData
                            text: modelData.label
                            checked: (form.revision, form.values[modelData.name] ?? modelData.checked)
                            onToggled: form.set(modelData.name, checked)
                            ToolTip.visible: hovered && modelData.help.length > 0
                            ToolTip.text: modelData.help
                        }
                    }
                }
                Repeater {
                    // mixed options: the usual fields (rebuilt each time the set opens)
                    model: setSwitch.checked && !setCard.allFlags ? setCard.modelData.members : []
                    delegate: FormField {
                        required property var modelData
                        owner: form
                        info: modelData
                        Layout.fillWidth: true
                    }
                }
            }
        }
    }

    // Files: off leaves every path to titan; on shows each path box with Browse.
    TopicCard {
        visible: form.fileFields.length > 0 && (!form.primaryOnly || form.showRest)
        GroupTitle { label: "Files" }
        Switch {
            id: filesSwitch
            Layout.fillWidth: true
            text: checked ? "Use these instead (an empty box keeps titan's)"
                : "Default: " + [...new Set(form.fileFields.map(f => f.hint || "titan decides"))].join(", ")
            onToggled: if (!checked) form.clear(form.fileFields.map(f => f.name))
        }
        AccentPane {
            visible: filesSwitch.checked
            Repeater {
                model: filesSwitch.checked ? form.fileFields : []
                delegate: FormField {
                    required property var modelData
                    owner: form
                    info: modelData
                    Layout.fillWidth: true
                }
            }
        }
    }
}
