import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import TitanDesktop

// A 3D model that the mouse turns, or a figure that moves, with what plays and holds it. `stage` is
// the backend's Stage: it has titan draw, and says which picture shows. A figure that isn't a 3D model
// is turned too, to the next side the game has (`sideTurned`).
ColumnLayout {
    id: root
    property var stage
    property var soundtrack: null  // the backend's Soundtrack: the sound of a film, on the Animations page
    property var preview: ({})     // the current one: number, name, note, facts, move, moveNote
    property string noun: "model"  // what the set calls it
    property bool sided: false     // the game has pictures of it from several sides
    property color accent: Theme.titan
    readonly property bool there: preview.number !== undefined
    readonly property bool solid: !!stage && stage.solid
    readonly property bool turns: solid || sided
    readonly property string numbered: noun.charAt(0).toUpperCase() + noun.slice(1) + " " + preview.number
    readonly property string move: (preview.move || "") + (preview.move && preview.moveNote ? " (" + preview.moveNote + ")" : preview.moveNote || "")
    readonly property string error: preview.error || (stage ? stage.error : "")
    signal sideTurned(int right)

    spacing: 8

    Label {
        objectName: "stageTitle"
        Layout.fillWidth: true
        text: !root.there ? "" : root.preview.name || root.numbered
        textFormat: Text.PlainText
        wrapMode: Text.Wrap
        maximumLineCount: 2
        elide: Text.ElideRight
        font.pixelSize: 16
        font.weight: Font.DemiBold
        color: Theme.text
    }
    Label {
        objectName: "stageFacts"
        Layout.fillWidth: true
        text: !root.there ? "" : [root.preview.name ? root.numbered : "", root.preview.note || "", root.move,
                                  ...(root.preview.facts || [])].filter(fact => fact).join("  ·  ")
        textFormat: Text.PlainText
        wrapMode: Text.Wrap
        maximumLineCount: 3
        elide: Text.ElideRight
        color: Theme.textSecondary
        font.pixelSize: 12
    }
    Label {
        objectName: "stageError"
        Layout.fillWidth: true
        visible: text.length > 0
        text: root.error
        wrapMode: Text.Wrap
        color: Theme.critical
    }

    Rectangle {
        id: box
        objectName: "stage"
        readonly property real dpr: Screen.devicePixelRatio
        function measure() { if (root.stage && width > 0 && height > 0) root.stage.setBox(width * dpr, height * dpr) }
        Layout.fillWidth: true
        Layout.fillHeight: true
        Layout.minimumHeight: 160
        radius: Theme.radius
        color: Theme.pictureBg
        border.color: activeFocus ? Theme.alpha(root.accent, 0.8) : "transparent"
        clip: true
        activeFocusOnTab: true
        onWidthChanged: measure()
        onHeightChanged: measure()
        onDprChanged: measure()
        Component.onCompleted: measure()

        Keys.onPressed: (event) => {
            const turns = { [Qt.Key_Left]: [15, 0], [Qt.Key_Right]: [-15, 0], [Qt.Key_Up]: [0, -15], [Qt.Key_Down]: [0, 15] }
            if (event.key === Qt.Key_Space) root.stage.toggle()
            else if (event.key === Qt.Key_Comma) root.stage.step(-1)
            else if (event.key === Qt.Key_Period) root.stage.step(1)
            else if (root.solid && event.key in turns) root.stage.turnBy(...turns[event.key])
            else if (root.solid && (event.key === Qt.Key_Plus || event.key === Qt.Key_Equal)) root.stage.zoomBy(1.25)
            else if (root.solid && event.key === Qt.Key_Minus) root.stage.zoomBy(0.8)
            else if (root.solid && event.key === Qt.Key_Home) root.stage.resetView()
            else if (root.sided && event.key === Qt.Key_Left) root.sideTurned(-1)
            else if (root.sided && event.key === Qt.Key_Right) root.sideTurned(1)
            else return
            event.accepted = true
        }

        Image {
            id: picture
            objectName: "stageImage"
            readonly property size pixels: root.stage ? root.stage.imageSize : Qt.size(0, 0)
            readonly property real fit: Math.min((box.width - 16) / Math.max(1, pixels.width), (box.height - 16) / Math.max(1, pixels.height))
            // Pixel art in whole steps of the screen's own pixels, as in PictureImage.
            readonly property real zoom: fit * box.dpr < 1 ? fit : Math.min(8, Math.floor(fit * box.dpr) / box.dpr)
            anchors.centerIn: parent
            width: root.solid ? box.width : pixels.width * zoom
            height: root.solid ? box.height : pixels.height * zoom
            cache: false  // each address is one moment
            smooth: root.solid || zoom < 1
            mipmap: !root.solid && zoom < 1
            source: root.stage && !root.error ? root.stage.image : ""
        }

        MouseArea {
            id: mouse
            property point last
            property real travelled: 0  // sideways, since the figure was turned to another side
            anchors.fill: parent
            enabled: root.turns
            hoverEnabled: true
            preventStealing: true  // the page would scroll instead
            cursorShape: !root.turns ? Qt.ArrowCursor : pressed ? Qt.ClosedHandCursor : Qt.OpenHandCursor
            onPressed: (event) => { box.forceActiveFocus(); last = Qt.point(event.x, event.y); travelled = 0 }
            onPositionChanged: (event) => {
                if (!pressed) return
                const right = event.x - last.x, down = event.y - last.y
                last = Qt.point(event.x, event.y)
                if (root.solid) { root.stage.drag(right, down); return }
                travelled += right
                const sides = Math.trunc(travelled / 45)
                if (sides) { travelled -= sides * 45; root.sideTurned(sides) }
            }
            onDoubleClicked: if (root.solid) root.stage.resetView()
            // The wheel alone goes on scrolling the page.
            onWheel: (event) => {
                event.accepted = root.solid && !!(event.modifiers & Qt.ControlModifier)
                if (event.accepted) root.stage.zoomBy(Math.pow(1.0015, event.angleDelta.y || event.angleDelta.x))
            }
        }
        Label {
            objectName: "stageHint"
            anchors { left: parent.left; bottom: parent.bottom; right: zooms.left; margins: 8 }
            elide: Text.ElideRight
            text: !root.there || !root.stage ? "" : root.solid
                  ? "Turned " + root.stage.turn + "°, from " + Math.abs(root.stage.tilt) + "° " + (root.stage.tilt < 0 ? "below" : "above")
                    + (mouse.containsMouse ? "  ·  drag to turn it" : "")
                  : root.sided && mouse.containsMouse ? "Drag to turn it" : picture.zoom >= 1 ? "×" + Math.round(picture.zoom * 100) / 100
                  : Math.round(picture.zoom * 100) + "%"
            font.pixelSize: 11
            color: Theme.textSecondary
        }
        Row {
            id: zooms
            anchors { right: parent.right; bottom: parent.bottom; margins: 4 }
            visible: root.solid
            spacing: 0
            Repeater {
                model: [
                    { sign: "−", tip: "Further away (Ctrl and the wheel, or −)", act: () => root.stage.zoomBy(0.8) },
                    { sign: "+", tip: "Closer (Ctrl and the wheel, or +)", act: () => root.stage.zoomBy(1.25) },
                    { sign: "↺", tip: "As it was (double click, or Home)", act: () => root.stage.resetView() }
                ]
                ToolButton {
                    required property var modelData
                    objectName: "stageZoom"
                    width: 28; height: 28
                    text: modelData.sign
                    font.pixelSize: 15
                    focusPolicy: Qt.NoFocus
                    onClicked: modelData.act()
                    ToolTip.visible: hovered
                    ToolTip.delay: 600
                    ToolTip.text: modelData.tip
                }
            }
        }
        BusyIndicator { anchors.centerIn: parent; running: visible; visible: root.there && !root.error && picture.source == "" }
    }

    RowLayout {
        Layout.fillWidth: true
        visible: !!root.stage && root.stage.count > 1
        spacing: 10
        Button {
            objectName: "play"
            Layout.preferredWidth: 78
            text: root.stage && root.stage.playing ? "Pause" : "Play"
            onClicked: root.stage.toggle()
            ToolTip.visible: hovered
            ToolTip.delay: 600
            ToolTip.text: "Space, with the picture clicked. Comma and full stop go one picture back and on."
        }
        Slider {
            id: place
            objectName: "stagePlace"
            Layout.fillWidth: true
            Layout.minimumWidth: 40
            from: 0
            to: Math.max(1, root.stage ? root.stage.count - 1 : 1)
            onMoved: root.stage.seek(Math.round(value))
            // Moving it by hand sets value itself, which would end a plain binding.
            Binding {
                target: place
                property: "value"
                value: root.stage ? root.stage.number : 0
                when: !place.pressed
                restoreMode: Binding.RestoreNone
            }
        }
        Label {
            objectName: "stageTime"
            text: root.stage ? root.stage.timeText : ""
            font.family: Theme.monoFont
            font.pixelSize: 11
            color: Theme.textSecondary
        }
    }
    RowLayout {
        Layout.fillWidth: true
        visible: !!root.soundtrack && root.soundtrack.available
        spacing: 10
        Button {
            objectName: "stageSound"
            Layout.preferredWidth: 100
            text: root.soundtrack && root.soundtrack.on ? "Sound on" : "Sound off"
            highlighted: !!root.soundtrack && root.soundtrack.on
            onClicked: root.soundtrack.toggle()
            ToolTip.visible: hovered
            ToolTip.delay: 600
            ToolTip.text: "Hear this film, and those you look at next"
        }
        Label { text: "Volume"; color: Theme.textTertiary; font.pixelSize: 11 }
        Slider {
            objectName: "stageVolume"
            Layout.preferredWidth: 90
            enabled: !!root.soundtrack && root.soundtrack.on
            from: 0; to: 100
            value: root.soundtrack ? root.soundtrack.player.volume : 0
            onMoved: root.soundtrack.player.setVolume(Math.round(value))
        }
        Label {
            objectName: "stageSoundError"
            Layout.fillWidth: true
            text: root.soundtrack ? root.soundtrack.error : ""
            wrapMode: Text.Wrap
            color: Theme.critical
            font.pixelSize: 11
        }
    }
}
