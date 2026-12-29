import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import TitanDesktop

// The player below a page's sounds: what plays (or the current one) with all of its text, play
// and stop, where it is, and how loud. `source` is the backend's SoundScreen.
ColumnLayout {
    id: root
    property var source
    property string noun: "sound"
    property color accent: Theme.titan
    property string about: ""  // said of every sound of the set
    readonly property var player: source ? source.player : null
    readonly property var sound: source ? source.shown : ({})
    readonly property bool here: !!source && source.playing >= 0  // what the player has is of this set
    readonly property string mode: here && player ? player.state : "stopped"
    readonly property bool going: mode === "playing" || mode === "paused"
    readonly property string numbered: noun.charAt(0).toUpperCase() + noun.slice(1) + " " + sound.number
    // As titan-desktop's lists write a length.
    function clock(seconds) {
        const whole = Math.floor(seconds)
        const two = n => String(n).padStart(2, "0")
        const minutes = Math.floor(whole / 60)
        return (minutes >= 60 ? Math.floor(minutes / 60) + ":" + two(minutes % 60) : minutes) + ":" + two(whole % 60)
    }

    spacing: 8

    RowLayout {
        Layout.fillWidth: true
        spacing: 12
        ColumnLayout {
            Layout.fillWidth: true
            Layout.alignment: Qt.AlignTop
            spacing: 4
            Label {
                objectName: "soundTitle"
                Layout.fillWidth: true
                text: root.sound.number === undefined ? "" : root.sound.name || root.numbered
                textFormat: Text.PlainText
                wrapMode: Text.Wrap  // speech says all of it
                maximumLineCount: 5
                elide: Text.ElideRight
                font.pixelSize: 15
                font.weight: Font.DemiBold
                color: Theme.text
            }
            Label {
                objectName: "soundFacts"
                Layout.fillWidth: true
                visible: text.length > 0
                text: [root.sound.name ? root.numbered : "", root.sound.note || "", root.about].filter(fact => fact).join("  ·  ")
                wrapMode: Text.Wrap
                color: Theme.textSecondary
                font.pixelSize: 12
            }
            Label {
                objectName: "soundError"
                Layout.fillWidth: true
                visible: text.length > 0
                text: root.mode === "failed" ? root.player.error : ""
                wrapMode: Text.Wrap
                color: Theme.critical
                font.pixelSize: 12
            }
        }
        Button {
            objectName: "openOutside"
            Layout.alignment: Qt.AlignTop
            flat: root.mode !== "failed"
            enabled: root.sound.number !== undefined
            text: "Open in your player"
            onClicked: root.source.openOutside(root.sound.number)
            ToolTip.visible: hovered
            ToolTip.delay: 600
            ToolTip.text: "Open this " + root.noun + " with the program your system has for such files"
        }
    }
    RowLayout {
        Layout.fillWidth: true
        spacing: 10
        Button {
            objectName: "playSound"
            Layout.preferredWidth: 84
            enabled: root.sound.number !== undefined && root.mode !== "loading"
            text: root.mode === "playing" ? "Pause" : root.mode === "loading" ? "…" : "Play"
            onClicked: root.source.toggle(root.sound.number)
        }
        Button {
            objectName: "stopSound"
            enabled: root.going || root.mode === "loading"
            text: "Stop"
            onClicked: root.player.stop()
        }
        Slider {
            id: place
            objectName: "soundPlace"
            Layout.fillWidth: true
            Layout.minimumWidth: 60
            enabled: root.going && root.sound.seconds > 0
            from: 0
            to: Math.max(0.1, root.sound.seconds || 0)
            onMoved: root.player.seek(value)
            // Moving it by hand sets value itself, which would end a plain binding.
            Binding {
                target: place
                property: "value"
                value: root.going ? root.player.position : 0
                when: !place.pressed
                restoreMode: Binding.RestoreNone
            }
        }
        Label {
            objectName: "soundTime"
            text: (root.going ? root.clock(place.value) + " / " : "") + (root.sound.length || "")
            font.family: Theme.monoFont
            font.pixelSize: 11
            color: Theme.textSecondary
        }
        Label { text: "Volume"; color: Theme.textTertiary; font.pixelSize: 11; Layout.leftMargin: 6 }
        Slider {
            objectName: "soundVolume"
            Layout.preferredWidth: 90
            from: 0; to: 100
            value: root.player ? root.player.volume : 0
            onMoved: root.player.setVolume(Math.round(value))
        }
    }
}
