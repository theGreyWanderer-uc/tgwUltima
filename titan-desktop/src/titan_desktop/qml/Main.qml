import QtQuick
import QtQuick.Controls
import TitanDesktop

ApplicationWindow {
    id: win
    width: 1320
    height: 840
    minimumWidth: 980
    minimumHeight: 640
    visible: false  // app.py shows it: maximized, or as it was last closed
    color: Theme.bgDeep
    title: app.workspace ? app.workspace.game.title + " · " + app.workspace.heading + " — TITAN"
         : app.picking ? app.pickingGame.title + " — TITAN" : "TITAN"

    // The open game's accent drives every FluentWinUI3 control (buttons, focus, selection).
    property color accent: app.workspace ? app.workspace.game.accent
                         : app.picking ? (app.pickingGame.accent || Theme.titan) : Theme.titan
    Behavior on accent { ColorAnimation { duration: 300 } }
    // By group: palette.accent would set the disabled colour too, and a disabled Export would
    // look like an enabled one.
    palette.active.accent: accent
    palette.inactive.accent: accent
    palette.disabled.accent: Theme.disabledAccent
    font.family: Theme.uiFont

    property string lastMessage: ""
    Connections {
        target: app
        function onMessage(text) { win.lastMessage = text; messageTimer.restart() }
    }
    Timer { id: messageTimer; interval: 6000; onTriggered: win.lastMessage = "" }

    GamePicker {
        id: picker
        anchors.fill: parent
        enabled: !app.workspace && !app.picking
        opacity: enabled ? 1 : 0
        visible: opacity > 0
        scale: enabled ? 1 : 1.04
        Behavior on opacity { NumberAnimation { duration: 260; easing.type: Easing.OutCubic } }
        Behavior on scale { NumberAnimation { duration: 260; easing.type: Easing.OutCubic } }
        onOpenGame: (gameId) => app.openGame(gameId)
        onEnabledChanged: if (enabled) forceActiveFocus()
    }

    // A game's flavors, when it has more than one (titan._meta.list_flavors).
    Loader {
        id: flavorLoader
        anchors.fill: parent
        active: app.picking
        opacity: active ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: 220; easing.type: Easing.OutCubic } }
        sourceComponent: FlavorPicker { focus: true }
        onLoaded: item.forceActiveFocus()
    }

    Loader {
        id: workspaceLoader
        anchors.fill: parent
        active: app.workspace !== null
        opacity: active ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: 260; easing.type: Easing.OutCubic } }
        sourceComponent: Workspace {
            ws: app.workspace
            statusMessage: win.lastMessage
        }
    }

    // Toast for messages while a picker is showing (e.g. after launching titan setup, or when
    // titan's config no longer has the game that was open). A workspace has its status bar.
    Rectangle {
        objectName: "toast"
        visible: !app.workspace && win.lastMessage.length > 0
        anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom; bottomMargin: 96 }
        width: toastText.implicitWidth + 32
        height: 36
        radius: 18
        color: Theme.card
        border.color: Theme.stroke
        Label { id: toastText; anchors.centerIn: parent; text: win.lastMessage; color: Theme.text }
    }

    SetupDialog {}

    // Back from installing or moving a game: have titan look again.
    onActiveChanged: if (active) app.windowActivated()

    Component.onCompleted: picker.forceActiveFocus()
}
