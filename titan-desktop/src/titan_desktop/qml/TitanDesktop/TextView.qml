import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import TitanDesktop

// One text as a whole: a book page by page, a conversation with what one says and what is answered, or
// a script. `text` is the backend's preview and `lines` its model. The words the list was filtered by
// are marked, and the text starts at the first of them. Where a talk or script goes on elsewhere, the
// line is a link to there, and "Back" leads back.
ColumnLayout {
    id: root
    property var text: ({})
    property var lines
    property color accent: Theme.titan
    property string noun: "text"
    signal copy()

    property var trail: []  // the lines whose links were followed
    property int landed: -1  // the line the last one led to
    readonly property bool shown: text.number !== undefined
    onTextChanged: {
        trail = []
        landed = -1
        Qt.callLater(() => list.positionViewAtIndex(root.text.first || 0, root.text.first ? ListView.Center : ListView.Beginning))
    }
    function follow(from, to) {
        trail = [...trail, from]
        go(to)
    }
    function back() {
        const last = trail[trail.length - 1]
        trail = trail.slice(0, -1)
        go(last)
    }
    function go(line) {
        landed = line
        list.positionViewAtIndex(line, ListView.Center)
    }
    function escaped(piece) {
        return piece.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
    }
    function marked(pieces) {
        const parts = pieces.map((piece, i) => i % 2 ? "<span style='background-color:" + Theme.mark + "'>" + escaped(piece) + "</span>" : escaped(piece))
        return "<div style='white-space:pre-wrap'>" + parts.join("") + "</div>"
    }

    spacing: 8

    RowLayout {
        Layout.fillWidth: true
        visible: root.shown
        spacing: 8
        ColumnLayout {
            Layout.fillWidth: true
            Layout.alignment: Qt.AlignTop
            spacing: 3
            Label {
                objectName: "textTitle"
                readonly property string numbered: root.noun.charAt(0).toUpperCase() + root.noun.slice(1) + " " + root.text.number
                Layout.fillWidth: true
                text: !root.shown ? "" : root.text.name || numbered
                textFormat: Text.PlainText
                wrapMode: Text.Wrap
                maximumLineCount: 2
                elide: Text.ElideRight
                font.pixelSize: 16
                font.weight: Font.DemiBold
                color: Theme.text
            }
            Label {
                objectName: "textNote"
                Layout.fillWidth: true
                visible: text.length > 0
                text: root.text.note || ""
                textFormat: Text.PlainText
                wrapMode: Text.Wrap
                maximumLineCount: 3
                elide: Text.ElideRight
                color: Theme.textSecondary
                font.pixelSize: 12
            }
        }
        Button {
            objectName: "textBack"
            Layout.alignment: Qt.AlignTop
            visible: root.trail.length > 0
            text: "← Back"
            flat: true
            onClicked: root.back()
            ToolTip.visible: hovered
            ToolTip.text: "Back to where the last link was"
        }
        Button {
            objectName: "copyText"
            Layout.alignment: Qt.AlignTop
            visible: !root.text.error
            text: "Copy"
            flat: true
            onClicked: root.copy()
            ToolTip.visible: hovered
            ToolTip.text: "Copy the whole " + root.noun
        }
    }
    Label {
        objectName: "textError"
        Layout.fillWidth: true
        visible: text.length > 0
        text: root.text.error || ""
        wrapMode: Text.Wrap
        color: Theme.critical
    }
    Flow {
        Layout.fillWidth: true
        visible: facts.count > 0
        spacing: 16
        Repeater {
            id: facts
            objectName: "textFacts"
            model: root.text.facts || []
            Column {
                required property var modelData
                spacing: 1
                Label { text: modelData.name; color: Theme.textTertiary; font.pixelSize: 11 }
                Label {
                    width: Math.min(implicitWidth, root.width)
                    text: modelData.value
                    textFormat: Text.PlainText
                    wrapMode: Text.Wrap
                    color: Theme.text
                    font.pixelSize: 12
                }
            }
        }
    }
    ListView {
        id: list
        objectName: "textLines"
        Layout.fillWidth: true
        Layout.fillHeight: true
        Layout.topMargin: 4
        clip: true
        model: root.lines
        activeFocusOnTab: true
        cacheBuffer: 0  // as in EntryList
        boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: ListBar {}
        Keys.onPressed: (event) => {
            const steps = {
                [Qt.Key_Up]: -60, [Qt.Key_Down]: 60, [Qt.Key_PageUp]: 40 - height, [Qt.Key_PageDown]: height - 40,
                [Qt.Key_Space]: height - 40
            }
            if (event.key === Qt.Key_Home) positionViewAtBeginning()
            else if (event.key === Qt.Key_End) positionViewAtEnd()
            else if (event.key in steps) {
                contentY += steps[event.key]
                returnToBounds()
            }
            else return
            event.accepted = true
        }
        delegate: Item {
            id: row
            required property int index
            required property var line  // text, role, who, depth, to, page, pieces
            readonly property string role: line.role
            readonly property bool code: role === "code"
            readonly property bool link: line.to >= 0
            readonly property int indent: 18 * Math.min(line.depth, 10)
            // A line of a script stands by the next; what is asked begins something new.
            readonly property int above: line.page ? 25 : code || index === 0 ? 0 : role === "asked" ? 9 : role === "" ? 6 : 3
            width: ListView.view.width - 16
            height: above + body.implicitHeight + (code ? 1 : 3)

            Rectangle {
                visible: row.line.page
                y: 12
                width: parent.width; height: 1
                color: Theme.stroke
            }
            Rectangle {
                anchors { fill: body; leftMargin: -6; rightMargin: -6 }
                visible: row.index === root.landed
                radius: Theme.radius
                color: Theme.alpha(root.accent, 0.16)
            }
            Label {
                visible: row.role === "asked"
                x: row.indent; y: row.above
                text: "›"
                color: root.accent
                font: body.font
            }
            Text {
                id: body
                readonly property string lead: row.line.who ? row.line.who + ": " : row.role === "offers" ? "Answers: " : ""
                readonly property bool marks: row.line.pieces.length > 0
                x: row.indent + (row.role === "asked" ? 14 : 6)
                y: row.above
                width: parent.width - x
                // Most lines are plain: that is quicker, and keeps the spaces a script has.
                textFormat: marks || lead ? Text.RichText : Text.PlainText
                text: marks || lead ? root.marked([...(marks ? [lead + row.line.pieces[0], ...row.line.pieces.slice(1)] : [lead + row.line.text])])
                                    : row.line.text
                wrapMode: row.code ? Text.WrapAnywhere : Text.Wrap
                lineHeight: row.role === "" ? 1.2 : 1
                font.family: row.code ? Theme.monoFont : Theme.uiFont
                font.pixelSize: row.code || row.role === "does" || row.role === "when" || row.role === "offers" ? 12 : 13
                font.weight: row.role === "asked" ? Font.DemiBold : Font.Normal
                font.italic: row.role === "when"
                font.underline: row.link && mouse.containsMouse
                color: row.link ? root.accent
                     : row.role === "when" ? Theme.textSecondary
                     : row.role === "does" || row.role === "offers" ? Theme.textTertiary : Theme.text
            }
            MouseArea {
                id: mouse
                objectName: "textLink"
                anchors.fill: body
                enabled: row.link
                visible: enabled
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                onClicked: root.follow(row.index, row.line.to)
                ToolTip.visible: containsMouse
                ToolTip.delay: 600
                ToolTip.text: "Go to where it goes on"
            }
        }
        Label {
            anchors.centerIn: parent
            visible: root.shown && list.count === 0 && !root.text.error
            text: "Nothing is written in it"
            color: Theme.textTertiary
        }
    }
}
