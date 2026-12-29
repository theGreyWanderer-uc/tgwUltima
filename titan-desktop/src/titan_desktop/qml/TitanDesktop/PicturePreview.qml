import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import TitanDesktop

// One picture enlarged, with its frames: pick one, or play them. Frames keep their places, so a
// walking figure walks on the spot. `picture` is the backend's preview, with the address its
// frames are under (`images`); they are drawn already.
ColumnLayout {
    id: root
    property var picture: ({})
    property string noun: "picture"  // what the set calls it
    property bool fill: false  // a small one may grow until it fills its box
    property color accent: Theme.titan
    readonly property string numbered: noun.charAt(0).toUpperCase() + noun.slice(1) + " " + picture.number
    readonly property var frames: picture.frames || []
    readonly property string images: picture.images || ""
    readonly property string shownKey: picture.number + "|" + frames.length
    property int current: 0
    readonly property var frame: frames[Math.min(current, frames.length - 1)] || ({})
    onShownKeyChanged: {  // another one: its first frame, at rest
        play.checked = false
        current = picture.start || 0
        Qt.callLater(() => strip.positionViewAtIndex(current, ListView.Contain))
    }

    spacing: 8

    Label {
        objectName: "pictureTitle"
        Layout.fillWidth: true
        text: root.picture.number === undefined ? "" : root.frame.name || root.picture.name || root.numbered
        wrapMode: Text.Wrap
        maximumLineCount: 2
        elide: Text.ElideRight
        font.pixelSize: 16
        font.weight: Font.DemiBold
        color: Theme.text
    }
    Label {
        objectName: "pictureFacts"
        Layout.fillWidth: true
        wrapMode: Text.Wrap
        text: [root.frame.name || root.picture.name ? root.numbered : "",
               root.frame.width ? root.frame.width + " × " + root.frame.height + " pixels" : "",
               root.frame.anchor ? "anchor " + root.frame.anchor : "",
               root.picture.note || ""].filter(fact => fact).join("  ·  ")
        color: Theme.textSecondary
        font.pixelSize: 12
        HoverHandler { id: factsHover }
        ToolTip.visible: factsHover.hovered && !!root.frame.anchor
        ToolTip.delay: 600
        ToolTip.text: root.noun === "character" ? "The anchor is where the character starts on its line, from the top left."
                                                : "The anchor is the pixel the game puts on the thing's place, from the top left."
    }
    Label {
        objectName: "pictureError"
        Layout.fillWidth: true
        visible: text.length > 0
        text: root.picture.error || ""
        wrapMode: Text.Wrap
        color: Theme.critical
    }

    Rectangle {
        id: stage
        Layout.fillWidth: true
        Layout.fillHeight: true
        Layout.minimumHeight: 160
        visible: root.frames.length > 0
        radius: Theme.radius
        color: Theme.pictureBg
        clip: true

        // Squares show what is transparent.
        Canvas {
            anchors.fill: parent
            onPaint: {
                const c = getContext("2d")
                c.clearRect(0, 0, width, height)
                c.fillStyle = Theme.alpha("#ffffff", 0.045)
                for (let y = 0; y * 10 < height; ++y)
                    for (let x = y % 2; x * 10 < width; x += 2) c.fillRect(x * 10, y * 10, 10, 10)
            }
        }
        Item {
            id: canvas
            readonly property real dpr: Screen.devicePixelRatio
            readonly property real fit: Math.min((stage.width - 16) / Math.max(1, root.picture.width || 1),
                                                 (stage.height - 16) / Math.max(1, root.picture.height || 1))
            // As in PictureImage, but the same for every frame.
            readonly property real zoom: fit * dpr < 1 ? fit : Math.min(root.fill ? 32 : 8, Math.floor(fit * dpr) / dpr)
            anchors.centerIn: parent
            width: (root.picture.width || 0) * zoom
            height: (root.picture.height || 0) * zoom
            Image {
                objectName: "pictureImage"
                x: (root.frame.x || 0) * canvas.zoom
                y: (root.frame.y || 0) * canvas.zoom
                width: (root.frame.width || 0) * canvas.zoom
                height: (root.frame.height || 0) * canvas.zoom
                smooth: canvas.zoom < 1
                mipmap: canvas.zoom < 1
                source: root.images && root.frames.length
                        ? root.images + "/" + root.picture.number + "/" + Math.min(root.current, root.frames.length - 1) : ""
            }
        }
        Label {
            anchors { right: parent.right; bottom: parent.bottom; margins: 6 }
            visible: canvas.zoom !== 1
            text: canvas.zoom >= 1 ? "×" + Math.round(canvas.zoom * 100) / 100 : Math.round(canvas.zoom * 100) + "%"
            font.pixelSize: 11
            color: Theme.textSecondary
        }
    }

    RowLayout {
        Layout.fillWidth: true
        visible: root.frames.length > 1
        spacing: 10
        Button {
            id: play
            objectName: "play"
            checkable: true
            text: checked ? "Stop" : "Play"
            ToolTip.visible: hovered
            ToolTip.text: checked ? "Stop at this frame" : "Show the frames one after another"
        }
        Label {
            objectName: "frameCount"
            Layout.fillWidth: true
            text: "Frame " + root.current + "  ·  " + root.frames.length + " frames"
            elide: Text.ElideRight
            color: Theme.textSecondary
            font.pixelSize: 12
        }
        Timer {
            interval: 125
            repeat: true
            running: play.checked && root.visible && root.frames.length > 1
            onTriggered: root.current = (root.current + 1) % root.frames.length
        }
    }
    ListView {
        id: strip
        objectName: "frameStrip"
        Layout.fillWidth: true
        Layout.preferredHeight: 62
        visible: root.frames.length > 1
        orientation: ListView.Horizontal
        clip: true
        spacing: 4
        model: root.frames.length
        boundsBehavior: Flickable.StopAtBounds
        ScrollBar.horizontal: ListBar {}
        delegate: Rectangle {
            id: small
            required property int index
            width: 48; height: 48
            radius: 4
            color: Theme.pictureBg
            border.color: index === root.current ? root.accent : "transparent"
            PictureImage {
                anchors { fill: parent; margins: 2 }
                maxZoom: root.fill ? 8 : 2
                source: root.images && root.picture.number !== undefined
                        ? root.images + "/" + root.picture.number + "/" + small.index : ""
            }
            TapHandler { onTapped: { play.checked = false; root.current = small.index } }
            HoverHandler { id: smallHover; cursorShape: Qt.PointingHandCursor }
            ToolTip.visible: smallHover.hovered
            ToolTip.delay: 600
            ToolTip.text: "Frame " + small.index + (root.frames[small.index]?.name ? "  " + root.frames[small.index].name : "")
        }
        // A mouse wheel goes up and down; the strip goes sideways.
        WheelHandler {
            onWheel: (event) => {
                const most = Math.max(0, strip.contentWidth - strip.width)
                strip.contentX = Math.max(0, Math.min(most, strip.contentX - (event.angleDelta.y || event.angleDelta.x)))
            }
        }
    }
}
