# titan-desktop

Desktop UI for [TITAN](https://github.com/theGreyWanderer-uc/tgwUltima) (`titan-ultima`),
built with PySide6 + Qt Quick/QML and the FluentWinUI3 style. Windows and Linux.

## What it does today

1. **Game picker.** A chronological carousel of every game titan supports, with a
   timeline scrubber. Each card shows what *titan* knows about that game's install.
2. **Workspace.** One layout for every game: a title bar with command search (Ctrl+K), a
   nav rail of work areas, a content layer, and a status bar. The work areas and their
   commands come from titan's own CLI tree, so the release build and a dev build each show
   exactly what they support. Maps, Sprites, Tiles & textures, Gumps
   (windows, buttons, pointers, menus), Story pictures (what the introduction and the ending
   are put together from), Fonts, Palettes, 3D models, Animations, Sounds & speech, Music,
   Places & zones, World objects, Containers, Eggs & triggers, NPCs, Schedules, Monsters, Saves, Flags, Conversations, Books & signs, Names & game text, Scripts, Object
   types and Archives have a screen of their own, the same in every game: pick from titan's
   list, look at it or listen to it, export it. In a font you can write something, and export
   that as a picture. What is on a map, and the people of a game with their belongings and
   their day, can be looked at as a new game starts or as they are in a save. The filter
   over books, conversations and scripts looks in the texts themselves. 3D models can be
   turned and zoomed. Animations play at the game's own speed where titan knows it, and
   Export writes them from the side you see. The films of Ultima IX and Ultima Online play with
   their sound once you turn it on, and are exported as videos. On Windows, WAV, MP3 and MIDI play as they
   are; Ogg files, and any sound on another system, need `ffplay` or `mpv` on the PATH. MIDI
   plays only on Windows. What can't play opens in your own player.
3. **Runner.** Any titan command can be run from its page. Output streams to a console.
   Commands run in `~/Documents/titan-desktop/<game>`.

## The rule: titan knows, the desktop asks

The desktop never detects installs and never stores game paths. It reads `titan.toml` with
titan's own search order and path expansion. When titan doesn't know an install, the desktop
offers to run titan's own `titan setup` in a terminal, then picks up the new config by itself.

## Install

> Not on PyPI yet. Until the first release, run it from source as described below.

```bash
pip install titan-desktop
titan-desktop
```

Needs Python 3.10 or newer. On Linux, Qt also needs the `libxcb-cursor0` package
(`sudo apt install libxcb-cursor0` on Debian and Ubuntu).

You need your own copies of the games. The desktop comes with no game files.

## Run from source

Use the `titanDev` conda env, which holds titan's editable dev build
(`../titan-ultima`). The desktop needs titan's front-end contract
(`titan._meta.CONTRACT`), which dev titan has before any release. An older titan shows as
"too old".

```bash
conda activate titanDev
pip install --no-deps -e .         # first time only; --no-deps never touches titan
titan-desktop                      # or: python -m titan_desktop
```

Useful flags: `--config path/to/titan.toml`, `--game u7bg`, `--page palettes`,
`--command shape-export`, `--screenshot out.png` (render headlessly and exit).

`scripts/dev-install.ps1` / `scripts/dev-install.sh` install into titanDev (pass other env
names to install there too).

## Where files go

| what                  | Windows                                  | Linux                          |
|-----------------------|------------------------------------------|--------------------------------|
| decoded-asset cache   | `%LOCALAPPDATA%\titan-desktop\cache`     | `~/.cache/titan-desktop`       |
| desktop preferences   | `%LOCALAPPDATA%\titan-desktop\state`     | `~/.local/state/titan-desktop` |
| command output        | `~/Documents/titan-desktop/<game>`       | same                           |
| titan's config        | titan's own: `./titan.toml`, `%APPDATA%\titan\config.toml`, `~/.config/titan/config.toml` | |

Set `TITAN_DESKTOP_HOME` to move the cache and state roots.

## Layout

```
src/titan_desktop/
  app.py           entry point, style, QML engine
  catalog.py       the game cards: names, accents, blurbs; titan facts joined in
  paths.py         cache / state / output folders
  platform.py      Windows title bar, opening a file or a terminal
  adapter/         the only code that imports titan (Qt-free)
    titan_bridge.py  titan version, config, per-game status
    titan_meta.py    titan's game list (titan._meta): groups, platforms, config sections
    commands.py      reads titan's Typer CLI tree: subject, action, options
    screens.py       titan's lists for pages with a screen: maps, sprites, tiles, gumps, story pictures, fonts, palettes, 3D models, animations, sounds, music, what is on the maps, people, kinds of things, places, texts, archives
    pictures.py      an opened set of sprites, tiles, gumps or story pictures, or a font, drawn when a page asks
    figures.py       an opened set of 3D models or animations: its thumbnails, and the one looked at
    sounds.py        an opened set of sounds or music, and the files they are played from
    placed.py        the opened objects, containers or eggs of a map, a game's people, kinds of things or places, or a save, in words for the page
    flags.py         a game's story flags by town and person, what people say with them off and on, how far the story can be brought, and the copy of a save to write
    texts.py         an opened set of books, names, conversations or scripts, and the search in it
    player.py        plays a file with what the system brings
    flavors.py       the installs and mods a game can be opened with
    session.py       per-game session: open archives, warm caches
    cache.py         memory LRU + disk cache, per titan build
  backend/         QObjects/models bound by QML
    flags.py         the Flags page: its towns, its switches, and writing a copy of the save
    stage.py         the large picture of a 3D model or an animation, and its clock
    soundtrack.py    a film's sound, kept together with its pictures
  qml/             Main.qml + TitanDesktop module (Theme, picker, workspace, pages)
tests/
```

## License

MIT, see [LICENSE](LICENSE). `titan-ultima` and PySide6 are installed separately and have their
own licenses.
