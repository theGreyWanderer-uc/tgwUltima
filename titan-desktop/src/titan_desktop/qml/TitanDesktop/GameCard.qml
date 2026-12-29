import QtQuick
import QtQuick.Controls
import QtQuick.Shapes
import QtQuick.Effects
import TitanDesktop

// One tall "codex" card in the picker grid, laid out at its design size (the picker scales it to fit).
// Every text here uses Text.QtRendering: the app default is native glyphs, which blur when scaled.
Item {
    id: card
    property bool isCurrent: false
    property string glyph
    property string title
    property string subtitle
    property int year
    property color accent: Theme.titan
    property bool configured: false
    property bool found: false  // not in titan's config, but titan finds it: it opens as it is
    property bool guess: false  // titan sees it in a usual folder, and wants that confirmed
    property bool gone: false   // configured, but the game isn't where titan's config says
    property bool needsInstall: true
    property bool supported: true
    signal activated()

    readonly property bool hovered: mouse.containsMouse

    scale: hovered ? 1.07 : 1.0
    opacity: isCurrent || hovered ? 1.0 : 0.72
    Behavior on scale { NumberAnimation { duration: 220; easing.type: Easing.OutCubic } }
    Behavior on opacity { NumberAnimation { duration: 320; easing.type: Easing.OutCubic } }

    Rectangle {
        id: face
        anchors.fill: parent
        radius: Theme.radiusLarge
        clip: true
        // Accent glow under the focused card only. The software backend (VMs, RDP, offscreen)
        // can't run MultiEffect's shader and would drop the card entirely, so skip it there.
        layer.enabled: card.isCurrent && GraphicsInfo.api !== GraphicsInfo.Software
        layer.effect: MultiEffect {
            shadowEnabled: true
            shadowColor: card.accent
            shadowOpacity: 0.6
            shadowBlur: 1.0
            shadowVerticalOffset: 14
            autoPaddingEnabled: true
        }
        gradient: Gradient {
            GradientStop { position: 0.0; color: Qt.tint(Theme.card, Theme.alpha(card.accent, 0.42)) }
            GradientStop { position: 0.55; color: Qt.tint(Theme.layer, Theme.alpha(card.accent, 0.10)) }
            GradientStop { position: 1.0; color: Theme.bgDeep }
        }
        border.width: 1
        border.color: card.isCurrent ? Theme.alpha(card.accent, 0.85) : Theme.alpha("#ffffff", 0.07)

        // Astrolabe rings behind the glyph; the dashed ring turns on the focused card.
        Item {
            id: rings
            width: 260; height: 260
            anchors.horizontalCenter: parent.horizontalCenter
            y: 14
            Repeater {
                model: [{ r: 118, a: 0.10 }, { r: 92, a: 0.16 }, { r: 64, a: 0.10 }]
                Shape {
                    anchors.fill: parent
                    preferredRendererType: Shape.CurveRenderer
                    ShapePath {
                        strokeColor: Theme.alpha(card.accent, modelData.a + 0.08)
                        strokeWidth: 1
                        fillColor: "transparent"
                        PathAngleArc {
                            centerX: 130; centerY: 130
                            radiusX: modelData.r; radiusY: modelData.r
                            startAngle: 0; sweepAngle: 360
                        }
                    }
                }
            }
            Shape {
                anchors.fill: parent
                preferredRendererType: Shape.CurveRenderer
                ShapePath {
                    strokeColor: Theme.alpha(card.accent, 0.55)
                    strokeWidth: 1.2
                    strokeStyle: ShapePath.DashLine
                    dashPattern: [1, 7]
                    fillColor: "transparent"
                    PathAngleArc { centerX: 130; centerY: 130; radiusX: 105; radiusY: 105; startAngle: 0; sweepAngle: 360 }
                }
                RotationAnimator on rotation {
                    from: 0; to: 360; duration: 60000
                    loops: Animation.Infinite
                    running: card.isCurrent || card.hovered
                }
            }
        }

        Label {
            renderType: Text.QtRendering
            text: card.glyph
            anchors.horizontalCenter: rings.horizontalCenter
            anchors.verticalCenter: rings.verticalCenter
            font.family: Theme.glyphFont
            font.pixelSize: card.glyph.length > 3 ? 62 : 78
            font.letterSpacing: 3
            color: "#FFFFFF"
            opacity: 0.94
        }

        Label {
            renderType: Text.QtRendering
            anchors { left: parent.left; top: parent.top; margins: 16 }
            text: card.year
            font.pixelSize: 17
            font.letterSpacing: 2
            color: Theme.alpha("#ffffff", 0.55)
        }

        Column {
            anchors { left: parent.left; right: parent.right; bottom: status.top; margins: 18; bottomMargin: 14 }
            spacing: 2
            Rectangle { width: 28; height: 2; radius: 1; color: card.accent }
            Item { width: 1; height: 8 }
            Label {
                renderType: Text.QtRendering
                width: parent.width
                text: card.title
                font.family: Theme.displayFont
                font.pixelSize: 27
                font.weight: Font.DemiBold
                color: Theme.text
                elide: Text.ElideRight
            }
            Label {
                renderType: Text.QtRendering
                width: parent.width
                text: card.subtitle
                font.pixelSize: 19
                color: Theme.textSecondary
                elide: Text.ElideRight
            }
        }

        Chip {
            id: status
            anchors { left: parent.left; bottom: parent.bottom; margins: 16 }
            dot: true
            fontSize: 17
            renderType: Text.QtRendering
            tone: !card.supported ? Theme.unsupported
                : !card.needsInstall ? Theme.textSecondary
                : card.gone ? Theme.critical
                : card.configured || card.found ? Theme.success : Theme.caution
            text: !card.supported ? "NOT SUPPORTED"
                : !card.needsInstall ? "NO INSTALL NEEDED"
                : card.gone ? "MISSING"
                : card.configured ? "CONFIGURED"
                : card.found ? "FOUND"
                : card.guess ? "CONFIRM FOLDER" : "NOT CONFIGURED"
        }
    }

    MouseArea {
        id: mouse
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onClicked: card.activated()
    }
}
