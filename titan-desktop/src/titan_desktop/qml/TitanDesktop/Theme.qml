pragma Singleton
import QtQuick

// Design tokens. Controls come from the FluentWinUI3 style; these cover the surfaces,
// text and status colours around them (values follow WinUI 3 dark-theme resources).
QtObject {
    // Layers, darkest first
    readonly property color bgDeep: "#0D0D10"
    readonly property color bg: "#151519"          // window / nav pane (Mica-like base)
    readonly property color layer: "#1C1C21"       // content layer (LayerFillColorDefault)
    readonly property color card: "#232329"        // cards on the layer
    readonly property color cardHover: "#2A2A31"
    readonly property color stroke: "#2F2F37"
    readonly property color strokeSubtle: "#24242B"
    readonly property color pictureBg: "#3E3E48"    // behind pictures: both black and white show on it

    readonly property color mark: "#6E5413"         // behind words that were looked for

    readonly property color text: "#F3F3F6"
    readonly property color textSecondary: "#A9A9B4"
    readonly property color textTertiary: "#73737E"

    readonly property color titan: "#D4A64A"       // TITAN brand accent (picker, no game open)
    readonly property color disabledAccent: "#33333A"  // where a disabled control would show the accent
    readonly property color success: "#6CCB5F"
    readonly property color caution: "#FCE100"
    readonly property color critical: "#FF99A4"
    readonly property color unsupported: "#F0484E"   // picker: games titan has no support for
    readonly property color cautionBg: "#3A3320"
    readonly property color criticalBg: "#442726"
    readonly property color infoBg: "#1F2A3A"

    readonly property int radius: 6
    readonly property int radiusCard: 10
    readonly property int radiusLarge: 14

    readonly property bool windows: Qt.platform.os === "windows"
    readonly property string uiFont: windows ? "Segoe UI Variable Text" : "Inter"
    readonly property string displayFont: windows ? "Segoe UI Variable Display" : "Inter"
    readonly property string glyphFont: windows ? "Georgia" : "DejaVu Serif"
    readonly property string monoFont: windows ? "Cascadia Mono" : "DejaVu Sans Mono"

    function alpha(c, a) { return Qt.rgba(c.r, c.g, c.b, a) }

    // Page icons, by titan's subject id: plain Unicode, so no icon font is needed anywhere.
    readonly property var pageIcons: ({
        overview: "◈", all: "∗", maps: "⌖",
        sprites: "◆", tiles: "▦", gumps: "▣", scenes: "❖", fonts: "A", palettes: "◐",
        models: "⬢", animations: "▷", music: "♫", sounds: "♪",
        places: "⌂", objects: "◇", containers: "▢", eggs: "◎",
        npcs: "♙", schedules: "◷", monsters: "♞", saves: "⧉", flags: "⚑",
        conversations: "❝", books: "❡", text: "¶", scripts: "§",
        types: "≡", archives: "▤", setup: "⚙"
    })
    // What the pages with a screen of their own are for (the overview's tiles).
    readonly property var screenHints: ({
        maps: "Pick a map and render it", palettes: "See every colour, and export them",
        archives: "See what the game's files hold, and export it",
        sprites: "See the game's pictures, and export them",
        tiles: "See the ground, walls and textures, and export them",
        gumps: "See the windows, buttons and menus, and export them",
        scenes: "See the pictures the story is told with, and export them",
        fonts: "Write something in the game's fonts, and export it",
        models: "See the game's 3D models from every side, and export them",
        animations: "See how people, creatures and things move, and export it",
        sounds: "Hear the game's sounds and speech, and export them",
        music: "Hear the game's music, and export it",
        places: "Find the towns, buildings and zones of the world",
        objects: "See what is on each map, and where",
        containers: "See what is in every chest, bag and body",
        eggs: "See what makes things happen on each map",
        npcs: "See who is in the game, and what they carry",
        schedules: "See what people do all day, and where",
        monsters: "See how strong each monster is, and what it leaves",
        saves: "See how far each save is, and who is in the party",
        flags: "See what the game remembers, and what changes it",
        conversations: "Read all that people say, and what they need to hear",
        books: "Read the game's books, scrolls and signs",
        text: "Find the names of things and the game's messages",
        scripts: "Read the game's own code",
        types: "See what is special about each kind of thing"
    })
}
