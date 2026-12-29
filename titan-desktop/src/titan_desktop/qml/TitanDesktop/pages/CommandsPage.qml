import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import TitanDesktop

// Generic page for any subject: titan's commands, grouped by what they do, as a master/detail
// view with a runner. Subjects get screens of their own one by one (Maps, Palettes); this page
// keeps every titan command reachable meanwhile, and beside such a screen.
SplitView {
    id: page
    property var ws
    property color accent: Theme.titan
    readonly property var sel: ws ? ws.selected : ({})
    readonly property var info: ws ? ws.pageInfo : ({})

    orientation: Qt.Horizontal
    // Hairline divider with a wider invisible grab area.
    handle: Item {
        implicitWidth: 7
        Rectangle {
            anchors.horizontalCenter: parent.horizontalCenter
            width: 1; height: parent.height
            color: SplitHandle.pressed || SplitHandle.hovered ? page.accent : Theme.strokeSubtle
        }
    }

    // ── Command list ────────────────────────────────────────────────────────
    Item {
        SplitView.preferredWidth: 340
        SplitView.minimumWidth: 240

        ColumnLayout {
            anchors.fill: parent
            spacing: 0
            Label {
                objectName: "pageTitle"
                Layout.margins: 16
                Layout.bottomMargin: 0
                text: page.info.label || ""
                font.family: Theme.displayFont
                font.pixelSize: 20
                font.weight: Font.DemiBold
                color: Theme.text
            }
            Label {  // the game's own word for it, so its files and guides stay recognisable
                Layout.leftMargin: 16
                Layout.rightMargin: 16
                Layout.bottomMargin: 8
                Layout.fillWidth: true
                elide: Text.ElideRight
                readonly property int count: page.ws ? page.ws.commands.count : 0
                text: (page.info.term ? "In this game: " + page.info.term + "  ·  " : "")
                     + count + (count === 1 ? " command" : " commands")
                     + (page.ws && page.ws.query ? "  ·  “" + page.ws.query + "”" : "")
                color: Theme.textTertiary
                font.pixelSize: 12
            }
            ListView {
                id: list
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                model: page.ws ? page.ws.commands : null
                boundsBehavior: Flickable.StopAtBounds
                ScrollBar.vertical: ScrollBar {}

                section.property: "actionLabel"
                section.delegate: Label {
                    required property string section
                    width: ListView.view.width
                    leftPadding: 22
                    topPadding: 10
                    bottomPadding: 4
                    text: section
                    color: page.accent
                    font.pixelSize: 12
                    font.weight: Font.DemiBold
                }

                delegate: Item {
                    id: row
                    width: ListView.view.width
                    height: 58
                    readonly property bool selected: page.sel.name === model.name && page.sel.group === model.group

                    Rectangle {
                        anchors { fill: parent; leftMargin: 8; rightMargin: 8; topMargin: 1; bottomMargin: 1 }
                        radius: Theme.radius
                        color: row.selected ? Theme.alpha("#ffffff", 0.075)
                             : rowHover.hovered ? Theme.alpha("#ffffff", 0.04) : "transparent"
                        Rectangle {
                            width: 3; radius: 2
                            height: row.selected ? 18 : 0
                            anchors.verticalCenter: parent.verticalCenter
                            color: page.accent
                        }
                    }
                    ColumnLayout {
                        anchors { fill: parent; leftMargin: 22; rightMargin: 16; topMargin: 8; bottomMargin: 8 }
                        spacing: 2
                        Label {
                            Layout.fillWidth: true
                            text: app.advanced ? model.name : (model.summary || model.name)
                            font.family: app.advanced ? Theme.monoFont : Theme.uiFont
                            font.pixelSize: 13
                            elide: Text.ElideRight
                            color: row.selected ? Theme.text : Qt.lighter(Theme.textSecondary, 1.15)
                        }
                        Label {
                            Layout.fillWidth: true
                            text: app.advanced ? model.summary : model.name
                            font.family: app.advanced ? Theme.uiFont : Theme.monoFont
                            elide: Text.ElideRight
                            color: Theme.textTertiary
                            font.pixelSize: app.advanced ? 12 : 11
                        }
                    }
                    HoverHandler { id: rowHover }
                    TapHandler { onTapped: page.ws.selectCommand(index) }
                }

                Label {
                    anchors.centerIn: parent
                    visible: list.count === 0 && page.ws && !page.ws.loading
                    text: "No matching titan commands"
                    color: Theme.textTertiary
                }
            }
        }
    }

    // ── Command title (pinned, with Run), then options and output (scrolling) ──
    ColumnLayout {
        SplitView.fillWidth: true
        spacing: 0

        Label {
            visible: !page.sel.name
            Layout.margins: 32
            text: "Select a command"
            color: Theme.textTertiary
        }

        RowLayout {
            visible: !!page.sel.name
            Layout.fillWidth: true
            Layout.margins: 28
            Layout.bottomMargin: 14
            spacing: 10
            Label {
                text: page.sel.name || ""
                font.family: Theme.displayFont
                font.pixelSize: 26
                font.weight: Font.DemiBold
                color: Theme.text
            }
            Chip { text: (page.sel.subjectLabel || "") + " · " + (page.sel.actionLabel || ""); tone: page.accent }
            // What the flavor sets (game, mod) is said here, as on Maps, not as form cards.
            Chip { visible: !!(page.ws && page.ws.heading); text: page.ws ? page.ws.heading : ""; tone: Theme.textSecondary }
            Item { Layout.fillWidth: true }
            // Run stays in reach however far the options scroll.
            Button {
                // Back to the top: shown once the page has scrolled at all; styled like the
                // action button beside it, as a square.
                visible: detail.contentItem.contentY > 0
                text: "↑"
                font.pixelSize: 16
                highlighted: true
                implicitWidth: implicitHeight
                onClicked: topScroll.start()
                ToolTip.visible: hovered
                ToolTip.text: "Back to the top"
                NumberAnimation {
                    id: topScroll
                    target: detail.contentItem
                    property: "contentY"
                    to: 0
                    duration: 200
                    easing.type: Easing.OutCubic
                }
            }
            BusyIndicator { running: page.ws && page.ws.job.running; visible: running; implicitWidth: 28; implicitHeight: 28 }
            Button {
                text: "Cancel"
                visible: page.ws && page.ws.job.running
                onClicked: page.ws.job.cancel()
            }
            Button {
                id: runButton
                // The prompt check reads the selected command, which QML can't see; reading
                // page.sel.name (and the form's revision) re-evaluates it when either changes.
                readonly property bool inTerminal: app.advanced
                    ? (page.sel.name, page.ws ? page.ws.willPrompt(argsField.text) : false)
                    : (form.revision, page.sel.name, page.ws ? page.ws.formPrompts(form.values) : false)
                text: inTerminal ? "Run in terminal" : "Run"
                highlighted: true
                enabled: page.ws && !page.ws.job.running
                onClicked: app.advanced ? page.ws.run(argsField.text) : page.ws.runForm(form.values)
            }
        }

        ScrollView {
            id: detail
            visible: !!page.sel.name
            Layout.fillWidth: true
            Layout.fillHeight: true
            contentWidth: availableWidth
            clip: true

            ColumnLayout {
                width: detail.availableWidth
                spacing: 14

                Label {
                    Layout.leftMargin: 28; Layout.rightMargin: 28
                    text: page.sel.invocation || ""
                    font.family: Theme.monoFont
                    color: Theme.textTertiary
                }
                Label {
                    Layout.fillWidth: true
                    Layout.leftMargin: 28; Layout.rightMargin: 28
                    text: page.sel.help || ""
                    textFormat: Text.PlainText
                    wrapMode: Text.Wrap
                    color: Theme.textSecondary
                    lineHeight: 1.15
                }

                // Parameters (Advanced: the form below covers them otherwise)
                Rectangle {
                    Layout.fillWidth: true
                    Layout.leftMargin: 28; Layout.rightMargin: 28
                    visible: app.advanced && (page.sel.params || []).length > 0
                    radius: Theme.radiusCard
                    color: Theme.card
                    border.color: Theme.strokeSubtle
                    implicitHeight: paramCol.implicitHeight + 24

                    ColumnLayout {
                        id: paramCol
                        anchors { fill: parent; margins: 12 }
                        spacing: 0
                        Repeater {
                            model: page.sel.params || []
                            ColumnLayout {
                                Layout.fillWidth: true
                                spacing: 2
                                Rectangle { Layout.fillWidth: true; height: 1; color: Theme.strokeSubtle; visible: index > 0 }
                                RowLayout {
                                    Layout.fillWidth: true
                                    Layout.topMargin: 8
                                    spacing: 8
                                    Label {
                                        text: modelData.kind === "argument" ? "<" + modelData.name + ">" : modelData.opts.join(", ")
                                        font.family: Theme.monoFont
                                        font.pixelSize: 13
                                        color: modelData.required ? page.accent : Theme.text
                                    }
                                    Chip {
                                        visible: modelData.type_name.length > 0
                                        text: modelData.is_flag ? "flag" : modelData.type_name
                                        implicitHeight: 20
                                    }
                                    Chip { visible: modelData.required; text: "required"; tone: page.accent; implicitHeight: 20 }
                                    Item { Layout.fillWidth: true }
                                    Label {
                                        visible: modelData.default.length > 0 && !modelData.is_flag
                                        text: "default " + modelData.default
                                        color: Theme.textTertiary
                                        font.pixelSize: 12
                                    }
                                }
                                Label {
                                    Layout.fillWidth: true
                                    Layout.bottomMargin: 8
                                    visible: modelData.help.length > 0
                                    text: modelData.help
                                    wrapMode: Text.Wrap
                                    color: Theme.textSecondary
                                    font.pixelSize: 12
                                }
                            }
                        }
                    }
                }

                // Options: a card per topic (the form), or typed arguments in Advanced.
                ColumnLayout {
                    Layout.fillWidth: true
                    Layout.leftMargin: 28; Layout.rightMargin: 28
                    spacing: 10
                    Label { text: "Options"; font.weight: Font.DemiBold; color: Theme.text; font.pixelSize: 15 }
                    CommandForm {
                        id: form
                        Layout.fillWidth: true
                        visible: !app.advanced
                        ws: page.ws
                        accent: page.accent
                        hideFixed: true
                    }
                    TextField {
                        id: argsField
                        Layout.fillWidth: true
                        visible: app.advanced
                        font.family: Theme.monoFont
                        placeholderText: "arguments and options, e.g. "
                            + (page.sel.params || []).filter(p => p.kind === "argument").map(p => "<" + p.name + ">").join(" ")
                            + " -o out/"
                        onAccepted: runButton.clicked()
                    }
                    Label {
                        // The command line Run runs (Advanced only, as on Maps).
                        Layout.fillWidth: true
                        visible: app.advanced
                        text: (page.sel.name, page.ws ? page.ws.preview(argsField.text) : "")
                        font.family: Theme.monoFont
                        font.pixelSize: 12
                        color: Theme.textTertiary
                        elide: Text.ElideMiddle
                    }
                    Label {
                        Layout.fillWidth: true
                        visible: runButton.inTerminal
                        text: "This command asks questions, so it opens in a terminal window."
                        color: Theme.textTertiary
                        font.pixelSize: 12
                        wrapMode: Text.WordWrap
                    }
                    Label {
                        visible: app.advanced && page.ws && page.ws.flavorArgsText.length > 0
                        text: (page.ws ? page.ws.flavorArgsText : "") + " is added for this flavor."
                        color: Theme.textTertiary
                        font.pixelSize: 12
                    }
                }

                // Output: where it runs, what titan reported, the files it wrote, its log.
                Rectangle {
                    Layout.fillWidth: true
                    Layout.leftMargin: 28; Layout.rightMargin: 28
                    radius: Theme.radiusCard
                    color: Theme.card
                    border.color: Theme.strokeSubtle
                    implicitHeight: outputCol.implicitHeight + 28

                    ColumnLayout {
                        id: outputCol
                        anchors { left: parent.left; right: parent.right; top: parent.top; margins: 14 }
                        spacing: 10
                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 8
                            Label { text: "Output"; font.weight: Font.DemiBold; color: Theme.text }
                            Label {
                                Layout.fillWidth: true
                                text: "runs in " + (page.ws ? page.ws.outputDir : "")
                                color: Theme.textTertiary
                                font.pixelSize: 12
                                elide: Text.ElideMiddle
                            }
                            Button { text: "Open folder"; flat: true; onClicked: app.openPath(page.ws.outputDir) }
                            Button { text: "Clear"; flat: true; onClicked: page.ws.job.clear() }
                        }

                        // The last run as titan reports it: what its exit status means and the
                        // files it wrote (TITAN_RESULTS_FILE), wherever titan put them.
                        InfoBar {
                            id: runResult
                            readonly property var outcome: page.ws ? page.ws.job.outcome : ({})
                            Layout.fillWidth: true
                            visible: !!outcome.category && !(page.ws && page.ws.job.running)
                            severity: outcome.severity || "info"
                            title: outcome.title || ""
                            message: outcome.category === "ok"
                                ? ((outcome.outputs || []).length === 0 ? "titan reported no files written."
                                   : (outcome.outputs.length === 1 ? "1 output" : outcome.outputs.length + " outputs"))
                                : (outcome.hint || "")
                            Button {
                                visible: runResult.outcome.category === "config"
                                text: "Re-run titan setup"
                                onClicked: app.runTitanSetup()
                            }
                        }
                        Repeater {
                            model: page.ws && !page.ws.job.running ? (page.ws.job.outcome.outputs || []).slice(0, 12) : []
                            delegate: RowLayout {
                                required property string modelData
                                Layout.fillWidth: true
                                spacing: 8
                                Label {
                                    Layout.fillWidth: true
                                    text: modelData
                                    font.family: Theme.monoFont
                                    font.pixelSize: 12
                                    color: Theme.textSecondary
                                    elide: Text.ElideMiddle
                                }
                                Button { text: "Open"; flat: true; onClicked: app.openFile(modelData) }
                                Button { text: "Show in folder"; flat: true; onClicked: app.openPath(modelData) }
                            }
                        }
                        Label {
                            readonly property int more: page.ws ? (page.ws.job.outcome.outputs || []).length - 12 : 0
                            visible: more > 0 && !(page.ws && page.ws.job.running)
                            text: "… and " + more + " more"
                            color: Theme.textTertiary
                            font.pixelSize: 12
                        }

                        // titan's log: collapsed until wanted; a run opens it (text commands' result).
                        Switch { id: showLog; text: "Show titan's output" }
                        Rectangle {
                            Layout.fillWidth: true
                            Layout.preferredHeight: 260
                            visible: showLog.checked
                            radius: Theme.radius
                            color: Theme.bgDeep
                            border.color: Theme.strokeSubtle
                            ScrollView {
                                id: consoleScroll
                                anchors { fill: parent; margins: 1 }
                                TextArea {
                                    id: consoleText
                                    readOnly: true
                                    text: page.ws ? page.ws.job.log : ""
                                    font.family: Theme.monoFont
                                    font.pixelSize: 12
                                    color: Theme.textSecondary
                                    wrapMode: TextEdit.NoWrap
                                    selectByMouse: true
                                    background: null
                                    placeholderText: "titan output appears here"
                                    onTextChanged: cursorPosition = length
                                }
                            }
                        }
                    }
                }
                Item { Layout.preferredHeight: 20 }
            }
        }
    }

    Connections {
        target: page.ws
        function onSelectedChanged() { argsField.text = "" }
        function onPageLeft() { showLog.checked = false }  // the output was cleared too
    }
    Connections {
        target: page.ws ? page.ws.job : null
        function onRunningChanged() { if (page.ws.job.running) showLog.checked = true }
    }
}
