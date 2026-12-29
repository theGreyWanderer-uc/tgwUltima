import QtQuick
import QtQuick.Controls
import TitanDesktop

// Somebody's portrait in a small square, or the first letter of their name where the game has none.
Rectangle {
    id: root
    property string name
    property string address: ""  // the portrait's; "" = there is none
    property color accent: Theme.titan
    property int size: 42

    implicitWidth: size; implicitHeight: size
    radius: Theme.radius
    color: picture.shown ? Theme.pictureBg : Theme.alpha(accent, 0.16)
    clip: true
    Label {
        anchors.centerIn: parent
        visible: !picture.shown
        text: root.name.charAt(0).toUpperCase()
        font.family: Theme.glyphFont
        font.pixelSize: Math.round(root.size * 0.45)
        color: root.accent
    }
    PictureImage {
        id: picture
        readonly property bool shown: root.address.length > 0 && !empty
        anchors { fill: parent; margins: 1 }
        source: root.address
    }
}
