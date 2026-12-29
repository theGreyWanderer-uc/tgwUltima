import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import TitanDesktop

// Maps: pick one of the flavor's maps (titan._meta.list_maps), set a few options,
// Generate, and see the image here. The map command, its options and everything it
// reads come from titan; the map's own values (map number, a mod's map folder) and the
// flavor's are filled in for you.
SplitView {
    id: page
    property var ws
    property color accent: Theme.titan
    // The map the run on show renders: not always the chosen one, since another can be chosen
    // while titan renders. "" = the last run was some other command, which isn't shown here.
    readonly property string resultMap: ws && ws.jobScreen === "maps" ? ws.jobItem : ""
    readonly property var outcome: ws && resultMap ? ws.job.outcome : ({})
    // Every image the run wrote, in titan's order: the map first, then extras (UO's heightmap).
    readonly property var images: (outcome.outputs || []).filter(o => /\.(png|jpe?g|gif|bmp)$/i.test(o))
    property int imageIndex: 0
    onImagesChanged: imageIndex = 0
    readonly property string image: images[imageIndex] || ""
    readonly property var maps: ws ? ws.maps : null
    readonly property string mapKey: maps ? maps.key : ""
    onMapKeyChanged: form.dropPaths()  // the other options stay for the next map
    property bool actualSize: false
    // Graphics cards cap a texture's side (16384 on Direct3D 11); a larger image shown at
    // "actual size" would draw black, so it is scaled to fit that cap.
    readonly property int maxTexture: 16384
    readonly property real actualScale: imageInfo.known
        ? Math.min(1, maxTexture / Math.max(imageInfo.width, imageInfo.height)) : 1
    readonly property bool rendering: !!(ws && ws.job.running && resultMap)
    // The finished image's real size from its header; too large to show -> a notice instead.
    // Re-read after every render (a re-render can reuse the file name), cleared while rendering.
    readonly property var imageInfo: image && !rendering ? app.imageInfo(image) : ({})
    readonly property bool tooLarge: !!imageInfo.tooLarge
    // The folder of the last render on this page; kept after its output is cleared, so
    // "Open folder" still goes where it went (a chosen -o path, say).
    property string lastFolder: ""
    onImageChanged: if (image) lastFolder = image.replace(/[\\/][^\\/]*$/, "")

    // Bring the result box into view: on Generate (its placeholder) and when it ends.
    function showResult() {
        Qt.callLater(() => {
            const flick = detail.contentItem
            const target = resultHead.y - 14
            flick.contentY = Math.max(0, Math.min(target, flick.contentHeight - flick.height))
        })
    }
    Connections {
        target: page.ws ? page.ws.job : null
        function onRunningChanged() { page.showResult() }
    }
    orientation: Qt.Horizontal
    handle: Item {
        implicitWidth: 7
        Rectangle {
            anchors.horizontalCenter: parent.horizontalCenter
            width: 1; height: parent.height
            color: SplitHandle.pressed || SplitHandle.hovered ? page.accent : Theme.strokeSubtle
        }
    }

    PickList {
        SplitView.preferredWidth: 260
        SplitView.minimumWidth: 200
        source: page.maps
        noun: "map"
        accent: page.accent
    }

    // ── Map title (pinned), then options, Generate, result (scrolling) ───────
    ColumnLayout {
        SplitView.fillWidth: true
        spacing: 0

        PageHeader {
            ws: page.ws
            accent: page.accent
            title: page.maps && page.maps.title ? page.maps.title : "Maps"
            flick: detail.contentItem
            Button {
                text: "Generate"
                highlighted: true
                enabled: !!page.ws && !page.ws.job.running && page.mapKey.length > 0
                onClicked: { page.ws.runForm(form.values); page.showResult() }
            }
        }

        ScrollView {
            id: detail
            Layout.fillWidth: true
            Layout.fillHeight: true
            contentWidth: availableWidth
            clip: true

            ColumnLayout {
                width: detail.availableWidth
                spacing: 14

                ScreenOptions {
                    id: form
                    Layout.fillWidth: true
                    Layout.leftMargin: 28; Layout.rightMargin: 28
                    ws: page.ws
                    accent: page.accent
                    formName: "mapForm"
                    itemKey: page.mapKey
                }

                // The run's outcome as titan reports it.
                InfoBar {
                    Layout.fillWidth: true
                    Layout.leftMargin: 28; Layout.rightMargin: 28
                    visible: !!page.outcome.category && !(page.ws && page.ws.job.running) && page.outcome.category !== "ok"
                    severity: page.outcome.severity || "info"
                    title: (page.resultMap !== page.maps?.title ? page.resultMap + ": " : "") + (page.outcome.title || "")
                    message: page.outcome.hint || ""
                    Button { visible: page.outcome.category === "config"; text: "Re-run titan setup"; onClicked: app.runTitanSetup() }
                }

                // Which map the result is, and which of its images shows when there are several.
                RowLayout {
                    id: resultHead
                    Layout.fillWidth: true
                    Layout.leftMargin: 28; Layout.rightMargin: 28
                    visible: resultBox.visible
                    spacing: 8
                    Label {
                        objectName: "resultTitle"
                        text: "Result: " + page.resultMap
                        font.weight: Font.DemiBold
                        font.pixelSize: 15
                        color: Theme.text
                    }
                    Item { Layout.fillWidth: true }
                    ComboBox {
                        objectName: "imagePicker"
                        visible: page.images.length > 1
                        Layout.preferredWidth: 300
                        model: page.images.map(p => p.replace(/^.*[\\/]/, ""))
                        currentIndex: page.imageIndex
                        onActivated: (index) => page.imageIndex = index
                    }
                }

                // The rendered map; a dark placeholder while it renders.
                Rectangle {
                    id: resultBox
                    Layout.fillWidth: true
                    Layout.leftMargin: 28; Layout.rightMargin: 28
                    Layout.preferredHeight: Math.max(320, detail.height - 80)
                    visible: page.image.length > 0 || page.rendering
                    radius: Theme.radiusCard
                    color: Theme.bgDeep
                    border.color: Theme.strokeSubtle
                    clip: true

                    ColumnLayout {
                        anchors.centerIn: parent
                        visible: page.rendering
                        spacing: 10
                        BusyIndicator { Layout.alignment: Qt.AlignHCenter; running: page.rendering }
                        Label {
                            Layout.alignment: Qt.AlignHCenter
                            text: "Rendering " + page.resultMap + "…"
                            color: Theme.textSecondary
                        }
                    }
                    ColumnLayout {
                        // Too large for the desktop to show: say so, and offer what can.
                        anchors.centerIn: parent
                        width: Math.min(parent.width - 80, 560)
                        visible: !page.rendering && page.tooLarge
                        spacing: 10
                        Label {
                            Layout.fillWidth: true
                            horizontalAlignment: Text.AlignHCenter
                            text: "This map is too large to show here"
                            font.pixelSize: 16
                            font.weight: Font.DemiBold
                            color: Theme.text
                        }
                        Label {
                            Layout.fillWidth: true
                            horizontalAlignment: Text.AlignHCenter
                            wrapMode: Text.Wrap
                            color: Theme.textSecondary
                            text: page.imageInfo.width + " × " + page.imageInfo.height + " pixels needs about "
                                  + page.imageInfo.megabytes + " MB to display; the desktop shows up to "
                                  + page.imageInfo.limitMegabytes + " MB. The file is fine: open it in your "
                                  + "image viewer, or choose a smaller Resolution and Generate again."
                        }
                        RowLayout {
                            Layout.alignment: Qt.AlignHCenter
                            spacing: 8
                            Button { text: "Open folder"; highlighted: true; onClicked: app.openPath(page.image) }
                            Button { text: "Open"; onClicked: app.openFile(page.image) }
                        }
                    }
                    Rectangle {
                        // Backing for the viewer's buttons, so they read over any map.
                        visible: viewerButtons.visible
                        z: 1
                        anchors { fill: viewerButtons; margins: -6 }
                        radius: Theme.radius
                        color: Qt.rgba(0, 0, 0, 0.7)
                    }
                    Flickable {
                        id: viewer
                        visible: !page.rendering && !page.tooLarge
                        anchors { fill: parent; margins: 1 }
                        function centre() {
                            contentX = Math.max(0, (contentWidth - width) / 2)
                            contentY = Math.max(0, (contentHeight - height) / 2)
                        }
                        contentWidth: page.actualSize ? picture.implicitWidth : width
                        contentHeight: page.actualSize ? picture.implicitHeight : height
                        boundsBehavior: Flickable.StopAtBounds
                        ScrollBar.vertical: ScrollBar {}
                        ScrollBar.horizontal: ScrollBar {}
                        Image {
                            id: picture
                            width: viewer.contentWidth
                            height: viewer.contentHeight
                            // Cleared while rendering, so a re-render with the same name reloads.
                            source: page.image && !page.tooLarge && !page.rendering ? app.fileUrl(page.image) : ""
                            fillMode: Image.PreserveAspectFit
                            // A full U7 world is ~25000 px square: decode it scaled unless asked.
                            sourceSize: page.actualSize
                                ? (page.actualScale < 1
                                   ? Qt.size(Math.floor(page.imageInfo.width * page.actualScale),
                                             Math.floor(page.imageInfo.height * page.actualScale))
                                   : undefined)
                                : Qt.size(4096, 4096)
                            // Actual size opens on the middle: maps are often empty at the corners.
                            onStatusChanged: if (status === Image.Ready && page.actualSize) viewer.centre()
                            asynchronous: true
                            cache: false
                            smooth: !page.actualSize
                        }
                    }
                    RowLayout {
                        id: viewerButtons
                        visible: !page.rendering && page.image.length > 0 && !page.tooLarge
                        anchors { right: parent.right; top: parent.top; margins: 14 }
                        spacing: 6
                        z: 2
                        Button {
                            text: page.actualSize ? "Fit" : "Actual size"
                            onClicked: {
                                page.actualSize = !page.actualSize
                                if (page.actualSize) Qt.callLater(viewer.centre)
                            }
                        }
                        Button { text: "Open"; onClicked: app.openFile(page.image) }
                        Button { text: "Show in folder"; onClicked: app.openPath(page.image) }
                    }
                    Label {
                        id: caption
                        visible: !page.rendering && text.length > 0
                        z: 2
                        padding: 4
                        leftPadding: 8; rightPadding: 8
                        background: Rectangle { radius: Theme.radius; color: Qt.rgba(0, 0, 0, 0.7) }
                        anchors { left: parent.left; bottom: parent.bottom; margins: 10 }
                        text: picture.status === Image.Ready
                              ? (page.imageInfo.known ? page.imageInfo.width + " × " + page.imageInfo.height
                                 : picture.implicitWidth + " × " + picture.implicitHeight)
                                + (page.actualSize && page.actualScale < 1
                                   ? "  (shown at " + Math.round(page.actualScale * 100) + "%, the largest this display allows)" : "")
                                + "  ·  " + page.image
                              : picture.status === Image.Loading ? "Loading image…"
                              : picture.status === Image.Error ? "The desktop couldn't show this image; Open shows it in your image viewer."
                              : ""
                        color: Theme.textTertiary
                        font.pixelSize: 11
                        elide: Text.ElideMiddle
                        width: parent.width - 20
                    }
                }

                OutputCard {
                    Layout.fillWidth: true
                    Layout.leftMargin: 28; Layout.rightMargin: 28; Layout.bottomMargin: 24
                    ws: page.ws
                    folder: page.lastFolder
                }
            }
        }
    }
}
