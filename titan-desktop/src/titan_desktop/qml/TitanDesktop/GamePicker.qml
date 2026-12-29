import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Shapes
import TitanDesktop

// First screen: pick the game to work with. Every game on one screen, in chronological order.
Item {
    id: root
    signal openGame(string gameId)

    readonly property int cardWidth: 248
    readonly property int cardHeight: 356
    readonly property real maxBannerText: Math.max(60, height * 0.2)  // the cards keep the room
    property int currentIndex: -1
    readonly property var current: currentIndex >= 0 && currentIndex < app.games.count ? app.games.get(currentIndex) : ({})
    // Assigned (not bound) so the Behavior animates every change, including the
    // jump to the last-used game during startup.
    property color glow: Theme.titan
    Behavior on glow { ColorAnimation { duration: 500; easing.type: Easing.OutCubic } }
    onCurrentChanged: glow = current.accent || Theme.titan

    // A game titan can't work on yet is set up first; everything else opens.
    readonly property bool needsSetup: !!current.id && current.supported && current.needsInstall
        && app.error.length === 0 && (current.gone || !(current.configured || current.found))
    function openCurrent() {
        if (!current.id || !current.supported) return
        if (needsSetup) app.openSetup(current.id)
        else root.openGame(current.id)
    }
    function step(d) { currentIndex = Math.max(0, Math.min(app.games.count - 1, currentIndex + d)) }
    Component.onCompleted: currentIndex = app.lastGameIndex

    Keys.onLeftPressed: step(-1)
    Keys.onRightPressed: step(1)
    Keys.onUpPressed: step(-gridArea.columns)
    Keys.onDownPressed: step(gridArea.columns)
    Keys.onReturnPressed: openCurrent()
    Keys.onEnterPressed: openCurrent()
    focus: true
    Shortcut { sequences: ["F5"]; enabled: root.enabled; onActivated: app.reloadConfigNow() }

    // ── Backdrop: deep base + ambient glow tinted by the focused game ─────────
    Rectangle { anchors.fill: parent; color: Theme.bgDeep }
    Shape {
        anchors.fill: parent
        ShapePath {
            strokeWidth: -1
            fillGradient: RadialGradient {
                centerX: root.width / 2; centerY: root.height * 0.46
                focalX: centerX; focalY: centerY
                centerRadius: Math.max(root.width, root.height) * 0.62
                GradientStop { position: 0.0; color: Theme.alpha(root.glow, 0.30) }
                GradientStop { position: 0.45; color: Theme.alpha(root.glow, 0.08) }
                GradientStop { position: 1.0; color: "transparent" }
            }
            startX: 0; startY: 0
            PathLine { x: root.width; y: 0 }
            PathLine { x: root.width; y: root.height }
            PathLine { x: 0; y: root.height }
            PathLine { x: 0; y: 0 }
        }
    }
    // Giant watermark of the focused glyph
    Label {
        anchors.centerIn: parent
        anchors.verticalCenterOffset: -30
        text: root.current.glyph || ""
        font.family: Theme.glyphFont
        font.pixelSize: Math.min(root.height * 0.75, 560)
        color: root.glow
        opacity: 0.045
    }

    // ── Header ────────────────────────────────────────────────────────────────
    RowLayout {
        id: header
        anchors { left: parent.left; right: parent.right; top: parent.top; margins: 32 }
        spacing: 12
        ColumnLayout {
            spacing: 2
            Label {
                text: "T I T A N"
                font.pixelSize: 13
                font.weight: Font.DemiBold
                font.letterSpacing: 3
                color: Theme.titan
            }
            Label {
                text: "Choose a game to work with"
                font.family: Theme.displayFont
                font.pixelSize: 30
                font.weight: Font.DemiBold
                color: Theme.text
            }
        }
        Item { Layout.fillWidth: true }
        Button {
            text: "Look again"
            flat: true
            onClicked: app.reloadConfigNow()
            ToolTip.visible: hovered
            ToolTip.text: "Look for games again (F5)"
        }
        // Green when titan is the newest release on PyPI, yellow when a newer one exists;
        // the old tones while titan doesn't know (offline, update check off, titan 0.8.0).
        Chip {
            text: app.titanVersion ? "titan " + app.titanVersion + (app.titanIsDevBuild ? " · dev build" : "") : "titan not found"
            tone: !app.titanVersion ? Theme.critical
                : app.titanReleaseState === "current" ? Theme.success
                : app.titanReleaseState === "outdated" ? Theme.caution
                : app.titanIsDevBuild ? Theme.titan : Theme.textSecondary
            dot: true
            ToolTip.visible: hovered
            ToolTip.text: (app.titanReleaseState === "outdated"
                    ? (app.titanIsDevBuild ? "Newer release on PyPI: " + app.titanLatestRelease + "\n"
                       : "titan " + app.titanLatestRelease + " is available: pip install --no-deps -U titan-ultima\n")
                    : app.titanReleaseState === "current" ? "Newest release on PyPI.\n" : "")
                + (app.titanLocation || "titan-ultima is not importable") + "\nconda env: " + app.pythonEnv
        }
        // Only while titan has no config; once setup has written one, the chip goes away.
        Chip {
            id: configChip
            visible: app.titanVersion && !app.configPath && app.error.length === 0
            text: "SETUP"
            tone: Theme.caution
            clickable: true
            onClicked: app.runTitanSetup()
            ToolTip.visible: hovered
            ToolTip.text: "titan doesn't know any installs yet.\n"
                + "Click to run titan setup in a terminal; this window reloads when it saves."
        }
    }

    // titan's report on its own config (titan._config_health): a copy that shadows
    // the main config, entries only an old setup wrote, paths that no longer resolve.
    // titan fixes what it can (renames, backs up; never deletes); the desktop only asks.
    InfoBar {
        id: configBar
        objectName: "configBar"
        readonly property var issues: app.configIssues
        readonly property bool fixable: issues.some(i => i.fixable)
        visible: app.error.length === 0 && issues.length > 0
        anchors { left: parent.left; right: parent.right; top: header.bottom; margins: 32; topMargin: 16 }
        maxMessageHeight: root.maxBannerText
        severity: issues.some(i => i.severity === "warning") ? "caution" : "info"
        title: issues.length === 1 ? issues[0].title : "titan's config needs attention"
        message: issues.map(i => (issues.length > 1 ? "• " + i.title + ": " : "") + i.message
                            + (i.fix ? "\n   Fix: " + i.fix : "")).join("\n")
        Button {
            visible: configBar.fixable
            text: app.fixingConfig ? "Fixing…" : "Fix"
            enabled: !app.fixingConfig
            highlighted: true
            onClicked: app.fixConfig()
            ToolTip.visible: hovered
            ToolTip.text: "titan applies the fixes listed (titan config --fix)"
        }
        Button {
            visible: configBar.issues.some(i => i.setup)
            text: app.issueGame.id ? "Set up " + app.issueGame.title + "…" : "Run titan setup"
            onClicked: app.issueGame.id ? app.openSetup(app.issueGame.id) : app.runTitanSetup()
        }
        Button {
            visible: configBar.issues.length > 0 && configBar.issues[0].file.length > 0
            text: "Open folder"
            onClicked: app.openPath(configBar.issues[0].file)
        }
        Button { text: "Ignore"; flat: true; onClicked: app.ignoreConfigIssues() }
    }

    InfoBar {
        id: errorBar
        objectName: "errorBar"
        visible: app.error.length > 0
        anchors { left: parent.left; right: parent.right; top: header.bottom; margins: 32; topMargin: 16 }
        severity: "critical"
        maxMessageHeight: root.maxBannerText
        title: app.errorFile ? "titan can't read its config" : "titan problem"
        message: app.error
        Button { visible: app.errorFile.length > 0; text: "Open file"; highlighted: true; onClicked: app.openFile(app.errorFile) }
        Button { text: "Retry"; onClicked: app.reloadConfigNow() }
    }

    // ── Card grid: every game on one screen ──────────────────────────────────
    // Cards render at their designed size and are scaled uniformly to fit. The column
    // count is whichever gives the largest cards; gaps scale with the cards so the
    // hover enlargement never touches a neighbour.
    Item {
        id: gridArea
        anchors {
            left: parent.left; right: parent.right; margins: 32
            top: app.error.length > 0 ? errorBar.bottom : configBar.visible ? configBar.bottom : header.bottom
            topMargin: 20
            bottom: details.top; bottomMargin: 20
        }

        readonly property int n: app.games.count
        readonly property real gapRatio: 0.16          // gap as a fraction of a scaled card's width
        function fitFor(c) {
            const r = Math.ceil(n / c)
            const sw = width / (c * root.cardWidth + (c - 1) * gapRatio * root.cardWidth)
            const sh = height / (r * root.cardHeight + (r - 1) * gapRatio * root.cardWidth)
            return Math.min(sw, sh)
        }
        readonly property int columns: {
            let best = 1, bestFit = 0
            for (let c = 1; c <= Math.max(1, n); ++c) {
                const f = fitFor(c)
                if (f > bestFit + 1e-6) { best = c; bestFit = f }
            }
            return best
        }
        readonly property real fit: Math.max(0.1, Math.min(1.0, fitFor(columns)))
        readonly property real gap: gapRatio * root.cardWidth * fit

        Grid {
            id: grid
            anchors.centerIn: parent
            columns: gridArea.columns
            spacing: gridArea.gap

            Repeater {
                model: app.games
                Item {
                    id: cell
                    width: root.cardWidth * gridArea.fit
                    height: root.cardHeight * gridArea.fit
                    z: card.hovered ? 2 : (index === root.currentIndex ? 1 : 0)

                    // Unanimated fit scale here; the card animates only its own hover zoom.
                    Item {
                        width: root.cardWidth
                        height: root.cardHeight
                        x: (cell.width - width) / 2
                        y: (cell.height - height) / 2
                        scale: gridArea.fit

                        GameCard {
                            id: card
                            anchors.fill: parent
                            isCurrent: index === root.currentIndex
                            glyph: model.glyph
                            title: model.title
                            subtitle: model.subtitle
                            year: model.year
                            accent: model.accent
                            configured: model.configured
                            found: model.found
                            guess: model.guess
                            gone: model.gone
                            needsInstall: model.needsInstall
                            supported: model.supported
                            onActivated: isCurrent ? root.openCurrent() : (root.currentIndex = index)
                        }
                    }
                }
            }
        }
    }

    // ── Focused game details + open ───────────────────────────────────────────
    ColumnLayout {
        id: details
        anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom; bottomMargin: 40 }
        width: Math.min(parent.width - 64, 620)
        spacing: 10

        Label {
            Layout.fillWidth: true
            horizontalAlignment: Text.AlignHCenter
            text: root.current.blurb || ""
            wrapMode: Text.Wrap
            maximumLineCount: 2
            elide: Text.ElideRight
            color: Theme.textSecondary
            font.pixelSize: 14
        }
        RowLayout {
            Layout.alignment: Qt.AlignHCenter
            spacing: 8
            Button {
                objectName: "primaryButton"
                text: root.current.supported === false
                    ? (root.current.title || "") + " isn't supported by titan yet"
                    : root.needsSetup ? "Set up " + root.current.title + "…"
                    : "Open " + (root.current.title || "") + (root.current.subtitle ? " — " + root.current.subtitle : "")
                enabled: root.current.supported !== false
                highlighted: true
                palette { active.accent: root.glow; inactive.accent: root.glow }
                onClicked: root.openCurrent()
            }
            Button {
                visible: root.needsSetup
                text: "Open anyway"
                flat: true
                onClicked: root.openGame(root.current.id)
                ToolTip.visible: hovered
                ToolTip.text: "titan's commands also work on files you choose"
            }
            Button {
                visible: !root.needsSetup && !!root.current.supported && !!root.current.needsInstall && app.error.length === 0
                text: "Change folder…"
                flat: true
                onClicked: app.openSetup(root.current.id)
            }
        }
    }

    Label {
        anchors { right: parent.right; bottom: parent.bottom; margins: 12 }
        text: "←  →  ↑  ↓  browse    ·    Enter  open"
        font.pixelSize: 11
        color: Theme.textTertiary
    }
}
