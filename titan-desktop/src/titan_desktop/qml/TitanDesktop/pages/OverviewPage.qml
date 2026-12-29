import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import TitanDesktop

// What titan knows about this game, and what you can do with it.
ScrollView {
    id: page
    property var ws
    property color accent: Theme.titan
    readonly property var status: ws ? ws.status : ({})
    readonly property var game: ws ? ws.game : ({})

    contentWidth: availableWidth
    clip: true

    ColumnLayout {
        width: page.availableWidth
        spacing: 20

        // ── Hero ────────────────────────────────────────────────────────────
        Rectangle {
            Layout.fillWidth: true
            Layout.margins: 24
            Layout.bottomMargin: 0
            Layout.preferredHeight: 168
            radius: Theme.radiusLarge
            clip: true
            gradient: Gradient {
                orientation: Gradient.Horizontal
                GradientStop { position: 0; color: Qt.tint(Theme.card, Theme.alpha(page.accent, 0.38)) }
                GradientStop { position: 1; color: Theme.card }
            }
            border.color: Theme.alpha(page.accent, 0.3)
            Label {
                anchors { right: parent.right; verticalCenter: parent.verticalCenter; rightMargin: 36 }
                text: page.game.glyph || ""
                font.family: Theme.glyphFont
                font.pixelSize: 132
                color: page.accent
                opacity: 0.22
            }
            ColumnLayout {
                anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; margins: 28 }
                spacing: 4
                Label {
                    text: (page.game.year || "") + ""
                    color: Theme.alpha("#ffffff", 0.6)
                    font.letterSpacing: 2
                    font.pixelSize: 12
                }
                Label {
                    text: page.game.title + "  ·  " + (page.ws ? page.ws.heading : page.game.subtitle)
                    font.family: Theme.displayFont
                    font.pixelSize: 28
                    font.weight: Font.DemiBold
                    color: Theme.text
                }
                Label {
                    Layout.fillWidth: true
                    Layout.rightMargin: 180
                    text: page.game.blurb || ""
                    wrapMode: Text.Wrap
                    color: Theme.textSecondary
                }
            }
        }

        // ── Install, when titan doesn't know it yet (a known install is the InstallBar) ──
        InfoBar {
            Layout.fillWidth: true
            Layout.leftMargin: 24; Layout.rightMargin: 24
            readonly property string gone: page.status.gone || ""
            visible: page.status.needsInstall && (!page.status.configured || gone.length > 0)
            severity: app.error || gone ? "critical" : "caution"
            title: app.error ? "titan can't tell where " + page.game.title + " is installed"
                 : gone ? page.game.title + " isn't where titan's config says: " + gone
                 : page.game.title + " isn't set up yet"
            message: app.error ? app.error
                   : gone ? page.status.base + "\nSet it up again with the folder titan finds now, or choose one."
                   : (page.status.guess ? "titan found it in a usual folder: confirm that it's the right one. "
                                        : "Choose its folder; titan checks and saves it. ")
                   + "Commands still work when you pass file paths."
            Button { visible: app.error.length === 0; text: "Set up…"; highlighted: true; onClicked: app.openSetup(page.game.id) }
            Button { text: "Reload"; onClicked: app.reloadConfigNow() }
        }
        InfoBar {
            Layout.fillWidth: true
            Layout.leftMargin: 24; Layout.rightMargin: 24
            visible: !page.status.needsInstall
            severity: "info"
            title: "No install needed"
            message: page.ws && page.ws.game.free[page.ws.game.part] ? page.ws.game.free[page.ws.game.part] + "."
                   : "These titan commands work on files you choose."
        }

        // ── What you can do ─────────────────────────────────────────────────
        Label {
            Layout.leftMargin: 24
            text: "Work areas"
            font.pixelSize: 15
            font.weight: Font.DemiBold
            color: Theme.text
        }
        BusyIndicator { Layout.leftMargin: 24; visible: page.ws && page.ws.loading; running: visible }
        Label {
            Layout.leftMargin: 24
            visible: page.ws && page.ws.error.length > 0
            text: page.ws ? page.ws.error : ""
            color: Theme.critical
            wrapMode: Text.Wrap
            Layout.fillWidth: true
        }

        Flow {
            Layout.fillWidth: true
            Layout.leftMargin: 24; Layout.rightMargin: 24; Layout.bottomMargin: 24
            spacing: 12
            Repeater {
                model: page.ws ? page.ws.pages : null
                Rectangle {
                    visible: model.id !== "overview" && (app.advanced || model.id !== "all")
                    width: visible ? 220 : 0
                    height: visible ? 92 : 0
                    radius: Theme.radiusCard
                    color: tileHover.hovered ? Theme.cardHover : Theme.card
                    border.color: tileHover.hovered ? Theme.alpha(page.accent, 0.5) : Theme.strokeSubtle
                    Behavior on color { ColorAnimation { duration: 120 } }
                    ColumnLayout {
                        anchors { fill: parent; margins: 14 }
                        spacing: 2
                        Label { text: Theme.pageIcons[model.id] || "•"; color: page.accent; font.pixelSize: 18 }
                        Item { Layout.fillHeight: true }
                        Label { text: model.label; color: Theme.text; font.weight: Font.DemiBold }
                        Label {
                            text: model.count < 0 ? Theme.screenHints[model.id] || ""
                                : model.count + (model.count === 1 ? " command" : " commands")
                                  + (model.term ? " · " + model.term : "")
                            color: Theme.textTertiary
                            font.pixelSize: 12
                        }
                    }
                    HoverHandler { id: tileHover; cursorShape: Qt.PointingHandCursor }
                    TapHandler { onTapped: page.ws.selectPage(model.id) }
                }
            }
        }
    }
}
