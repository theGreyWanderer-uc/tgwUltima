# titan-ultima

**TITAN** - Tool for Interpreting and Transforming Archival Nodes.

TITAN is a Python CLI and library for working with proprietary data formats
from *Ultima 8: Pagan*, *Ultima Underworld: The Stygian Abyss*,
*Ultima Underworld II: Labyrinth of Worlds*,
*Ultima 7: The Black Gate / Serpent Isle*, *Ultima 6: The False Prophet*,
*The Savage Empire* and *Martian Dreams* (Worlds of Ultima), *Akalabeth* and *Ultima I* to *V*
for DOS, and the *Ultima Online Classic Client*.
It reads, extracts, converts, inspects, and
reconstructs archives, shapes/tiles, palettes, music, speech, maps, world
objects, saves, dialogue, and Exult runtime data. Early *Ultima 9: Ascension*
support (FLX archives, `TYPENAME.FLX`, and `sound/*.flx` decoding) is also
available under `titan u9`.
`titan u1` to `titan u5` draw the maps of the first five Ultimas and export their
tiles, pictures and fonts; `titan u3` also makes Ultima 7 maps of the NES version's
Sosaria and Ambrosia. `titan akalabeth` draws the world and the dungeon that Akalabeth makes from
a lucky number. `titan u5laz` finds and checks installs of *Ultima V: Lazarus*, the Dungeon Siege
remake, and renders its maps.

Run `titan --help`, `titan uw1 --help`, `titan uw2 --help`, `titan u8 --help`, `titan u7 --help`,
`titan u6 --help`, `titan se --help`, `titan md --help`, `titan akalabeth --help`, `titan u1 --help` to `titan u5 --help`, `titan u5laz --help`, `titan u9 --help`, `titan uo --help`, or see the full
[CLI reference](cli_reference.md).

---

## Installation

```bash
pip install titan-ultima
```

Requirements:

- Python 3.10+
- NumPy >= 1.24
- Pillow >= 10.0
- PyAV >= 15.0 (`av`), for the films of Ultima IX and Ultima Online
- Typer >= 0.15
- questionary >= 2.0
- tomli >= 2.0 on Python < 3.11, for `titan.toml` support

Optional:

- `pyvista` plus VTK (`pip install pyvista`) — used by `titan uw2
  model-render`, `uw2 map-3d-render`, U9 preview rendering, and
  `u9 map-render-3d`.
- `trimesh` (`pip install "titan-ultima[glb]"`) — used by `titan uw2
  map-3d-export` and `titan u9 map-export-glb` to write GLB. Standalone OBJ/STL
  model export does not require it.

---

## Quick Start

Run setup once. It detects common Akalabeth, Ultima 1 to 5, Ultima 6, Ultima 7, Ultima 8, Ultima 9, Savage Empire, Martian Dreams, Ultima V: Lazarus, and UO install locations,
detects Exult runtime folders and the Exult install directory (for
`exult_bg.flx` / `exult_si.flx`), writes `titan.toml`, and can extract the
U8 shape/glob data used by map rendering.

```bash
titan setup
```

After setup, many commands can use configured paths:

```bash
# U8 map render
titan u8 map-render -m 5

# U8 dialogue web viewer
titan dialogue prepare
# Optional: export NPC JSON files and META sidecars
titan dialogue copy
titan dialogue validate
titan dialogue launch

# U7 configured commands
titan u7 map-render --game bg --sc 85 -o britain_bg.png
titan u7 typeflag-dump --game si -f csv -o tfa_si.csv
titan u7 gamedat-info --game si -f detail -o gamedat_info.txt

# Build embedded U3 NES Sosaria as a selected native U7 secondary map
titan u3 map-create --output-dir scratch/ --map-num 4 --no-render

# UO configured commands, if [uo.game] base is set
titan uo gump-export -o uo_gumps/
titan uo animation-body-names-export -o uo_metadata/

# U9 save browser, if [u9.game] base is set
titan u9 save-browse
```

U9 setup searches common GOG, Galaxy, Steam, EA/Origin, manual and Heroic locations,
as well as an existing `[u9.game].base` or `[u9.paths].static`. It searches
up to three directory levels, skips backup/patch/save folders, and verifies
the three bitmap archives, matching `sdInfo` tables and `ankh.pal` before
selecting an install. `titan config` checks the saved paths and core archive
headers/directories. Relative `[u9.paths]` values resolve from the game base.
U9 commands also use configured input paths. Omit known game assets, or use a
bare filename below the configured static/sound/runtime/savegame folders:

```bash
titan u9 palette-info
titan u9 texture-info 4423
titan u9 texture-export-all -o u9_textures/
titan u9 model-info 1510
titan u9 animation-pose-export 1 1510 --no-preview -o posed_model/
titan u9 text-search "Farewell"
titan u9 flx-list Speech.flx
titan u9 map-render 14 -o region_14.png
```

Explicit command-line paths take precedence. Generic FLX tools still require
an archive choice, and numbered terrain/fixed/nonfixed commands require a
filename or region number. IDs, comparison saves, replacement PNGs/CSVs,
animation plans and output paths are never guessed. Texture commands default
to `bitmap16`; set `[u9.paths].textures` to select another tier. Matching
`sdInfo` tables follow the selected tier. Optional companion files for an
explicit external source come from that source's installation, avoiding
accidental joins to the configured installation.

`texture-export-all` exports every frame from the highest-quality available
tier (`bitmap16`, then `bitmapC`, then `bitmapsh`), at base resolution only.
`--all-mips` adds that tier's smaller stored mip levels; `--all-tiers` separately
requests every available quality tier. Supply a texture FLX to export just that
archive. Output folders contain clean numeric PNG names and a `manifest.json`
with counts and errors. Progress uses the standard library, and paletted frames
without a palette are reported as errors instead of exporting grey images.

On Windows, Galaxy's `Program Files (x86)/GOG Galaxy/Games/Ultima 9` layout
is checked first, followed by `GOG Games/Ultima 9` and `Ultima 9` at the drive
root, across drives C through G. Paths with spaces are supported; quote them
when passing a path on the command line.

`titan setup` detects Ultima 6 installs in GOG Galaxy, GOG offline, Heroic
and common manual locations. It saves `[u6.game] base` and inventories
available map, VGA tile, palette, dialogue, book, font, portrait, schedule
and DOS save resources under `[u6.paths]`. `titan config` displays these
paths and checks they exist. The `[u6.paths]` entries are an inventory;
commands use standard filenames below `[u6.game] base`.
You can also configure the base manually or pass `-g`/`--game-dir` directly,
which overrides the configured base and works without setup:

```bash
titan u6 map-render -g "C:/Ultima6" --full -o u6_world.png
```

`titan setup` detects Ultima Underworld and Ultima Underworld II installs,
including both games inside a GOG "Ultima Underworld 1+2" folder. You can also
set the root manually; commands also accept `-g`/`--game-dir`:

```toml
[uw2.game]
base = "C:/Games/Ultima Underworld 2"
```

```bash
titan uw2 map-render --slots 0 -o castle_maps/
titan uw2 model-render --item 0x158 --item 0x15c -o model_renders/
titan uw2 model-export -o model_exports/
titan uw2 object-info 457
titan uw2 shape-export OBJECTS.GR 302 -o fountain/
titan uw2 shape-export ANIMO.GR 6 -o fountain/
```

