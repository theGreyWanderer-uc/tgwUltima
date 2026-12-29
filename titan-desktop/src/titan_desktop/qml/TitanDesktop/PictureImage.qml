import QtQuick
import QtQuick.Window

// One picture inside a box, every pixel as large as fits in whole steps (up to `maxZoom`), so
// pixel art stays sharp; a picture larger than the box is scaled down smoothly.
Item {
    id: root
    property alias source: image.source
    property alias asynchronous: image.asynchronous
    property int maxZoom: 3
    readonly property bool empty: image.implicitWidth * image.implicitHeight <= 1

    // Whole steps of the screen's own pixels, which a scaled display has more of.
    readonly property real dpr: Screen.devicePixelRatio
    readonly property real fit: empty ? 1 : Math.min(width / image.implicitWidth, height / image.implicitHeight)
    readonly property real zoom: fit * dpr < 1 ? fit : Math.min(maxZoom, Math.floor(fit * dpr) / dpr)

    Image {
        id: image
        anchors.centerIn: parent
        width: implicitWidth * root.zoom
        height: implicitHeight * root.zoom
        smooth: root.zoom < 1
        mipmap: root.zoom < 1
        asynchronous: true
        retainWhileLoading: true  // another palette: no flicker
    }
}
