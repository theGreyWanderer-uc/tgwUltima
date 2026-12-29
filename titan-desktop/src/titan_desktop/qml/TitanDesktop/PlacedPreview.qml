import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import TitanDesktop

// All that is known of one line of what is on a map: where the objects of a kind are; or a
// container, egg or trigger with its facts and what is in it; or a person or monster with what they
// have or do; or a kind of thing or a place, with a large picture in the rows' place. `line` is the
// backend's preview and `rows` its model of places, contents or steps. The pictures are under the address `images`, the people's portraits
// under `portraits`, and `screen` is the picture a save has of itself.
ColumnLayout {
    id: root
    property var line: ({})
    property var rows
    property string images: ""
    property string portraits: ""
    property string screen: ""
    property string noun: "thing"
    readonly property string picture: images && line.picture ? images + "/" + line.picture : ""

    component PictureBox: Rectangle {
        property int size
        property string address
        Layout.alignment: Qt.AlignTop
        visible: address.length > 0 && !picture.empty  // some things have a blank one
        implicitWidth: size; implicitHeight: size
        radius: Theme.radius
        color: Theme.pictureBg
        PictureImage {
            id: picture
            anchors { fill: parent; margins: 6 }
            source: parent.address
        }
    }

    spacing: 10

    RowLayout {
        Layout.fillWidth: true
        visible: root.line.number !== undefined
        spacing: 12
        PictureBox {
            objectName: "placedPortrait"
            size: 104
            address: root.portraits && root.line.portrait ? root.portraits + "/" + root.line.portrait : ""
        }
        PictureBox {
            objectName: "placedPicture"
            size: 76
            address: root.line.large ? "" : root.picture
        }
        ColumnLayout {
            Layout.fillWidth: true
            Layout.alignment: Qt.AlignTop
            spacing: 3
            Label {
                objectName: "placedTitle"
                readonly property string numbered: root.noun.charAt(0).toUpperCase() + root.noun.slice(1) + " " + root.line.number
                Layout.fillWidth: true
                text: root.line.number === undefined ? "" : root.line.name || numbered
                textFormat: Text.PlainText
                wrapMode: Text.Wrap
                maximumLineCount: 2
                elide: Text.ElideRight
                font.pixelSize: 16
                font.weight: Font.DemiBold
                color: Theme.text
            }
            Label {
                objectName: "placedNote"
                Layout.fillWidth: true
                visible: text.length > 0
                text: root.line.note || ""
                textFormat: Text.PlainText
                wrapMode: Text.Wrap
                maximumLineCount: 6
                elide: Text.ElideRight
                color: Theme.textSecondary
                font.pixelSize: 12
            }
        }
    }
    PictureImage {
        objectName: "placedScreen"
        Layout.fillWidth: true
        Layout.preferredHeight: 200
        visible: root.screen.length > 0 && !!root.line.screen
        source: root.screen
    }
    Label {
        objectName: "placedLineError"
        Layout.fillWidth: true
        visible: text.length > 0
        text: root.line.error || ""
        wrapMode: Text.Wrap
        color: Theme.critical
    }
    Flow {
        Layout.fillWidth: true
        visible: facts.count > 0
        spacing: 16
        Repeater {
            id: facts
            objectName: "placedLineFacts"
            model: root.line.facts || []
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
    Label {
        objectName: "rowsTitle"
        visible: text.length > 0
        text: root.line.rowsTitle || ""
        color: Theme.textSecondary
        font.pixelSize: 12
        font.weight: Font.DemiBold
    }
    ListView {
        id: list
        objectName: "placedRows"
        readonly property bool pictured: root.images.length > 0 && !!root.line.pictured
        Layout.fillWidth: true
        Layout.fillHeight: true
        visible: !large.visible
        clip: true
        model: root.rows
        cacheBuffer: 0  // as in EntryList
        boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: ListBar {}
        delegate: RowLayout {
            id: row
            required property var row  // title, text, depth, picture, wrap
            width: ListView.view.width - 14
            height: Math.max(list.pictured ? 34 : 24, row.row.wrap ? more.implicitHeight + 9 : 0)
            spacing: 10
            Item {
                Layout.leftMargin: 18 * Math.min(row.row.depth, 8)
                visible: list.pictured
                implicitWidth: 30; implicitHeight: 30
                PictureImage {
                    anchors.fill: parent
                    maxZoom: 1
                    source: list.pictured && row.row.picture ? root.images + "/" + row.row.picture : ""
                }
            }
            Label {
                Layout.leftMargin: list.pictured ? 0 : 18 * Math.min(row.row.depth, 8)
                Layout.maximumWidth: list.width * (row.row.wrap && row.row.text ? 0.4 : 0.6)
                Layout.alignment: row.row.wrap ? Qt.AlignTop : Qt.AlignVCenter
                Layout.topMargin: row.row.wrap ? 4 : 0
                text: row.row.title
                textFormat: Text.PlainText
                elide: Text.ElideRight
                color: Theme.text
                font.pixelSize: 12
            }
            Label {
                id: more
                Layout.fillWidth: true
                Layout.alignment: row.row.wrap ? Qt.AlignTop : Qt.AlignVCenter
                Layout.topMargin: row.row.wrap ? 5 : 0
                text: row.row.text
                textFormat: Text.PlainText
                wrapMode: row.row.wrap ? Text.Wrap : Text.NoWrap
                elide: row.row.wrap ? Text.ElideNone : Text.ElideRight
                color: Theme.textTertiary
                font.pixelSize: 11
            }
        }
    }
    Rectangle {
        id: large
        objectName: "placedLarge"
        Layout.fillWidth: true
        Layout.fillHeight: true
        visible: !!root.line.large && root.picture.length > 0 && !largePicture.empty
        radius: Theme.radius
        color: Theme.pictureBg
        clip: true
        PictureImage {
            id: largePicture
            anchors { fill: parent; margins: 10 }
            maxZoom: 4
            source: root.line.large ? root.picture : ""
        }
    }
}