If setup cannot find UO automatically, add it manually:

```toml
[uo.game]
base = "C:/Program Files (x86)/Electronic Arts/Ultima Online Classic"
```

The detailed dialogue web documentation lives in
[src/titan/dialogue/websrc/READMEd.md](src/titan/dialogue/websrc/READMEd.md).

---

## Capabilities

The table below is the compact command map. The CLI reference is the main
place for command options, longer examples, and format notes.

| Area | Ultima 8 | Ultima 7 / Exult | Quick example | Reference |
|---|---|---|---|---|
| Archives | Flex `.FLX` list/extract/create/update (`archive-list` and `archive-extract` do the first two in every game) | Create an empty U7/Exult archive via `u7 flex-create`; add a standalone shape to its lowest permitted empty or a specific record via `u7 flex-add-shape` (`SHAPES.VGA` automatic allocation starts at 150) | `titan u7 flex-add-shape U7O.VGA actor.shp --index 460 --in-place` | [Shared Flex commands](cli_reference.md#flex-archive-commands), [U7 Flex commands](cli_reference.md#u7-flex-archive-commands) |
| Shapes | `sprite-list` and `sprite-export` show and export the sprites of every game, `tileset-list` and `tileset-export` the tiles and textures of every game but Ultima VIII, `gumpset-list` and `gumpset-export` the windows, buttons, pointers and menus of every game but Akalabeth and Ultima I to III, `sceneset-list` and `sceneset-export` the pictures of the story of Ultima I to VII, Ultima V: Lazarus, Savage Empire, Martian Dreams and Underworld II; export/import U8 `.shp` frames; `shape-batch` also accepts `U8SHAPES.FLX` directly and uses bundled U8 class names in exported PNG filenames when available | Export U7 shapes from `SHAPES.VGA`, `FACES.VGA`, etc.; create standalone `.shp` files from A-Z-sorted PNG frames via `shape-import`; export combined frame/origin/hotspot/WIHH data via `shape-frame-report`; render animations via `shape-animate`; inventory cycling/translucency/animation content via `shape-cycle-scan` | `titan u7 shape-frame-report STATIC/SHAPES.VGA -o shape_frames.csv` | [U8 commands](cli_reference.md#ultima-8-commands-titan-u8), [U7 shape commands](cli_reference.md#u7-shape-commands) |
| Shape conversion | `shape-convert-u7`/`shape-convert-u7-all`: convert one or every U8 static/scenery shape into a U7/Exult-compatible shape (resize + palette requantize + hotspot-convention shift, footprint-calibrated against real U7 game data) | (target format) | `titan u8 shape-convert-u7-all STATIC/U8SHAPES.FLX --typeflag STATIC/TYPEFLAG.DAT --u7-static /path/to/u7/STATIC` | [U8 shape-convert-u7](cli_reference.md#u8-shape-convert-u7) |
| Palettes | Export U8 VGA palette | Export 12+ U7 palettes from `PALETTES.FLX`; inspect slots, semantic names, and colour-cycling via `palette-info` | `titan u7 palette-export PALETTES.FLX -o palettes/` | [U7 palette commands](cli_reference.md#u7-palette-commands) |
| Music | `track-list` and `track-export` show and export the music of every game but Ultima I to V, for the MT-32 or (`--gm`) for today's players; XMIDI to MIDI from `MUSIC.FLX` (preserves embedded playlist names in exported MIDI filenames when present) | MIDI export from `ADLIBMUS.DAT`, `MT32MUS.DAT`, `ENDSCORE.XMI`; optional GM rewrite | `titan u7 music-export MT32MUS.DAT --target gm -o music_gm/` | [U8 music commands](cli_reference.md#music-commands), [U7 music commands](cli_reference.md#u7-music-commands) |
| Sound and speech | `soundset-list` and `soundset-export` show and export the sounds and speech of every game that has recordings (not Akalabeth, Ultima I to VI, Savage Empire and Martian Dreams), with the words where the game has them; Sonarc sound effects and speech FLX archives (preserves embedded 8-byte SFX identifiers in exported WAV filenames when present) | Creative Voice `.voc` decode and `U7SPEECH.SPC` export | `titan u7 speech-export U7SPEECH.SPC -o speech_wav/` | [Sound commands](cli_reference.md#sound-commands), [U7 voice commands](cli_reference.md#u7-voice--speech-commands) |
| Dialogue web | Prepare, optionally copy NPC JSON/META files, validate, and launch the U8 dialogue web machine | Not applicable | `titan dialogue launch` | [Dialogue CLI](cli_reference.md#dialogue-commands-titan-dialogue), [Dialogue README](src/titan/dialogue/websrc/READMEd.md) |
| Maps | `map-list` and `map-render` draw the worlds, towns and dungeons of Akalabeth and Ultima I to V; render U8 isometric/top-down maps from `FIXED.DAT`, GLOBs, shapes, saves | Export, render, and materialize universal U7 map JSON; create empty secondary Exult maps; render native maps with `SHAPES.VGA` and optional `u7ireg*` | `titan u7 map-export-json STATIC/ -o u7_map.json` | [U8 map commands](cli_reference.md#u8-map-commands), [U7 map commands](cli_reference.md#u7-map-commands) |
| Type data | Decode U8 `TYPEFLAG.DAT` | Decode U7 `TFA.DAT`, `SHPDIMS.DAT`, `WGTVOL.DAT`, `OCCLUDE.DAT` | `titan u7 typeflag-dump STATIC/ -f csv -o tfa_data.csv` | [U8 data commands](cli_reference.md#u8-data-inspection-commands), [U7 type flag commands](cli_reference.md#u7-type-flag-commands) |
| Saves and runtime data | `saveset-list` shows what is in a save of Akalabeth, Ultima VI, VII, VIII, IX, Savage Empire or Martian Dreams (time, place, party, notes) and `flagset-list` the story flags of all but Akalabeth, with who sets and checks each one, and for Ultima VII what people say with it off and on; the `-export` commands write them as CSV or JSON. List/extract U8 save archives | The same, with `--mod` for a mod's. Read Exult `.sav`; inspect loose `gamedat/`; dump NPCs, schedules, flags; set story flags in a new copy of an Exult or original save (`flags-set`) | `titan u7 flagset-list global --save 3` | [Saves and flags](cli_reference.md#saves-and-flags-of-any-game), [U8 save commands](cli_reference.md#u8-save-archive-commands), [U7 save commands](cli_reference.md#u7-save-commands) |
| Books, names, conversations and scripts | `bookset-list`, `textset-list`, `talkset-list` and `scriptset-list` show what one can read in a game, its names and messages, what its people say, and its own code, for every game but Ultima I to V (Ultima Online: names and messages only); `--find` looks for words in all of it; the `-export` commands write text, CSV or JSON | The same, with `--mod` for a mod's | `titan u7 talkset-list people --talks 1025` | [Books, names, conversations and scripts](cli_reference.md#books-names-conversations-and-scripts-of-any-game) |
| 3D models | `modelset-list` and `modelset-export` show and export the 3D models of Ultima IX, both Ultima Underworlds and Ultima V: Lazarus, as GLB for Blender or as pictures from any side | Not applicable | `titan u9 modelset-export creatures --format png` | [3D models](cli_reference.md#3d-models-of-any-game) |
| Animations | `animset-list` and `animset-export` show and export what moves in every game but Akalabeth and Ultima I to V (people and creatures with all they do, things, effects, cutscenes), as GIF or PNG, and the films of Ultima IX and Ultima Online as videos with sound | The same, with `--mod` for a mod's | `titan uw2 animset-export creatures --figures 64` | [Animations](cli_reference.md#animations-of-any-game) |
| Fonts | `fontset-list` and `fontset-export` show and export the fonts of every game but Ultima I and II, and write your own words with them (`--text`) | The same, with `--mod` for a mod's; `font-create` wizard for Exult-compatible font shapes | `titan u7 fontset-export font-0 --text "Hail, Avatar"` | [Fonts](cli_reference.md#fonts-of-any-game), [U7 font-create](cli_reference.md#u7-font-create) |
| Object types | `typeset-list` and `typeset-export` say what holds for each kind of thing in every game but Ultima I to V: weight, size, what weapons do and armour protects, what it is worn on, and the spells of Akalabeth, Ultima VI, VII, VIII and IX, Ultima V: Lazarus, both Ultima Underworlds and Ultima Online (Magery) | The same, with `--mod` for a mod's | `titan uw1 typeset-list objects --types 0-15` | [Object types and places](cli_reference.md#object-types-and-places-of-any-game) |
| Places and zones | `placeset-list` and `placeset-export` show the places of Akalabeth, Ultima IX (rooms, zones, roads), Ultima V: Lazarus and Ultima Online (houses, and regions with a server profile) | Towns, buildings and dungeons of Black Gate, zones of Serpent Isle | `titan u7 placeset-list towns` | [Object types and places](cli_reference.md#object-types-and-places-of-any-game) |
| What is on a map | `objectset-list`, `containerset-list` and `eggset-list` show the objects, containers and eggs or triggers on the maps of every game but Ultima I to V (Akalabeth and Ultima Online: objects only), new or from a `--save`; the `-export` commands write them as CSV or JSON | The same, with `--mod` for a mod's maps | `titan u8 eggset-list 40` | [Objects, containers and eggs](cli_reference.md#objects-containers-and-eggs-of-any-game) |
| People and monsters | `npcset-list`, `scheduleset-list` and `monsterset-list` show who is in a game and what they carry, what they do when and where, and what each kind of monster is like, where the game's files say so; the `-export` commands write them as CSV or JSON. `--save` takes a save | The same, with `--mod` for a mod's people | `titan u7 npcset-list people --npcs 1-3` | [People, schedules and monsters](cli_reference.md#people-schedules-and-monsters-of-any-game) |
| World query | Not applicable | Repeatable IFIX/IREG searches with shape/frame, name, class, flags, area, mod inheritance, refinement and TOML recipes | `titan u7 world-query --game bg` | [U7 world-query](cli_reference.md#u7-world-query) |
| Container data | Not applicable | Browse IREG container contents with full nesting; filter by container name, item name, or tile area; optional per-frame item names via Exult FLX | `titan u7 container-browse --game bg --container-name chest` | [U7 container-browse](cli_reference.md#u7-container-browse) |
| Egg data | Not applicable | Query IREG egg trigger objects — type, usecode function, probability, location | `titan u7 egg-query --game bg --type usecode` | [U7 egg-query](cli_reference.md#u7-egg-query) |
| Text and misc data | Gump layout, XOR credits, quotes, transform palettes | Global flags and selected runtime metadata | `titan u8 credits-decrypt ECREDITS.DAT` | [U8 data commands](cli_reference.md#u8-data-inspection-commands) |

### Ultima Underworld

Titan draws the nine levels of `LEV.ARK` as cutaway maps and in 3D, and exports them as
GLB files for Blender. The textures of walls, floors and ceilings come with the names
the game has for them in `STRINGS.PAK`.

`titan setup` records the install as `[uw1.game] base`; `-g` overrides it.

```powershell
titan uw1 map-render --level 1 -g "C:/UW1" -o uw1_maps/
titan uw1 map-3d-render --level 1 --view iso-ne -g "C:/UW1" -o uw1_3d/
titan uw1 map-3d-export --level 9 -g "C:/UW1" -o uw1_void/
titan uw1 texture-info -g "C:/UW1"
titan uw1 texture-export -g "C:/UW1" -o uw1_textures/ --contact-sheets
titan uw1 palette-export --all -g "C:/UW1" -o uw1_palettes/
titan uw1 archive-extract LEV.ARK
titan uw1 sprite-export objects -o uw1_objects/
titan uw1 tileset-export walls -o uw1_walls/
titan uw1 gumpset-export screens -o uw1_screens/
titan uw1 soundset-export speech -o uw1_speech/
titan uw1 track-export music --gm -o uw1_music/
titan uw1 containerset-export level:1 -o uw1_level1_containers.csv
titan uw1 npcset-export people -o uw1_people.csv
```

See [UW1 commands](cli_reference.md#ultima-underworld-commands-titan-uw1).

### Ultima Underworld II

Native UU2 support covers `LEV.ARK` map extraction, 2D cutaway maps, textured
3D map rendering/GLB export, standalone built-in model rendering/export, `PALS.DAT`, terrain
and `.GR` image archives, `ALLPALS.DAT`
auxiliary palettes, `COMOBJ.DAT` render metadata, and `OBJECTS.DAT` animation
descriptors. Map rendering uses verified `OBJECTS.GR` icons for model-based
furniture by default and can optionally project built-in `UW2.EXE` geometry.
Standalone model commands decode that geometry directly, apply palette
materials and item-selected `TMOBJ.GR` textures, then render PNG views or write
one OBJ/MTL/PNG asset set per item. Placed meshes use native scale 1, clockwise
45-degree headings, and the `0x0078` model pivot; standalone OBJ vertices are
also relative to that pivot. NPC animation archives remain future work.

| Area | Coverage | Quick example |
|---|---|---|
| Maps | Render directly from `LEV.ARK`, terrain, doors, decals, `OBJECTS.GR`, animated `ANIMO.GR` overlays, and 2D furniture icons; optional `UW2.EXE` geometry and diagnostic extraction | `titan uw2 map-render --slots 0 -g "C:/UW2" -o maps/ --tick 1` |
| 3D maps | Render selectable camera views or export GLB from textured tile geometry, placed `UW2.EXE` furniture, and sprite/ANIMO billboards; objects remain individually named | `titan uw2 map-3d-render --slot 0 --region 17,46,22,52 -g "C:/UW2" -o castle_3d/` |
| 3D objects | Render standalone camera views or export 21 mapped built-in item IDs as individual OBJ/MTL assets; UV faces use `TMOBJ.GR`, other faces use palette materials | `titan uw2 model-export -g "C:/UW2" -o models/` |
| Archives | List and extract the blocks of `LEV.ARK`, `CNV.ARK`, `SCD.ARK` and `BYT.ARK`, decompressed | `titan uw2 archive-extract LEV.ARK` |
| Palettes | Export any 256-color VGA palette from `PALS.DAT`, or `--all` of them | `titan uw2 palette-export PALS.DAT --index 0 -o palettes/` |
| Sprites | Export the objects (with their names), portraits, weapons, effects and armour | `titan uw2 sprite-export portraits -o portraits/` |
| Tiles and textures | Export the walls and floors (under the names the game gives them), doors, furniture and switches | `titan uw2 tileset-export walls -o walls/` |
| Gumps | Export the windows, buttons, gauges, icons, mouse pointers and full screens | `titan uw2 gumpset-export screens -o screens/` |
| Story pictures | Export the backgrounds of the cutscenes, put together as their scripts do | `titan uw2 sceneset-export cutscenes -o backgrounds/` |
| Sound and music | Export the speech, effects and music, as WAV and MIDI | `titan uw2 track-export music --gm -o music/` |
| Shapes | Inspect/export one or every non-empty image from any `.GR` archive | `titan uw2 shape-export OBJECTS.GR 302 -g "C:/UW2" -o fountain/` |
| Object metadata | Dump sprite/NPC/model/texture render types; inspect `ANIMO.GR` frame ranges | `titan uw2 object-info 457 -g "C:/UW2"` |

See [UU2 commands](cli_reference.md#ultima-underworld-ii-commands-titan-uw2).

### Ultima 6

U6 support covers reading (and limited save-editing of) the full game: tiles,
world/dungeon maps, world objects and eggs, actors, party/game state, story
flags, dialogue, and text/reference data.

| Area | Coverage | Quick example |
|---|---|---|
| Archives | List and extract the game's libraries (`CONVERSE.A/B`, `BOOK.DAT`, the VGA pictures); LZW decompression | `titan u6 archive-extract CONVERSE.A` |
| Sprites | Objects and people put together from their tiles, with names; portraits | `titan u6 sprite-export portraits -o portraits/` |
| Tiles | The ground's tiles with their names, moving ones with every frame, or all 2,048 | `titan u6 tileset-export ground -o ground/` |
| Gumps | The windows, main menu, title and mouse pointers | `titan u6 gumpset-export menu -o menu/` |
| Story pictures | The introduction, creating a character, the rescue from the gargoyles and the ending, in their own colours | `titan u6 sceneset-export ending -o ending/` |
| Music | The game's twelve songs, written for the AdLib card, as MIDI | `titan u6 track-export music --gm -o music/` |
| Graphics | Tiles (plain/transparent/pixel-block), palette, `TILEFLAG` terrain/object metadata | `titan u6 tile-export-all -g "<install>" -o tiles_png/` |
| Maps | Surface world and dungeon-level rendering, animated tiles, correct multi-tile object compositing, optional world-object overlay | `titan u6 map-render -g "<install>" --full -o u6_world.png` |
| World objects | Object placement with container/inventory resolution; eggs (spawn probability/target); the 256-actor identity table | `titan u6 object-list -g "<install>" --block 5` |
| Story and saves | Party roster, player state, clock/weather; read/compare/write per-NPC talk flags and global quest state, including writing changes back to a save | `titan u6 gamestate-dump -g "<install>/SAVEGAME"` |
| Dialogue | `CONVERSE.A/B` bytecode disassembler, with known global variables annotated by name | `titan u6 converse-dump CONVERSE.A --item 5` |
| Text and reference data | Fonts (English + runic/gargoyle); object names; books/signs; NPC daily schedules | `titan u6 book-dump BOOK.DAT --book 0` |

See the [U6 commands reference](cli_reference.md#ultima-6-commands-titan-u6)
for the full command list.

Map crops retain visible cells of multi-tile objects whose anchors lie just
outside the region.
Invisible world objects are hidden by default; add `--show-invisible` alongside
`--objects` to reveal them. The z-order audit accepts the same visibility option.
Rendering and auditing share the original U6 cell-stack rules,
verified against bounded runs of the original executable. Object, tile and
coordinate-specific layering exceptions have been removed. The audit describes
ordered pixel overlaps for inspection; its candidate count is not an error count.
Invalid crop coordinates, dimensions or
map bounds produce a clear error before the output file is written.

### Akalabeth

`titan akalabeth` covers *Akalabeth: World of Doom* in the version for DOS that GOG sells. The game
has no maps in its files: it makes its world and its dungeon from the lucky number that one types
for a new character. titan does the same, for the number in your saved game or any other:

```powershell
titan akalabeth map-render --map all -o maps/
titan akalabeth map-render --map dungeon --lucky-number 1234 --part 2
titan akalabeth monsterset-list monsters
titan akalabeth talkset-list people --talks 1
```

Its pictures, music, fonts, goods, spells and texts have the commands every game has.
See the [Akalabeth commands](cli_reference.md#akalabeth-commands-titan-akalabeth).

### Savage Empire

`titan se` covers *Worlds of Ultima: The Savage Empire* for DOS, which runs on Ultima VI's
engine. `titan setup` finds it (GOG, Heroic, Lutris or a folder of your own) and saves
`[se.game] base`; `--game-dir` takes the `SAVAGE` folder or the one it is in.

```powershell
titan se map-render --region 396,276,36,28 --objects --actors -o village.png
titan se npcset-list people
titan se talkset-list people --find drum
titan se flagset-list talk --save "<install>/SAVAGE/SAVEGAME"
```

Besides maps it has the commands every game has: people, creatures and their animations,
portraits, story pictures, music, conversations, object types, saves and story flags.
See the [Savage Empire commands](cli_reference.md#savage-empire-commands-titan-se).

### Martian Dreams (initial)

`titan md map-render` reuses the U6 tile, map, animation and object decoders
with an explicit MD resource profile. It reads MD's size-prefixed libraries
and `MDPAL` directly; no extraction or renaming of game files is required.
Use the `MARTIAN` directory or its installation parent with `--game-dir`,
or run `titan setup` to detect GOG Galaxy, GOG offline, Heroic and manual installs.
Setup saves `[md.game] base` and inventories available map, tile, palette,
dialogue, text, font, portrait, music and DOS save resources under `[md.paths]`.
`titan config` displays these paths and checks they exist. MD commands use
`[md.game] base` by default; `--game-dir` overrides it. The `[md.paths]` entries
are an inventory; individual commands retain their standard MD filenames.

```powershell
titan md map-render -g "<install>/MARTIAN" --region 385,596,64,64 --objects --actors -o md_start.png
titan md map-render -g "<install>/MARTIAN" --dungeon 0 --objects -o md_underground.png
titan md map-render -g "<install>/MARTIAN" --full --objects -o md_world.png
```

The surface is 1024x1024 tiles (16384x16384 pixels); underground levels
0-4 are 256x256 tiles. `--region x,y,width,height` crops either map.
`--objects` includes multi-tile sprites and respects invisible objects,
foreground flags and MD's hidden markers (`--show-markers` reveals them).
Add `--show-invisible` with `--objects` to include invisible world-object sprites.
Background cells draw beneath ordinary objects using the original MD flag and
per-cell precedence.
`--actors` adds party members, NPCs and creatures between ordinary objects
and foreground cells. MD cold, appearance and flag fields use explicit MD
layouts. Invisible NPCs are hidden; invisible party members retain outlines.
`--save <DOS SAVEGAME directory>` selects the saved clock and world flags,
plus saved actor/object placements when their overlays are enabled. Initial
placements are the default. Saved cistern pressure and canal-valve flags select
fixed dry/wet art; changing `--tick` cannot switch the water state. Power flags
control machinery and restore saved lamp/furnace/steam-leak art; watches follow the game hour.
`--lighting` adds DOS light falloff, blockers, windows, readied party lights,
brown-berry vision and original darkness masks to crops up to 11x11 tiles,
viewed from their center. It also selects visible brick/interior/iron wall faces
and clips object footprint cells at unseen wall corners, following the
original viewport compositor. Scene validation includes object/actor footprints
wrapping across the surface world seam.
Atlas exports stay full bright by default.
`--palette-tick N` selects VGA color cycling separately from tile animation ticks;
zero keeps the original colors.
Cistern filling/release cutscenes and transient effects are not simulated.

MD inspections are read-only:

| Command | Reads |
|---|---|
| `actor-list [--actor N] [--save DIR]` | Active actor slots or one slot, names, stats, appearance and raw flags (JSON) |
| `gamestate-dump [--save DIR]` | Party, Gregorian clock, gender, dream state, berry timers and world flags (JSON) |
| `converse-dump [--item N]` | NPC scripts in `TALK.LZC`, excluding the non-NPC build-text record |
| `converse-report` | Script counts and unresolved opcode offsets/operands (JSON) |
| `look-dump [--tile N]` | Correctly unwrapped `LOOK.LZC` name records and range lookup (JSON) |
| `book-dump [--book N]` | `MDTEXT.LZC` books/signs with page markers preserved |

All accept `-g/--game-dir` and `-o/--output FILE`; inspections print to stdout
when output is omitted. Retail `TALK.LZC` contains 99 NPC scripts. Dr. Blood's
two `0xdf` instructions decode as MD `SET_YSTRING`: select an actor's name
for `$Y`, with `"you"` for resolved actor 1. This was verified against the
original executable and bounded emulation; the U6 opcode table is unchanged.

### Ultima 9 (early)

U9 support is newer than U8/U7 and includes FLX archives, `TYPENAME.FLX`,
`sound/*.flx` (`Speech.flx`, `sfx.flx`, `music.flx`) decoding and metadata,
PCM/native-record replacement, `anim.flx` skeletal clips, and 3D model +
texture export from `static/sappear.flx`.

| Area | Coverage | Quick example |
|---|---|---|
| Archives | List/extract any U9 `.flx`/`.FLX` archive | `titan u9 archive-list sound/Speech.flx` |
| Save browser | Browse saves, plain integrity findings, maps, NPCs and activities; make preserving backups and offline reports | `titan u9 save-browse --game-dir C:\Ultima\Ultima9` |
| Save integrity | Verify selected archive custody, fixed/nonfixed allocator structure, and fixed-layout compatibility; display separate verdicts or write JSON | `titan u9 save-check C:\Ultima\Ultima9 --fixed-reference C:\Ultima\Ultima9\static` |
| Metadata | Decode `TYPENAME.FLX` type-ID → name pairs | `titan u9 typename-dump static/TYPENAME.FLX` |
| Sound and speech | Decode audio to WAV; report sizes/codecs/SFX links and lossless `sfxenv.flx` acoustic presets; replace one or many records from compatible PCM WAV or native data | `titan u9 sound-report sound/ -o sounds.csv` |
| Dialogue text | List, search and export `text.flx`/`misctext.flx` strings by source block; parse and round-trip the `text.dat` key table, reproduce the game's `"<speaker> : <line>"` lookup, and export each item with its verified key and target line | `titan u9 text-keys-export static/text.dat -t static/text.flx --npcs runtime/NPC.FLX -o text_keys.csv` |
| Palette | Inspect `ankh.pal`, its exact index-254 transparency key and duplicate slots; export a PNG swatch plus complete text table | `titan u9 palette-export static/ankh.pal -o palette/` |
| Texture archives | Parse headers/directories/row tables and export any frame or stored mip from `bitmap*.flx`; the same reader handles all 6,898 pre-baked terrain panels in `Texture8.*`/`texture16.*` | `titan u9 texture-export static/Texture8.9 1087 -p static/ankh.pal -o panels/` |
| Terrain and region maps | Losslessly parse `terrain.*` grids/chunks and environment headers; render textured bird's-eye maps with water, depth-tested model meshes, filterable footprints, and exact cell/tile/chunk-ID grids; catalogue every region in a labelled numeric atlas; export bounded Y-up GLB scenes with shared repeated-model meshes; render those scenes through VTK/OpenGL with a south-high orthographic camera | `titan u9 map-render-3d britannia.glb --width 8192 --height 8192 -o britannia_south_high.png` |
| 3D models and textures | Parse and losslessly round-trip all 3,748 retail hierarchical `sappear.flx` records, expose connection geometry separately, and explicitly retain but quarantine 16 orphaned indexed records as forensic data; export game-compatible render meshes to textured OBJ+MTL+PNG or geometry-only STL, with optional naming and previews | `titan u9 model-export static/sappear.flx 2 -t static/bitmap16.flx -o model_2/` |
| Animation clips | Losslessly parse every `anim.flx` clip's signed header, active registry IDs and inactive capacity residue, named transform tracks and typed events; report stored-sample and controller timing separately; export registry-backed candidates, a selected static pose, or a versioned rigid-animation bundle containing local limb meshes, exact tracks and an animated GLB | `titan u9 animation-bundle-export static/anim.flx 172 static/sappear.flx 3223 -o avatar_bundle/` |
| 2D UI icons | List/export the standalone 2D icons (spell-rune sigils, item icons, ...) mixed into the same `bitmap16.flx`/`bitmapC.flx`/`bitmapsh.flx` archives as 3D model textures -- identified as the entries no `sappear.flx` model ever references, kept in a separate module/command group/output dir from the mesh commands above | `titan u9 icon-export-all static/sappear.flx static/bitmapsh.flx -p static/ankh.pal -o icon_export/` |

U9 2D map commands default to the 28-pixel-per-cell `--resolution full` preset;
`75`, `50`, and `25` select proportional smaller outputs. The VTK/OpenGL
`u9 map-render-3d` command defaults to 16,384x16,384, with
`--resolution half` selecting 8,192x8,192.

See the [U9 commands reference](cli_reference.md#ultima-9-commands-titan-u9)
for the full command list.

### Ultima Online Classic Client

UO support is export-oriented: it reads the installed Classic Client data
directly and writes reviewable PNG, WAV, and CSV outputs. The client directory
can be passed per command or configured once as `[uo.game] base`.

| Area | Coverage | Quick example |
|---|---|---|
| 2D art | Land/static art, gumps, textures, lights, fonts, radar colors, hues | `titan uo gump-export -o gumps/` |
| World metadata | Tiledata, `animdata.mul`, `art.def`, all `.def` redirect files, localization/speech/skills text, multis | `titan uo def-export -o defs/` |
| Audio and animation | Sound effects to WAV; legacy animation frames with body/action/direction naming, resolution metadata, and packaged body-name clues | `titan uo animation-export --limit 20 -o anims/` |

See the [UO commands reference](cli_reference.md#ultima-online-classic-client-commands-titan-uo)
for the concise command list.

---

## Common Workflows

### U8 Dialogue Web

```bash
titan dialogue prepare
# Optional NPC export step
titan dialogue copy
titan dialogue validate
titan dialogue launch
```

For setup, local development, export behavior, and known dialogue-machine
limits, see the dedicated
[dialogue web README](src/titan/dialogue/websrc/READMEd.md).

### U7 Exult Runtime Inspection

```bash
# Inspect configured Serpent Isle GAMEDAT, including mod fallback sources.
titan u7 gamedat-info --game si -f detail

# Inspect a mod's packaged patch/initgame.dat archive directly.
titan u7 gamedat-info mods/<mod-name>/patch/initgame.dat --static STATIC/

# Inspect a specific Exult save archive.
titan u7 save-info exult00si.sav
titan u7 save-npcs exult00si.sav --static STATIC/ -f detail
titan u7 save-schedules exult00si.sav -f detail
```

### U7 Map Creation, Interchange, and Rendering

```bash
# Export a complete native map to universal JSON.
titan u7 map-export-json STATIC/ -o u7_map.json

# Render directly from JSON without consulting native U7 map files.
titan u7 map-render-json u7_map.json --static STATIC/ --sc 0x55 \
  -o superChunk_85_from_json.png

# Materialize universal JSON as a selected native secondary map.
titan u7 map-create --output-dir scratch/ --map-num 4 --from-json u7_map.json

# Superchunk render.
titan u7 map-render STATIC/ --sc 0x55 -o superChunk_85.png

# Full world render.
titan u7 map-render STATIC/ --full -o u7_world.png

# Minimap sample with grid.
titan u7 map-sample STATIC/ --scale 4 --grid -o minimap.png
```

`u7 map-render` also accepts an Exult mod's `patch/` directory as its graphics
and map source. If that directory's `SHAPES.VGA` is a sparse override archive,
Titan fills its empty records in memory from the base game selected by
`--game bg|si` and configured in `titan.toml`. If those paths are not
configured, Titan looks for the nearest base `STATIC/` above the mod's
`patch/` directory. Complete base-game archives continue through the normal
renderer path unchanged.

U7 map rendering combines each shape's TFA footprint with its real
`SHAPES.VGA` frame count. Frame bit `0x20` swaps X/Y dimensions only for
shapes with 32 or fewer real frames, where frames 32+ are generated
reflections. Shapes with more than 32 real archive frames keep their stored
dimensions. This matches current Exult behavior and fixes extended mod doors
and other multi-frame objects without changing door-state or open-frame
rules.

U7 shape export, batch export, animation, cycle scans, frame reports and shape
insertion share the same base-plus-patch resolution. Archives inside an Exult
`mods/` or `patch/` tree discover their matching base VGA in the nearest game
`STATIC/` directory, then fall back to the selected `--game` configuration.
For copied or renamed patches, provide `--base-archive path/to/SHAPES.VGA`.
Imports check occupancy in both archives and preserve the sparse patch on disk;
overriding an inherited shape requires `--index N --replace`. A recognized patch
whose base cannot be found fails with instructions to provide `--base-archive`.

Root Flex updates preserve the detected U7/Exult or U8 format. Extraction
manifests also preserve the format and header for reconstruction; fresh root
`flex-create` outputs use U7 for `.VGA`, otherwise U8 unless
`--archive-format u7` is supplied.

### U3 NES Map Creation

```bash
# List U3 NES commands, then inspect every map-create option
titan u3 --help
titan u3 map-create --help

# Make a map and a picture of it, from the terrain of the configured Serpent Isle
titan u3 map-create --render
titan u3 map-create --land ambrosia --render

# Create the map in the selected native U7 secondary-map slot
titan u3 map-create --output-dir "D:/work/maps" --map-num 4 --seed 42
```

U3-specific generation uses Titan's embedded original NES maps, then
passes resulting universal map document directly to shared U7 native writer.
Without `--output-dir` the map goes to titan's exports folder, where a new one
replaces the last of the same land. In a folder of your own, replacing `mapNN` requires
`--overwrite-map` and adding shared terrain `--update-chunks`. Interactive runs
offer a classic render after creation. Scripts can choose `--render` or `--no-render`.

### U7 World Query

```bash
# Interactive wizard — walks through shape class, flag, and area filters.
titan u7 world-query --game bg

# With explicit paths (no titan.toml required).
titan u7 world-query STATIC/ --save gamedat/

# Pre-set STATIC from config, add a runtime GAMEDAT for IREG objects.
titan u7 world-query --game si --save Exult/serpentisle/gamedat
```

The wizard prompts for shape-class checkboxes, optional shape numbers, TFA flag
checkboxes, area (all or specific superchunks), and output format (summary /
full text / CSV). Output can be printed or saved to a file.

### U7 Container Browse

```bash
# Interactive wizard — configured BG paths.
titan u7 container-browse --game bg

# Show all chests with their full contents tree.
titan u7 container-browse STATIC/ --save gamedat/ --container-name chest

# Find containers holding a sword.
titan u7 container-browse STATIC/ --save gamedat/ --contains-name sword

# Export to CSV with per-frame item names (requires Exult installation).
titan u7 container-browse STATIC/ --save gamedat/ -f csv -o containers.csv \
  --exult-flx "<Exult install>/data/exult_bg.flx"

# Configured paths with per-frame names from titan.toml [exult.paths].
titan u7 container-browse --game bg --container-name desk
```

Container previews use matching BG/SI bundle defaults followed by mod patches.
Use `container-browse --custom-game` for a custom game's STATIC metadata.
Container mappings retain signed gump IDs, raw words/records and framing
diagnostics.

U7 inspection also exposes Exult's effective READY alternatives, defaults and
fallback attempt order, separately from stored slots and runtime fit checks.
Context-aware IREG decoding covers bodies, spellbooks, virtue stones, barges,
jawbones and hatchable shapes, retaining raw payloads and missing-context
diagnostics.

IREG specials and saved readied-slot IDs are also preserved and decoded.
`titan u7 ireg-dump <file> --superchunk N --game bg --static STATIC/ -o report.json`
exports objects, scheduled Usecode state, attributes, strings, slot IDs,
orphan records and full raw-stream evidence. `--static` is optional; output
files must be new.

Layout/checkmark/debug fields can also be inspected as CSV:

```bash
titan u7 static-data-dump container STATIC/ --game si --patch-dir mod/patch
titan u7 static-data-dump gumps STATIC/ --game si --patch-dir mod/patch
titan u7 static-data-dump container --file mod/patch/container.dat
```

The same patch/file inspection options cover weapon, ammo and armor tables.
Use `--data-format retail` for DOS game tables; the default is `exult`.
Retail mode keeps the one-byte count at 255, preserves padding that Exult uses
for removals, and selects retail weapon/ammo fields:

```bash
titan u7 static-data-dump weapons STATIC/ --game bg --data-format retail
titan u7 static-data-dump ammo --file AMMO.DAT --data-format retail
```

Scripted schedule names, saved actor extensions and effective dead status are
included in their readers/reports. Additional inspection commands expose
dynamic/paperdoll definitions and Usecode analysis:

```bash
titan u7 static-data-dump paperdoll STATIC/ --game si --patch-dir mod/patch
titan u7 usecode-disasm STATIC/USECODE 0x400 --annotate --validate
titan u7 usecode-disasm STATIC/USECODE --symbols
titan u7 usecode-disasm STATIC/USECODE 0x400 --patch-file mod/patch/usecode --original
```

Combat-layer authoring APIs edit copies and preserve raw bytes. Usecode and
gump inspection do not execute VM callbacks or controls.

Paperdoll skin references resolve from matching `shape_files.txt` defaults and
patches. NPC browsing loads the world's Avatar metadata and Usecode symbols;
runtime overrides can be supplied with `--avatar-skin`, `--avatar-sex` and
`--si-shapes` / `--no-si-shapes`. Reports identify any remaining context needed.
AMMO exports retain signed fields and expose unsigned words/Exult loader values,
with warnings when high bits make those interpretations disagree. Retail BG/SI
executables verify the signed selectors; `retail_sprite_meaning` and
`retail_damage` expose retail interpretation separately from Exult.

Save inspection retains ordered duplicate members and named empty payloads.
`U7Save.members` provides occurrence metadata; `get_all_data(name)` returns all
matching payloads. `save-list` reports partial-container diagnostics, while
extraction validates strictly by default and writes duplicates separately with
a name manifest. Use a fresh output directory:

```bash
titan u7 save-list exult00bg.sav --strict
titan u7 save-extract exult00bg.sav -o inspected-save/
```

`--permissive` allows available partial payloads with warnings and a manifest.
NPC decoding also applies Exult's Avatar-triggered legacy unused compatibility;
raw used-in-game words remain separate from effective unused status.

### U7 Egg Query

```bash
# Interactive wizard — configured BG paths.
titan u7 egg-query --game bg

# All usecode eggs.
titan u7 egg-query STATIC/ --save gamedat/ --type usecode

# Find every placement of a specific usecode function.
titan u7 egg-query STATIC/ --save gamedat/ --fn 0x06BC

# Export usecode eggs to CSV.
titan u7 egg-query STATIC/ --save gamedat/ --type usecode -f csv -o usecode_eggs.csv
```

### U8 Map Rendering

```bash
titan u8 map-render -m 5
titan u8 map-render -m 0 --no-roof
titan u8 map-render-all --maps 0 5 39 --views iso_classic iso_high
```

### U6 World Rendering

```bash
# One surface superchunk, with world objects (furniture, items, etc.) overlaid.
titan u6 map-render -g "C:/Ultima6" --region 0,0,64,64 --objects -o chunk0.png

# A dungeon level.
titan u6 map-render -g "C:/Ultima6" --dungeon 0 --objects -o dungeon0.png

# The entire surface world.
titan u6 map-render -g "C:/Ultima6" --full -o u6_world.png
```

### U9 Sound Extraction

```bash
# List an archive's decoded entry headers first.
titan u9 sound-list sound/Speech.flx

# Decode every supported entry to WAV (PCM, mono/stereo ADPCM, EA MicroTalk).
titan u9 sound-extract sound/Speech.flx -o speech_wav/
titan u9 sound-extract sound/sfx.flx -o sfx_wav/
titan u9 sound-extract sound/music.flx -o music_wav/

# Report all audio metadata and SFX-template links.
titan u9 sound-report sound/ -o u9_sound_records.csv

# Replace TV sound 1322 from 22,050 Hz, 16-bit mono PCM WAV into a new FLX.
titan u9 sound-import sound/sfx.flx 1322 1322_EASports.wav -o sfx_patched.flx
```

### U9 Palette Inspection and Export

```bash
# Inspect layout, exact transparency semantics, and repeated colour slots.
titan u9 palette-info static/ankh.pal --duplicates

# Write a 16x16 RGB swatch and a complete RGB/reserved/alpha text inventory.
titan u9 palette-export static/ankh.pal -o palette/
```

### U9 3D Model Export

```bash
# Inspect record type plus limb/LOD/render/mount/material/texture counts first.
titan u9 model-info static/sappear.flx 2

# Export every material field and join texture metadata from all tiers found
# in the static directory, including invalid UV counts per material row. Limit
# to one model with --model or use --only errors when desired.
titan u9 model-material-report static --model 3306 -o television_materials.csv

# Export a textured OBJ (+ MTL + PNG textures) -- bitmap16.flx covers every
# real texture referenced by any model in this project's test copy of the game.
# preview.png (back-ish) + preview_front.png (rotated 180 degrees) are rendered
# alongside it automatically (needs `pip install pyvista`).
titan u9 model-export static/sappear.flx 2 -t static/bitmap16.flx -o model_2/

# Add real palette colors for any 8-bit textures instead of flat grayscale.
titan u9 model-export static/sappear.flx 2 -t static/bitmapsh.flx -p static/ankh.pal -o model_2/

# Geometry-only STL, no textures or preview needed.
titan u9 model-export static/sappear.flx 2 -f stl --no-preview -o model_2_stl/
```

### U9 Texture Inspection and Export

```bash
# Inspect the decoded set/frame headers and every stored mip size.
titan u9 texture-info static/bitmap16.flx 568

# Export dynamic frame metadata across all three tiers. Matching sdInfo,
# sappear material animation evidence, and model names are auto-discovered.
titan u9 texture-frame-report static --entry 7344 -o television_frames.csv

# Export one of the game's own stored mip levels.
titan u9 texture-export static/bitmap16.flx 568 --mip 2 -o textures/

# Texture8/texture16 terrain-panel files use the same entry format.
titan u9 texture-export static/Texture8.9 1087 -p static/ankh.pal -o panels/
```

### U9 Terrain Inspection and Export

```bash
# Includes signed water level, floating wave amplitude and raw region flags.
titan u9 terrain-info static/terrain.9

# Inspect the UV orientation encoded at each point in a placed chunk.
titan u9 terrain-chunk static/terrain.9 -t 12,20 -f uv-rotation

# Count textures across the placed terrain surface, not orphaned chunk data.
titan u9 terrain-textures static/terrain.9 --sdinfo static/sdInfo16.flx
```

---

## Configuration

`titan.toml` stores default paths so commands can run without long path
arguments. Command-line options always override config values.

Config search order:

1. `./titan.toml`
2. `~/.config/titan/config.toml`
3. User profile folder `titan\config.toml`

Use `titan --config <other config.toml> <command>` to override.

Minimal multi-game shape:

```toml
[u8.game]
base     = "<Ultima 8 install>"
language = "ENGLISH"

[u8.paths]
fixed    = "FIXED.DAT"
palette  = "U8PAL.PAL"
typeflag = "TYPEFLAG.DAT"
shapes   = "shapes/"
globs    = "globs/"
savegame = "cloud_saves/SAVEGAME"

[u7bg.game]
base    = "<Black Gate install>/ULTIMA7"
variant = "blackgate"

[u7bg.paths]
static  = "STATIC/"
shapes  = "STATIC/SHAPES.VGA"
palette = "STATIC/PALETTES.FLX"
gamedat = "gamedat/"

[u7si.game]
base    = "<Serpent Isle install>/SERPENT"
variant = "serpentisle"

[u7si.paths]
static  = "STATIC/"
shapes  = "STATIC/SHAPES.VGA"
palette = "STATIC/PALETTES.FLX"
gamedat = "gamedat/"

[u7si.mods."<mod-name>".paths]
root    = "<User profile>/Exult/serpentisle/mods/<mod-name>"
saves   = "<User profile>/Exult/serpentisle/mods/<mod-name>/saves"
gamedat = "<User profile>/Exult/serpentisle/mods/<mod-name>/gamedat"
archive = "<Serpent Isle install>/SERPENT/mods/<mod-name>/patch/initgame.dat"

[exult.paths]
bg_flx  = "<Exult install>/data/exult_bg.flx"
si_flx  = "<Exult install>/data/exult_si.flx"

[uo.game]
base    = "<Ultima Online Classic Client install>"

[search]
folders = ["D:/Old Games", "E:/Ultima"]   # optional: extra folders setup looks in
```

Notes:

- `titan setup` writes this file for you. Use `titan --config <file> setup`
  to write a different config file, including one in a new directory.
- Rerunning setup keeps existing values and adds missing entries. Before
  updating an existing file, it saves the original (including comments) as
  `<file>.bak`, or `<file>.bak.1`, etc. if a backup already exists. The updated
  TOML is reformatted; use `titan config --edit` to change existing settings.
- Setup first asks the stores where games are installed: Steam (every library
  in `libraryfolders.vdf` and the app manifests), GOG (the Windows registry
  entries GOG Galaxy and the offline installers write, confirmed by each
  game's `goggame-*.info`), EA's installer, the classic UO client registration
  that freeshard installers such as UO Forever write, Windows' installed-programs
  list, and Heroic and Lutris on Linux. Then it looks in each
  `[search] folders` entry and in the usual install folders on every fixed
  drive. Everything is read locally; nothing goes online. Setup says where it
  found an install, for example `Found Ultima 9 (Steam): ...`.
- Setup detects both language-folder and flat U8 layouts, and recognizes
  Roman-numeral U7 folder names such as `Ultima VII - Complete`.
- U8 relative paths expand from the configured U8 install and language folder,
  except `shapes` and `globs`, which are working folders in titan's data folder
  (`%LOCALAPPDATA%\Titan\u8` on Windows, `~/.local/share/titan/u8` elsewhere;
  `TITAN_DATA` moves it). `titan flex-extract` puts the install's `U8SHAPES.FLX`
  and `GLOB.FLX` there by default. Older extractions in the current folder
  are not read; the map commands extract again on first use.
- U7 `gamedat` should usually point at Exult's initialized runtime copy when
  available.
- U7 mod `saves` is discovered by scanning the mod profile root recursively for
  `.sav` files and choosing the folder with the most saves.
- A fully annotated template is available in
  [titan.toml.example](titan.toml.example).
- Full config details are in
  [cli_reference.md#configuration-titantoml](cli_reference.md#configuration-titantoml).

Inspect the active config:

```bash
titan config
titan config --edit
```

---

## Library Use

TITAN can also be imported as a Python library. U8 modules live under
`titan.u8`; U7 modules live under `titan.u7`; U6 modules live under
`titan.u6`; early U9 modules live under `titan.u9`. The old top-level U8
modules (`from titan.shape import U8Shape`, `titan.palette`, `titan.map`, ...)
still work but are deprecated and warn on import; `from titan import U8Shape`
keeps working without a warning.

```python
from titan.u7.flex import U7FlexArchive
from titan.u7.palette import U7Palette
from titan.u7.shape import U7Shape

archive = U7FlexArchive.from_file("SHAPES.VGA")
shape = U7Shape.from_data(archive.get_record(150))
palette = U7Palette.from_file("PALETTES.FLX")
shape.to_pngs(palette)[0].save("shape_150_frame0.png")
```

---

## Supported File Families

| Family | Ultima 8 | Ultima 7 / Exult | Ultima Online Classic |
|---|---|---|---|
| Archives | `*.FLX`, speech FLX archives | Flex/VGA archives, Exult ZIP/FLEX saves | UOP plus MUL/IDX pairs where used by the Classic Client |
| Shapes and art | `U8SHAPES.FLX`, `U8FONTS.FLX`, `U8GUMPS.FLX` | `SHAPES.VGA`, `FACES.VGA`, `GUMPS.VGA`, `SPRITES.VGA`, `POINTERS.SHP`, generated font shapes | `art*`, `gumpart*`, `texmaps`, `light`, `fonts`, legacy `anim*.mul/idx` |
| Palettes and colors | `U8PAL.PAL`, `XFORMPAL.DAT` | `PALETTES.FLX` | `hues.mul`, `radarcol.mul` |
| Audio | `SOUND.FLX`, `MUSIC.FLX`, `E*.FLX` / `G*.FLX` | `ADLIBMUS.DAT`, `MT32MUS.DAT`, `ENDSCORE.XMI`, `INTROSND.DAT`, `U7SPEECH.SPC` | `sound*` effects |
| Maps | `FIXED.DAT`, `GLOB.FLX`, `NONFIXED.DAT`, `U8SAVE.000` | `U7MAP`, `U7CHUNKS`, `U7IFIX*`, `SHAPES.VGA`, `gamedat/u7ireg*` | Not yet |
| Type and object data | `TYPEFLAG.DAT`, `GUMPAGE.DAT` | `TFA.DAT`, `SHPDIMS.DAT`, `WGTVOL.DAT`, `OCCLUDE.DAT`, `npc.dat`, `schedule.dat`, `flaginit` | `tiledata.mul`, `animdata.mul`, `.def`, multis |
| Text | `ECREDITS.DAT`, `QUOTES.DAT` | Selected Exult save/runtime metadata | `Cliloc.*`, speech/skills/system text files |

---

## Game Files

TITAN requires the original game files. You must own a legitimate copy of the
games. `titan setup` reads where Steam, GOG, EA, Heroic, Lutris and Windows
installers put them,
then checks common GOG, EA/Origin, manual, Pentagram, ScummVM and Exult paths
and any `[search] folders` you list.

Typical GOG, EA/Origin, manual, ScummVM/Pentagram, and Exult folders are
auto-detected where possible. If setup cannot find a game, enter the game's
base folder manually when prompted.

---

## Documentation

- [CLI reference](cli_reference.md)
- [Dialogue web README](src/titan/dialogue/websrc/READMEd.md)
- [Annotated config template](titan.toml.example)
- [Font credits](FONTS_CREDITS.md)
- [Third-party notices](THIRD_PARTY_NOTICES.md)

---

## Credits

TITAN uses the following excellent open-source tools:

- [LeRF](https://github.com/ddlee-cn/LeRF-PyTorch) by Jiacheng Li, Chang Chen,
  et al. Adaptive downscaling and geometric transforms are powered by LeRF's
  official LUTs and NumPy implementation.

The `font-create` wizard ships six TrueType fonts for Ultima script systems.
It previews the mapped font, supports redoing font settings, and saves to a
separate shape or Exult patch destination. TOML recipes support the same
rendering options without prompts; see [font-create](cli_reference.md#u7-font-create).
See [FONTS_CREDITS.md](FONTS_CREDITS.md) for full attribution and licensing
details.

For artwork, `titan u7 shape-create` guides PNG conversion through the U7 main
palette, preview and redo, then saves a shape, a FLX/VGA archive, or both. It
supports frame folders, optional comparison PNGs, flats, sparse mod patches,
safe slot allocation and repeatable TOML recipes. See
[shape-create](cli_reference.md#u7-shape-create).

---

## License

MIT

TITAN also distributes a modified `fold` component derived from the Pentagram
project as part of dialogue tooling. That component is licensed under
**GNU GPL v2 or later** and is **not** covered by TITAN's MIT license.

See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) and
`src/titan/third_party/fold/` for attribution, license scope, source mapping,
build entry points, and bundled GPL license text.

**Ultima** (Copyright 1981-1999, Electronic Arts)

This fan-made tool requires a legitimate copy of the original games:
[Ultima 8](https://www.gog.com/en/game/ultima_8_pagan) and
[Ultima 7](https://www.gog.com/en/game/ultima_7_complete). This project is not
affiliated with Electronic Arts. All rights to Ultima remain with Electronic
Arts.
