import QtQuick
import QtQuick.Controls

// The box over a list that filters it. Esc or × clears it.
TextField {
    id: root
    property string clearTip: "Show everything (Esc)"

    placeholderText: "Filter by name or number"
    rightPadding: clearButton.visible ? clearButton.width + 6 : leftPadding
    // Esc closes the game (Workspace), so with a filter to clear this box takes it first.
    Keys.onShortcutOverride: (event) => event.accepted = event.key === Qt.Key_Escape && text.length > 0
    Keys.onEscapePressed: (event) => { event.accepted = text.length > 0; clear() }
    ToolButton {
        id: clearButton
        objectName: "clearFilter"
        visible: root.text.length > 0
        anchors { right: parent.right; rightMargin: 3; verticalCenter: parent.verticalCenter }
        width: 26; height: 26
        text: "×"
        font.pixelSize: 16
        focusPolicy: Qt.NoFocus
        onClicked: root.clear()
        ToolTip.visible: hovered
        ToolTip.text: root.clearTip
    }
}
