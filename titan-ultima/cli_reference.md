# TITAN CLI Reference

**TITAN** – Tool for Interpreting and Transforming Archival Nodes  
Command-line reference for all `titan` subcommands.

---

## Global options

These flags apply before any subcommand:

| Flag | Short | Description |
|------|-------|-------------|
| `--version` | | Print version and exit; mentions a newer release on PyPI (checked at most daily; `TITAN_NO_UPDATE_CHECK=1` turns it off) |
| `--config FILE` | `-c` | Path to a `titan.toml` config file. Auto-detected from `./titan.toml` → `~/.config/titan/` → `%APPDATA%\titan\` if not given |
| `--help` | `-h` | Show help and exit |

```
titan [--config FILE] <command> [options]
```

---

## CLI layout

TITAN organises commands into **game-specific sub-apps** and **shared
(game-agnostic) root commands**:

```
titan <shared-command>          # Flex archives, XMIDI music, config/setup
titan dialogue <command>        # U8 dialogue web pipeline + local viewer
titan akalabeth <command>       # Akalabeth: World of Doom for DOS
titan u1 … u5 <command>        # Ultima I to V for DOS; u3 also has the NES map conversion
titan u5laz <command>           # Ultima V: Lazarus (the Dungeon Siege remake)
titan uw1 <command>             # Ultima Underworld: The Stygian Abyss
titan uw2 <command>             # Ultima Underworld II: Labyrinth of Worlds
titan u8 <command>              # Ultima 8: Pagan
titan u7 <command>              # Ultima 7: The Black Gate / Serpent Isle
titan u6 <command>              # Ultima 6: The False Prophet
titan se <command>              # Savage Empire (Worlds of Ultima)
titan md <command>              # Martian Dreams maps, actors, saved state and text
titan u9 <command>              # Ultima 9: Ascension
titan uo <command>              # Ultima Online Classic Client
```

> **Backward compatibility:** The old root-level U8 commands (e.g.
> `titan shape-export`) still work as hidden, deprecated aliases that
> forward to `titan u8 shape-export`. They are not shown in `--help`
> but remain functional.

### Option names

Options mean the same thing in every game:

| Option | Meaning |
|---|---|
| `-g`, `--game-dir DIR` | The game's install folder (falls back to `[<game>.game] base`) |
| `--save SAVE` | A save to read: a slot, save file or save folder, as each game takes it |
| `-o`, `--output FILE` | One output file |
| `-o`, `--output-dir DIR` | A folder of output files |
| `--format FORMAT` | Output format, e.g. `text`, `json`, `csv` |

Contributors adding commands: see [CLAUDE.md](CLAUDE.md) for the full checklist and the tests
that enforce it.

Where a default export folder is listed as `<data folder>/<game>/exports/<command>`,
`<data folder>` is titan's data folder: `%LOCALAPPDATA%\Titan` on Windows,
`~/.local/share/titan` elsewhere, or `TITAN_DATA` when set (`titan config` shows it).
Commands print the folder they wrote to.

### Errors and exit codes

titan prints its own errors as one `ERROR:` line (with a hint for setup
problems) and exits with a status that says what kind of problem it was:

| Status | Meaning |
|---|---|
| `0` | Success |
| `1` | A reported error that isn't one of the kinds below, usually a bad option value |
| `2` | Bad command-line arguments |
| `65` | An input file isn't in the expected format, or is damaged |
| `66` | A file that should exist doesn't |
| `69` | Not supported here (format variant, or an optional library isn't installed) |
| `70` | A bug in titan; the traceback is printed. Please report it |
| `73` | An output already exists; pass the command's `--force` / `--replace` to overwrite it |
| `74` | The system couldn't read or write a file |
| `78` | titan isn't set up for this: no install configured, a missing configured path, or an invalid `titan.toml` |
| `130` | Cancelled: Ctrl+C, or a wizard's input ended before it finished. Choosing a wizard's Quit is `0` |

A command reports these whether the error reaches titan's top level or the
command prints it itself.

Front ends can set `TITAN_RESULTS_FILE` to a path; titan then writes a JSON
document there when the command ends, `{"outputs": [...], "exit_code": N}`,
listing what the command wrote: its output file, or its output folder followed
by the files written into it during the run (up to 2000; a larger export lists
only the folder). Only paths that exist when the command ends are listed.

Older spellings still work, so existing scripts keep running; `--help`
shows only the new names:

| Old spelling | Now | Where |
|---|---|---|
| `--gamedir` | `--game-dir` | U6, Savage Empire, Martian Dreams, UW1, UW2 |
| `--savegame` | `--save` | Savage Empire, Martian Dreams |
| `--nonfixed` | `--save` | U8 (U9's `--nonfixed` is a region file and is unchanged) |
| `--gamedat` | `--save` | U7 commands that read a GAMEDAT folder or Exult save |
| `--output` | `--output-dir` | Commands that write a folder of files (`-o` is unchanged) |
| `--output-root` | `--output-dir` | `u7 map-create`, `u3 map-create` |
| `--json` | `--format json` | `uw1 texture-info`, `uw2 map-verify`, `uw2 shape-info`, `u7 save-list` |
| `--json FILE` | `--output FILE` | `u9 save-check` |

---

## Config-aware commands

The four U8 map commands (`u8 map-render`, `u8 map-render-all`, `u8 map-sample`,
`u8 map-sample-all`) accept path arguments that are **optional on the command
line** — they fall back to values from `titan.toml` if present.

Config-aware arguments: `--fixed`, `--shapes`, `--globs`, `--palette`,
`--typeflag`, `--save`.

CLI flags always win over config values. If a required path is missing from
both the command line and the config, TITAN prints an error pointing to
`titan setup`.

Whole-map renderers share `--resolution full|75|50|25`: the output size in percent
of full resolution. A whole map defaults to `25` (full-size maps run to tens of
thousands of pixels); a crop (`--region`, a U7 superchunk) defaults to `full`. File
names say the size (`map_004_iso_classic_25pct.png`). It applies to `u6`, `se`, `md`,
`u7` and `u8 map-render`, `u8 map-render-all`, `uw1` and `uw2 map-render`, `uo map-export`,
and `u9 map-render`/`map-atlas` (whose presets are pixels per cell). The minimap
samplers keep their `--scale`, and fixed-size views their `--size`.

`titan config` ends with any problems in titan's config (a copy that shadows
your main config, entries only an older setup wrote, a game folder that is gone,
other paths that no longer resolve), each with its fix. `titan config --fix` applies the automatic ones:
a shadowing copy is renamed to `.old`, an edited file is backed up to `.bak`
first, and nothing is deleted. A `[u7bg]` base whose files are Serpent Isle's (or
a `[u7si]` base with the Black Gate's) is replaced with the right install when
titan finds one; otherwise the report says what to do.

A `titan.toml` that isn't valid TOML, or has something else where titan reads a
section or a text (`u6 = 5`), stops every command with exit status 78 and names
the entries to correct.

`titan setup` also extracts what U8's maps read (`U8SHAPES.FLX` into `shapes/`,
`GLOB.FLX` into `globs/`) into titan's data folder when those are empty, so the
first render doesn't have to.

U6, Savage Empire and Martian Dreams commands that accept `-g`/`--game-dir` are
config-aware the same way, falling back to `[u6.game] base`, `[se.game] base` or
`[md.game] base` (all written by `titan setup`).

UO commands accept an optional `client` argument. If omitted, they fall back
to `[uo.game] base` in `titan.toml`.

UW1 and UW2 commands accept `-g`/`--game-dir`. If omitted, they use their
respective `[uw1.game] base` or `[uw2.game] base` setting (written by
`titan setup`).
Bare names such as `OBJECTS.GR` resolve below install's `DATA` directory.

See [Configuration (titan.toml)](#configuration-titantoml) below.

---

## Akalabeth commands (`titan akalabeth`)

*Akalabeth: World of Doom* in its version for DOS, which GOG sells (1.02). The commands read the
game's folder from `titan.toml` (`titan setup` finds it) or `-g`:

```toml
[akalabeth.game]
base = "C:/Ultima/Akalabeth - World of Doom"
```

The game has no maps in its files. Whoever makes a new character types a *lucky number*, and the game
makes the world and the dungeon from it: the same number always gives the same ones. titan makes them
in the same way, from the number in your saved game, or 7 if there is none. The program `AK.EXE` has
the game's pictures, which it draws line by line, most of its texts and the letters; titan reads all
of these from your copy.

Besides the commands here, the group has those of any game for [archives](#archives-of-any-game),
[sprites](#sprites-of-any-game), [tiles](#tiles-and-textures-of-any-game),
[fonts](#fonts-of-any-game), [music](#sounds-speech-and-music-of-any-game),
[objects](#objects-containers-and-eggs-of-any-game),
[monsters](#people-schedules-and-monsters-of-any-game),
[goods, spells and places](#object-types-and-places-of-any-game),
[saves](#saves-and-flags-of-any-game) and
[texts](#books-names-conversations-and-scripts-of-any-game).

### `akalabeth map-list` and `map-render`

```
titan akalabeth map-list [-g DIR] [--format json]
titan akalabeth map-render [--map world|dungeon|all] [--part N] [--lucky-number N | --save SAVE]
                           [--resolution full|75|50|25] [--no-people]
                           [--grid] [--grid-size N] [-o DIR] [-g DIR]
```

There are two maps: the `world`, 21 by 21 squares, and the `dungeon`. All the entrances in a world
lead into the same dungeon. It has no bottom; titan draws the first ten levels, and the last new
monster is on the ninth.

| Option | Meaning |
|--------|---------|
| `--map NAME` | `world` (default), `dungeon`, or `all` for both |
| `--part N` | Only this level of the dungeon, 1 to 10 |
| `--lucky-number N` | Draw the world and dungeon of this number. May be negative |
| `--save SAVE` | Draw those of this save: a `PLAYER.U0`, or the folder it is in. Not with `--lucky-number` |
| `--no-people` | Leave out the monsters, and the cross where you are (without a save: where a new character starts) |
| `--resolution`, `--grid`, `--grid-size N`, `-o` | As for [`map-render`](#map-render) of Ultima I to V |

The monsters are where they are when you come down a ladder; then they move. The plans of the dungeon
have signs of titan's own, with a legend, as the game only shows it from inside.

```bash
titan akalabeth map-render --map all
titan akalabeth map-render --lucky-number 1234 --grid --grid-size 5
titan akalabeth map-render --map dungeon --part 3 --no-people
```

### `akalabeth palette-export`

```
titan akalabeth palette-export [--palette vga] [--swatch-size N] [-o DIR]
```

Write the 256 colours of a VGA card as a PNG and a text file. The game sets none of its own: the world
is in colour 11, and each level of the dungeon has the next colour from 31 on.

---

## Ultima I to V commands (`titan u1` to `titan u5`)

The DOS versions of the first five games. The commands are the same in each group, and read the
game's folder from `titan.toml` (`titan setup` finds it) or `-g`:

```toml
[u4.game]
base = "C:/Ultima/Ultima4"
```

`u3` also has [`map-create`](#u3-map-create), which makes an Ultima VII map of the NES version's
Sosaria or Ambrosia. It needs no Ultima III, but Serpent Isle for the terrain. *Ultima V: Lazarus* is a game of
its own, [`u5laz`](#ultima-v-lazarus-commands-titan-u5laz).

Besides the commands here, the groups have those of any game for
[sprites](#sprites-of-any-game), [tiles](#tiles-and-textures-of-any-game),
[story pictures](#story-pictures-of-any-game), [gumps](#gumps-of-any-game) (`u4`, `u5`) and
[fonts](#fonts-of-any-game) (`u3`, `u4`, `u5`).

### `map-list`

```
titan u1|u2|u3|u4|u5 map-list [-g DIR] [--format json]
```

List the game's maps by the names `map-render` takes.

| Group | Maps |
|-------|------|
| `u1` | `world`; `castle:1`, `castle:2` and `town:1` to `town:8`, which the 8 castles and 32 towns share (the list says which is whose). Dungeons are made from random numbers as one enters, so the files have none |
| `u2` | Named after their files: `x20` is the Earth where the game starts, `x23` a castle there, `g30` Mars. The letter is `x` for the Earth or `g` for a planet, the first digit the time or the planet, the last the kind of place: 0 the surface, 1 a village, 2 a towne, 3 a castle, 4 a tower, 5 a dungeon |
| `u3` | `sosaria`, `ambrosia`, the towns and castles by the names of their files, `dungeon:mine` and so on, `battlefields` |
| `u4` | `britannia`, the towns and castles, `dungeon:deceit` to `dungeon:abyss`, `rooms:deceit` and so on, `battlefields` |
| `u5` | `britannia`, `underworld`, the towns, huts, castles and keeps, `dungeon:deceit` to `dungeon:doom`, `rooms:deceit` and so on (Despise has none), `battlefields`, `scenes` (shrines, the chamber of the Codex and other places with a map of their own) |

### `map-render`

```
titan u1|u2|u3|u4|u5 map-render [--map NAME] [--part N] [--resolution full|75|50|25]
                                [--graphics ega|cga] [--no-people] [--hour H]
                                [--grid] [--grid-size N] [-o DIR] [-g DIR]
```

Draw maps as PNG with the game's own tiles, one image for each: all floors or levels beside each other.

| Option | Meaning |
|--------|---------|
| `--map NAME` | A map of `map-list`, or `all` (default: the world) |
| `--part N` | Only this floor, level or room of the map, counted from 1 |
| `--resolution` | Output size in percent of full size (default: `full`; the largest world has 4096x4096 pixels) |
| `--graphics ega\|cga` | Whose tiles to draw with (default: `ega`). Not in `u2` and `u3`, which have CGA tiles alone |
| `--no-people` | Leave out people, monsters and things, and show what is under them |
| `--hour H` | `u5`: put people where their day has them at this hour, 0 to 23 (default: 12) |
| `--grid`, `--grid-size N` | Draw a line every N tiles with the coordinates (default: 8) |
| `-o`, `--output-dir DIR` | Output directory (default: `<data folder>/<game>/exports/map-render`) |

These games show their dungeons from inside and have no picture of them from above. Titan draws plans
with signs of its own, and a legend that says what they mean: ladders, doors and secret doors, chests,
fountains and what they do, traps, fields, what is written on walls, and the numbers of rooms, which
are the parts of `rooms:<dungeon>`.

```bash
titan u5 map-render --map britain --hour 22       # Britain at night
titan u4 map-render --map dungeon:abyss
titan u4 map-render --map rooms:abyss --part 7
titan u2 map-render --map all --resolution 50 -o maps/
```

### `palette-export`

```
titan u1|u2|u3|u4|u5 palette-export [--palette NAME] [--swatch-size N] [-o DIR]
```

Write the colours the game is drawn in as a PNG and a text file each: `ega` (`u1`, `u4`, `u5`), `cga`,
`cga-bright`, and `title`, what Ultima I makes of the 16 colours for its title picture. They are the
graphics card's, not the game's, so there is nothing to read them from and `-g` isn't needed.

---

## Ultima V: Lazarus commands (`titan u5laz`)

*Ultima V: Lazarus* is a fan remake that plays on the first Dungeon Siege, so
an install is two folders. `titan setup` finds and records both:

```toml
[u5laz.game]
base = "G:/SteamLibrary/steamapps/common/Dungeon Siege 1"   # DungeonSiege.exe is here

[u5laz.paths]
lazarus = "u5ll/Lazarus"   # relative to base, or a full path such as "C:/Lazarus"
```

Without a `lazarus` setting, titan looks in `<base>/u5ll/Lazarus`,
`<base>/Lazarus`, then `Lazarus` at the top of each drive, and prefers a
complete copy. It recognizes Lazarus by its files, not the folder's name.

### `u5laz lazarus-check`

```text
titan u5laz lazarus-check [-g DIR] [--format json]
```

Check the files Lazarus needs. `-g` takes the Dungeon Siege folder or the
Lazarus folder; the default is the configured install.

| Status | Meaning |
|---|---|
| `verified` | Identical to Lazarus 1.20 or Dungeon Siege build 1486 (`DS1-1486`) |
| `unrecognized` | Readable, but from another build |
| `present` | Readable; titan has no known hash for this file |
| `missing` | Not there (`DevLogic.dsres` and the campaign maps are optional) |
| `invalid` | Not a Dungeon Siege tank |

The exit status is 65 when a needed file is missing or invalid. An
`unrecognized` file doesn't fail the check, but if it's `DungeonSiege.exe`,
patches made for build 1486 must not be applied to it. In JSON,
`engine_build` and `lazarus_release` are null unless the files are exactly
those releases.

The report also shows the game's `Documents/Dungeon Siege` folder (settings and
saves). Dungeon Siege creates it when first started.

### `u5laz font-inspect` and `u5laz font-compare`

```text
titan u5laz font-inspect STOCK.raw --fonts-gas fonts.gas --format json
titan u5laz font-compare STOCK.raw REMASTER.raw --scale 2 --fonts-gas fonts.gas -o checks
```

Both read the same stock layout as `font-remaster`, including optional
`--fonts-gas`, `--line-height` and `--first-char`. The inspection JSON has
hexadecimal byte keys, top-down cell coordinates, advances, nonzero alpha
counts, solid 2×2 block counts and eight-connected ink components. Accents
and punctuation can have several components. These counts guide visual review.

Comparison scans the candidate using the scaled stock line height and the
same starting byte. It checks physical dimensions, coverage, cell positions,
advances, visible candidate markers and loss of all ink in a previously
visible glyph. A mismatch returns invalid-data. For readable inputs,
`comparison.json` records both reports and any differences. `sampling.png`
simulates point and bilinear filtering at 1×, 1.5× and 2×. It cannot verify
the game's texture selection, character identity or pixel alignment.

### `u5laz font-remaster`

```text
titan u5laz font-remaster STOCK.raw --font family.ttf [--fonts-gas fonts.gas] [--scale 2] -o work
titan u5laz font-remaster STOCK.raw --glyph-dir work/glyphs [--fonts-gas fonts.gas] [--scale 2] -o work
```

Use a Dungeon Siege `ipaR8888` font RAW with magenta cell markers, such as
12p Copperplate Light from `Objects.dsres` (`art/bitmaps/gui/fonts`). Give
both passes the original texture, scale and layout. Choose a separate output
folder. A plain image without markers cannot supply the advances.

When available, give `--fonts-gas` the extracted `ui/fonts/fonts.gas`. Titan
matches the RAW to a font by its `texture` field. It reads `height` and
`startrange` and warns if the scanned range disagrees with `endrange`.
Without that file Titan infers the line height from marker spacing and
starts at byte 32. For a single band it assumes the full texture height.

| Override | Meaning in the original 1× texture |
| --- | --- |
| `--line-height` | Scan every Nth row starting at the visual top. Overrides GAS height. |
| `--first-char` | First Windows-1252 byte, overriding GAS startrange. |
| `--cap-height` | Capital or digit ink height in pixels. |
| `--baseline` | Distance from the cell top to the first row below capital ink. |

For example, the stock 30p numbers font takes `--first-char 48 --line-height 31`.
Titan reads the capital metrics from H when possible, then tries other letters,
digits or the first visible glyph. It uses a and b to distinguish small capitals
from ordinary lowercase. It fits the replacement to each advance and chooses
the closest hinted size for lowercase a. At 2× the 12p Copperplate Light targets
14-pixel capitals and 12-pixel small capitals. Missing glyphs use enlarged stock
ink converted to black and white. Titan lists their Windows-1252 bytes in hex.

Titan pads incomplete final bands to a full line and reports the extra rows.
It preserves the measured cells even when a GAS range extends beyond them.
Check those character mappings before installing. The integer scale starts
at 2. Output is limited to 65,535 pixels per dimension, 16,777,216 pixels
total and a 1,024-pixel line height.

Edit the masks in `work/glyphs` at their native size. For example, `48.png`
is H and `68.png` is h. White is ink and black is empty.
Use an opaque pencil with smoothing off. A one-bit raster can have strokes
several pixels wide, so check stems and crossbars at high zoom. Keep the
top-right pixel black for the engine marker. The draft command refuses to
overwrite an existing glyph folder.

The second command reads every mask, restores the stock row shading and
writes the enlarged RAW (512×256 for a 256×128 font at 2×) under its original
name, plus `preview.png`. The mask folder is left alone. The game draws the
remastered font at the original size only with help: something must divide
the font's measurements by the scale and enlarge the interface (in U5LL, its
2× font fix with sharp 2× interface scaling, and line height 26 in
`fonts.gas`). Titan does not install the files.

### `u5laz region-list`

```text
titan u5laz region-list [-g DIR] [--format json]
```

List the 94 regions of the Lazarus map with their layer and, where the designers
gave one, a title: `ow-*` is the overworld, `uw-*` the Underworld, and the rest are
dungeons, shrines and other separate places.

### `u5laz map-render`

```text
titan u5laz map-render [--layer overworld|underworld] [--region NAME[,NAME...]]
                    [--view top|south] [--resolution full|75|50|25]
                    [--no-objects] [-o FILE.png] [-g DIR]
```

Draw the map, north up: terrain, buildings, and what stands there (trees, crops,
furniture, doors, signs, ships, items on the ground). `--no-objects` leaves only
the terrain and buildings. Without `--region` it draws a whole layer
(`overworld` by default). `--view south` looks from the south at an angle.

```bash
titan u5laz map-render                             # the overworld at 25%: 3690x3630
titan u5laz map-render --region ow-20 --view south # Lord British's castle
titan u5laz map-render --layer underworld
titan u5laz map-render --region uw-4,uw-5          # two regions that make one cave
```

| | Full size | Default |
|---|---|---|
| Whole layer | 6 pixels per metre (overworld 14760x14520) | `25` |
| `--region` | 16 pixels per metre | `full` |

The longer edge is at most 16384 pixels. The overworld takes about a minute and
a half and needs several GB of memory.

- The Lazarus overworld repeats: walk far enough east and you return from the west.
  The picture is one copy, cut through open sea. `--view south` looks under the water
  at the cut, so it also draws 40 m of the northern sea again along the south edge.
- The Underworld is six caves whose terrain never connects. They are placed side by
  side, so the distances between them mean nothing. For more detail draw them one by
  one: `uw-1`, `uw-2`, `uw-3`, `uw-4,uw-5`, `uw-6` and `uw-7`.
- People, monsters, decals, effects, mist and the game's baked lighting aren't drawn. The
  spots to click for sailing, docking and climbing are left out too.

Needs the optional `trimesh`, `pyvista` and `vtk` packages.

### `u5laz map-export-glb`

```text
titan u5laz map-export-glb [--layer overworld|underworld] [--region NAME[,NAME...]]
                        [--no-objects] [-o FILE.glb] [-g DIR]
```

Write the same map as one textured 3D scene for Blender and other viewers. One
unit is a metre, Y is up and north is -Z. The whole overworld is about 760 MB
(290 MB with `--no-objects`); a region is up to about 50 MB. Needs the optional `trimesh` package.

## Ultima Underworld commands (`titan uw1`)

All commands accept `-g`/`--game-dir`: the install's folder or its `DATA` folder. Without
it they use `[uw1.game] base` from `titan.toml`.

`F*.TR` archives contain floor and ceiling textures, `W*.TR` archives wall textures. Each
is there in two sizes, under the same numbers.

The map commands draw the nine levels of `LEV.ARK`, numbered as the game does: 1 to 8 are
the Stygian Abyss, 9 is the Ethereal Void, where the game ends. They draw as those of
[Ultima Underworld II](#ultima-underworld-ii-commands-titan-uw2) do and have the same
options, described there.

### `uw1 map-render`

```text
titan uw1 map-render [--level N ...] [--resolution full|75|50|25] [-o DIR] [--tick N]
    [projection and display options] [-g DIR]
```

Draw levels from above as a cutaway (default: level 1): floors, walls, doors, what hangs on the
walls (stairs, windows, banners, signs, levers), bridges and what lies about. `--no-objects`,
`--no-models`, `--no-doors`, `--no-flat-objects` and `--no-bridges` leave parts out.

```powershell
titan uw1 map-render --level 1 --level 2 --resolution full -o uw1_maps/
```

### `uw1 map-3d-render`

```text
titan uw1 map-3d-render [--level N ...] [--region x1,y1,x2,y2] [--view VIEW ...]
    [--size N | --width N --height N] [--include-ceilings] [--no-sprites]
    [quality options] [-o DIR] [-g DIR]
```

Draw levels, or a part of one, in 3D, with the furniture from `UW.EXE`. Views, framing and
quality options are those of [`uw2 map-3d-render`](#uw2-map-3d-render).

### `uw1 map-stack`

```text
titan uw1 map-stack [--max-levels N] [--view VIEW ...] [--stack-gap F]
    [--stagger-x F] [--stagger-y F] [--include-ceilings] [--include-sprites]
    [quality options] [-o DIR] [-g DIR]
```

Draw the eight levels of the Abyss in one picture, one below the other.

### `uw1 map-3d-export`

```text
titan uw1 map-3d-export [--level N] [--region x1,y1,x2,y2] [--include-ceilings]
    [--no-sprites] [--model-scale SCALE] [--sprite-scale SCALE] [--tick N] [--z-scale F]
    [-o DIR] [-g DIR]
```

Write a level as a textured GLB file for Blender and other viewers, with a named node for each
thing placed on it, and a JSON list of them. Requires `trimesh`.

### `uw1 map-grid`

```text
titan uw1 map-grid [--level N ...] [--tile-size N] [--margin N] [--background #RRGGBB]
    [--grid-label-step N] [--coordinate-mode display|raw|both] [--no-solid-labels]
    [-o DIR] [-g DIR]
```

Draw levels as a flat grid of tiles with their coordinates.

### `uw1 map-extract`

```text
titan uw1 map-extract [--level N ...] [-o DIR] [-g DIR]
```

Write levels (default: all) as `level_001.json` to `level_009.json`: tiles, objects, textures and
animations. In `texture_floor` and `texture_ceiling_runtime`, a number from 256 on is a floor: 256 is the
first texture of `F32.TR`. Smaller numbers are walls, of `W64.TR`.

### `uw1 texture-info`

```text
titan uw1 texture-info [-g DIR] [--format json]
```

Print the archive name, resolution, and number of texture records. `--format json`
includes each texture ID and byte offset.

### `uw1 texture-export`

```text
titan uw1 texture-export -o DIR [-g DIR] [--scale N] [--contact-sheets]
```

Export all floor/ceiling and wall records as PNG. The command uses palette 0
from `PALS.DAT`, adds descriptions from `STRINGS.PAK` when available, and
writes `textures_manifest.csv` plus `textures_manifest.json`. `--scale` uses
nearest-neighbour enlargement; `--contact-sheets` adds one sheet per archive.

```powershell
titan uw1 texture-export -g "C:/UW1" -o uw1_textures/ --contact-sheets
```

### `uw1 palette-export`

```text
titan uw1 palette-export [PALS.DAT] [--index N | --all] [--swatch-size N] [-o DIR] [-g DIR]
```

Export one 256-colour palette from `PALS.DAT` (default: palette 0), or every one
with `--all`, as a PNG swatch grid plus text. Without a file it reads the
configured install's.

## Ultima Underworld II commands (`titan uw2`)

Native UU2 support covers `LEV.ARK` map extraction and verification, U7-style
cutaway map rendering, palettes, terrain and `.GR` shape archives,
`STRINGS.PAK` texture descriptions and per-level texture usage, common object
render metadata, animation frame descriptors, and standalone rendering/export of
built-in `UW2.EXE` polygon models. NPC animation archives and special model
classes such as doors and bridges are not yet exposed by standalone 3D
commands.

All commands accept `-g`/`--game-dir`; it may point at install root or its
`DATA` directory. `[uw2.game] base` supplies same value from `titan.toml`.

### `uw2 map-extract`

```text
titan uw2 map-extract -o DIR [--slots N ...] [--write-decoded-blocks] [-g DIR]
```

Decodes selected `LEV.ARK` slots (all available slots by default) into level
JSON, including tiles, object chains, texture mappings, automap records, map
notes, `DL.DAT` lighting, `TERRAIN.DAT`, and `SHADES.DAT`. Output matches the
data contract used by the original `uuw2data/scripts` renderers.

### `uw2 map-verify`

```text
titan uw2 map-verify [--format json] [-o FILE] [-g DIR]
```

Smoke-checks `LEV.ARK` before a longer extract or render: confirms the 320-block
table, checks each populated slot's map, texture-mapping, and automap block
sizes, decodes every populated slot through the normal level parser, and prints
the `0x7c06` marker histogram. Problems are collected and reported rather than
raised, so one malformed slot does not mask the rest of the archive. Exits
non-zero when any check fails, which makes it usable as a pre-flight gate.

```bash
titan uw2 map-verify -g "C:/UW2"
```

### `uw2 map-render`

```text
titan uw2 map-render [--slots N ...] [--resolution full|75|50|25] [-o DIR] [--workdir DIR]
    [--keep-intermediates | --reuse-workdir] [--tick N]
    [projection and display options] [-g DIR]
```

Reads `LEV.ARK`, `T64.TR`, `DOORS.GR`, `TMFLAT.GR`, `TMOBJ.GR`, `OBJECTS.GR`,
`ANIMO.GR`, `COMOBJ.DAT`, `OBJECTS.DAT`, and built-in geometry from `UW2.EXE`
directly into memory, then writes
only final U7-style cutaway PNG files. Ordinary object sprites and animated
effect overlays plus model-based furniture render from map object chains.
Verified `OBJECTS.GR` icons for tables, chairs, benches, chests, nightstands,
and other early model-class items render as background sprites, so loose food
and other objects remain above them. Stairs, passages, banners and windows, which are
squares with one of the level's wall textures, are drawn over the wall they hang on.
Bridges cover what is below them; `--no-bridges` leaves them out. The game also lowers
ceilings with bridges, as in the sewers. Those are never drawn here, and in 3D only with
`--include-ceilings`. Slot 0 is Castle Britannia;
its fountain combines item 302 from `OBJECTS.GR` with item 457's selected
`ANIMO.GR` frame.

```bash
titan uw2 map-render --slots 0 -g "C:/UW2" -o castle_maps/ --name-files --tick 1
```

`--tick` selects frames within each animation range. `--no-objects` suppresses
ordinary and animated sprites; `--object-scale` tunes their size. `--no-models`
suppresses model-class objects. `--model-style icons` is the default;
`--model-icon-scale` tunes those icons. `--model-style geometry` restores the
experimental `UW2.EXE` projection, with `--model-scale` controlling its size.
Native scale `1` is the default. Placed geometry uses UW2's clockwise
45-degree headings and executable model-origin pivots.
No extracted
files remain by default. `--keep-intermediates` writes diagnostic JSON and PNG
assets under `OUTPUT/_map_data` or `--workdir`; `--reuse-workdir` supports the
legacy extracted renderer path. Run `titan uw2 map-render --help` for all
projection, wall, lighting, fill, and debug-grid options.

### `uw2 map-grid`

```text
titan uw2 map-grid -o DIR [--slots N ...] [--tile-size N] [--margin N]
    [--background #RRGGBB] [--grid-label-step N]
    [--coordinate-mode display|raw|both] [--no-solid-labels] [--name-files]
    [-g DIR]
```

Renders a flat top-down diagnostic grid: one axis-aligned square per tile, with
no oblique projection and no wall height at all. Because a tile's screen box is
a pure function of its coordinates, anything out of place is a data problem
rather than a projection artefact, which makes this the view for checking tile
adjacency, diagonal cut corners, door headings, and coordinate conventions.

Floor textures are composited per tile and clipped to the floor triangle on
diagonals; solid tiles fill flat. White edges mark every side not shared with an
open neighbour, yellow marks a diagonal hypotenuse, and orange marks doors at
their in-tile offset and heading. `--coordinate-mode` selects the per-tile
label: `display` (`x,display_y`), `raw` (`x,raw_y`), or `both`.
`--no-solid-labels` labels only non-solid tiles.

```powershell
titan uw2 map-grid -g "C:/UW2" --slots 0 -o grids/ --grid-label-step 4 --no-solid-labels
```

### `uw2 map-3d-render`

```text
titan uw2 map-3d-render [--slot N ...] [--region x1,y1,x2,y2]
    [--view iso-ne|iso-nw|iso-se|iso-sw|low-ne|low-nw|top ...]
    [--size N | --width N --height N] [--model-scale SCALE]
    [--ceiling-source runtime|ua] [--z-scale F]
    [--zoom F] [--fit-margin F] [--supersample N] [--downsample-filter F]
    [--texture-filter linear|nearest] [--texture-scale N]
    [--backend pyvista|software|auto] [--name-files] [-o DIR] [-g DIR]
```

Builds textured 3D tile geometry directly from original archives, places
mapped `UW2.EXE` furniture as meshes, and places ordinary/ANIMO objects as
camera-facing textured billboards. `--region` uses inclusive raw tile bounds;
omitting it builds the full 64x64 level. `--slot` repeats to render several
levels with the same settings. Ceilings are omitted for external camera views
unless `--include-ceilings` is set. Default views are `iso-ne` and `top`.

```powershell
titan uw2 map-3d-render -g "C:/UW2" --slot 0 --region 17,46,22,52 `
    --view iso-ne --view top -o castle_dining_3d/
```

Framing and quality:

- `--size` sets a square image; `--width`/`--height` override either axis.
- `--zoom` above the default crops closer in; `--fit-margin` above `1.0` pulls
  back to leave framing around the map. Their default pair reproduces the
  framing the camera presets were tuned against.
- `--supersample N` renders at N times the requested size and downsamples with
  `--downsample-filter` (`lanczos`, `nearest`, or `box`).
- `--texture-filter nearest` with `--texture-scale 4` keeps the original 64x64
  art crisp instead of smoothing it, for an in-game pixel look. These improve
  sampling and framing only; they add no detail beyond the source art.

`low-ne` and `low-nw` share the isometric bearings with the camera dropped
towards the floor, so wall faces and ceiling clearance read instead of the plan.

`--ceiling-source` selects which ceiling-texture rule to use: `runtime` (the
runtime port's, the default) or `ua` for UnderworldAdventures' `mapping[32]`.
They disagree on every level, so this is the switch to reach for when
comparing Titan against another implementation.

Rendering normally uses PyVista/VTK. `--backend software` forces a
dependency-free Pillow fallback that paints each triangle in its texture's
average colour, back to front; `auto` (the default) uses PyVista when it is
importable and falls back with a warning when it is not. The fallback shows
layout and geometry, not textures.

### `uw2 map-stack`

```text
titan uw2 map-stack [--world SLUG ...] [--max-levels N] [--view VIEW ...]
    [--stack-gap F] [--stagger-x F] [--stagger-y F] [--include-ceilings]
    [--include-sprites] [quality options] [-o DIR] [-g DIR]
```

Renders each world's levels as one vertically stacked cutaway, first available
level on top and each lower level dropped by `--stack-gap`. `--world` filters
by slugified world name (`prison_tower`, `ice_caverns`, ...) and repeats;
`--max-levels` keeps only the first N levels of each world. `--stagger-x` and
`--stagger-y` slide lower levels sideways to expose overlaps. Ceilings and
object billboards are omitted by default so interiors stay readable, and the
same framing, texture, and backend options as `map-3d-render` apply.

```powershell
titan uw2 map-stack -g "C:/UW2" --world prison_tower --max-levels 4 -o stacks/
```

### `uw2 map-3d-export`

```text
titan uw2 map-3d-export --slot N [--region x1,y1,x2,y2]
    [--include-ceilings] [--no-sprites] [--model-scale SCALE]
    [--ceiling-source runtime|ua] [--z-scale F] [--name-files]
    [-o DIR] [-g DIR]
```

Exports same shared scene to textured GLB plus JSON manifest. Architecture is
grouped by terrain material. Each placed mesh or sprite retains slot/item data
and individually named GLB nodes; multi-material models use one named part per
material. Sprite items use crossed planes so they remain visible from external
viewer angles. Requires `trimesh`.

Castle dining-room validation crop:

```powershell
titan uw2 map-3d-export -g "C:/UW2" --slot 0 --region 17,46,22,52 `
    -o castle_dining_3d/
```

Specially handled classes are placed alongside ordinary furniture: bridges,
the `0x16D`-`0x16F` texture-map walls, `0x170`-`0x17F` wall controls, levers,
switches, and writing. Each records the texture it selected
(`texture_source`, `texture_index`, and for level-mapped materials
`texture_role`), plus `wall_mounted`, `removable_wall`, `trigger_link`, and
`enchanted` where they apply. Writing objects additionally carry
`writing_prefix` and `writing_text` decoded from `STRINGS.PAK`, so a sign's
readable message survives into the GLB manifest.

Doorways are composed rather than drawn as one mesh: each is a single object
holding separately named frame and panel parts, so an exporter can move the
leaf without touching the surround. Each records `door_open`,
`door_portcullis`, `door_secret`, `doordir`, `door_swing_degrees`, and
`door_lift`. Portcullis bars are reconstructed rather than decoded - `UW2.EXE`
has no portcullis model - so those objects report
`door_geometry: reconstructed`; all other doors report `decoded`.

Object Z is not guessed. Map `zpos` supplies base height. Native model Z stays
in map-height units while model X/Y uses `--model-scale`, which defaults to
native scale `1`. Castle table base 96, native tabletop height 10, and food at
zpos 106 therefore coincide. Titan also applies each model's `0x0078` placement
pivot before its clockwise heading rotation.

### `uw2 model-render`

```text
titan uw2 model-render [-o DIR] [--item ID ...] [--flags N] [--size N]
    [--view iso|front|side|top ...] [-g DIR]
```

Decodes selected polygon models directly from `UW2.EXE` and renders them
without loading a map. Flat faces use model palette entries from the
executable. UV-mapped faces use the item-selected image from `TMOBJ.GR`.
Default items are table `0x158`, chair `0x15c`, and shelf `0x169`; default
views are `iso` and `front`. Item IDs accept decimal or `0x` hexadecimal.
This command needs optional PyVista/VTK packages.

```bash
titan uw2 model-render -g "C:/UW2" -o model_renders/ \
    --item 0x158 --item 0x15c --view iso --view front
```

### `uw2 model-export`

```text
titan uw2 model-export [-o DIR] [--item ID ...] [--flags N] [-g DIR]
```

Exports each selected model to its own directory containing OBJ geometry, MTL
materials, optional `TMOBJ.GR` PNG texture, and `metadata.json`. Output root
also contains `manifest.json`. Omitting `--item` exports all 21 item IDs in
Titan's current built-in model mapping. Repeated `--item` values select a
subset. `--flags` selects dynamic painting, gravestone, pillar, or shelf
texture variants where applicable.

Exported vertices are relative to the executable model's `0x0078` placement
pivot. Metadata retains the raw origin vertex, adjusted placement origin, and
collision half-extents.

OBJ UV V-coordinates are flipped to match OBJ/OpenGL image origin. Textured
face commands `00A8`, `00B4`, `00CE`, `00A0`, and `00D2` use the selected
object texture; the constant `6` field in `00A8`/`00A0` is not a
`TMOBJ.GR` image index. Faces without bitmap art retain UU2 palette colors as
MTL diffuse materials.

```text
model_exports/
    manifest.json
    item_344_table/
        table_item_344_model_24.obj
        table_item_344_model_24.mtl
        tmobj_032.png
        metadata.json
```

Door frames, doors, bridges, levers, switches, writing, variable ceiling
height, and owner-controlled bed colors require special instance rules and
remain outside this first standalone batch exporter.

### `uw2 texture-catalog`

```text
titan uw2 texture-catalog -o DIR [-g DIR]
```

Writes `texture_catalog.json`: one entry per `T64.TR` texture ID with its
readable wall and floor descriptions decoded from `STRINGS.PAK` block 10, the
raw and cleaned forms of each, and the joined `TERRAIN.DAT` property word
(water, lava, stairs, grating, and similar). Wall descriptions are stored at the
texture's own string index and floor descriptions at `510 - texture_id`. Each
entry names the matching `textures/t64_###.png` produced by
`map-render --keep-intermediates`.

```bash
titan uw2 texture-catalog -g "C:/UW2" -o uw2_textures/
```

### `uw2 texture-usage`

```text
titan uw2 texture-usage -o DIR [--slots N ...] [--write-catalog] [-g DIR]
```

Reports where each named texture is actually used. For every requested slot
(all available slots by default) it writes
`level_###_texture_usage.json` listing each texture ID with its catalog
description, per-role counts, and the tile coordinates that use it as a floor,
wall, or ceiling. Both ceiling interpretations are reported side by side:
`ceiling_runtime` (the runtime port's rule) and `ceiling_ua`
(UnderworldAdventures' `mapping[32]`). A `texture_usage_summary.json` totals
each level. `--write-catalog` also emits `texture_catalog.json` alongside.

```bash
titan uw2 texture-usage -g "C:/UW2" -o uw2_usage/ --slots 0 --slots 24
```

### `uw2 palette-export`

```text
titan uw2 palette-export [PALS.DAT] [--index N | --all] [--swatch-size N] [-o DIR] [-g DIR]
```

Exports selected 256-color, 6-bit VGA palette as PNG swatch grid plus text;
`--all` exports every palette in the file.

### `uw2 shape-info`

```text
titan uw2 shape-info ARCHIVE.GR [-a ALLPALS.DAT] [--format json] [-o FILE] [-g DIR]
```

Lists declared/decoded image counts, bitmap encoding, dimensions, offsets,
and auxiliary palette index. `--format json` emits machine-readable metadata.

### `uw2 shape-export`

```text
titan uw2 shape-export ARCHIVE.GR INDEX [-p PALS.DAT] [-a ALLPALS.DAT]
    [--palette-index N] [--transparent-index N] [-o DIR] [-g DIR]
```

Exports one sparse archive index to RGBA PNG. Defaults: palette 0, transparent
index 0, `PALS.DAT`/`ALLPALS.DAT` beside configured game data.

Castle Britannia fountain proof:

```bash
titan uw2 shape-export OBJECTS.GR 302 -g "C:/UW2" -o fountain/
titan uw2 shape-export ANIMO.GR 6 -g "C:/UW2" -o fountain/
```

### `uw2 shape-batch`

```text
titan uw2 shape-batch ARCHIVE.GR [-p PALS.DAT] [-a ALLPALS.DAT] [--contact-sheet]
    [--palette-index N] [--transparent-index N] [-o DIR] [-g DIR]
```

Exports every non-empty GR slot. Also writes `<archive>_summary.json`.

### `uw2 terrain-export`

```text
titan uw2 terrain-export -o DIR [--contact-sheet] [--scale N] [-g DIR]
```

Exports every `T64.TR` terrain texture as `t64_###.png` plus a
`t64_summary.json`, matching the layout `texture-catalog` entries reference.
`--scale` upsamples with nearest-neighbour for pixel-art inspection, and
`--contact-sheet` writes a tiled `t64_contact_sheet.png`. `uw2 shape-batch`
takes the same `--contact-sheet` flag for GR archives; cells are sized to the
largest image so ragged archives such as `TMOBJ.GR` stay aligned.

```powershell
titan uw2 terrain-export -g "C:/UW2" -o uw2_terrain/ --contact-sheet --scale 4
```

### `uw2 object-info`

```text
titan uw2 object-info ITEM_ID [--comobj COMOBJ.DAT]
    [--objects OBJECTS.DAT] [-g DIR]
```

Prints one item's decoded `COMOBJ.DAT` render fields as JSON. IDs 448..463
also include `OBJECTS.DAT` animation start/end frames when available.

### `uw2 object-dump`

```text
titan uw2 object-dump [--comobj COMOBJ.DAT] [--objects OBJECTS.DAT]
    [-f json|csv] [-o FILE] [-g DIR]
```

Exports all 512 common-object records. Default output: `uw2_objects.json`.

---

## Shared commands (root level)

### Archives of any game

An archive is one file holding many entries: Flex (Ultima VII, VIII), FLX (IX), the
libraries of Ultima VI, Savage Empire and Martian Dreams, the Underworlds' ARK, Ultima Online's UOP,
Akalabeth's datafile and the tanks of Dungeon Siege, which Ultima V: Lazarus runs on. Two commands read them all.
They are in the `akalabeth`, `u5laz`, `u6`, `se`, `md`, `uw1`, `uw2`, `u7`, `u8`, `uo` and `u9` groups.

---

#### `archive-list`

List a game's archives and what each holds, or the entries of one.

```
titan <game> archive-list [file] [--archive-format F] [--format text|json]
titan u7 archive-list [file] [--game bg|si] [--mod MOD] ...
```

| Argument | Description |
|----------|-------------|
| `file` | An archive's path, or its name in the list. Without it, the game's archives are listed |
| `--archive-format F` | `flex`, `flx`, `library`, `library16`, `ark`, `uop`, `allegro` or `tank`. Titan finds this from the file, except for Ultima VI's plain libraries outside the game's folder |
| `--game bg\|si`, `--mod MOD` | `u7` only: which game (default `bg`), and a mod or Exult game whose archives come first |
| `--format text\|json` | Output format (default: `text`) |

Entries are listed with their number, their size in the file and, where the archive has
one or titan knows it, their name. Empty slots are left out. `Slots` is `-` when only
reading the whole file would tell.

**Examples**
```bash
titan u6 archive-list                    # BOOK.DAT, CONVERSE.A, ...
titan u7 archive-list --mod Keyring      # the mod's archives, then the game's
titan uo archive-list soundLegacyMUL.uop
```

---

#### `archive-extract`

Extract an archive's entries as they are stored, decompressed.

```
titan <game> archive-extract <file> [--entries LIST] [--archive-format F] [-o DIR]
titan u7 archive-extract <file> [--game bg|si] [--mod MOD] ...
```

| Argument | Description |
|----------|-------------|
| `file` | An archive's path, or its name in `archive-list` |
| `--entries LIST` | Entry numbers and ranges, e.g. `3,7-9` (default: all) |
| `--archive-format F`, `--game`, `--mod` | As for `archive-list` |
| `-o DIR`, `--output-dir DIR` | Output directory (default: a folder named after the archive under titan's exports) |

Files are named after the entry's number, so `flex-create` and `u9 flx-pack` can rebuild
the archive from them (all entries of a Flex also get the `_manifest.txt` that
`flex-create` uses), or after their path inside a tank or UOP. A damaged entry is reported
and the others are still written; the exit status is then 65.

**Examples**
```bash
titan uw2 archive-extract LEV.ARK
titan u9 archive-extract static/text.flx --entries 40-45 -o some_text/
```

---

### Sprites of any game

Sprites are the pictures of things, with their frames: objects and people, portraits,
effects, paper dolls. Two commands show and export them in every game's group, however a game stores them. They need the game's
folder in `titan.toml` (`titan setup`). The
[ground, walls and textures](#tiles-and-textures-of-any-game) and the
[windows, buttons and pointers](#gumps-of-any-game) have two commands each that work the same
way.

| Game | Sets |
|------|------|
| `akalabeth` | `creatures` (the monsters) and `things`, as one sees them from 1 to 5 steps away |
| `u1` | `creatures`, `vehicles` (and the player), `people`, `ships` and `fighters` (in space) |
| `u2` | `creatures` (and people), `dungeon-monsters` |
| `u3` | `creatures` (and people) |
| `u4` | `creatures` (people and ships too) |
| `u5` | `creatures` (and people), `dungeon-monsters`, `dungeon-things`; the last two also for CGA |
| `u5laz` | `items` (things in the inventory) |
| `u6` | `objects` (put together from the game's tiles), `portraits` |
| `se` | `objects`, `portraits` |
| `md` | `objects`, `portraits`, `figures` |
| `uw1`, `uw2` | `objects`, `portraits`, `creature-portraits`, `player-portraits`, `ghost-portraits` (UW2), `weapons`, `effects`, `figures`, `armour-male`, `armour-female` |
| `u7` | `objects`, `portraits`, `effects`, `figures` (paper dolls: Serpent Isle, some mods) |
| `u8` | `objects` |
| `uo` | `objects` (items) |
| `u9` | `items` (things in the inventory) |

---

#### `sprite-list`

List a game's sets of sprites, or the sprites of one.

```
titan <game> sprite-list [SET] [--format text|json]
titan u7 sprite-list [SET] [--game bg|si] [--mod MOD] ...
```

| Argument | Description |
|----------|-------------|
| `SET` | A set from the table above. Without it, the game's sets are listed with the file each is in |
| `--game bg\|si`, `--mod MOD` | `u7` only: which game (default `bg`), and a mod or Exult game whose sprites lie over the game's |
| `--format text\|json` | Output format (default: `text`) |

Sprites are listed with the game's own number, how many frames they have and, where titan
knows it, their name. Empty slots are left out.

---

#### `sprite-export`

Export a set of sprites as PNG images with transparency.

```
titan <game> sprite-export <SET> [--sprites LIST] [--palette NAME] [--sheet]
    [--scale N] [-o DIR]
titan u7 sprite-export <SET> [--game bg|si] [--mod MOD] ...
```

| Argument | Description |
|----------|-------------|
| `SET` | A set from the table above |
| `--sprites LIST` | Sprite numbers and ranges, e.g. `150,200-210` (default: all) |
| `--palette NAME` | Draw with another of the game's palettes, by name or number (default: the game's normal one). Not for `u5laz`, `uo` and `u9`, whose pictures have colours of their own |
| `--sheet` | All frames of a sprite in one image, lined up where the game places them |
| `--scale N` | Enlarge every pixel N times, 1-16 (default: 1) |
| `--game`, `--mod` | As for `sprite-list` |
| `-o DIR`, `--output-dir DIR` | Output directory (default: a folder named after the set under titan's exports) |

Files are named after the sprite and its frame (`0150_00.png`), or after the sprite with
`--sheet` (`0150.png`). `pictures.csv` beside them lists every file with its name, size and
anchor: the pixel the game puts on the thing's place, from the top left. A damaged sprite is
reported and the others are still written; the exit status is then 65.

**Examples**
```bash
titan u7 sprite-list objects --mod Keyring
titan u7 sprite-export objects --sprites 150,200-210 --palette night
titan u6 sprite-export portraits --scale 4 -o portraits/
titan u8 sprite-export objects --sprites 1 --sheet
```

---

### Tiles and textures of any game

What the ground, walls and 3D models are covered with, in every group but `u8`. Ultima VIII has none of its own: its ground is made of shapes.

| Game | Sets |
|------|------|
| `akalabeth` | `all` (the land) |
| `u1` | `all` (the land), `town`, `last-fight` |
| `u2`, `u3`, `u4` | `all` |
| `u5` | `all`, `dungeon-walls` |
| `u5laz` | `ground` (and buildings), `objects`, `people` (and creatures and armour), `effects` (and marks on the ground; floating words are stored mirrored) |
| `u6`, `se`, `md` | `ground` (the 256 tiles a map is made of, moving ones with all their frames), `all` (every tile, also the parts objects are put together from) |
| `uw1` | `walls`, `floors` (and ceilings), `walls-small`, `floors-small`, `doors`, `furniture`, `switches` |
| `uw2` | `walls` (floors too), `doors`, `furniture`, `switches` |
| `u7` | `ground` (8x8 pixels, up to 32 of a kind) |
| `uo` | `ground` (flat land), `slopes` (the textures sloping land is drawn with), `lights` |
| `u9` | `ground`, `objects` (the textures of 3D models), `map-N` (the ground of region N as one picture, cut into tiles named by their place) |

The sets of `u1`, `u4` and `u5` are for EGA; those with `-cga` at the end (`all-cga`) have the same for
CGA. `u2` and `u3` have CGA pictures alone.

Names are the game's own where it has them: Ultima Underworld describes its walls and floors,
and Ultima IX's textures are named after the things whose models use them. Textures of
Dungeon Siege and Lazarus have a name and no number, so `u5laz` numbers a set by name.

---

#### `tileset-list`

List a game's sets of tiles and textures, or what is in one.

```
titan <game> tileset-list [SET] [--format text|json]
titan u7 tileset-list [SET] [--game bg|si] [--mod MOD] ...
```

`SET` is a set from the table above; the options are those of [`sprite-list`](#sprite-list).

---

#### `tileset-export`

Export a set of tiles or textures as PNG images.

```
titan <game> tileset-export <SET> [--tiles LIST] [--palette NAME] [--sheet]
    [--scale N] [-o DIR]
titan u7 tileset-export <SET> [--game bg|si] [--mod MOD] ...
```

`--tiles LIST` takes numbers and ranges, e.g. `3,7-9` (default: all). The other options, the
files' names and `pictures.csv` are those of [`sprite-export`](#sprite-export).

**Examples**
```bash
titan uw1 tileset-list walls
titan u6 tileset-export ground --sheet --scale 4
titan u9 tileset-export objects --tiles 5625
```

---

### Gumps of any game

What a game draws on the screen itself: windows and panels, buttons, mouse pointers, the main
menu. Ultima VII, VIII, IX and Online call these gumps, and titan uses the word for the others
too, in every group but `akalabeth`, `u1`, `u2` and `u3`, whose pictures are all
[of the story](#story-pictures-of-any-game).

| Game | Sets |
|------|------|
| `u4` | `windows` (the frame of the screen; also for CGA) |
| `u5` | `title` (and headings; also for CGA), `logos` |
| `u5laz` | `windows` (panels and buttons too), `menu`, `pointers` |
| `u6` | `windows`, `menu` (and title), `pointers` |
| `se` | `windows` (and what is behind the portraits), `pointers` |
| `md` | `windows`, `menu` (and titles), `pointers` |
| `uw1`, `uw2` | `windows`, `buttons`, `gauges` (compass, flasks and gems), `icons` (spells), `pointers`, `screens` (map, inventory frame, title and other full screens) |
| `u7` | `windows` (named after the containers that open them), `pointers`, `menu` |
| `u8` | `windows` (named after the containers that open them), `pointers` |
| `uo` | `windows` (and buttons), `clothes-male`, `clothes-female` (what is worn on the paper doll, named after the item) |
| `u9` | `windows` (buttons and maps too, and the spellbook's pictures by the names of their spells) |

Menus, titles and Underworld's screens are drawn in the colours the game shows each of them in,
which aren't those of the world; `--palette` picks others. The pictures of a game's story
(introductions, endings, scenes) have [commands of their own](#story-pictures-of-any-game).

---

#### `gumpset-list`

List a game's sets of gumps, or the gumps of one.

```
titan <game> gumpset-list [SET] [--format text|json]
titan u7 gumpset-list [SET] [--game bg|si] [--mod MOD] ...
```

`SET` is a set from the table above; the options are those of [`sprite-list`](#sprite-list).

---

#### `gumpset-export`

Export a set of gumps as PNG images.

```
titan <game> gumpset-export <SET> [--gumps LIST] [--palette NAME] [--sheet]
    [--scale N] [-o DIR]
titan u7 gumpset-export <SET> [--game bg|si] [--mod MOD] ...
```

`--gumps LIST` takes numbers and ranges, e.g. `3,7-9` (default: all). The other options, the
files' names and `pictures.csv` are those of [`sprite-export`](#sprite-export).

**Examples**
```bash
titan u7 gumpset-list windows
titan uw2 gumpset-export screens -o uw2_screens/
titan uo gumpset-export clothes-female --gumps 60400-60500
```

---

### Story pictures of any game

What a game's introduction, its ending and other scenes are put together from: backgrounds,
people, titles. In the groups `u1` to `u7`, `u5laz`, `se`, `md` and `uw2`; the other games tell their stories
with films, which [`animset-list`](#animset-list) has, or on full screens, which are among the
[gumps](#gumps-of-any-game).

| Game | Sets |
|------|------|
| `u1` | `title` (also for CGA), `ending` |
| `u2`, `u3` | `introduction` |
| `u4` | `introduction`, `ending` (and the visions); also for CGA |
| `u5` | `introduction`, `creation`, `ending`; also for CGA |
| `u5laz` | `introduction`, `ending-good`, `ending-evil`, `chapters` (Dungeon Siege's logos and chapter titles). Lazarus cuts its stills into pieces; titan puts them together |
| `u6` | `introduction`, `creation` (the woods, the gypsy, the portraits to choose from), `rescue` (from the gargoyles), `ending` |
| `se` | `title`, `introduction`, `creation` (with the menu and the credits), `events` (as in `md`), `ending` |
| `md` | `title`, `introduction`, `creation`, `events` (what happens in the game, with what is said there), `obelisks`, `ending` |
| `u7` | `introduction`: all of The Black Gate's; of Serpent Isle's the Guardian's face, as the rest is a film |
| `uw2` | `cutscenes`: the large backgrounds the view moves over, put together as the scripts do |

Every picture is drawn in the colours the game shows it in; `--palette` picks others. Lazarus's have
colours of their own.

---

#### `sceneset-list`

List a game's sets of story pictures, or the pictures of one.

```
titan <game> sceneset-list [SET] [--format text|json]
titan u7 sceneset-list [SET] [--game bg|si] [--mod MOD] ...
```

`SET` is a set from the table above; the options are those of [`sprite-list`](#sprite-list).

---

#### `sceneset-export`

Export a set of story pictures as PNG images.

```
titan <game> sceneset-export <SET> [--pictures LIST] [--palette NAME] [--sheet]
    [--scale N] [-o DIR]
titan u7 sceneset-export <SET> [--game bg|si] [--mod MOD] ...
```

`--pictures LIST` takes numbers and ranges, e.g. `3,7-9` (default: all). The other options, the
files' names and `pictures.csv` are those of [`sprite-export`](#sprite-export).

**Examples**
```bash
titan md sceneset-list events
titan u6 sceneset-export ending -o u6_ending/
titan u5laz sceneset-export introduction -o lazarus_stills/
```

---

### Fonts of any game

The letters a game writes with. The commands are the same in every group but `u1` and `u2`, whose
games have no font in a file.

| Group | Fonts |
|-------|-------|
| `akalabeth` | `normal`; `arial-black` and `neat-font`, which are in `AK.DAT` but not used |
| `u3` | `normal` |
| `u4` | `normal`, `normal-cga` |
| `u5` | `normal`, `runic`, both also for a Hercules card, and `story` (the introduction and ending) |
| `u5laz` | Those Dungeon Siege and Lazarus declare in `ui/fonts`, e.g. `copperplate-light-12` |
| `u6` | `normal`, `runic` (runes and Gargish), `story` (the introduction and endings) |
| `se` | `story`, `normal` |
| `md` | `story` (conversations and the story), `normal` |
| `uw1`, `uw2` | `normal`, `italic`, `small`, `big`, `buttons`, `character` |
| `u7` | `font-0`, `font-1` and so on, the shapes of `FONTS.VGA`; `menu`; Black Gate's `guardian`; Serpent Isle's `font0000` |
| `u8` | `font-0` to `font-15` |
| `uo` | `ascii-0` to `ascii-9`, in colour; `unicode-0` and on, one for each `unifont*.mul` |
| `u9` | Eighteen textures, e.g. `font-544` |

A character has the number of its letter: 65 is A. Where a font has something else in that place, a
rune or a pointing hand, that is what is shown.

---

#### `fontset-list`

List a game's fonts, or the characters of one with how far each takes the pen.

```
titan <game> fontset-list [FONT] [--format text|json]
titan u7 fontset-list [FONT] [--game bg|si] [--mod MOD] ...
```

`FONT` is a font from the table above, or its title; the options are those of
[`sprite-list`](#sprite-list).

---

#### `fontset-export`

Export the characters of a font as PNG images, or a text written with it.

```
titan <game> fontset-export <FONT> [--characters LIST] [--text TEXT] [--palette NAME]
    [--sheet] [--scale N] [-o DIR]
titan u7 fontset-export <FONT> [--game bg|si] [--mod MOD] ...
```

| Argument | Description |
|----------|-------------|
| `FONT` | A font as `fontset-list` calls it |
| `--characters LIST` | Only these, by number, e.g. `65-90` (default: all) |
| `--text TEXT` | Write this in the font instead, as `text.png`. `\n` starts a new line; characters the font doesn't have are left blank |
| `--sheet` | All characters in one image, `font.png`, instead of one each (`0065.png`) |
| `--palette`, `--scale`, `-o`, `--game`, `--mod` | As for [`sprite-export`](#sprite-export) |

`pictures.csv` lists the characters: the `file` and where in it (`x`, `y`, `width`, `height`), the
point that lies on the line (`anchor_x`, `anchor_y`), and `advance`, how many pixels on the next
character starts.

**Examples**
```bash
titan u6 fontset-export runic --text "HAIL AVATAR" --scale 4
titan uw1 fontset-export big --sheet
titan u7 fontset-export font-0 --game si --characters 65-90 --palette night
```

---

### Sounds, speech and music of any game

Two commands show and export a game's sounds and speech, two more its music, in the same way in
every group. They need the game's folder in `titan.toml` (`titan setup`).

| Game | Sounds and speech | Music |
|------|-------------------|-------|
| `akalabeth` | none | `music` |
| `u5laz` | `effects`, `speech` | `music` |
| `u6` | none recorded | `music` |
| `se` | none recorded | `music`, with the titles the songs have in the file |
| `md` | none recorded | `music`, `introduction` (and ending), `introduction-more` |
| `uw1` | `speech` (with the words) | `music`, `music-adlib` |
| `uw2` | `speech`, `introduction`, `effects` | `music`, `music-adlib` |
| `u7` | `speech`, `introduction` (Black Gate), `scenes` (what is said in the films, with the first words), `effects`, `effects-blaster` | `music`, `introduction`, `scenes` (ending, and Serpent Isle's scenes), `music-adlib`, `introduction-adlib` (Black Gate), `recorded` |
| `u8` | `effects`, `speech-N` (with the words; a set for each shape *N* that speaks) | `music`, `music-adlib`, `transitions` |
| `uo` | `effects` | `music` |
| `u9` | `effects`, `speech` (with the words and who says them) | `music` |

Ultima VI, VII, Savage Empire, Martian Dreams and the first Underworld have the music device make their
effects; there is no recording of them in the game. For Ultima VII titan lists the recordings Exult
plays instead: `effects` as an MT-32 makes them, `effects-blaster` as a Sound Blaster does. These
and `recorded` come from Exult's data folder (`[exult.paths]` in `titan.toml`). A mod's own
folders of recordings are sets called `mod-sfx`, `mod-music` and so on, before the game's.

Songs written for an AdLib card (`music-adlib`, all of `u6`) come out as MIDI files with the same
notes, not with that card's sound.

---

#### `soundset-list`, `track-list`

List a game's sets of sounds (`soundset-list`) or of music (`track-list`), or what is in one.

```
titan <game> soundset-list [SET] [--format text|json]
titan <game> track-list [SET] [--format text|json]
titan u7 track-list [SET] [--game bg|si] [--mod MOD] ...
```

| Argument | Description |
|----------|-------------|
| `SET` | A set from the table above. Without it, the game's sets are listed with the file each is in |
| `--game bg\|si`, `--mod MOD` | `u7` only: which game (default `bg`), and a mod or Exult game whose sounds lie over the game's |
| `--format text\|json` | Output format (default: `text`) |

Sounds are listed with the game's own number, their length and, where titan knows it, their
name. In JSON a set has `mt32` when its music is written for that device.

---

#### `soundset-export`, `track-export`

Export a set of sounds (`soundset-export`) or of music (`track-export`).

```
titan <game> soundset-export <SET> [--sounds LIST] [-o DIR]
titan <game> track-export <SET> [--tracks LIST] [--gm] [-o DIR]
titan u7 track-export <SET> [--game bg|si] [--mod MOD] ...
```

| Argument | Description |
|----------|-------------|
| `SET` | A set from the table above |
| `--sounds LIST`, `--tracks LIST` | Numbers and ranges, e.g. `3,7-9` (default: all) |
| `--gm` | Music for the MT-32 with the instrument numbers of General MIDI. Without it, today's players play it with the wrong instruments; an MT-32, or a program that acts as one, needs it without. Music of other kinds stays as it is |
| `--game`, `--mod` | As for the lists |
| `-o DIR`, `--output-dir DIR` | Output directory (default: a folder named after the set under titan's exports) |

Recordings are written as WAV, or as the MP3 and Ogg files the game has, and music as MIDI, MP3
or Ogg. Files are named after the number and the first words of the name
(`0007_Good_Morrow_thief.wav`); `sounds.csv` beside them lists every file with its whole name
and length. A damaged sound is reported and the others are still written; the exit status is then
65. All of Ultima IX's speech is ten hours, and its compression is slow to undo: expect more than an
hour, or name the lines you want with `--sounds`.

**Examples**
```bash
titan uw1 soundset-list speech
titan u7 track-export music --gm -o music/
titan u9 soundset-export speech --sounds 100-120
titan u8 track-export music --tracks 49
```

---

### Objects, containers and eggs of any game

What is placed on a game's maps, in three views: the kinds of **objects** and where each one is, the
**containers** with what is in them, and the **eggs and triggers** with what they do. The commands
are the same in every group.

| Group | Maps are called | Places are in | Notes |
|-------|-----------------|---------------|-------|
| `akalabeth` | `dungeon` | squares; `z` is the level | Objects only: doors, chests, traps, ladders and holes of the first ten levels. `--save` takes the save whose dungeon to list |
| `u5laz` (Lazarus) | `region:doom1` | metres, in the region's own layout | Chests, crates and barrels with what is in them. People, monsters and the designers' unseen helpers are left out |
| `u6` | `surface`, `dungeon:0` | tiles | The files don't say what is a container, so only those holding something are listed as one. Eggs say when they hatch (by day, by night) and the `alignment` of who comes, if it isn't their usual one |
| `se` | `surface`, `underground:0` | tiles | As in `u6`, but an egg works once and at any time, and how many it brings depends on what comes |
| `md` | `surface`, `underground:0` | tiles | As in `u6` |
| `uw1` | `level:1` | tiles | Creatures with what they carry, triggers and traps. As a new game starts |
| `uw2` | `slot:0` | tiles | As in `uw1` |
| `u7` | `0`, `01` | tiles | Not the trees and mountains the ground's own chunks draw |
| `u8` | `3` | world units | Not the ground, which is stamped from globs |
| `uo` | `facet:0` | tiles | Objects only: chests and spawners are the server's, and the client has no file of them |
| `u9` | `region:9` | world units | People too. Any object can have triggers; those without a name are listed as `trigger` |

Without `--save`, a map is shown as a new game starts. What people carry is only listed where a map's
own files have it (`uw1`, `uw2`, `u9`); [`npcset-list`](#people-schedules-and-monsters-of-any-game)
has it for the others.

---

#### `objectset-list`, `containerset-list`, `eggset-list`

List a game's maps, what is on one, or all that is known of some of it.

```
titan <game> objectset-list [MAP] [--objects LIST] [--save SAVE] [--format text|json]
titan <game> containerset-list [MAP] [--containers LIST] [--save SAVE] [--format text|json]
titan <game> eggset-list [MAP] [--eggs LIST] [--save SAVE] [--format text|json]
titan u7 eggset-list [MAP] [--game bg|si] [--mod MOD] ...
```

| Argument | Description |
|----------|-------------|
| `MAP` | A map as the table above calls it, or its title. Without it, the game's maps are listed |
| `--objects LIST` | Kinds of object by the game's own number, e.g. `377,522`: shows where each one is |
| `--containers LIST`, `--eggs LIST` | Numbers from the list, e.g. `3,7-9`: shows all that is known of them, and what is in them |
| `--save SAVE` | A save's slot or path (`u6`, `md`, `u7`, `u8`, `u9`; default: as a new game starts) |
| `--game bg\|si`, `--mod MOD` | `u7` only: which game (default `bg`), and a mod or Exult game |
| `--format text\|json` | Output format (default: `text`) |

---

#### `objectset-export`, `containerset-export`, `eggset-export`

Write what is on a map as a table.

```
titan <game> objectset-export <MAP> [--objects LIST] [--save SAVE] [--format csv|json] [-o FILE]
titan <game> containerset-export <MAP> [--containers LIST] ...
titan <game> eggset-export <MAP> [--eggs LIST] ...
```

| Argument | Description |
|----------|-------------|
| `MAP` | A map as the lists call it |
| `--objects`, `--containers`, `--eggs` | As for the lists (default: all) |
| `--save`, `--game`, `--mod` | As for the lists |
| `--format csv\|json` | A table for spreadsheets (default: `csv`), or JSON |
| `-o FILE`, `--output FILE` | Output file (default: one named after the map under titan's exports) |

Every row is one thing. All games have the columns `entry` (the line of the list it belongs to),
`row`, `in_row` (the row of what it is in), `kind`, `name`, `frame`, `x`, `y`, `z`, `inside`
(`chest, bag`), `note` and `does` (what a door or lever sets off). After them come the ones a game's
own formats have, such as `quality`, `amount`, `monster` or `chance_percent`.

**Examples**
```bash
titan u7 objectset-list 0 --objects 377
titan u7 containerset-export 0 --save 3 -o chests.csv
titan u8 eggset-list 40
titan uw1 eggset-list level:3 --format json
```

---

### People, schedules and monsters of any game

Who is in a game with what they carry (**npcs**), what they do all day (**schedules**), and what each
kind of **monster** is like and may leave behind. The commands are the same in every group that has
them.

| Group | Sets of people | Schedules | Monsters | Notes |
|-------|----------------|-----------|----------|-------|
| `akalabeth` | – | – | `monsters` | Ten, and at most one of each on a level. `waits` says where, for the lucky number of your saved game, or 7 |
| `u5laz` (Lazarus) | `people` | `people` | `monsters` | Numbered by template. Places are only told by region. Monsters are the hostile ones Lazarus uses, with how many stand there and how many things bring them |
| `u6` | `people` | `people` | `monsters` | The people are everyone in a new game, creatures too. The monsters are read from the install's `GAME.EXE`, which has people among them: their strengths, spells, belongings, and which maps they are on. Each one that comes has up to half more or less health and strengths. `open chest` is the mimic |
| `se` | `people` | `people` | `monsters` | As in `u6`, from `SAVAGE/GAME.EXE`. Those of a tribe go by their own name and their tribe's (`Kawiut (Barrab)`), as far as the conversations name them. A few creatures always have the same weapon with them |
| `md` | `people` | `people` | `monsters` | As in `u6`, from `MARTIAN/GAME.EXE`. Creatures bring nothing with them there |
| `uw1`, `uw2` | `people`, `creatures` | – | `monsters` | People have a name and a conversation; the other creatures are a set of their own. A number is the level times 1,000 and the slot there. The games have no schedules |
| `u7` | `people` | `people` | `monsters` | A day has eight times, and a step lasts until the next one. A mod's monsters replace the game's |
| `u8` | `people` | – | `monsters` | Schedules are in the game's scripts. The monsters are read from the install's `U8.EXE` and numbered by shape: how strong each kind is, whom it fights, what hurts it, what it leaves and which maps it is on in a new game. Three are single people, whose health is in `npcset-list`. Scripts bring some monsters too, at times with numbers of their own |
| `u9` | `people` | `people` | `monsters` | What people do goes by how long things take more than by the time of day, in sequences that call each other. What they carry isn't known. Monsters are the records the game copies |

---

#### `npcset-list`, `scheduleset-list`, `monsterset-list`

List a game's sets, who is in one, or all that is known of some of them.

```
titan <game> npcset-list [SET] [--npcs LIST] [--save SAVE] [--format text|json]
titan <game> scheduleset-list [SET] [--npcs LIST] [--save SAVE] [--format text|json]
titan <game> monsterset-list [SET] [--monsters LIST] [--format text|json]
titan u7 npcset-list [SET] [--game bg|si] [--mod MOD] ...
```

| Argument | Description |
|----------|-------------|
| `SET` | A set as the table above calls it, or its title. Without it, the game's sets are listed |
| `--npcs LIST`, `--monsters LIST` | Numbers from the list, e.g. `3,7-9`: shows all that is known of them, with what they carry or do |
| `--save SAVE` | A save's slot or path (`u6`, `md`, `u7`, `u8`, `u9`; default: as a new game starts). Schedules differ only in `u7`'s saves |
| `--game bg\|si`, `--mod MOD` | `u7` only: which game (default `bg`), and a mod or Exult game |
| `--format text\|json` | Output format (default: `text`) |

People have the numbers the game's own files give them, the same in both lists.

---

#### `npcset-export`, `scheduleset-export`, `monsterset-export`

Write a set as a table.

```
titan <game> npcset-export <SET> [--npcs LIST] [--save SAVE] [--format csv|json] [-o FILE]
titan <game> scheduleset-export <SET> [--npcs LIST] ...
titan <game> monsterset-export <SET> [--monsters LIST] ...
```

| Argument | Description |
|----------|-------------|
| `SET` | A set as the lists call it |
| `--npcs`, `--monsters` | As for the lists (default: all) |
| `--save`, `--game`, `--mod` | As for the lists |
| `--format csv\|json` | A table for spreadsheets (default: `csv`), or JSON |
| `-o FILE`, `--output FILE` | Output file (default: one named after the set under titan's exports) |

A person or monster is one row, followed by one for each thing they carry or do, with the columns of
[`objectset-export`](#objectset-export-containerset-export-eggset-export). `inside` names whose it
is. Steps of a schedule have `when` and a place of their own; what a monster may leave behind has
`chance_percent`.

**Examples**
```bash
titan u7 npcset-list people --npcs 1-3
titan u6 scheduleset-export people -o u6_days.csv
titan uw2 monsterset-list monsters
titan u6 monsterset-list monsters --monsters 14
titan u8 monsterset-list monsters --monsters 83
titan u9 npcset-export people --save 1 --format json
```

---

### Object types and places of any game

What **kinds of things** a game has and what holds for all of a kind, wherever they are, and which
**places** its maps have. The commands are the same in every group that has them.

| Group | Sets of types | Sets of places | Notes |
|-------|---------------|----------------|-------|
| `akalabeth` | `objects` (what one can buy), `spells` | `places` | A weapon adds a fifth of one's strength to its `damage`. The spells are the magic amulet's. Places are the castle, towns and dungeons of the world of your saved game |
| `u5laz` (Lazarus) | `objects`, `dungeon-siege` | `places` | Types are the templates that show a name in the game: Lazarus's own, with those it has in place of Dungeon Siege's, and the others of Dungeon Siege. Places are those the makers named, and where a new game starts; they are only told by region |
| `u6`, `se`, `md` | `objects`, `tiles`, `spells` (`u6`) | – | From `TILEFLAG`; ten of a light thing, such as gold, weigh as much as it says there. What weapons and armour do is read from the install's `GAME.EXE`: a blow does anything from 1 to its `damage`, less anything from 1 to the `protection` of all the other one wears. `warmth` (`md`) helps against the cold. In Savage Empire no blow misses. The spells are in `GAME.EXE` alone: casting one takes its `mana` and at least the level of its `circle`. `range` counts squares, `lasts` the game's minutes. The more someone has of what a spell is `resisted_by`, and the less intelligent the caster, the more often they resist |
| `uw1`, `uw2` | `objects`, `spells` | – | From `COMOBJ.DAT` and `OBJECTS.DAT`, with the states a thing can be in, from ruined to new. The spells' runes are read from the install's `UW.EXE` or `UW2.EXE`. Casting one from the rune bag takes its `mana` and the level it `needs`, and may fail, less often the higher the Casting skill. Only three spells can last at a time; those that do have the icon the game shows meanwhile, from the gumps `icons`. A creature that resists magic shrugs it off one time in three, two in three or always. In Britannia (`uw2`) only the first three circles work. A few spells have no runes: in `uw1` only creatures and things cast them, in `uw2` nobody does |
| `u7` | `objects`, `ground`, `spells` | `towns`, `buildings`, `dungeons` (Black Gate), `zones` (Serpent Isle) | A mod's types replace the game's. Of a mod's map no places are known. A spell's words of power are read from `USECODE`, its picture is a page of the spellbook, from the gumps `windows`, and what it throws is in `WEAPONS.DAT`. Casting one takes its `mana`, one of each of its `reagents` and the level it `needs`. `range` counts squares, `lasts` the game's minutes. What a mod has a script of its own for has `changed`: its words of power are the mod's, all else is what the game's own spell does |
| `u8` | `objects`, `spells` | – | From `TYPEFLAG.DAT`: things that are drawn or have a name. What weapons and armour do is read from the install's `U8.EXE`: a fifth of the Avatar's strength is added to a weapon's `damage`, and each point of `protection` takes 3% off a blow. The names of the spells and their reagents are read from the usecode, in its language. Reagents are used up when a spell is made ready: in a ritual that makes a token for one use (necromancy), on a pentagram that charges a focus with several `uses` (sorcery), or to enchant the spell's book (thaumaturgy); theurgy takes none. The `mana` of sorcery and thaumaturgy is for that too, and using the focus or book then takes no more. `candles` says which of the pentagram's five are red; its places are the Aphelion, the two Mesostel and the two Perivolcan. A tile is what an object's `size` counts in |
| `uo` | `objects`, `ground`, `spells` | `facet:0` and on, `houses` | From `tiledata.mul`. The regions of a map are its server's: they are listed once `server_profile` is set under `[uo.reference]`. The spells are the 64 of Magery, named by the client's `Cliloc.enu`, with their pictures from the gumps `windows`. What they do is up to the server: here it is as on the official ones, and a server of another kind can have its own rules. Casting one takes its `mana`, one of each of its `reagents` and at least the Magery it `needs`; from a scroll it takes no reagents, and the Magery of two circles lower. The `damage` is about what 100 Evaluating Intelligence does to someone without resistance; intelligence and Inscription add to it. `range` counts tiles |
| `u9` | `objects`, `spells` | `rooms`, `zones`, `roads` | A zone sets something off, or has monsters that may turn up. `mass_code` and `volume_code` are the numbers the file has. What weapons, shields and armour do is read from the install's `u9.exe`: strength adds 2, 4 or 8 to the `damage` of a blow, not of a shot, and each piece of armour takes off a random number up to its `protection`. `attacks` says what stands out in the plain attack and the three special ones a trainer teaches, `skill` which kind of weapon they are learned for; `reach` and `range` are in world units. The names of the spells and rituals, their words of power and `reagents` are read from `misctext.flx`, their pictures are in the gumps `windows`; the rest is what the program does. The reagents are used up when a spell is put in the spellbook, for which it `needs` its circle's number of cleansed shrines; casting it takes only its `mana`. What `lasts` goes on taking mana, but not from a scroll, which has a time of its own |

---

#### `typeset-list`, `placeset-list`

List a game's sets, what is in one, or all that is known of some of it.

```
titan <game> typeset-list [SET] [--types LIST] [--format text|json]
titan <game> placeset-list [SET] [--places LIST] [--format text|json]
titan u7 placeset-list [SET] [--game bg|si] [--mod MOD] ...
```

| Argument | Description |
|----------|-------------|
| `SET` | A set as the table above calls it, or its title. Without it, the game's sets are listed |
| `--types LIST` | Kinds of thing by the game's own number, e.g. `377,522`: shows all that is known of them |
| `--places LIST` | Numbers from the list, e.g. `3,7-9`: shows what they cover and all else that is known |
| `--game bg\|si`, `--mod MOD` | `u7` only: which game (default `bg`), and a mod or Exult game |
| `--format text\|json` | Output format (default: `text`) |

---

#### `typeset-export`, `placeset-export`

Write a set as a table, a row for each type or place.

```
titan <game> typeset-export <SET> [--types LIST] [--format csv|json] [-o FILE]
titan <game> placeset-export <SET> [--places LIST] [--format csv|json] [-o FILE]
```

The columns that all games share are those of
[`objectset-export`](#objectset-export-containerset-export-eggset-export); after them come the ones
that a game knows something for, such as `weight`, `protection`, `flags`, `covers` or `people`.
`-o FILE` is one named after the set under titan's exports, if not given.

**Examples**
```bash
titan uw1 typeset-list objects --types 0-15
titan u7 typeset-export objects --game si -o si_types.csv
titan u6 typeset-list objects --types 33-50
titan u6 typeset-list spells --types 32-41
titan u6 typeset-export spells -o u6_spells.csv
titan uw1 typeset-list spells --types 0-5
titan u7 typeset-list spells --game si --types 8-15
titan u7 typeset-export spells -o u7_spells.csv
titan u9 typeset-list spells --types 5-8,37-45
titan u8 typeset-list spells --types 10-21
titan u8 typeset-export spells -o u8_spells.csv
titan uo typeset-list spells --types 17-24
titan uo typeset-export spells -o uo_magery.csv
titan u7 placeset-list buildings --places 1-20
titan u9 placeset-export zones --format json
```

---

### Saves and flags of any game

What is in a game's **saves**, and its story **flags**: what the game remembers of what you have done,
with what its own scripts do about each one. The commands are the same in every group whose saves
titan reads. They only show; nothing in a save is changed. [`u7 flags-set`](#u7-flags-set) and
[`u6 flags-set`](#u6-flags-set) change flags.

| Group | Sets of flags | A flag's number and name | Notes |
|-------|---------------|--------------------------|-------|
| `akalabeth` | – | – | Saves only: the character, what they own, the quest and the lucky number. The game keeps one save, `PLAYER.U0` |
| `u6` | `talk`, `quest` | Eight for each person: 8 times their number, and the flag. `Iolo: met` is the first of a person's | Which words one has to say, from the conversations. `quest` has the two the game keeps elsewhere. `about` says what the game's program does with the few it looks at itself |
| `se` | `talk` | Sixteen for each person: 16 times their number, and the flag | As in `md`. Those of a tribe share a conversation, but not their flags |
| `md` | `talk` | As in `u6` | Also those only the game's program uses. `about` says when the program turns a flag on, what it does then, and what switching it doesn't do |
| `u7` | `global` | From Exult's lists (`exult_bg.flx`, `exult_si.flx`) and a mod's `autonotes.txt`; else after who sets it | With the note Exult's notebook has for it, the scripts of the game or mod, the `person` it is about, its `town`, and what it does in the story (`about`), from titan's own notes. A mod's own flags come first, with the mod as their `town`; in a mod with another story than the game's, the rest are `From The Black Gate` or `From Serpent Isle`. `--save` also takes an original `GAMEnn.U7` |
| `u8` | `global` | The names in the game's scripts | Some hold a number, not just on or off (`highest`) |
| `u9` | `global` | After the object whose trigger sets it. The eight shrines have names | What a new game starts with isn't in a file, so only a save's have a value |

---

#### `saveset-list`, `flagset-list`

List a game's saves or sets of flags, what is in one, or all that is known of some of it.

```
titan <game> saveset-list [SAVE] [--parts LIST] [--format text|json]
titan <game> flagset-list [SET] [--flags LIST] [--save SAVE] [--format text|json]
titan u7 flagset-list [SET] [--game bg|si] [--mod MOD] ...
```

| Argument | Description |
|----------|-------------|
| `SAVE` | A save's slot, path, file name or title. Without it, the game's saves are listed |
| `SET` | A set as the table above calls it, or its title. Without it, the game's sets are listed |
| `--parts LIST` | Numbers from the list of what is in the save, e.g. `1`: shows all that is known of a person in the party, or the notebook |
| `--flags LIST` | The flags' own numbers, e.g. `3,7-9`: shows who sets and checks each one, and in `u7` what people say with it off and on |
| `--save SAVE` | A save's slot or path (default: as a new game starts) |
| `--game bg\|si`, `--mod MOD` | `u7` only: which game (default `bg`), and a mod or Exult game |
| `--format text\|json` | Output format (default: `text`) |

Line 0 of a save is the game itself: its date and time, map and place, and what else the save says. After
it come the Avatar and the party, then Ultima VII's notebook and key ring or Ultima IX's diary.

What people say with a flag of Ultima VII is read from the game's conversations, which takes some seconds.
Each entry has the person, what the player has to ask about for it, and what follows while the flag is off
and once it is on: what is said first, what happens, and what one can ask about from then on. Where other
things matter too, `if` names the fewest that make the flag count, such as `Left Trinsic is off`; "something
else is so" stands for what only the script knows. In JSON they are each flag's `reactions`.

---

#### `saveset-export`, `flagset-export`

Write what is in a save, or a set of flags, as a table.

```
titan <game> saveset-export <SAVE> [--parts LIST] [--format csv|json] [-o FILE]
titan <game> flagset-export <SET> [--flags LIST] [--save SAVE] [--format csv|json] [-o FILE]
```

| Argument | Description |
|----------|-------------|
| `SAVE`, `SET` | As the lists call it |
| `--parts`, `--flags` | As for the lists (default: all) |
| `--save`, `--game`, `--mod` | As for the lists |
| `--format csv\|json` | A table for spreadsheets (default: `csv`), or JSON |
| `-o FILE`, `--output FILE` | Output file (default: one named after the save or set under titan's exports) |

A flag is one row with its `value` (empty if titan can't tell), followed by one for each script that uses
it, with the columns of [`objectset-export`](#objectset-export-containerset-export-eggset-export):
`does` says what the script sets it to and `note` what it checks. `when_told` is what one has to say
for it, `says` what is answered.

**Examples**
```bash
titan u7 saveset-list
titan u7 flagset-list global --save 3 --flags 5
titan u6 flagset-export talk -o u6_flags.csv
titan u8 flagset-list global --format json
```

---

### Books, names, conversations and scripts of any game

What is written and said in a game: its **books** and signs, its **names** and messages, what its
people **say**, and its **scripts**, the game's own code. The commands are the same in every group;
a game without one of the four has no commands for it.

| Group | Books & signs | Names & game text | Conversations | Scripts |
|-------|---------------|-------------------|---------------|---------|
| `akalabeth` | `books` (what the menu shows) | `messages` | `people` (Lord British) | |
| `u5laz` | `books` | `objects`; `dungeon-siege` | `people` | `skrit`: the source files as they are; `dungeon-siege` |
| `u6` | `books` | `objects` | `people` | |
| `se` | | `objects`, `scenes` | `people`; the tribes have one each, under its first member | |
| `md` | `books` | `objects`, `scenes` | `people` | |
| `uw1`, `uw2` | `books`, `signs` | `objects`, `textures`, `messages`, `menus`, `conditions`, `spells`, `talk`, `events`, `debug`, `scenes` | `people` | `people`: the conversations' programs |
| `u7` | `books`, `scrolls`, `signs`, `plaques`, `graves` (`bg`); `unchanged` | `objects`, `variants`, `messages` | `people`; `unchanged` | `usecode`; `unchanged` |
| `u8` | `books`, `scrolls`, `plaques`, `graves` | `objects`, `credits`, `quotes` | `people` | `usecode` |
| `uo` | | `messages` (also `messages-deu`, ...), `objects`, `ground`, `skills`, `words`, `interface` | | |
| `u9` | `books` (also `books-de`, ...) | `objects`, `messages` | `people` | `triggers` |

Ultima VII's and VIII's books and conversations are in their scripts, so titan follows the scripts
to find them. Ultima Online's are the server's. What leads to what in Ultima IX's conversations is
in the program itself: titan shows a person's lines in the order the game stores them, with who says
each one where `text.dat` tells.

With an Ultima VII mod that has scripts of its own, the sets have what the mod changes or adds, and
`unchanged` has what is still the game's: Exult keeps it, but a mod with a story of its own may not
use it. A mod has only the sets of books it has something for (`signs`, but no `graves`), and one that
writes nothing has the game's, without `unchanged`.

Lazarus runs on Dungeon Siege and uses some of its things and scripts. Those are in `dungeon-siege`,
and `objects` and `skrit` have Lazarus's own. A number means the same thing in both sets.

How a conversation reads:

| Line | Meaning |
|------|---------|
| `> name, job` | What one says or picks; what follows from it is indented below |
| `Iolo: Well met.` | What is said, after who says it where the game tells |
| `someone: ...`, `[a companion]: ...` | `u7`: who says it is only settled in the game; the second is one of the party |
| `[answers: name, job, bye]` | The answers one can pick from here on |
| `[if ...]`, `[otherwise]` | When the indented lines below are said |
| `[turns on flag 5 (met Iolo)]` | What the game does |
| `[goes on at “...”]` | The talk goes on where that is said |

---

#### `bookset-list`, `textset-list`, `talkset-list`, `scriptset-list`

List a game's sets, what is in one, or some of its texts as a whole; or look for words.

```
titan <game> bookset-list [SET] [--books LIST] [--find WORDS] [--format text|json]
titan <game> textset-list [SET] [--texts LIST] [--find WORDS] ...
titan <game> talkset-list [SET] [--talks LIST] [--find WORDS] ...
titan <game> scriptset-list [SET] [--scripts LIST] [--find WORDS] ...
titan u7 bookset-list [SET] [--game bg|si] [--mod MOD] ...
```

| Argument | Description |
|----------|-------------|
| `SET` | A set as the table above calls it, or its title. Without it, the game's sets are listed |
| `--books`, `--texts`, `--talks`, `--scripts LIST` | Numbers from the list, e.g. `3,7-9`: shows those texts as a whole |
| `--find WORDS` | Look for these words, in one set or in all of them; capitals don't matter |
| `--game bg\|si`, `--mod MOD` | `u7` only: which game (default `bg`), and a mod or Exult game |
| `--format text\|json` | Output format (default: `text`) |

The numbers are the game's own where it has any: a book's in `BOOKS-EN.FLX`, a message's in
`Cliloc.enu`, a person's, a function's or class's in usecode (in decimal).

---

#### `bookset-export`, `textset-export`, `talkset-export`, `scriptset-export`

Write a set: books, conversations and scripts as a text file each or as one table, names and messages
as one table.

```
titan <game> bookset-export <SET> [--books LIST] [--format text|csv|json] [-o DIR]
titan <game> textset-export <SET> [--texts LIST] [--format csv|json] [-o FILE]
titan <game> talkset-export <SET> [--talks LIST] [--format text|csv|json] [-o DIR]
titan <game> scriptset-export <SET> [--scripts LIST] [--format text|csv|json] [-o DIR]
```

| Argument | Description |
|----------|-------------|
| `SET` | A set as the lists call it |
| `--books`, `--texts`, `--talks`, `--scripts` | As for the lists (default: all) |
| `--game`, `--mod` | As for the lists |
| `--format` | `text`: a file for each text (default); `csv` (default for `textset-export`) or `json`: all of them in one file |
| `-o DIR`, `--output-dir DIR` | Output directory (default: one named after the set under titan's exports) |
| `-o FILE`, `--output FILE` | `textset-export`: output file (default: one named after the set under titan's exports) |

The table of names has the columns `number`, `text` and `note`. The others have one row a line:
`number`, `name`, `page`, `line`, `kind` (`said`, `asked`, `when`, `does`, `offers`, `code`), `depth`,
`who`, `text`, and in `to` the line where the talk or script goes on.

**Examples**
```bash
titan u7 bookset-list --find moongate
titan u7 talkset-list people --talks 1025
titan uw2 talkset-export people -o uw2_talk
titan u9 textset-export messages -o u9_messages.csv
titan u8 scriptset-list usecode --scripts 59
```

---

### 3D models of any game

The things of a game that are 3D models, with their textures. Two commands show and export them in
the `u5laz`, `uw1`, `uw2` and `u9` groups; the other games have none. They need the game's folder in
`titan.toml` (`titan setup`).

| Group | Sets |
|-------|------|
| `u5laz` | `creatures`, `weapons` (and armour), `things`, `ground` (the pieces that places are built from) |
| `uw1`, `uw2` | `things`: the furniture, doors and boulders inside the program (`UW.EXE`, `UW2.EXE`) |
| `u9` | `creatures`, `things` |

Ultima IX's models have the numbers the game uses. Dungeon Siege's have only names, so titan
numbers those of a set by name; the name in the list is what the game calls the thing, then the
model's own. Lazarus uses many of Dungeon Siege's models for something else: its names come first
("Orc, Orc General, Krug Scout and 10 more").

---

#### `modelset-list`

List a game's sets of 3D models, what is in one, or all about some.

```
titan <game> modelset-list [SET] [--models LIST] [--format text|json]
```

| Argument | Description |
|----------|-------------|
| `SET` | A set as the table above calls it, or its title. Without it, the game's sets are listed |
| `--models LIST` | Numbers from the list, e.g. `3,7-9`: shows the size, parts and textures of those |
| `--format text\|json` | Output format (default: `text`) |

---

#### `modelset-export`

Write a set of 3D models, or some of it, a file each.

```
titan <game> modelset-export <SET> [--models LIST] [--format glb|png] [--size N]
                             [--turn DEGREES] [--tilt DEGREES] [-o DIR]
```

| Argument | Description |
|----------|-------------|
| `SET` | A set as `modelset-list` calls it |
| `--models LIST` | Only these, by number (default: all) |
| `--format` | `glb`: for Blender and other 3D programs, with the textures inside (default); `png`: a picture |
| `--size N` | Width and height of a picture in pixels (default: 512) |
| `--turn DEGREES` | For a picture: how far to go around the model from its front (default: 30) |
| `--tilt DEGREES` | For a picture: how far to look down on it, up to 90; negative from below (default: 15) |
| `-o DIR`, `--output-dir DIR` | Output directory (default: one named after the set under titan's exports) |

**Examples**
```bash
titan u9 modelset-list creatures
titan uw2 modelset-export things -o uw2_furniture
titan u5laz modelset-export creatures --models 12 --format png --turn 90
```

---

### Animations of any game

What moves in a game: its people and creatures with everything they do, things and effects, water
and lava, cutscenes. The commands are the same in every group but `u3`.

| Group | Sets |
|-------|------|
| `u5laz` | `creatures`, `things` (3D) |
| `u6`, `se`, `md` | `creatures`, `things`, `ground` |
| `uw1`, `uw2` | `creatures`, `effects`, `walls` and `floors` (water, lava and fire), `cutscenes` |
| `u7` | `creatures`, `things`, `effects`, `cutscenes` (the films of Black Gate's ending, and of Serpent Isle's introduction and ending) |
| `u8` | `creatures`, `things`, `cutscenes` |
| `uo` | `creatures`, `worn` (clothes, armour and weapons on a figure), `things`, `cutscenes` (the introduction) |
| `u9` | `creatures`, `things` (3D), `cutscenes` (the films in `Movies`) |

A *figure* is one person, creature, thing or cutscene; its *moves* are what it does. Figures and
moves have the numbers the game uses, where it has any.

Not every game's files say how fast something moves: `animset-list` says so for the sets where the
speed is an estimate.

Ultima IX's program sets the moves by class: a dog, a hellhound and a wolf have the same ones. titan
has those tables, and says what a class does with a move (`movement, walks forward`). What people do
beside walking goes by the weapon in their hand and by what a script asks of them, so everybody with a
person's body lists all of people's moves. A few models belong to nobody in `NPC.FLX`; they get the
moves that fit their limbs, and `animset-list` says that it's a guess.

---

#### `animset-list`

List a game's sets of animations, who and what is in one, or the moves of some.

```
titan <game> animset-list [SET] [--figures LIST] [--format text|json]
titan u7 animset-list [SET] [--game bg|si] [--mod MOD] ...
```

| Argument | Description |
|----------|-------------|
| `SET` | A set as the table above calls it, or its title. Without it, the game's sets are listed |
| `--figures LIST` | Numbers from the list, e.g. `3,7-9`: shows the moves of those, and from which sides each can be seen |
| `--game bg\|si`, `--mod MOD` | `u7` only: which game (default `bg`), and a mod or Exult game |
| `--format text\|json` | Output format (default: `text`) |

---

#### `animset-export`

Write the moves of a set's figures, or of some, in a folder for each figure.

```
titan <game> animset-export <SET> [--figures LIST] [--moves LIST] [--facing SIDE]
                            [--format gif|png] [--scale N] [-o DIR]
titan u5laz|u9 animset-export <SET> [--figures LIST] [--moves LIST] [--size N]
                            [--turn DEGREES] [--tilt DEGREES] [--format gif|png] [-o DIR]
```

| Argument | Description |
|----------|-------------|
| `SET` | A set as `animset-list` calls it |
| `--figures LIST` | Only these, by number (default: all). A whole set can be thousands of files |
| `--moves LIST` | Only these of their moves, by number (default: all) |
| `--facing SIDE` | Only seen from this side: `south`, `west`, ... or, in Ultima Underworld, `front`, `left`, ... (default: each side) |
| `--format` | `gif`: a moving picture for each move; `png`: a file for each of its pictures. Without it, the films of `u9` and `uo` become videos with their sound, and everything else a GIF |
| `--scale N` | How many times as large (default: 1) |
| `--size N` | `u5laz`, `u9`: width and height in pixels (default: 320). Films keep their own size |
| `--turn`, `--tilt DEGREES` | `u5laz`, `u9`: where to look from, as for `modelset-export`. Not for films |
| `--game`, `--mod` | As for `animset-list` |
| `-o DIR`, `--output-dir DIR` | Output directory (default: one named after the set under titan's exports) |

A GIF has at most 256 colours and no half-transparent pixels; use `--format png` for more.

Ultima IX's films are copied as they are, as `.mpg`. Ultima Online's is a Bink film, which few
players open, so it's converted to `.mp4`. Films have thousands of pictures: a GIF of a long one
takes minutes and much memory.

**Examples**
```bash
titan uo animset-list creatures --figures 1
titan uo animset-export creatures --figures 1 --moves 0 --facing south
titan u7 animset-export creatures --game si --figures 401 --scale 3
titan uw2 animset-export cutscenes --format png -o uw2_scenes
titan u7 animset-export cutscenes --game si --figures 1 -o si_ending
titan u9 animset-export creatures --figures 13 --moves 10-19 --turn 60
titan u9 animset-export cutscenes --figures 2 -o u9_introduction
```

---

### Flex archive commands

---

#### `flex-info`

Show detailed header information for a Flex archive.

```
titan flex-info <file>
```

| Argument | Description |
|----------|-------------|
| `file` | Path to the `.flx` archive |

Prints the Flex header comment, record count, unknown field, and a hex dump
of the raw 128-byte header.

**Example**
```bash
titan flex-info U8SHAPES.FLX
```

---

#### `flex-list`

List all records in a Flex archive with their indices and sizes.

```
titan flex-list <file>
```

| Argument | Description |
|----------|-------------|
| `file` | Path to the `.flx` archive |

**Example**
```bash
titan flex-list GLOB.FLX
```

---

#### `flex-extract`

Extract all records from a Flex archive into a directory.

```
titan flex-extract <file> [-o DIR]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to the `.flx` archive |
| `-o DIR`, `--output-dir DIR` | Output directory (default: `./<flexname>/`) |

Records are written as `NNNN_NAME.<ext>` when the archive contains an
embedded name table (SOUND.FLX, MUSIC.FLX), or `NNNN.<ext>` otherwise.
`NNNN` is the zero-padded record index, `NAME` is the sanitised name
(up to 32 characters), and `<ext>` is inferred from the archive name
or detected per-record (`.shp`, `.dat`, `.raw`, `.xmi`, `.txt`, etc.).
Speech FLX archives (`E44.FLX`, `G289.FLX`, etc.) contain a text
transcript in record 0 (`.txt`) and Sonarc audio in remaining records (`.raw`).

A companion `NNNN_NAME.meta.txt` metadata sidecar is written alongside each
record with the source archive, record index, name, byte size, content
type, hex header preview, and format-specific details (Sonarc sample rate,
XMIDI FORM size, shape frame count).

A `_manifest.txt` is written alongside for round-trip reconstruction
with `flex-create`.

Empty records are skipped and counted separately.

**Examples**
```bash
titan flex-extract U8SHAPES.FLX        # configured U8 install: into titan's data folder
titan flex-extract GLOB.FLX            # (the folders the map commands read)
titan flex-extract MUSIC.FLX    -o music_xmi/   # → 0001_intro.xmi, 0001_intro.meta.txt, ...
titan flex-extract SOUND.FLX    -o sound_raw/   # → 0001_ARMHIT1A.raw, 0001_ARMHIT1A.meta.txt, ...
titan flex-extract E44.FLX      -o e44/         # → 0000.txt (transcript), 0001.raw, ...
```

---

#### `flex-create`

Create a Flex archive from a directory of numbered files.

```
titan flex-create <directory> [-o FILE] [-C COMMENT] [--archive-format u7|u8]
```

| Argument | Description |
|----------|-------------|
| `directory` | Source directory containing `NNNN.*` files |
| `-o FILE`, `--output FILE` | Output `.flx` path (default: `<dirname>.flx`) |
| `-C TEXT`, `--comment TEXT` | Comment string to embed in the Flex header |
| `--archive-format u7\|u8` | Explicit format for a new archive or intentional conversion |

If a `_manifest.txt` is present (produced by `flex-extract`), it is used to
reconstruct the original record layout including empty slots, archive format,
version marker and reserved header fields. The original archive need not remain
available. Without a manifest, numeric filename prefixes determine record slots;
missing indices remain empty. New `.VGA` outputs default to U7; other fresh
outputs default to U8 unless `--archive-format u7` is supplied.

**Example**
```bash
titan flex-create shapes/ -o MY_SHAPES.FLX -C "Rebuilt by TITAN"
```

---

#### `flex-update`

Replace a single record inside an existing Flex archive.

The source header determines whether Titan writes U7/Exult or U8 format.
U7 version markers and reserved fields are preserved, including for `.FLX`
files. Damaged tables and record bounds are rejected before writing.
This low-level command replaces an explicit record; use `u7 flex-add-shape`
for base-aware free-slot allocation and shape validation.

```
titan flex-update <file> --index N --data FILE [-o FILE]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to the `.flx` archive |
| `--index N` | Record index to replace (0-based) |
| `--data FILE` | Path to the replacement data file |
| `-o FILE`, `--output FILE` | Output path (default: overwrites input) |

The command detects the U7/Exult and U8/Pentagram Flex header dialects and
rewrites with the matching implementation. U7 titles, magic/version fields,
reserved header bytes, empty slots, and record indices are preserved.

**Example**
```bash
titan flex-update U8SHAPES.FLX --index 42 --data my_shape.shp -o U8SHAPES_PATCHED.FLX
```

---

---

## Ultima 8 commands (`titan u8`)

All commands below are invoked as `titan u8 <command>`. The old root-level
forms (e.g. `titan shape-export`) still work as deprecated aliases.

### U8 interactive wizards and browsers

#### `u8 palette-browse`

Browse Pagan's 256-colour palette using the same numbered terminal swatches as
the U7 palette browser. Page colours, inspect decimal/hex indices, stored VGA
components and display RGB, find nearest RGB matches, and try RGB gradients.
Preview numbered PNG sheets in the foreground image viewer. **C** selects the
eight DOS target palettes: normal, greyscale, no red, rain storm, fire storm,
saturate and the GBR/BRG shifts. These use decoded `U8/PAL.C` formulas and
six-bit rounding; they preview fade targets rather than fade timing.

```powershell
conda run --no-capture-output -n titanDev titan u8 palette-browse --game-dir C:\ULTIMA8
titan u8 palette-browse C:\ULTIMA8\ENGLISH\STATIC\U8PAL.PAL --index 128
titan u8 palette-browse C:\ULTIMA8\ENGLISH\STATIC\U8PAL.PAL --export
```

| Argument / option | Meaning |
|---|---|
| `SOURCE` | Optional native palette file; otherwise choose a U8 installation/language owner |
| `--game-dir DIR` | Installation, language or STATIC directory for owner discovery |
| `--index INT` | Initial colour/page, 0–255; accepts decimal on the command line |
| `--effect INT` | Initial DOS target palette, 0–7; default 0 (normal) |
| `--export` | Export the selected palette/effect and exit |
| `-o`, `--output-dir DIR` | Export root; default `<data folder>/u8/exports/palette-browse` |

**N/B** page, **I** inspects (decimal or `0x` hex), **V** shows all colours,
**P** opens the numbered PNG, **F** finds an RGB colour, **G** matches a gradient,
**U** shows source details, **E** exports, **A/W** change palette/data source,
and **Q** quits. Native byte palettes (772 bytes, including a four-byte header)
and word palettes (1536 bytes) are accepted. Components must be 0–63.

Each export gets a fresh numbered folder containing a searchable HTML report,
the selected effect's 256-row CSV and PNG, JSON and PNG sheets for all eight
effects, and an exact `original.pal` copy. Reports show index 255's stored RGB
while identifying its decoded-sprite transparency role. RGB matching excludes
255. Pentagram blend information at indices 8–14 is labelled as optional
translucent-painting behaviour; it is separate from native `XFORMPAL.DAT` lookup
tables. U7 cycling bands are not applied to Pagan.

Format and implementation notes:
[U8 palette browser](reference/u8/palette_browser/u8_palette_browser.md).

#### `u8 container-browse`

Browse bags, chests and named NPC inventories across a captured native U8SAVE or
GAMEDAT and the selected STATIC's FIXED records. The active map uses its live
cache; other maps use stored FIXED/NONFIXED inventories. Search names, IDs, flags and nested contents; inspect quantities,
raw quality, equipment slots and parent links. Open native sprite PNGs or exact
saved or verified usecode container gump artwork with its direct contents in the
image viewer. G places native sprites within GUMPAGE storage bounds; repeated G
rerolls the random layout. H opens empty artwork and L selects random/saved
positions. Shape, NPC and owner-map
browsers return to the inventory when closed.

Both U7 and U8 use the same persistent results/detail flow. In the results list,
**S** performs quick search and **F** edits independent container name/shape,
contains-item name/shape, direct/any-depth, owner, map and kind filters where
available. Inside an inventory, **T** shows the named contents tree, **D** shows
the complete native record, and **U** (**P** alias) opens the parent. **B** returns
to the calling list/browser. Breadcrumbs retain distinct IDs for repeated bags.
List **E** offers current results or all inventories; detail **E** exports that
inventory and its nested containers. Current-result exports retain every active
filter; all-inventory exports clear list filters.

```powershell
conda run --no-capture-output -n titanDev titan u8 container-browse --game-dir C:\ULTIMA8
titan u8 container-browse C:\ULTIMA8\cloud_saves\GAMEDAT --shapes C:\ULTIMA8\ENGLISH\STATIC\U8SHAPES.FLX --container 1
titan u8 container-browse C:\ULTIMA8\cloud_saves\SAVEGAME\U8SAVE.005 --shapes C:\ULTIMA8\ENGLISH\STATIC\U8SHAPES.FLX --export
```

| Argument / option | Meaning |
|---|---|
| `SOURCE` | Optional native U8SAVE or GAMEDAT folder; otherwise select interactively |
| `--game-dir DIR` | U8 installation, language or STATIC owner for discovery |
| `--shapes FILE` | Matching U8SHAPES.FLX; otherwise configured or selected owner |
| `-p`, `--palette FILE` | Matching U8PAL.PAL; otherwise graphics owner |
| `--gumps FILE` | Matching U8GUMPS.FLX; otherwise graphics owner |
| `--gumpage FILE` | Matching GUMPAGE.DAT storage bounds; otherwise gump graphics owner |
| `--layout random\|saved` | Random scatter by default; saved uses nonzero native anchors and scatters unset positions |
| `--seed INT` | Repeatable exported layout; subsequent interactive G previews reroll |
| `--names CSV` | Optional `npc_id,name` overrides |
| `--fixed FILE` | Matching FIXED.DAT; otherwise world graphics owner |
| `--cache-only` | Live-cache inventories only; default also scans stored maps |
| `--npc-backpack`, `--no-npc-backpack` | Labelled backpack fallback for NPCs with no known gump; enabled by default |
| `--map ID` | Initial map filter, 0–255; also scopes all-inventory exports |
| `--container ID` | Cache slot 1–9215 or `FIXED:MAP:RECORD` / `NONFIXED:MAP:RECORD`; stored indices are zero-based |
| `--data-only` | Inspect links without graphics; empty containers without type metadata remain unknown |
| `--export` | Export the selected inventory, or all inventories, and exit |
| `-o`, `--output-dir DIR` | Fresh export root; default `<data folder>/u8/exports/container-browse` |

Reports include `containers.csv`, a master `contents.csv` with inventory ID,
nesting depth and named path, `tree.txt`, complete `inventory.json`, linked per-container HTML and native
PNG previews and `gump_placements.csv` with painted bounds and origins.
Windows image previews restore minimized viewers and bring them forward on
every request, including reused Photos windows; they are not left always on top.
Repeated exports create new folders. Free slots are excluded;
cycles and disagreement between parent references and contents chains appear
as diagnostics. Stored IDs and parent links stay within their archive and map;
live IDs remain cache slots. J filters by map; K includes live/stored filters.
Closed
containers use verified usecode gump mappings where known, with saved
shape/frame taking priority. Composition preserves native pixels, includes
editor markers and keeps nested contents inside their own containers. Missing
storage metadata leaves empty artwork available with a diagnostic. Unknown
NPC gumps use an explicitly labelled backpack preview; saved, Avatar and corpse
artwork retain priority. Preview
positions never change the save. See [the container browser reference](reference/u8/container_browser/u8_container_browser.md).

#### `u8 map-browse`

Choose a matching STATIC owner and native save/GAMEDAT, then browse complete
FIXED/NONFIXED records with shared arrow/Enter menus, hotkeys and redirected
input. Preview top-down colour samples or native isometric PNGs in the image
viewer. Inspect objects, parent/child containers and named captured NPC slots;
open the existing shape and NPC browsers and return to the map.

```powershell
conda run --no-capture-output -n titanDev titan u8 map-browse --game-dir C:\ULTIMA8
conda run --no-capture-output -n titanDev titan u8 map-browse C:\ULTIMA8\cloud_saves\GAMEDAT --shapes C:\ULTIMA8\ENGLISH\STATIC\U8SHAPES.FLX --map 8
titan u8 map-browse --game-dir C:\ULTIMA8\ENGLISH --static-only
titan u8 map-browse C:\ULTIMA8\cloud_saves\GAMEDAT --shapes C:\ULTIMA8\ENGLISH\STATIC\U8SHAPES.FLX --map 8 --export -o titan-out/u8_map_browse_export
```

| Option | Meaning |
| --- | --- |
| Optional `SOURCE` | Native U8SAVE, GAMEDAT directory or loose NONFIXED.DAT |
| `--game-dir` | U8 installation, language or STATIC directory |
| `--shapes`, `--palette/-p` | Matching world U8SHAPES.FLX and U8PAL.PAL |
| `--fixed`, `--globs` | Explicit FIXED.DAT and GLOB.FLX; otherwise same STATIC owner |
| `--map/-m` | Initial map slot, 0-255; zero is the NPC registry, not a world map |
| `--names` | Optional `npc_id,name` CSV overrides |
| `--static-only` | FIXED data without a save snapshot |
| `--export` | Export selected `--map` and exit |
| `--output-dir/-o` | Report parent folder; default `<data folder>/u8/exports/map-browse` |

The map menu supports **T/I** overview/isometric preview, **O** objects,
**N** named NPCs, **F** filters, **V** projection/overview scale/grid,
**E** export, **M** another map and **Q** quit. Filters cover storage, record
scope, exact shape, text search, world Z and roofs. Editor markers are hidden
in images by default; a filter toggle shows them, and their raw records remain
available in the object list/exports. GLOB children are expanded
before height/roof filtering; inventory Z remains an equipment/containment field.
Each export creates a fresh `map_NNN_report[_NNN]` folder with `index.html`,
`overview.png`, `isometric.png`, `objects.csv` and `report.json`.

Record identity is archive + map + record index, never a cached item ID.
NPC links use captured allocated NPC slots; the raw `npc_num` byte also has
egg-specific meanings. Missing/malformed GLOBs and invalid sprite references
appear as rendering diagnostics. PNGs preserve native isometric pixels; the
overview samples colours. These views do not run game lighting, animation or
usecode. Existing reports and source STATIC/GAMEDAT files are preserved.

Format/workflow notes: `reference/u8/map_browser/u8_map_browser.md`.

#### `u8 world-query` / `u8 egg-query`

Search U8 world placements, inventories and egg/trigger definitions across all
captured maps. Both commands open paged interactive result browsers unless
`--format table|csv|json` or `--export` is supplied. Loaded-map ITEMCACH replaces
stored FIXED/NONFIXED for that map; unloaded maps retain both archive identities.

```powershell
conda run --no-capture-output -n titanDev titan u8 world-query --game-dir C:\ULTIMA8
conda run --no-capture-output -n titanDev titan u8 egg-query --game-dir C:\ULTIMA8
titan u8 world-query C:\ULTIMA8\cloud_saves\GAMEDAT --shapes C:\ULTIMA8\ENGLISH\STATIC\U8SHAPES.FLX --shape 143 --scope all --export
titan u8 egg-query C:\ULTIMA8\cloud_saves\GAMEDAT --shapes C:\ULTIMA8\ENGLISH\STATIC\U8SHAPES.FLX --type usecode --type teleport --type destination --type monster --type ambient --export
```

Common filters: `--query`, repeatable `--shape`, `--map`, `--family`,
`--storage all|cache|fixed|nonfixed|glob`, `--scope world|all|contained|diagnostics`,
`--area x0,y0,x1,y1` (native world units), `--min-z` / `--max-z`, `--status-mask`,
and `--shape-flags`. `--expand-globs` optionally searches lazily derived children;
ordinary searches include their structural stamp records. `--static-only`
searches FIXED without a snapshot. Contained spatial filters use the top-level
owner's position, never packed inventory coordinates.

Egg filters add repeatable `--type usecode|teleport|destination|teleport_other|monster|glob|ambient`,
`--class` (U8 usecode class, decimal/hex), `--destination-map` and
`--destination-id`. TYPEFLAG is required. Native fields include 32-unit hatch
ranges, usecode classes and bundled labels, teleport target links, spawn count,
shape, activity and the native eight-entry probability table. SI_NOISY entries
are labelled candidates; arbitrary usecode handlers and fired state are not
inferred.

F edits filters; K/J pages results; E exports; details link sprites, shapes,
parents/stamps, inventories/NPCs, stored maps and teleport destinations.
Exports create fresh `world[_NNN]` / `eggs[_NNN]` folders under
`<data folder>/u8/exports/world-query` / `<data folder>/u8/exports/egg-query` (override with
`-o`), with complete CSV/JSON, offline paged/searchable HTML and up to 64 distinct
native sprite previews. Existing reports and game files are preserved.

See [U8 world and egg search](reference/u8/world_search/u8_world_search.md)
for coverage, field meanings and limitations.

#### `u8 save-browse`

Choose a native U8SAVE archive or current GAMEDAT and browse verified state
with Titan's shared arrow/Enter menus, hotkeys and redirected-input fallback.
Graphics are loaded when requested; data views work without U8SHAPES.FLX.

```powershell
titan u8 save-browse --game-dir C:\ULTIMA8
titan u8 save-browse C:\ULTIMA8\cloud_saves\SAVEGAME\U8SAVE.005 --compare C:\ULTIMA8\cloud_saves\GAMEDAT
conda run --no-capture-output -n titanDev titan u8 save-browse --game-dir C:\ULTIMA8
```

| Argument / option | Meaning |
|---|---|
| `SOURCE` | Optional initial native U8SAVE or GAMEDAT folder; otherwise choose interactively |
| `--game-dir DIR` | U8 installation, language or STATIC directory for source discovery and graphics |
| `--compare SOURCE` | Initial comparison target; selected primary save is the before snapshot |
| `--shapes FILE` | Matching U8SHAPES.FLX for optional NPC/shape previews |
| `-p`, `--palette FILE` | Matching U8PAL.PAL; otherwise the shapes owner |
| `--anim FILE` | Matching ANIM.DAT for optional animation browsing |
| `--symbols FILE` | Optional native FLAGSYM.DAT with verified offsets and widths |
| `--names CSV` | Optional `npc_id,name` overrides shared with NPC reports |
| `-o`, `--output-dir DIR` | Export root; default `<data folder>/u8/exports/save-browse` |

**O** shows coverage and complete overview; **F** browses entries with hex
inspection and extraction. **A/N/I/R/G/M/U/V/K** open Avatar, named NPCs,
cached items, cache regions, global flags, stored maps, container gumps,
gump rectangles and kernel processes. Rows support search, paging and
JSON/CSV/text exports. Global flags support explicit bit index/width and
all-bit views; NPCs/items/regions/maps can include empty/free slots.

**P** opens the NPC artwork/equipment/animation browser within the captured
snapshot; **Q** there returns to save browsing. Map rows open stored records
and kernel rows open process details. Shape-bearing records can open frame
and animation browsing. **C** compares another snapshot, retaining complete
counts for limited previews and exporting all differences. **E** produces
an offline HTML overview and JSON/CSV data bundle. **D** chooses another
primary snapshot and clears its comparison; **W** changes graphics, **Q** quits.

Missing state remains missing in the entry inventory; absent FLAG.DAT uses
the native zero default. Invalid known entries remain inspectable as bytes;
unknown entries remain opaque and kernel coverage remains partial. Sources
and existing exports are preserved; repeated exports choose new names.
See [the save browser reference](reference/u8/save_browser/u8_save_browser_reference.md).

#### `u8 npc-browse`

Browse native NPCs from current GAMEDAT, a U8SAVE archive or paired loose
NPCDATA/ITEMCACH files. Uses the same source menus, terminal artwork and
animation player as shape browsing. Character names come from permanent NPC
usecode classes, with saved Avatar names and optional CSV overrides.

```powershell
titan u8 npc-browse --game-dir C:\ULTIMA8
titan u8 npc-browse C:\ULTIMA8\cloud_saves\GAMEDAT --shapes C:\ULTIMA8\ENGLISH\STATIC\U8SHAPES.FLX --npc 7
conda run --no-capture-output -n titanDev titan u8 npc-browse --game-dir C:\ULTIMA8
```

| Argument / option | Meaning |
|---|---|
| `SOURCE` | Optional initial save, GAMEDAT directory or loose NPCDATA.DAT; otherwise choose interactively |
| `--game-dir DIR` | U8 installation, language or STATIC directory for graphics selection |
| `--shapes FILE` | Initial matching U8SHAPES.FLX; otherwise configured or selected graphics |
| `-p`, `--palette FILE` | Explicit U8PAL.PAL; otherwise selected shapes owner |
| `--anim FILE` | Explicit matching ANIM.DAT; otherwise selected shapes owner |
| `--itemcach FILE` | Cache override for the initial snapshot; otherwise paired save/directory/sibling |
| `--npc N` | Open native slot 0–255 directly, including unused state |
| `--names CSV` | Optional unique `npc_id,name` overrides |
| `-o`, `--output-dir DIR` | Export root; default `<data folder>/u8/exports/npc-browse` |

NPC lists support number/name/usecode/shape-class search, paging, stored-map
and shape filters, and allocated/alive/dead/unused/all views. Allocation uses
cache free-list membership and a nonzero shape; `in_use` is not sufficient in
initial saves. Alive/dead filters use the native `dead` bit, not HP alone.

In details, **N/B** move through the current search/filter, **S** returns to
selection/search, **F** changes filters, **T** shows complete stored state,
and **I** inspects the eight numbered equipment references with item artwork
and invalid/free-reference diagnostics. The NPC preview uses its full stored
frame and item flip flag. Missing artwork leaves the state view usable.

For allocated NPCs, **G** opens the inventory gump with its contents and **C**
opens nested inventory browsing; **B** there returns to the same NPC. An empty
inventory still opens its artwork. Saved gumps take priority, followed by native
Avatar/corpse artwork and a labelled backpack fallback for other NPCs. G previews
remain in the output root's `inventory_previews` folder; viewer launch failures
print the PNG path so it can be opened manually.

**A** opens this NPC's sprite/animation browser; **M** selects an action or raw
frames, **D** selects direction, **P** plays the preview, and **Q** returns to
NPC details. **O** opens the snapshot overview, **D** in NPC details chooses
another snapshot, **W** changes graphics source, and **Q** quits. Source changes
clear the initial cache override; graphics changes reload owner-specific assets.

**E** exports the current named NPC list to CSV, one NPC's full JSON, one NPC's
HTML/CSV/contact-sheet bundle, or the complete allocated-NPC report. Existing
files are preserved by choosing new filenames/directories. Redirected input
uses line menus and skips terminal artwork; desktop terminals support arrows,
Enter, hotkeys, path completion and live animation playback.

Names use the native permanent-NPC dispatch rule `NPC slot + 1024`, with
status `0x80` clear. `npc_name`, `npc_usecode_class`, `npc_usecode_name` and
`label_source` preserve the distinction between character identities, bundled
English usecode symbols and shared sprite classes. See
[the NPC browser reference](reference/u8/npc_browser/u8_npc_browser_reference.md).

#### `u8 shape-browse`

Browse world sprites, gumps and font glyphs with Titan's shared interactive
menus, terminal images and animation player. Start from configured U8 paths
or select an installation/language/STATIC folder. Shape IDs retain their
native archive slots, including gaps. Search by decimal/hex ID or bundled
usecode class label; labels apply to world shapes, not gumps/fonts.

```powershell
titan u8 shape-browse
titan u8 shape-browse --game-dir C:\ULTIMA8
titan u8 shape-browse --archive C:\ULTIMA8\ENGLISH\STATIC\U8SHAPES.FLX --shape 1 --action 7 --direction 2 --overlay 1
```

| Option | Meaning |
|---|---|
| `--game-dir DIR` | Installation root, language folder or STATIC directory; otherwise use configured U8 base/archive owner |
| `--archive FILE` | Start directly with a Flex archive or standalone `.shp` |
| `--shape N` | Initial populated native shape ID; also assigns a standalone file's ID |
| `--frame N` | Initial raw sprite frame, or sequence step when `--action` is supplied; default 0 |
| `-p`, `--palette FILE` | Explicit U8 palette; otherwise use the selected archive owner's configured palette or U8PAL.PAL |
| `--typeflag FILE` | Explicit TYPEFLAG.DAT; otherwise load the world archive owner's file |
| `--anim FILE` | Explicit ANIM.DAT; otherwise load the world archive owner's file |
| `--wpnovlay FILE` | Explicit WPNOVLAY.DAT, paired with ANIM.DAT |
| `--action N` | Initial actor action, 0–63; default raw sprite frames |
| `--direction N` | 0=N, 1=NE, 2=E, 3=SE, 4=S, 5=SW, 6=W, 7=NW; default 0 |
| `--overlay N` | Avatar weapon/glow slot; requires `--shape 1 --action N` |
| `-o`, `--output-dir DIR` | Default export root; `<data folder>/u8/exports/shape-browse` |

Arrow keys/Enter or hotkeys select menus; redirected input uses line menus.
Folder/file prompts support Tab completion in a desktop terminal.
U8 previews use solid background cells and show source/rendered
dimensions. Previews retain native pixels when the available width permits;
static images retain taller artwork in scrollback. Playback also fits the
available height and updates when resized. A full-detail 128×102 backpack
needs 260 columns (and 108 rows during playback). Reduce the terminal font
size or zoom for smaller physical artwork without dropping source pixels.
Use **I** to open the original pixels when the terminal is too narrow.
When launching through Conda, use `conda run --no-capture-output -n titanDev
titan u8 shape-browse` to keep terminal menus/images connected.

| Browser control | Action |
|---|---|
| `F` / `B`, `N` | Next/previous frame or ANIM step; choose an index |
| `S`, `J` / `K` | Paged/searchable shape picker; next/previous matching shape |
| `O` | Filter all/animated shapes, or TYPEFLAG fixed/solid/container/equipment/roof/translucent properties |
| `M`, `D`, `U` | Actor action/raw frames; direction; available avatar weapon/glow overlay |
| `H`, `T` | Current ANIM node details; shape properties and frame metadata |
| `P` | Live terminal playback: Space pauses/resumes, `+`/`-` changes speed, Q/Esc returns |
| `I`, `V` | Open current image or a sheet of up to twelve frames/steps |
| `E` | Export indexed/RGBA frames, named contact sheet sets, an aligned sequence GIF, or complete JSON metadata |
| `L`, `A`, `W`, `Q` | Change palette, archive, data source, or quit |

PNG exports retain native frame dimensions; indexed PNGs preserve palette
indices and transparent index 255. GIF previews align frame drawing origins
and apply ANIM flips and WPNOVLAY screen offsets. GIF speed is chosen during
export, from 20–2000 ms per step. Existing files and loaded source files are
preserved; choose another output path if a filename is already present.

In **E → C (Named contact sheet frame sets)** choose raw frame ranges or
named ANIM action/direction sets, then the current set, one selected set,
or all sets for the current shape. Raw sheets contain up to twelve frames;
longer ANIM sequences produce multiple sheets, covering every step. Each
sheet shows its group name and native frame/step numbers. Examples:

```text
shape_0001_action_07_attack_e_steps_0000_0005.png
shape_0001_action_07_attack_e_overlay_1_sword_steps_0000_0005.png
shape_0001_frames_0012_0023.png
```

Animation sets keep aligned drawing origins and ANIM flips. A selected
avatar overlay is included where the action has matching WPNOVLAY data;
its slot and name appear in the filename. Default directories are
`shape_NNNN_contact_sheets/animations` and
`shape_NNNN_contact_sheets/raw_frames` beneath the export root. Saving all
sets applies to the current shape and preserves existing output files.

Metadata and palettes stay with the selected archive owner. Explicit flags
can pair external files deliberately. Missing metadata leaves raw browsing
available; malformed automatic metadata produces a diagnostic. Gumps/fonts
and generic standalone files do not acquire world metadata automatically.
Configured archive/palette/metadata paths apply only within the selected
owner directory. Redirected sessions save exports and preview files without
launching desktop viewers; live playback needs a desktop terminal.

Actor previews show sprites at a chosen viewer speed. Movement, collision,
sound, usecode, palette cycling and destination-dependent XFORMPAL blending
are not simulated. JSON reports retain ANIM repeat values and node fields.
See [the U8 shape browser reference](reference/u8/shape_browser/u8_shape_browser_reference.md)
for ownership, rendering and validation details.

### Shape commands

---

#### `u8 shape-export`

Export all frames from a single U8 Shape (`.shp`) file to PNG images.

```
titan u8 shape-export <file> [-p PAL] [-o DIR]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to the `.shp` shape file |
| `-p FILE`, `--palette FILE` | Path to `.pal` palette (default: greyscale) |
| `-o DIR`, `--output-dir DIR` | Output directory (default: `./<shapename>/`) |

Frames are saved as `<shapename>_fNNNN.png`. When the input filename stem is
numeric (for example `0068.shp`), Titan checks its bundled
`usecode_classes.csv` mapping and uses the matching U8 class name when
available, producing filenames such as `0068_DOOR_NS_f0000.png`.

**Example**
```bash
titan u8 shape-export shapes/0001.shp -p U8PAL.PAL -o out/
```

---

#### `u8 shape-batch`

Batch-export all `.shp` files in a directory to PNG, or export every
non-empty shape directly from a U8 Flex shape archive such as
`U8SHAPES.FLX` or `U8GUMPS.FLX`.

```
titan u8 shape-batch <directory-or-archive.flx> [-p PAL] [-o DIR]
```

| Argument | Description |
|----------|-------------|
| `directory-or-archive.flx` | Directory containing `.shp` files, or a U8 Flex shape archive |
| `-p FILE`, `--palette FILE` | Path to `.pal` palette (default: greyscale) |
| `-o DIR`, `--output-dir DIR` | Output directory (default: `<dir>/png/` for directory input, `<name>_png/` for FLX input) |

Class names apply only to world shapes. For `U8SHAPES.FLX` input, each
exported shape uses its slot number plus bundled class name when available
(for example `0068_DOOR_NS_f0000.png`), with numeric fallback for unmapped
shapes. Any other archive, such as `U8GUMPS.FLX`, gets plain slot numbers
(`0037_f0000.png`), because its numbers are not usecode class IDs.

For directory input, Titan uses the same numeric-stem class-name expansion as
`shape-export`, except for files whose `NNNN.meta.txt` sidecar (written when
an archive is extracted) names an archive other than `U8SHAPES.FLX`.

**Example**
```bash
titan u8 shape-batch shapes/ -p U8PAL.PAL -o shapes_png/

# Directly from the archive
titan u8 shape-batch STATIC/U8SHAPES.FLX -p STATIC/U8PAL.PAL -o u8shapes_png/

# Gumps (paperdoll, containers, spellbook, menus)
titan u8 shape-batch STATIC/U8GUMPS.FLX -p STATIC/U8PAL.PAL -o u8gumps_png/
```

---

#### `u8 shape-import`

Import edited PNG frames back into a U8 shape file.

```
titan u8 shape-import <directory> --original FILE [-p PAL] [-o FILE]
```

| Argument | Description |
|----------|-------------|
| `directory` | Directory containing `*_fNNNN.png` frame images |
| `--original FILE` | Original `.shp` file (provides metadata reference) |
| `-p FILE`, `--palette FILE` | Path to `.pal` palette for colour quantisation |
| `-o FILE`, `--output FILE` | Output `.shp` path (default: `<base>_imported.shp`) |

**Example**
```bash
titan u8 shape-import edited_frames/ --original shapes/0001.shp -p U8PAL.PAL -o 0001_new.shp
```

---

#### `u8 shape-convert-u7`

Convert a U8 static/scenery shape into a U7/Exult-compatible shape, for
porting U8 art into a U7 de-make (see `titan.u8.u7_shape_convert`'s
module docstring for the full reasoning). Both engines share the same
2:1 dimetric projection and 8-direction sprite convention, so this is a
**resize + palette requantize + hotspot-convention shift** (U8's
bottom-center hotspot -> U7's bottom-right corner), not a geometric
reprojection. Target size is footprint-calibrated against a real U7
`STATIC` directory's own `SHAPES.VGA`/`TFA.DAT` (matched by tile
footprint, then applied as one uniform scale factor -- not a forced
absolute width/height, which real testing showed distorts shapes whose
aspect ratio doesn't match the "typical" object at that footprint).
Static/scenery shapes only (furniture, items, decor) -- not actor/NPC
animation sets, a distinct frame-semantics problem. **Known
limitation**: multi-orientation objects (e.g. a desk with separate U8
shapes per facing) don't reliably map onto U7's compass convention --
confirmed both mathematically and visually, and confirmed *not*
fixable by a per-pixel rotate/skew (produces a garbled result; see the
module docstring for the full investigation). Visually verify facing
when placing converted multi-orientation objects.

```
titan u8 shape-convert-u7 <file> <shape_num> --typeflag FILE --u7-static DIR [--u8-palette FILE] [--u7-palette FILE] [-o FILE]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to the U8 `.shp` file to convert |
| `shape_num` | This shape's number in `TYPEFLAG.DAT`/`U8SHAPES.FLX` (for footprint lookup) |
| `--typeflag FILE` | Path to U8's `TYPEFLAG.DAT` |
| `--u7-static DIR` | Path to a real U7/Exult `STATIC` directory (`SHAPES.VGA` + `TFA.DAT`) |
| `--u8-palette FILE` | Path to `U8PAL.PAL` |
| `--u7-palette FILE` | Path to U7's `PALETTES.FLX` (default: `<u7-static>/PALETTES.FLX`) |
| `-o FILE`, `--output FILE` | Output `.shp` path (default: `<name>_u7.shp`) |

**Example**
```bash
titan u8 shape-convert-u7 shapes/0078.shp 78 --typeflag STATIC/TYPEFLAG.DAT \
  --u7-static /path/to/ultima7/STATIC --u8-palette STATIC/U8PAL.PAL -o 0078_u7.shp
```

---

#### `u8 shape-convert-u7-all`

Batch version of `shape-convert-u7`: converts every used shape in a
`U8SHAPES.FLX` archive, one `.shp` file each (named `<shape_num>.shp`),
with the exact same options. The U7 footprint size calibration table
is built once and reused for the whole batch. Real-data run (BG
`U8SHAPES.FLX`, 2048 slots): 855 shapes converted (21,450 total
frames), 1,193 empty slots skipped, 0 failures.

```
titan u8 shape-convert-u7-all <file> --typeflag FILE --u7-static DIR [--u8-palette FILE] [--u7-palette FILE] [-o DIR]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to `U8SHAPES.FLX` |
| `--typeflag FILE` | Path to U8's `TYPEFLAG.DAT` |
| `--u7-static DIR` | Path to a real U7/Exult `STATIC` directory (`SHAPES.VGA` + `TFA.DAT`) |
| `--u8-palette FILE` | Path to `U8PAL.PAL` |
| `--u7-palette FILE` | Path to U7's `PALETTES.FLX` (default: `<u7-static>/PALETTES.FLX`) |
| `-o DIR`, `--output-dir DIR` | Output directory (default: `<data folder>/u8/exports/shape-convert-u7-all`) |

**Example**
```bash
titan u8 shape-convert-u7-all STATIC/U8SHAPES.FLX --typeflag STATIC/TYPEFLAG.DAT \
  --u7-static /path/to/ultima7/STATIC --u8-palette STATIC/U8PAL.PAL -o u7_shapes/
```

---

### Palette commands

---

#### `u8 palette-export`

Export a U8 palette (`.pal`) as a PNG colour swatch and text dump.

```
titan u8 palette-export <file> [-o DIR] [--effect NAME]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to `.pal` file |
| `-o DIR`, `--output-dir DIR` | Output directory (default: current directory) |
| `--effect NAME` | What the game turns the palette into: `greyscale`, `no-red`, `rain-storm`, `fire-storm`, `saturate`, `gbr-shift` or `brg-shift`; `all` writes every one, the palette itself included. Default: `normal`, the palette as stored |

Outputs a 256-colour swatch PNG and a plain-text index listing.

**Example**
```bash
titan u8 palette-export U8PAL.PAL -o palette/
titan u8 palette-export U8PAL.PAL --effect rain-storm -o palette/
```

---

### Music commands

---

#### `u8 music-export`

Extract and convert music from `MUSIC.FLX` (Flex archive of XMIDI tracks)
to standard MIDI files in a single step.  Also handles standalone `.xmi`
files.

```
titan u8 music-export <file> [-o DIR]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to `MUSIC.FLX` or a standalone `.xmi` file |
| `-o DIR`, `--output-dir DIR` | Output directory (default: `<name>_midi/`) |

Multi-track XMIDI files (e.g. records 258, 260) are converted to MIDI
Format 1 with all tracks preserved.  Single-track records produce Format 0.
When exporting from `MUSIC.FLX`, Titan uses the embedded playlist names for
output filenames when available (for example `0001_intro.mid`).

**Examples**
```bash
# One-step: Flex archive → MIDI
titan u8 music-export MUSIC.FLX -o music_midi/

# Standalone XMIDI file
titan u8 music-export some_track.xmi -o midi/
```

---

### Sound commands

---

#### `u8 sound-export-all`

Extract and decode all Sonarc audio from `SOUND.FLX` to WAV in a single
step.

```
titan u8 sound-export-all <file> [-o DIR]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to `SOUND.FLX` (Flex archive of Sonarc audio) |
| `-o DIR`, `--output-dir DIR` | Output directory (default: `<name>_wav/`) |

When `SOUND.FLX` contains its standard 8-byte embedded SFX name table,
Titan uses those identifiers in the output filenames when available
(for example `0001_GRUNT7A.wav`).

**Example**
```bash
titan u8 sound-export-all SOUND.FLX -o sound_wav/
```

---

#### `u8 sound-export`

Decode a single Sonarc-compressed audio file (`.raw`) to WAV.

```
titan u8 sound-export <file> [-o DIR]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to `.raw` Sonarc audio file |
| `-o DIR`, `--output-dir DIR` | Output directory (default: `./<name>/`) |

**Example**
```bash
titan u8 sound-export sound_raw/0001.raw -o sound_wav/
```

---

#### `u8 sound-batch`

Batch-decode all Sonarc `.raw` files in a directory to WAV.

```
titan u8 sound-batch <directory> [-o DIR]
```

| Argument | Description |
|----------|-------------|
| `directory` | Directory containing `.raw` files |
| `-o DIR`, `--output-dir DIR` | Output directory (default: `<dir>/wav/`) |

**Example**
```bash
titan u8 sound-batch sound_raw/ -o sound_wav/
```

---

### Low-level music commands (shared / root)

These root-level commands operate on individual pre-extracted `.xmi` files.
For most workflows, prefer the game-specific one-step commands above.

---

#### `music-export`

Convert a single XMIDI (`.xmi`) file to standard MIDI.

```
titan music-export <file> [-o DIR]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to `.xmi` XMIDI file |
| `-o DIR`, `--output-dir DIR` | Output directory (default: `./<name>/`) |

**Example**
```bash
titan music-export music_xmi/0044.xmi -o midi/
```

---

#### `music-batch`

Batch-convert all XMIDI `.xmi` files in a directory to standard MIDI.

```
titan music-batch <directory> [-o DIR]
```

| Argument | Description |
|----------|-------------|
| `directory` | Directory containing `.xmi` files |
| `-o DIR`, `--output-dir DIR` | Output directory (default: `<dir>/midi/`) |

**Example**
```bash
titan music-batch music_xmi/ -o music_midi/
```

---

### U8 map commands

All four U8 map commands share a common set of **config-aware path flags** and
**filtering / display flags** documented below.

#### Common path flags (config-aware)

These are optional when a `titan.toml` config is active that provides them.
CLI values always override config values.

| Flag | Description |
|------|-------------|
| `--fixed PATH` | Path to `FIXED.DAT` (static world object data) |
| `--shapes DIR` | Directory of pre-extracted `.shp` shape files (from `flex-extract U8SHAPES.FLX`) |
| `--globs DIR` | Directory of pre-extracted GLOB `.dat` files (from `flex-extract GLOB.FLX`) |
| `--palette PATH`, `-p PATH` | Path to `U8PAL.PAL` colour palette |
| `--typeflag PATH` | Path to `TYPEFLAG.DAT`. Enables engine-accurate pairwise depth sorting for correct building/wall rendering. Highly recommended |
| `--save SAVE` | Save to overlay: a slot number (`3`), a file name (`U8SAVE.003`) or a path to a native U8SAVE or loose `NONFIXED.DAT`. Slots and bare names are read from `[u8.paths] savegame`. Without it, `[u8.paths] nonfixed` is the default; with neither, the base world is drawn. Merges stored dynamic world items into the render. NPC registry slot 0 and inventory records are excluded; active cached state is a separate snapshot. |

FIXED and NONFIXED use the shared complete 16-byte record parser. Contained
items are excluded using their native flags, including nested inventories;
TYPEFLAG is unnecessary for containment. NONFIXED slot 0 stores the NPC
registry, rather than world map 0. Use `fixed-dump`/`nonfixed-dump` below to
inspect every raw field, parent link and rejected-record diagnostic. Stored
world items retain flags, quality, NPC/map bytes, next reference and source
record metadata. Rendering remains a static view and does not execute item
status behavior or reconstruct NPC placements from registry/cache state.

All four commands combine eligible FIXED and NONFIXED placements before map
selection, so a map with only NONFIXED world items is supported. GLOB references
from either source expand before shape filtering. The saved `FLIPPED` status
mirrors sprite pixels about their origin and swaps X/Y TYPEFLAG footpads for
depth sorting; the sampler uses mirrored coordinates for its colour samples.
Other runtime status effects, including invisibility/translucency blending,
remain outside these static views.

#### Common filter flags

All map commands accept these typeflag-based exclusion switches.
`--typeflag` must be provided (or configured) to use them.

| Flag | Excludes |
|------|----------|
| `--no-fixed` | `SI_FIXED` — immovable/static objects |
| `--no-solid` | `SI_SOLID` — collision geometry |
| `--no-sea` | `SI_SEA` — water tiles |
| `--no-land` | `SI_LAND` — ground / floor tiles |
| `--no-occl` | `SI_OCCL` — occluders |
| `--no-bag` | `SI_BAG` — containers |
| `--no-damaging` | `SI_DAMAGING` — damage-dealing tiles |
| `--no-noisy` | `SI_NOISY` — ambient sound triggers |
| `--no-draw` | `SI_DRAW` — non-drawable objects |
| `--no-ignore` | `SI_IGNORE` — ignored objects |
| `--no-roof` | `SI_ROOF` — roof tiles (useful for interior views) |
| `--no-transl` | `SI_TRANSL` — translucent objects |
| `--no-editor` | `SI_EDITOR` — editor-only objects (usecode eggs, monster eggs, teleport eggs, collision volumes, debug markers). **Recommended** for player-accurate renders |
| `--no-explode` | `SI_EXPLODE` — explosive objects (1 shape in vanilla U8) |
| `--no-unk46` | `SI_UNKNOWN46` — reserved flag bit 14 (39 shapes in vanilla U8) |
| `--no-unk47` | `SI_UNKNOWN47` — reserved flag bit 15 (1 shape in vanilla U8) |

> **Tip — player-accurate renders:** For renders closest to what the original
> engine displays, use `--no-editor --no-ignore` together with
> `--save 0` (slot 0). Editor shapes (eggs, debug markers, translucent
> collision volumes) and ignored shapes are never drawn by the game engine.

#### Common display flags

| Flag | Default | Description |
|------|---------|-------------|
| `--grid` | off | Overlay chunk grid lines at 512-world-unit spacing with coordinate labels |
| `--grid-size PX` | `2` | Grid line thickness in pixels |

#### Depth sorting

When `--typeflag` is provided (or configured via `titan.toml`), the map
renderer uses an **engine-accurate dependency-graph depth sort**:

1. **Initial ordering** by `(z, x, y)` matching the engine's `ListLessThan`.
2. **Screen-space bounding boxes** computed per-object using the `iso_classic`
   projection formulas.
3. **Sweep-line overlap detection** across screen-X, building pairwise
   dependency edges via the full `SortItem::operator<` comparator
   (including animtype, translucency, draw-flag, solidity, and occlusion
   tie-breaking for flat objects).
4. **Iterative topological DFS** paint order with silent cycle handling.

Without `--typeflag`, objects are sorted by a simple `(z, x, y)` key which
may produce incorrect layering in buildings with overlapping walls and roofs.

#### View projections

| View | Description |
|------|-------------|
| `iso_classic` | **(default)** U8 native 2:1 isometric |
| `iso_high` | Steeper isometric — more top-down angle |
| `iso_low` | Shallower isometric — emphasises wall faces |
| `iso_north` | North facade faces the camera |
| `iso_south` | South facade faces the camera |
| `birdseye` | Pure top-down orthographic |

---

#### `u8 map-render`

Render a single U8 map to a PNG image.

```
titan u8 map-render [path flags] --map N [--view VIEW] [-o FILE] [filter flags] [display flags]
```

| Argument | Required | Description |
|----------|----------|-------------|
| `--map N`, `-m N` | **yes** | Map number (0–255) |
| `--view VIEW`, `-V VIEW` | no | Projection view (default: `iso_classic`) |
| `--resolution full\|75\|50\|25` | no | Output size in percent of full resolution (default: `25`) |
| `-o FILE`, `--output FILE` | no | Output PNG path (default: `<data folder>/u8/exports/map-render/map_<N>_<view>[_<P>pct].png`) |

**Examples**

Without config (all paths explicit):
```bash
titan u8 map-render \
  --fixed FIXED.DAT --shapes shapes/ --globs globs/ -p U8PAL.PAL \
  --typeflag TYPEFLAG.DAT --map 5 -o map_005.png
```

With `titan.toml` (paths from config):
```bash
titan u8 map-render -m 5
titan u8 map-render -m 5 --view iso_high -o map_005_high.png
titan u8 map-render -m 39 --save 3            # overlay save slot 3
titan u8 map-render -m 0  --no-roof               # remove roof tiles
```

---

#### `u8 map-render-all`

Render every non-empty U8 map (or a selection) in one or more projection views.

```
titan u8 map-render-all [path flags] [-o DIR] [--views VIEW ...] [--maps N ...] [filter flags] [display flags]
```

| Argument | Default | Description |
|----------|---------|-------------|
| `-o DIR`, `--output-dir DIR` | `<data folder>/u8/exports/map-render-all` | Output directory |
| `--views VIEW ...` | all views | One or more projection views to render |
| `--maps N ...` | all non-empty | Specific map numbers to render |

Output files are named `map_<NNN>_<view>.png`.

**Examples**
```bash
# Render all maps, all views (with config)
titan u8 map-render-all

# Render specific maps in two views
titan u8 map-render-all --maps 0 5 39 --views iso_classic iso_high -o renders/

# No-config form
titan u8 map-render-all \
  --fixed FIXED.DAT --shapes shapes/ --globs globs/ -p U8PAL.PAL \
  --typeflag TYPEFLAG.DAT --maps 5 39 --views iso_classic
```

---

#### `u8 map-sample`

Render a top-down colour-sampled minimap of a single U8 map.

```
titan u8 map-sample [path flags] --map N [-s N] [-o FILE] [filter flags]
```

| Argument | Default | Description |
|----------|---------|-------------|
| `--map N`, `-m N` | **required** | Map number (0–255) |
| `--scale N`, `-s N` | `64` | World units per output pixel. Lower = higher resolution (32 → 1024 px, 16 → 2048 px for a U8 map) |
| `-o FILE`, `--output FILE` | `map_<N>_sample_<scale>.png` | Output PNG path |

**Examples**
```bash
titan u8 map-sample -m 5 -s 32 -o maps/map_005_mini.png
titan u8 map-sample -m 0 -s 16           # high-res minimap
```

---

#### `u8 map-sample-all`

Colour-sample all (or selected) U8 maps at one or more scales.

```
titan u8 map-sample-all [path flags] [-o DIR] [-s N] [--scales N ...] [--maps N ...] [filter flags]
```

| Argument | Default | Description |
|----------|---------|-------------|
| `-o DIR`, `--output-dir DIR` | `<data folder>/u8/exports/map-sample-all` | Output directory |
| `--scale N`, `-s N` | `64` | Scale to use when `--scales` is not given |
| `--scales N ...` | | One or more scales (overrides `--scale`) |
| `--maps N ...` | all non-empty | Specific map numbers to sample |

**Examples**
```bash
titan u8 map-sample-all --scales 64 32 16 -o minimaps/
titan u8 map-sample-all --maps 0 5 --scales 32
```

---

### U8 data inspection commands

---

#### `u8 anim-dump`

Inspect `ANIM.DAT` actor actions and their eight directional sprite sequences.
This is runtime animation choreography: frame references, movement, sound,
callbacks and flags. It contains no sprite pixels or 3D models.

```
titan u8 anim-dump FILE [--shape N] [--action N] [--direction N]
                      [--frames] [--format text|json|csv] [-o FILE]
```

| Argument | Description |
|----------|-------------|
| `FILE` | Path to native U8 `ANIM.DAT` |
| `--shape N` | Select a shape ID, 0–2047; default: all populated shapes |
| `--action N` | Select an action ID, 0–63; default: all populated actions |
| `--direction N` | Select 0=N, 1=NE, 2=E, 3=SE, 4=S, 5=SW, 6=W, 7=NW; implies frame detail |
| `--frames` | Include frame nodes for every selected direction |
| `--format` | `text` (default), `json`, or `csv` |
| `-o FILE`, `--output FILE` | Write a new report file; default: stdout. Existing files and the source are preserved. |

Without frame detail, output lists actions with frame counts, repeat, flags,
unknown header fields and raw headers. Detailed output also includes sprite
frames, signed Z changes, sound IDs, signed movement, attack range, flip,
on-ground, special-code and usecode-callback bits, unknown fields and raw nodes.
CSV has one row per action, or one row per frame node when detail is requested.
JSON includes total and selected counts; filtering retains original IDs.

`repeat` is the decoded engine wait count, not milliseconds. `delta_dir` is a
signed **9-bit** value in steps of four world units; `movement_world_units`
reports that multiplication, before collision handling. Unknown action IDs
use labels such as `action_36`. Action names are labels, not a promise of
identical behaviour for every actor. Sprite references require the matching
shape archive for validation; this command validates ANIM's own structure.

```bash
titan u8 anim-dump ANIM.DAT
titan u8 anim-dump ANIM.DAT --shape 1 --action 0 --direction 0
titan u8 anim-dump ANIM.DAT --shape 1 --frames --format json -o avatar_actions.json
titan u8 anim-dump ANIM.DAT --action 7 --format csv -o attacks.csv
```

The reusable parser is `titan.u8.U8AnimData`. It rejects malformed offsets,
overlapping offset tables, zero-length populated actions and truncated nodes,
while allowing shared tables/actions and retaining unreferenced file bytes.
See [ANIM.DAT format notes](reference/u8/anim/u8_anim_dat_reference.md) for the binary layout
and the differences between the decoded U8 source and Pentagram.

---

#### `u8 wpnovlay-dump`

Inspect `WPNOVLAY.DAT` weapon overlay sprite frames and signed screen-pixel
offsets. Its Flex record IDs are avatar action IDs; payload lengths depend
on avatar shape 1 in the matching `ANIM.DAT`.

```
titan u8 wpnovlay-dump FILE [--anim FILE] [--action N] [--overlay-type N]
                          [--direction N] [--frames] [--format text|json|csv]
                          [-o FILE]
```

| Argument | Description |
|----------|-------------|
| `FILE` | Path to native U8 `WPNOVLAY.DAT` |
| `--anim FILE` | Matching `ANIM.DAT`; default: `ANIM.DAT` beside the overlay file |
| `--action N` | Select avatar action ID 0–63; default: all populated records |
| `--overlay-type N` | Select an original overlay slot; 0=mace, 1=sword, 2=axe, 3=dagger, 4–6=glows; further slots retained |
| `--direction N` | Select 0=N through 7=NW; implies per-step frame details |
| `--frames` | Include frame details for every selected direction |
| `--format` | `text` (default), `json`, or `csv` |
| `-o FILE`, `--output FILE` | Write a new report file; default: stdout. Both input files and existing outputs are preserved. |

Summary output reports frame/type counts and executable sprite shape mappings.
Detailed output includes sequence step, corresponding avatar sprite frame,
overlay sprite frame, signed X/Y offsets and raw four-byte node hex. Offsets
are screen pixels added to the avatar's draw position, not world movement.
Sprite shapes come from executable tables, not from the overlay file itself;
unassigned slots have no inferred shape mapping. All 15 retail overlay slots
are retained, including glows and unassigned slots. Frame zero is retained
as an ordinary frame value.

CSV has one row per action/type, or one row per node with frame detail. JSON
groups overlay types under actions. The parser rejects invalid Flex bounds,
missing avatar actions and payloads that do not divide into whole overlay
blocks. Use ANIM from the same installation; the format stores no identity
marker that could conclusively validate every pairing.

```bash
titan u8 wpnovlay-dump WPNOVLAY.DAT
titan u8 wpnovlay-dump WPNOVLAY.DAT --action 7 --overlay-type 1 --direction 0
titan u8 wpnovlay-dump WPNOVLAY.DAT --frames --format json -o titan-out/u8_wpnovlay_export/wpnovlay_frames.json
titan u8 wpnovlay-dump WPNOVLAY.DAT --anim ANIM.DAT --frames --format csv -o titan-out/u8_wpnovlay_export/wpnovlay_frames.csv
```

The reusable parser is `titan.u8.U8WeaponOverlayData`. See the
[WPNOVLAY.DAT reference](reference/u8/wpnovlay/u8_wpnovlay_dat_reference.md)
for the layout, executable mappings and runtime selection limits.

---

#### `u8 itemcach-dump`

Inspect saved `ITEMCACH.DAT` item slots and native cache metadata. FILE can
be a loose DAT or a native Origin `U8SAVE` archive containing it.

```
titan u8 itemcach-dump FILE [--item N] [--shape N] [--view items|regions]
                          [--all-slots] [--format text|json|csv] [-o FILE]
```

| Argument | Description |
|----------|-------------|
| `FILE` | Loose `ITEMCACH.DAT` or native `U8SAVE` archive |
| `--item N` | Exact slot ID 0–9215, including free/null data |
| `--shape N` | Filter stored shape ID, 0–65535; items view only |
| `--view` | `items` (default) or `regions`; region view rejects item/shape filters |
| `--all-slots` | Include all 9,216 item slots or all 4,096 region cells |
| `--format` | `text` (default), `json`, or `csv` |
| `-o FILE`, `--output FILE` | New report file; default: stdout. Sources and existing reports are preserved. |

The default items view omits null/free-list slots. It reports stable slot IDs,
raw unsigned fields, allocation membership, status names, container references
and packed gump coordinates. Stored `frame_low` is only the low byte for NPCs;
`npcdata-dump` joins the high byte. Contained/equipped coordinates and Z >= 251
must not be treated as ordinary world positions. `map_num_raw` is the NPC map
field, not a per-object map ID for every ordinary cached item.

JSON includes complete cache metadata, all region cells, free/ethereal list
walks, list diagnostics and retained record tails. CSV has one row per selected
item or region; complex fields use JSON cells. The regions view defaults to
cells with a nonzero head or stored count. Free slots may contain stale shapes;
allocation is classified from lists rather than shape alone.

```bash
titan u8 itemcach-dump U8SAVE.000 --item 1
titan u8 itemcach-dump ITEMCACH.DAT --all-slots --format json -o titan-out/u8_itemcach_export/itemcach_all.json
titan u8 itemcach-dump U8SAVE.000 --view regions --all-slots --format csv -o titan-out/u8_itemcach_export/itemcach_regions.csv
```

The reusable parser is `titan.u8.U8ItemCache`. See the
[ITEMCACH.DAT reference](reference/u8/itemcach/u8_itemcach_dat_reference.md)
for both record layouts, coordinate context and diagnostic limits.

---

#### `u8 npc-animation-report`

Create a master CSV for filtering and offline per-NPC HTML reports with
named animation contact sheets. Join NPC slots to ITEMCACH sprite shapes,
then to the matching shape archive and ANIM actions. The `animation_name`
column sits directly after `frame`; rows retain action, direction and step
because one sprite frame may participate in multiple sequences.

```powershell
titan u8 npc-animation-report C:\ULTIMA8\cloud_saves\GAMEDAT --shapes C:\ULTIMA8\ENGLISH\STATIC\U8SHAPES.FLX -o titan-out/u8_npc_animation_export/gamedat
titan u8 npc-animation-report C:\ULTIMA8\cloud_saves\SAVEGAME\U8SAVE.005 --shapes C:\ULTIMA8\ENGLISH\STATIC\U8SHAPES.FLX --npc 1 -o titan-out/u8_npc_animation_export/avatar
```

| Argument / option | Meaning |
|---|---|
| `SOURCE` | Native U8SAVE archive, GAMEDAT directory, or loose NPCDATA.DAT |
| `--shapes FILE` | Matching U8SHAPES.FLX; otherwise configured U8 shape archive |
| `--anim FILE` | Matching ANIM.DAT; otherwise the shape archive owner's file; required |
| `-p`, `--palette FILE` | Explicit U8PAL.PAL; otherwise the selected shape owner |
| `--itemcach FILE` | Explicit matching ITEMCACH.DAT or save; otherwise the same snapshot or sibling loose file |
| `--npc N` | One native NPC slot, 0–255, including unused data if explicitly selected; default allocated nonzero-shape NPCs |
| `--names FILE` | Optional UTF-8 `npc_id,name` overrides for automatic permanent-NPC names; duplicate/invalid IDs and empty names are rejected |
| `-o`, `--output-dir DIR` | New or empty output directory; default `<data folder>/u8/exports/npc-animation-report` |

Open `index.html` in the output folder. `master.csv` includes frame dimensions
and origins, action headers/repeat/flags, node movement/sound/callback fields,
raw/unknown bytes, saved state and relative HTML/contact-sheet links.
`npcs/npc_NNN.html` contains complete saved NPC/item/equipment details and
expandable action/direction sections. `npc_state.json` preserves the joined
state and `manifest.json` records sources/hashes, counts and diagnostics.

Images under `assets/shape_NNNN/` are shared by NPCs using the same shape.
All action steps are paged into named contact sheets; raw frames not referenced
by ANIM appear separately with no invented action name. Missing sprite
references remain in the CSV and diagnostics; unavailable sheets are omitted.
Images show actor sprites with origin alignment and ANIM flips; equipped
weapon overlays are not inferred. NPC identity is separate from shape class
labels: permanent NPCs use their native slot's named usecode class; Avatar uses
its saved name when available. `--names` overrides these defaults. Unknown
identities retain slot labels. CSV includes `npc_name`, `npc_usecode_class`,
`npc_usecode_name` and `label_source` separately from shape `class_label`.

Saved action/direction/step matches and saved frame matches are separate
columns; they do not claim the snapshot represents a currently executing
animation. Existing outputs and source files are preserved. See
[the NPC animation report reference](reference/u8/npc_animation/u8_npc_animation_reference.md).

#### `u8 npcdata-dump`

Inspect all native NPC state fields and optionally join the matching item
cache for sprite frames, locations and equipment item details.

```
titan u8 npcdata-dump FILE [--itemcach FILE] [--npc N] [--map N]
                         [--all-slots] [--format text|json|csv] [-o FILE]
```

| Argument | Description |
|----------|-------------|
| `FILE` | Loose `NPCDATA.DAT` or native `U8SAVE` archive |
| `--itemcach FILE` | Matching loose ITEMCACH or save; a U8SAVE input pairs automatically |
| `--npc N` | Exact slot ID 0–255, including unused/null data |
| `--map N` | Select stored NPC map ID 0–255; requires paired ITEMCACH |
| `--all-slots` | Include all 256 records, including unused slots |
| `--format` | `text` (default), `json`, or `csv` |
| `-o FILE`, `--output FILE` | New report file; default: stdout. Both sources and existing reports are preserved. |

Records include stats, signed mana, direction, last action, animation step,
fall height, alignment, both complete flag words, equipment references, unknown
bytes and raw 49-byte hex. The 77-byte retail record tail is retained separately.
Paired output reconstructs `item_frame` from both files, retains raw item fields
and resolves the eight numbered equipment slots. Invalid equipment references
receive a diagnostic; free-slot references are retained. CSV list/object fields
are JSON cells.

The initial native saves have every stored `in_use` bit clear. Paired default
selection therefore uses nonzero cache shapes outside free/null lists; unpaired
selection uses nonzero NPC records and labels activity as unknown. `--all-slots`
or an explicit `--npc` exposes unused data. Plain-char stats follow the decoded
signed interpretation; Pentagram reads them unsigned, and raw bytes remain
available for comparison. Use a cache from the same snapshot for a loose pair.

```bash
titan u8 npcdata-dump U8SAVE.000 --npc 1
titan u8 npcdata-dump NPCDATA.DAT --itemcach ITEMCACH.DAT --format json -o titan-out/u8_npcdata_export/npcdata_allocated.json
titan u8 npcdata-dump U8SAVE.000 --all-slots --format csv -o titan-out/u8_npcdata_export/npcdata_all.csv
```

The reusable parser is `titan.u8.U8NpcData`. See the
[NPCDATA.DAT reference](reference/u8/npcdata/u8_npcdata_dat_reference.md)
for packed fields, flag meanings, presence selection and retained tail evidence.

---

#### `u8 fixed-dump` / `u8 nonfixed-dump`

Inspect full native FIXED/NONFIXED item records and their serialized inventory
hierarchy. FIXED takes a loose `FIXED.DAT`; NONFIXED takes a loose DAT or a
native Origin `U8SAVE` archive. These commands use explicit paths.

```
titan u8 fixed-dump FILE [--map N] [--record N] [--shape N]
                         [--view summary|items] [--scope all|world|contained|npc]
                         [--typeflag FILE] [--format text|json|csv] [-o FILE]
titan u8 nonfixed-dump FILE [same options]
```

| Argument | Description |
|----------|-------------|
| `FILE` | FIXED.DAT, NONFIXED.DAT, or a native save for nonfixed |
| `--map N` | Flex slot 0–255; NONFIXED slot 0 is the NPC registry |
| `--record N` | Zero-based record index within `--map`; automatically selects items view |
| `--shape N` | Filter stored shape ID, 0–65535 |
| `--view` | `summary` (default): all 256 directory slots; `items`: complete selected records |
| `--scope` | `all` (default), eligible `world` placements, `contained` inventory items, or `npc` registry roots |
| `--typeflag FILE` | Optional shape-family, shape-flag and equipment-type metadata in items view |
| `--format` | `text` (default), `json`, or `csv` |
| `-o FILE`, `--output FILE` | New report file; default stdout. Input files and existing reports are preserved. |

Summary rows report file offsets, payload sizes, raw/selected record counts,
world/contained/NPC/glob counts, maximum depth and diagnostic counts. Items
rows expose unsigned X/Y/Z, shape/frame, status/quality, NPC/map bytes and
the stored next reference, plus decoded flags, raw 16-byte hex, map-local
parent/root indices, packed gump coordinates and equipment slot.

`CONTAINED` (`0x0008`) changes X to serialized depth, rather than the parent
cache ID used by ITEMCACH. Parent links follow depth-first record order and
never follow the stored next reference. NPC actors can own inventory even
when their shape is not family 6. NONFIXED slot 0 NPCs carry their actual map
in `map_num_raw`; they are not ordinary placements in map 0. The stored frame
is only one byte; these commands do not join NPCDATA or simulate map loading.

All raw records remain inspectable, including null shapes, native-rejected
coordinates and unresolved depths. Bad archive bounds, overlapping payloads
and partial 16-byte items fail with an error. JSON includes the original header,
all 256 directory entries and selected diagnostics; CSV complex fields use
JSON cells. Empty maps appear in the default summary; empty item selections
retain CSV headers. `--record` requires `--map`; other filters intersect.

```bash
titan u8 fixed-dump FIXED.DAT
titan u8 fixed-dump FIXED.DAT --view items --typeflag TYPEFLAG.DAT --format json -o titan-out/u8_fixed_export/fixed_items.json
titan u8 nonfixed-dump U8SAVE.000 --map 0 --view items --format json -o titan-out/u8_nonfixed_export/initial_npc_registry.json
titan u8 nonfixed-dump NONFIXED.DAT --view items --scope contained --format csv -o titan-out/u8_nonfixed_export/gamedat_inventory.csv
```

The reusable parser is `titan.u8.U8MapItems` (`kind="fixed"` or `"nonfixed"`),
with immutable `U8MapItem` records and exact `to_bytes()` retention. See the
[FIXED.DAT reference](reference/u8/fixed/u8_fixed_dat_reference.md) and
[NONFIXED.DAT reference](reference/u8/nonfixed/u8_nonfixed_dat_reference.md).

---

#### `u8 typeflag-dump`

Parse U8 `TYPEFLAG.DAT` and dump all shape physics / flag metadata.

```
titan u8 typeflag-dump <file> [-o DIR]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to `TYPEFLAG.DAT` |
| `-o DIR`, `--output-dir DIR` | Output directory (default: stdout) |

Outputs one line per shape entry with footprint dimensions and all SI_ flag bits.

**Example**
```bash
titan u8 typeflag-dump TYPEFLAG.DAT -o typeflag/
```

---

#### `u8 gumpinfo-dump`

Dump U8 `GUMPAGE.DAT` container gump UI layout data.

```
titan u8 gumpinfo-dump <file> [-o DIR]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to `GUMPAGE.DAT` |
| `-o DIR`, `--output-dir DIR` | Output directory (default: stdout) |

**Example**
```bash
titan u8 gumpinfo-dump GUMPAGE.DAT -o gumpinfo/
```

---

#### `u8 credits-decrypt`

Decrypt U8 `ECREDITS.DAT` or `QUOTES.DAT` to plain text (XOR cipher).

```
titan u8 credits-decrypt <file> [-o DIR]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to `ECREDITS.DAT` or `QUOTES.DAT` |
| `-o DIR`, `--output-dir DIR` | Output directory (default: `./<name>/`) |

**Example**
```bash
titan u8 credits-decrypt ECREDITS.DAT -o credits/
titan u8 credits-decrypt QUOTES.DAT   -o credits/
```

---

#### `u8 xformpal-export`

Export the U8 colour-transform palette as a PNG swatch and text dump.

```
titan u8 xformpal-export [file] [-o DIR]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to `XFORMPAL.DAT` (optional — the hardcoded internal palette is always exported too) |
| `-o DIR`, `--output-dir DIR` | Output directory |

**Example**
```bash
titan u8 xformpal-export XFORMPAL.DAT -o xformpal/
```

---

### U8 save archive commands

Native U8 saves package GAMEDAT `*.DAT` files. Initial saves can have fewer
entries than runtime saves. These commands support the original DOS save
format; Pentagram's own runtime save format is a separate format.

#### `u8 avatar-dump`

Inspect the complete 77-byte avatar extension, separate from item/NPC slot 1.
Includes advancement points, the full name buffer, sex, cheat/stasis state,
random seed, hunger, language/audio/text/speed options, window positions,
unknown point and padding. Raw toggles are preserved without normalizing them.

```text
titan u8 avatar-dump <file> [--format text|json|csv] [-o FILE]
```

| Argument/option | Description |
|---|---|
| `file` | Loose AVATAR.DAT or native U8SAVE archive |
| `--format` | `text` (default), `json`, or `csv` |
| `-o FILE`, `--output FILE` | New report file; default stdout; existing files preserved |

Stored points are stat progression, not current NPC stats. The source's
effectiveStr byte represents hunger. Names use CP437 for display while all
32 name bytes remain available. Raw and signed seed values are both shown.
Missing archive AVATAR is an error for this dedicated dump.

```powershell
titan u8 avatar-dump U8SAVE.005 --format json -o avatar.json
```

#### `u8 gumps-dump`

Inspect saved container UI records and all 16 stored screen rectangles.
The native bark save routine emits no bytes. This is separate from the
static GUMPAGE.DAT layout exposed by gumpinfo-dump.

```text
titan u8 gumps-dump <file> [--view containers|rects] [--format text|json|csv] [-o FILE]
```

| Argument/option | Description |
|---|---|
| `file` | Loose GUMPS.DAT or native U8SAVE archive |
| `--view` | `containers` (default) or all 16 `rects` |
| `--format` | `text` (default), `json`, or `csv`; CSV contains selected rows |
| `-o FILE`, `--output FILE` | New report file; default stdout; existing files preserved |

Preserves container referents, signed inclusive screen rectangles, drag
positions, unsigned world coordinates, shape/frame, labels, stored counter
and residue. Counter/type mismatches produce diagnostics. Missing initial-save
GUMPS is reported by save-info; this dedicated dump requires a present entry.

```powershell
titan u8 gumps-dump U8SAVE.005 --view rects --format csv -o rects.csv
```

#### `u8 kernel-dump`

Inspect the native scheduler, process inventory and verified animation/time
and usecode process state with explicit partial coverage.

```text
titan u8 kernel-dump <file> [--view summary|processes|decoded|records]
    [--slot N] [--record N] [--format text|json|csv] [-o FILE]
```

| Argument/option | Description |
|---|---|
| `file` | Loose KERNEL.DAT or native U8SAVE archive |
| `--view` | `summary` (default), detailed `processes` with raw and decoded state, `decoded` state rows, or exact raw Flex `records` |
| `--slot N` | Saved process slot; requires processes or decoded view |
| `--record N` | Flex record index; requires records view |
| `--format` | `text` (default), `json`, or `csv` |
| `-o FILE`, `--output FILE` | New report file; default stdout; existing files preserved |

Shows native 1.00 build data, scheduler prefix, real-time words, priority
counts and complete 42-byte Process base fields/flags. A verified native
build/vtable/size profile identifies supported GameTime, Animation, actor
animation subclasses, waits/timers and UnkProcess usecode state. Includes
dependency/notification words, all 200 VM stack bytes, stack/frame pointers,
unit number, saved this state and instruction resume offset. Saved pointers
are retained raw and never followed; vtable mappings apply only to the
documented DOS build. Unmatched subtypes remain `unsupported`; malformed
matched subtypes are `invalid` with local diagnostics and preserved bytes.
The clock runs at 30 Hz and 27,000 ticks per game hour. Scheduler ticks,
game loops and game-clock ticks are separate counters.
Process slots can be reused. Initial-save KERNEL may be absent; no scheduler
state is synthesized. Raw record exports preserve all payload bytes.

```powershell
titan u8 kernel-dump U8SAVE.005 --view processes --format json -o processes.json
titan u8 kernel-dump U8SAVE.005 --view decoded --format json -o decoded.json
titan u8 kernel-dump U8SAVE.005 --view decoded --slot 20
titan u8 kernel-dump U8SAVE.005 --view records --record 1
```

#### `u8 flags-dump`

Inspect global usecode state from `FLAG.DAT`, a native save archive, or a
GAMEDAT directory. This is separate from item status and NPC state flags.
The file is 1,024 bytes / 8,192 packed bits, least significant bit first.
Some variables span several bits; bit rows do not imply independent booleans.

```text
titan u8 flags-dump <file> [--index N --width N] [--symbols FILE --name NAME]
    [--all-bits] [--format text|json|csv] [-o FILE]
```

| Argument/option | Description |
|---|---|
| `file` | Loose FLAG.DAT, native U8SAVE archive, or GAMEDAT directory |
| `--index N` | Inspect an explicit bit offset, 0–8191 |
| `--width N` | Unsigned field width, 1–16; default 1; requires `--index` when greater than 1 |
| `--symbols FILE` | Native FLAGSYM.DAT with verified name/offset/width records; shows all named variables, including zeros |
| `--name NAME` | Exact symbol name; requires `--symbols` |
| `--all-bits` | Show all 8,192 bits; default shows set bits |
| `--format` | `text` (default), `json`, or `csv` |
| `-o FILE`, `--output FILE` | New report file; default stdout; preserves existing files |

Symbol mode cannot be combined with `--index` or `--all-bits`.
Missing FLAG.DAT in a native save/directory uses the original engine's zero
initialization and is labelled as defaulted. A present file of any size other
than 1,024 bytes is rejected. Values are unsigned stored fields; a native
signed 16-bit consumer can interpret high-bit values differently.
Reconstructed usecode declarations are not a verified offset map and cannot
be supplied as `--symbols`.

```powershell
titan u8 flags-dump GAMEDAT/FLAG.DAT
titan u8 flags-dump U8SAVE.005 --all-bits --format csv -o flags.csv
titan u8 flags-dump U8SAVE.005 --index 7 --width 16
titan u8 flags-dump U8SAVE.005 --symbols FLAGSYM.DAT --name questVariable
```

#### `u8 save-info`

Summarize a native save archive or a loose GAMEDAT directory using verified
NONFIXED, ITEMCACH, NPCDATA, FLAG, AVATAR and GUMPS layouts, plus partial
KERNEL scheduler/process coverage.

```text
titan u8 save-info <file> [--format text|json] [-o FILE]
```

| Argument/option | Description |
|---|---|
| `file` | Native U8SAVE archive or GAMEDAT directory; directory input reads top-level `*.DAT` only |
| `--format` | `text` (default) or `json` |
| `-o FILE`, `--output FILE` | New report file; default stdout; preserves existing files |

Includes entry sizes/SHA-256/decoding status, missing entries, cache map and
allocation/region counts, paired NPC presence/maps/avatar stats, stored map
record counts and global flag coverage. NPC presence uses nonzero cache shapes
outside free/null lists, because the saved `in_use` bit alone is insufficient.
Current cache and NONFIXED map counts remain separate.

Includes avatar extension fields, container UI state and kernel summary.
KERNEL.DAT is labelled `partial`; the summary includes matched process class
counts, decode coverage, game-clock fields and subtype diagnostics. Other
process types and unknown entries remain uninterpreted.
Malformed known payloads stay visible with `invalid` status and decoding errors;
malformed archive structure fails the command. Missing runtime entries are
reported without declaring the save corrupt. Native archive headers do not
provide a save title or timestamp.

```powershell
titan u8 save-info U8SAVE.000
titan u8 save-info GAMEDAT --format json -o gamedat_info.json
```

#### `u8 save-diff`

Compare two native saves, two GAMEDAT directories, or one of each.

```text
titan u8 save-diff <before> <after> [--symbols FILE] [--limit N]
    [--format text|json] [-o FILE]
```

| Argument/option | Description |
|---|---|
| `before`, `after` | Native U8SAVE archive or GAMEDAT directory |
| `--symbols FILE` | Optional matching native FLAGSYM.DAT for named global variable differences |
| `--limit N` | Maximum rows per section and byte ranges per entry; default 100; 0 exports all; total counts are always complete |
| `--format` | `text` (default) or `json` |
| `-o FILE`, `--output FILE` | New report file; default stdout; preserves existing files |

Reports entry additions/removals/changes, sizes, hashes and changed byte ranges;
global bit/optional named variable changes; NPC slot fields and paired cache
state/full frames; cache slot fields, membership, metadata and regions;
and NONFIXED record additions/removals with raw ancestor context per map.
Also compares avatar stored fields, UI counters/rectangles/container record
multisets, kernel core/real-time/priority data and reusable process slots.
Derived kernel object/payload changes are reported as raw data differences.
The `kernel_process_state` section additionally compares matched native
clock/time, actor animation and usecode fields, stacks and serialized list
words. Class and decode status changes remain visible; saved slots can be
reused and no process continuity is inferred.
Map record order is ignored while duplicate multiplicity and parent context
are retained. A changed record appears as a removal/addition, not an inferred
move. Ordinary cache IDs are reusable; a slot difference does not establish
that the same game object persisted. Free/stale slots are included and labelled.

Missing FLAG.DAT compares as initialized zero state while file presence changes
remain visible. Missing/invalid known layouts skip their semantic comparison
with explicit reasons. Opaque entries, Flex headers/padding and unknown bytes
are covered by entry byte comparisons. Archive packing order is ignored.
This is a scoped state comparison, not complete live-world reconstruction.
Successful comparisons return exit code 0 whether or not differences exist.

```powershell
titan u8 save-diff U8SAVE.004 U8SAVE.005
titan u8 save-diff U8SAVE.000 GAMEDAT --limit 0 --format json -o save_diff.json
```

---

#### `u8 save-list`

List all entries inside a U8 save archive with their sizes.

```
titan u8 save-list <file>
```

| Argument | Description |
|----------|-------------|
| `file` | Path to `U8SAVE.000` (or `.001`–`.005`) |

**Example**
```bash
titan u8 save-list U8SAVE.000
```

---

#### `u8 save-extract`

Extract all (or a single named) entry from a U8 save archive.

```
titan u8 save-extract <file> [-o DIR] [--entry NAME]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to `U8SAVE.000` (or `.001`–`.005`) |
| `-o DIR`, `--output-dir DIR` | Output directory (default: `./<savename>/`) |
| `--entry NAME` | Extract only this named entry, e.g. `NONFIXED.DAT` |

Observed initial-save entries: `NONFIXED.DAT`, `NPCDATA.DAT`, `ITEMCACH.DAT`
and `AVATAR.DAT`. Runtime saves also contain `FLAG.DAT`, `GUMPS.DAT` and
`KERNEL.DAT`. FIXED.DAT is normally static world data outside the save.
Archive readers validate entry bounds, ASCII filename terminators and
case-insensitive duplicate names before listing or extracting.

**Examples**
```bash
titan u8 save-extract U8SAVE.000 -o save_all/
titan u8 save-extract U8SAVE.000 --entry NONFIXED.DAT -o save_single/
```

---

#### `u8 unkcoff-dump`

Dump the `UNKCOFF.DAT` code-offset table (a developer leftover in the game data).

```
titan u8 unkcoff-dump <file> [-o DIR]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to `UNKCOFF.DAT` |
| `-o DIR`, `--output-dir DIR` | Output directory (default: stdout) |

**Example**
```bash
titan u8 unkcoff-dump UNKCOFF.DAT -o unkcoff/
```

---

## Dialogue commands (`titan dialogue`)

Use these commands to generate dialogue runtime artifacts, optionally export
NPC JSON/META files, and launch the local web viewer.

---

#### `dialogue prepare`

Generate fold/text/json/data artifacts required by the dialogue viewer.

```
titan dialogue prepare [--usecode FILE] [--workdir DIR] [--symbols FILE] [--classes FILE] [--force]
```

| Argument | Description |
|----------|-------------|
| `--usecode FILE` | Path to `EUSECODE.FLX` (optional if configured via `titan setup`) |
| `--workdir DIR` | Runtime output directory (default: platform-specific Titan data dir) |
| `--symbols FILE` | Override bundled `symbols.csv` |
| `--classes FILE` | Override bundled `usecode_classes.csv` |
| `--force` | Regenerate artifacts by clearing existing runtime outputs first |

**Examples**
```bash
# Standard user flow after `titan setup`
titan dialogue prepare

# Advanced override
titan dialogue prepare --usecode <EUSECODE.FLX> --force
```

---

#### `dialogue copy`

Copy in-game NPC/actor JSON files from prepared runtime data and their bundled
META JSON sidecars into a destination folder. This is optional and is intended
to run after `dialogue prepare`.

```
titan dialogue copy [--workdir DIR] [--dest DIR]
```

| Argument | Description |
|----------|-------------|
| `--workdir DIR` | Runtime output directory |
| `--dest DIR`, `--destination DIR`, `-o DIR` | Destination directory. If omitted, TITAN prompts for it. |

**Examples**
```bash
titan dialogue copy
titan dialogue copy --dest ./npc-dialogue-export
```

---

#### `dialogue validate`

Validate dialogue artifacts required for launch.

```
titan dialogue validate [--workdir DIR] [--content-lint]
```

| Argument | Description |
|----------|-------------|
| `--workdir DIR` | Runtime output directory |
| `--content-lint` | Run deep JSON content lint checks (**unfinished feature; use as experimental diagnostics**) |

**Examples**
```bash
titan dialogue validate
titan dialogue validate --content-lint
```

---

#### `dialogue launch`

Launch the local static dialogue web viewer using prepared runtime data.

```
titan dialogue launch [--usecode FILE] [--workdir DIR] [--symbols FILE] [--classes FILE] [--host ADDR] [--port N] [--force] [--no-open]
```

| Argument | Description |
|----------|-------------|
| `--usecode FILE` | Path to `EUSECODE.FLX` (optional if configured via `titan setup`) |
| `--workdir DIR` | Runtime output directory |
| `--symbols FILE` | Override bundled `symbols.csv` |
| `--classes FILE` | Override bundled `usecode_classes.csv` |
| `--host ADDR` | Bind address (default: `127.0.0.1`) |
| `--port N` | Bind port (default: `4173`) |
| `--force` | Regenerate artifacts before launch |
| `--no-open` | Do not open browser automatically |

**Examples**
```bash
# Standard command (recommended)
titan dialogue launch

# Advanced network override
titan dialogue launch --host 127.0.0.1 --port 4173
```

---

## Ultima 7 commands (`titan u7`)

> Ultima 7 support is under active development. Commands listed below are
> available now; more will be added in future releases.
>
> Unless otherwise noted, U7 `.dat` inspection commands target the Exult
> loose-file flavor of the data (`GAMEDAT/`, `STATIC/`, and Exult save
> entries). They are useful for original data extracted into Exult-compatible
> files and for Exult-generated saves, but are not intended as generic parsers
> for every untouched commercial archive/container layout.

### U7 interactive wizards and browsers

**Start here for guided U7 workflows.** Run any command below to open its
interactive menus. Creation, browsing, and searching tools let you select the
game or world, including installed Exult mods and custom games.

| Workflow | Start command | What it does |
|---|---|---|
| [Create a font](#u7-font-create) | `titan u7 font-create` | Turn a TrueType font into U7 font shapes, with colour and custom-text previews. |
| [PNG to shape/archive](#u7-shape-create) | `titan u7 shape-create` | Convert a PNG or frame directory and save a shape or patch a VGA/Flex archive. |
| [Render a map](#u7-map-render) | `titan u7 map-render` | Review a 20% preview, then render the PNG at the chosen size with percentage progress. |
| [Browse shapes and properties](#u7-shape-browse) | `titan u7 shape-browse` | Browse graphics and frames; **T** opens properties and **O** filters them. |
| [Browse palettes](#u7-palette-browse) | `titan u7 palette-browse` | Inspect colour swatches, palette records, cycling colours, and gradient ramps. |
| [Browse NPCs](#u7-npc-save-browsers) | `titan u7 npc-browse` | Inspect NPC images, stats, schedules, and inventory. |
| [Browse saves](#u7-npc-save-browsers) | `titan u7 save-browse` | Choose a save and browse its NPCs and their state. |
| [Browse monsters](#u7-monster-browse) | `titan u7 monster-browse` | Inspect monster definitions, saved actors, equipment, and spawn eggs. |
| [Search the world](#u7-world-query) | `titan u7 world-query` | Choose a map, object filters, search area, and output. |
| [Inventory a map](#u7-map-inventory) | `titan u7 map-inventory` | Count every ground tile and object a map uses, ranked, with sprite previews. |
| [Browse containers](#u7-container-browse) | `titan u7 container-browse` | Find containers and inspect their nested contents. |
| [Search eggs](#u7-egg-query) | `titan u7 egg-query` | Find trigger eggs by type, usecode function, or area. |

Use arrow keys and Enter to select menu options; displayed hotkeys provide
shortcuts. Path prompts show a **Tab** completion hint. `--game si` selects
Serpent Isle as the initial flavour, for example `titan u7 shape-browse --game si`.

The sections below include each workflow's options and examples. Commands that
also support batch use keep those details alongside their wizard instructions.
[Archive](#u7-flex-archive-commands), [shape](#u7-shape-commands),
[palette](#u7-palette-commands), [map](#u7-map-commands), and
[save](#u7-save-commands) utility commands follow the interactive workflows.

---

#### `u7 font-create`

Interactive wizard for creating U7 FONTS.VGA-compatible shape files from
TrueType font sources. Uses arrow-key menus, confirmations, and path completion
in desktop terminals, matching `container-browse`; redirected input retains
line prompts. Choose BG/SI flavour, then the base game, a mod, or a custom Exult
game. The selected target supplies the palette, template archives, and patch
destination. For mods, template selection is scoped to the target's patch and
base STATIC directories. Standalone games use their own archives.
Selecting an
archive shows a live slot table with real frame counts and cell heights
from the effective base plus patch records. The selected archive is a
template; saving uses a separately selected destination. Continues through font slot selection,
TTF source (6 built-in
or custom path), rendering method (mono, LUT downscale, grayscale
threshold, hollow gradient), dimension overrides, palette / gradient
preset selection (with terminal colour swatches), colour glyph preview, and
shape naming and output format. Redo returns to the font settings while
keeping the game, template and slot. Preview uses the final palette mapping.
Desktop terminals also open a PNG preview using the selected game's colours,
with a checkerboard behind transparent pixels. If the viewer cannot open, the
wizard prints the preview file path. Redirected output remains plain text.
Gradient menus show colour swatches beside every preset. At the preview review
menu, **Custom text** previews 1-8 characters using the current font settings,
then returns to the review menu. Characters missing from the font are rejected.

For fonts that map glyphs to non-standard positions (e.g. Gargish), the
encoder automatically copies a representative glyph into frame 65 (‘A’)
as an Exult Studio preview placeholder, since Exult Studio hardcodes
frame 65 as the font thumbnail.

With `--config`, reads all parameters from a TOML recipe file and generates
the shape non-interactively.

```
titan u7 font-create [--config FILE] [-o FILE] [--force] [--allow-cycling] [--base-archive FILE]
```

| Argument | Description |
|----------|-------------|
| `--config FILE`, `-c FILE` | TOML config file (skip interactive prompts) |
| `-o FILE`, `--output FILE` | Shape output for `shp`/`both`; archive destination for `flex`. Works in both modes. |
| `--force` | Replace existing outputs. Interactive mode otherwise asks before replacing; recipes otherwise fail. |
| `--allow-cycling` | Allow automatic gradient matching to use cycling colours 224–254. |
| `--base-archive FILE` | Explicit base font VGA for a sparse template archive. |

**Interactive mode** (no arguments):
```bash
titan u7 font-create
```

**Non-interactive mode** (TOML recipe):
```bash
titan u7 font-create --config recipe.toml
titan u7 font-create --config recipe.toml -o my_font.shp
```

**Recipe TOML schema:**
```toml
[target]
game = "BG"           # "BG" or "SI"
slot = 2              # FONTS.VGA shape index (0-7 BG, 0-10 SI)
cell_height = 8       # Override (optional if slot pre-fills)
ink_height = 7        # Override (optional)
# h_lead = 0          # Optional assertion of Exult's fixed value for this slot
# total_frames = 127  # Optional override (33-256)
# code_range = [33, 126] # Optional inclusive character range, within frame count

[source]
font = "dosVga437"    # Built-in key or path: "./MyFont.ttf"
# archive = "./patch/fonts.vga"  # Optional template, separate from output
# base_archive = "./STATIC/FONTS.VGA"  # Optional explicit template base

[rendering]
method = "mono"       # "mono", "lut", "threshold", "hollow_gradient"
# lut = "black_ink"   # Required if method=lut
# threshold = 128    # Grayscale cutoff, 1-255, for method=threshold

# --- Hollow gradient options (method = "hollow_gradient" only) ---
# gradient_preset = "warm_flame"   # Use a named preset (see list below)
# gradient_indices = [36, 181, 182, 183, 184, 185]  # OR manual palette indices
# stroke_width = 1                 # Outline width in pixels
# stroke_index = 0                 # Palette index for stroke (overridden by preset)
# gradient_steps = 6               # Number of colour stops when resolving a preset
# allow_cycling = false            # Automatic matching defaults to indices 0-223

[palette]
ink = 0               # Palette index for ink pixels (mono/threshold)
transparent = 255     # U7 requires 255; other values are rejected
# file = "PALETTES.FLX"  # Explicit palette file (auto-discovered if omitted)

[output]
format = "shp"        # "shp", "flex", "both"
path = "./my_font.shp"
# flex_source = "./fonts_original.vga"  # Auto-resolved from exult.cfg if omitted
# force = false       # Set true to replace existing outputs without a prompt
```

Recipe file paths are relative to the recipe directory. A CLI `-o` or
`--base-archive` path is relative to the working directory. For `format = "flex"`,
`path` can name the archive destination when `flex_source` is omitted. For
`format = "both"`, `path` names the shape and `flex_source` names the archive.
Recipes never prompt; unresolved destinations and invalid settings fail clearly.

Ink height controls capital sizing and the font baseline, and must be between
1 and `cell_height - 1`. Exult sets h-lead by font slot; it cannot be changed
through a shape file. Font frames above 72×72 produce a warning, and frames
above 320 pixels wide or 200 pixels high are rejected.

Selecting a sparse `fonts.vga` template includes inherited retail slots.
`fonts_original.vga` and `fonts_serif.vga` inherit from the corresponding font
records in the common `exult.flx`. Titan finds that bundle through Exult's
`disk/data_path`, `[exult.paths].flx`, or standard install locations; an
extracted base VGA can be supplied explicitly. Saves preserve patch holes
and the archive format. Output files are replaced atomically, and malformed
archive tables are rejected before either output is written.

**Flex output & Exult config resolution:**

When `format = "flex"` or `"both"`, the wizard resolves the target font
archive by parsing Exult's `exult.cfg`:

1. Auto-discovers `exult.cfg` in the user profile Exult folder (Windows)
   or `~/.exult.cfg` (Linux/macOS)
2. Reads the game base path (`config/disk/game/{blackgate,serpentisle}/path`)
3. Reads the font config (`config/gameplay/fonts`) — defaults to `"original"`
4. Maps to the correct filename:
   - `"disabled"` → `<PATCH>/fonts.vga`
   - `"original"` → `<PATCH>/fonts_original.vga`
   - `"serif"` → `<PATCH>/fonts_serif.vga`
5. Displays the resolved path and offers to accept, use a mod's patch
   directory instead, or enter a custom path

For mods, enter the mod's patch directory (e.g.
`<Serpent Isle install>/SERPENT/mods/<mod-name>/patch`) and the wizard
appends the correct font filename automatically.

The archive is auto-extended if the target slot exceeds the current record
count, so new slots (11+) work without manual scripting.

**Hollow gradient** renders each glyph with a black stroke outline and
a vertical colour gradient fill. You can specify colours in two ways:

1. **Preset name** (`gradient_preset`) — hex CSS colours from the preset
   are interpolated into `gradient_steps` stops, then fitted together as a
   palette-aware ramp at generation time. All presets use this selection,
   balancing colour similarity, smooth progression, and distinct shades.
   The preview reports when suitable palette colours require repeated steps.
   Cycling colours 224–254 remain opt-in; index 255 stays transparent.
2. **Manual indices** (`gradient_indices`) — raw palette index array used
   as-is. Overrides any preset.

**Built-in gradient presets:**

| Key | Name | Colours | Source |
|-----|------|---------|--------|
| `warm_flame` | Warm Flame | `#ff9d3c` → `#7d2c00` | U7 SI palette |
| `sunrise` | Sunrise | `#FF512F` → `#F09819` | uiGradients |
| `juicy_orange` | Juicy Orange | `#FF8008` → `#FFC837` | uiGradients |
| `citrus_peel` | Citrus Peel | `#FDC830` → `#F37335` | uiGradients |
| `koko_caramel` | Koko Caramel | `#D1913C` → `#FFD194` | uiGradients |
| `blood_red` | Blood Red | `#f85032` → `#e73827` | uiGradients |
| `sin_city_red` | Sin City Red | `#ED213A` → `#93291E` | uiGradients |
| `firewatch` | Firewatch | `#cb2d3e` → `#ef473a` | uiGradients |
| `master_card` | Master Card | `#f46b45` → `#eea849` | uiGradients |
| `sun_horizon` | Sun on the Horizon | `#fceabb` → `#f8b500` | uiGradients |
| `learning_leading` | Learning and Leading | `#F7971E` → `#FFD200` | uiGradients |
| `electric_violet` | Electric Violet | `#4776E6` → `#8E54E9` | uiGradients |
| `purple_love` | Purple Love | `#cc2b5e` → `#753a88` | uiGradients |
| `deep_purple` | Deep Purple | `#673AB7` → `#512DA8` | uiGradients |
| `reef` | Reef | `#00d2ff` → `#3a7bd5` | uiGradients |
| `royal` | Royal | `#141E30` → `#243B55` | uiGradients |
| `midnight_city` | Midnight City | `#232526` → `#414345` | uiGradients |
| `frost` | Frost | `#000428` → `#004e92` | uiGradients |
| `cool_sky` | Cool Sky | `#2980B9` → `#6DD5FA` | uiGradients |
| `sexy_blue` | Sexy Blue | `#2193b0` → `#6dd5ed` | uiGradients |
| `cold_shivers` | Cold Shivers | `#83a4d4` → `#b6fbff` | uiGradients |
| `lush` | Lush | `#56ab2f` → `#a8e063` | uiGradients |
| `mojito` | Mojito | `#1D976C` → `#93F9B9` | uiGradients |
| `quepal` | Quepal | `#11998e` → `#38ef7d` | uiGradients |
| `kyoto` | Kyoto | `#c21500` → `#ffc500` | uiGradients |
| `witching_hour` | Witching Hour | `#c31432` → `#240b36` | uiGradients |
| `stellar` | Stellar | `#7474BF` → `#348AC7` | uiGradients |
| `flare` | Flare | `#f12711` → `#f5af19` | uiGradients |
| `crimson_tide` | Crimson Tide | `#642B73` → `#C6426E` | uiGradients |
| `steel_gray` | Steel Gray | `#1F1C2C` → `#928DAB` | uiGradients |

**Built-in TTF keys:** `dosVga437`, `ophidean`, `brit_plaques`,
`brit_plaquesSmall`, `brit_signs`, `gargish`

**Built-in LUT keys:** `black_ink`, `white_glow`, `yellow_text`,
`red_text`, `runic_multicolor`, `serpentine_metal`, `serpentine_gold`

---

#### `u7 shape-create`

After reviewing artwork with multiple RLE object frames, Titan asks whether
the frames should animate. **Yes** sets the shape's animated object flag in
the destination `TFA.DAT`; **No** clears that bit. Other flags, dimensions and
metadata entries are retained. Standalone SHP files carry the choice in
`<shape>.shp.animation.json`, because the SHP format contains no object flags.
Keep this sidecar with the shape when importing it later. Generic libraries
carry per-record choices in `<archive>.animation.json`; interface/font/effect
libraries do not change world-object TFA flags. Single-frame shapes and raw
terrain flats do not ask for automatic object animation.

`--animate` / `--no-animate` supplies the answer for scripted creation and
imports. A recipe uses `[conversion] animated = true` or `false` and never
prompts. The same prompt/options apply to `u7 shape-import`, `u7 flex-add-shape`
and validated U7 shape records in generic `flex-create` / `flex-update`.
Noninteractive imports without an answer preserve a matching saved choice;
without one they leave animation metadata unchanged. U8 and unrelated binary
records retain their existing import behavior.

Animation metadata is written beside the destination archive. To keep a
source archive's metadata separate, choose another output directory. Exult
extended shape IDs use a three-byte-entry patch table; packed retail animation
nibbles remain in the original STATIC TFA. Existing metadata is validated before
the archive is written. Format notes: `reference/tfa/u7_imported_shape_animation.md`.

Guided PNG → U7 shape → FLX/VGA workflow, modelled on `font-create`.
Desktop terminals use the same Questionary menus as `container-browse`: arrow
keys and Enter for selections and confirmations. The highlight follows the
arrow; file and folder prompts show a **Tab** hint for completion choices. Ctrl+C
cancels. Redirected input uses line prompts; TOML recipes remain non-interactive.
Accepts one PNG or a folder of PNG frames. The interactive flow is game flavour,
mod or Exult game target, source, palette and conversion settings, preview/redo, output format,
archive and slot selection, then a final save confirmation.
At **Palette file**, press Enter to use automatic selection from the chosen
target, or enter an existing palette file path. The wizard shows the detected
palette path. Enter the record number (normally **0**) at **Palette record**.

```text
titan u7 shape-create [SOURCE] [--game bg|si] [-o FILE] [--preview FILE]
titan u7 shape-create --config recipe.toml [-o FILE] [--force]
```

| Option | Purpose |
|--------|---------|
| `SOURCE` | One PNG or a frame directory; can also be selected in the wizard. |
| `--config FILE`, `-c FILE` | TOML recipe; runs without prompts. |
| `-o FILE`, `--output FILE` | Shape filename for shape/both output; archive destination for archive-only output. |
| `--game bg\|si` | Initial interactive game selection. Recipes select their game in `[target]`. |
| `--preview FILE` | Save a PNG contact sheet comparing source and converted frames, up to six frames. |
| `--allow-cycling` | Allow RGB matching to select indices 224–254. |
| `--base-archive FILE` | Explicit original archive for sparse patch inheritance. |
| `--force` | Replace existing output files. Does not authorize replacing an occupied shape slot. |
| `--in-place` | Allow the selected source archive to also be the destination. |

After choosing BG/SI flavour, select the base game, an installed mod, or a custom
game registered in `exult.cfg`. Titan also discovers mods from its configuration
and Exult's mods folder. **Other mod or Exult game folder** accepts a game/mod
root or its patch folder. The selected target supplies the archive source and
patch destination; both paths remain editable before saving.

Ordinary mods inherit the selected retail game's STATIC archives. A standalone
Exult game uses its own STATIC and patch archives, including Exult Flex files;
choosing SI flavour does not add retail SI shapes to its slot inventory.

Palette record **0**, the U7 main palette, is the default. Titan first checks
the selected target's patch and STATIC directories, or accepts an explicit
palette file. RGB conversion uses indices **0–223** unless cycling colours
are enabled. Matching indexed PNGs retain their deliberate palette indices.
For RLE objects, alpha below 128 becomes transparency at index 255.
Source images keep their dimensions; frames above **72×72** warn, and widths
above **320** or heights above **200** fail.

The wizard opens a PNG comparison in the image viewer on Windows, or a browser
on other platforms: source on the left, U7 conversion on the right, with a
checkerboard behind transparent pixels. Images use nearest-neighbour enlargement
and retain their detail. The terminal lists dimensions, origin and transparency;
it also prints the temporary PNG path if the viewer cannot open automatically. **Redo**
returns to conversion settings without restarting game selection. The optional
`--preview` PNG contact sheet is saved with the approved outputs. Recipes never
launch an image viewer.

Archive selection offers **SHAPES.VGA**, **GUMPS.VGA** (inventory/interface),
**FACES.VGA** (portraits), **SPRITES.VGA** (effects), another existing archive,
or a new library. Selecting GUMPS.VGA finds the selected target's archive and defaults the
destination to its `patch/GUMPS.VGA`. The source path can also select an existing mod
patch. Slot rules are selected automatically, followed by sparse patch or copy
output, destination, free-slot selection, and final save confirmation.

Objects in a `SHAPES.VGA` library allocate from **150** upward. Explicit raw
flats require every PNG to be **opaque 8×8** and allocate only within **0–149**.
Other shape libraries, such as `SPRITES.VGA` and U7 shape `.FLX` files, use
`kind = "generic"` and may start at slot 0. RLE 8×8 objects remain objects.

Free-slot selection checks the source archive, its inherited base, and the
destination patch. A new destination can be a **sparse patch** or a **copy of
the selected archive**. Existing destinations retain their other records;
this creation mode applies when creating a new destination. Sparse saves keep
inherited records as holes. U7 retail and Exult Flex headers are preserved.
Replacing an occupied slot requires an explicit slot plus `replace = true`
or interactive approval. Updating a source archive also requires explicit
in-place selection. Files are replaced atomically after conversion and archive
validation; source PNGs and explicitly supplied base archives cannot be used as output targets.

```bash
# Start the guided workflow with an image or a folder
titan u7 shape-create artwork.png
titan u7 shape-create actor_frames/ --game si --preview actor_comparison.png

# Repeat a saved recipe without prompts
titan u7 shape-create --config actor.toml
```

**Recipe example:**

```toml
[target]
game = "BG"
# static = "./my_game/STATIC" # Override the base archive directory
# patch = "./my_game/patch"   # Default destination directory
# standalone = true          # Own archives; do not inherit retail BG/SI

[source]
path = "./actor_frames"       # Or one PNG

[palette]
file = "./STATIC/PALETTES.FLX" # Optional if configured
index = 0

[conversion]
allow_cycling = false
flat = false
# animated = true            # Automatically cycle multiple RLE object frames
origin_x = 0                 # Exult Studio right extent; 0 anchors at right edge
origin_y = 0                 # Exult Studio bottom extent; 0 anchors at bottom edge

[archive]
source = "./STATIC/SHAPES.VGA" # Optional for a new custom library
# base = "./STATIC/SHAPES.VGA" # Use when source is a sparse mod patch
kind = "shapes"              # "shapes" or "generic"
mode = "patch"               # New destination: "patch" or "copy"
# slot = 460                 # Omit to select the first free permitted slot
replace = false              # True requires an explicit slot

[output]
format = "both"              # "shp", "flex", or "both"
path = "./out/actor.shp"      # For flex-only, may name the archive instead
archive = "./patch/shapes.vga"
preview = "./out/actor_comparison.png" # Optional
force = false
in_place = false
```

Recipe paths are relative to the recipe file. CLI path overrides are relative
to the working directory. Missing palettes/bases, invalid slots and existing
outputs fail clearly without prompting. `shape-import` and `flex-add-shape`
remain available for individual conversion and insertion steps.

---

#### `u7 map-render`

Render a U7 map region (single superchunk, arbitrary chunk range, or
the entire world) to PNG. Uses game-accurate parallel oblique projection
(not isometric — X/Y axes are screen-aligned, lift shifts diagonally at
45°). IFIX fixed objects are depth-sorted using an Exult-style
dependency DAG with sprite-accurate overlap detection.  RLE terrain
tiles (mountains, etc.) are promoted to depth-sorted objects with a
nearby-flat fill for seamless ground coverage.

Run `titan u7 map-render` to open the guided wizard. It uses the same arrow-key
menus and Tab-completed paths as the shape and font wizards. Choose BG/SI,
the retail game, an Exult mod or standalone world, and a map number; then
select a superchunk, custom chunk rectangle, or full world (the default when
no area was supplied), then the saved image size: full, 75%, 50% or 25% (the
default for the full world; `--resolution` preselects it). Projection,
saved-game objects, lift limits, grids, palette records, and shape filters
can be adjusted before rendering. Map and graphics overrides resolve against
the selected world's own base and patch.

The wizard first renders a PNG at **20% of full width and height** on a reduced
canvas. It opens the image in the system viewer and asks **“Is this the correct
map?”**. Accept it, choose a PNG filename, and confirm to start the final render
at the chosen size.
Both passes show percentage progress and the current stage; percentages track
rendering work, not a time estimate. Existing output files require confirmation.
Save failures can be retried without repeating a completed final render.

Any option other than `--game` keeps the batch behavior. With options but no
area (`--superchunk`, `--cx0/--cy0` or `--full`), the whole world renders, at
25% unless `--resolution` says otherwise. Add `--interactive`
(`-i`) to enter the wizard with supplied options as defaults, for example
`titan u7 map-render --game si --sc 0x55 --grid --interactive`.

```
titan u7 map-render [static] [--game bg|si]
                    [--interactive]
                    [--map-root DIR]
                    [--map-num N]
                    [--superchunk N | --cx0 X0 --cy0 Y0 --cx1 X1 --cy1 Y1 | --full]
                    [--resolution full|75|50|25]
                    [-p PAL] [-o FILE] [--view VIEW]
                    [--save DIR] [--grid] [--exclude FLAG ...]
                    [--zone-profile NAME] [--zone-id ID ...] [--all-zones]
                    [--highlight-tile-rect TX0,TY0,TX1,TY1,#RRGGBB[,LABEL] ...]
                    [--highlight-width N] [--highlight-lift N]
                    [--highlight-fill-alpha N] [--highlight-labels]
```

| Argument | Description |
|----------|-------------|
| `static` | Optional path to a base `STATIC/` or Exult mod `patch/` containing `SHAPES.VGA`, `TFA.DAT`, and related rendering assets. It also supplies map data unless `--map-root` is used. If omitted, resolved from `titan.toml` (`[u7bg.paths]` / `[u7si.paths]`) |
| `--game bg|si` | Select which config section supplies defaults and the base graphics for sparse mod patches (`bg` = `[u7bg.*]`, `si` = `[u7si.*]`) |
| `--mod NAME` | Render a mod's or Exult game's map (`titan u7 mods` lists them). Its patch folder's map files and art replace those in STATIC one by one, as Exult reads them; anything it doesn't bring comes from STATIC: its own if it has one, else the base game's. With `--map-root`, all map files come from that folder instead |
| `--map-root DIR` | Optional separate map-data root containing shared `U7CHUNKS` and root `U7MAP`/`U7IFIX*` or secondary `mapNN/` data. Rendering assets still come from `static`. When omitted, map data continues to come from `static` |
| `--superchunk N`, `--sc N` | Superchunk number 0–143 (hex ok, e.g. `0x55`). Renders a 16×16 chunk region |
| `--cx0`, `--cy0`, `--cx1`, `--cy1` | Chunk-level bounding box (0–191). Alternative to `--superchunk` |
| `--full` | Render the entire world map (shorthand for `--cx0 0 --cy0 0 --cx1 191 --cy1 191`). Also what renders when options are given but no area |
| `-p FILE`, `--palette FILE` | Path to `PALETTES.FLX`. Default resolution order: configured game palette, inferred mod base `STATIC/PALETTES.FLX`, then selected `static/PALETTES.FLX` |
| `--resolution full\|75\|50\|25` | Output size in percent of full resolution. Default: `25` for the full world (a full world is about 25000 px square at full size), otherwise `full` |
| `-o FILE`, `--output FILE` | Output PNG path (default: `<data folder>/u7/exports/map-render/u7_<game>_map<NN>_<region>_<view>[_<P>pct].png`, region `scNN`, `full` or a chunk range, `NN` the map number in hex) |
| `--view VIEW` | Projection view: `classic` (45° lift, default), `flat` (no lift), `steep` (exaggerated lift) |
| `--save DIR` | Path to `gamedat/` directory to include IREG dynamic objects |
| `--grid / --no-grid` | Overlay grid lines (default: off). Blue lines for chunk boundaries (16×16 tiles each, coords e.g. `80,96`) with coordinate labels; red lines for superchunk boundaries (16×16 chunks each) with SC number labels |
| `--grid-size N` | Grid line width in pixels (default: 1) |
| `--exclude FLAG` | Exclude shapes by TFA flag. Repeatable. Choices: `no_solid`, `no_water`, `no_animated`, `no_sfx`, `no_transparent`, `no_translucent`, `no_door`, `no_barge`, `no_light`, `no_poisonous`, `no_strange_movement`, `no_building` |
| `--zone-profile NAME` | Load built-in zone data and convert it to highlight rectangles. Current profiles: `si_zones`, `bg_zones` |
| `--zone-id ID` | Include only selected zone IDs from `--zone-profile`. Repeatable. Accepts numeric IDs (e.g. `3`, `13`) and symbolic IDs where applicable (e.g. `A`) |
| `--all-zones` | Include every zone from `--zone-profile`. Also the default when `--zone-profile` is set and no `--zone-id` is provided |
| `--highlight-tile-rect TX0,TY0,TX1,TY1,#RRGGBB[,LABEL]` | Outline a world-tile rectangle (inclusive bounds). Repeatable; each rectangle can use its own colour and optional custom label text. Also accepts `#RRGGBBAA` |
| `--highlight-width N` | Highlight rectangle outline width in pixels (default: 3) |
| `--highlight-lift N` | Projection lift for highlight rectangles (default: 0). Useful in `classic`/`steep` views when you want overlays shifted with lift |
| `--highlight-fill-alpha N` | Highlight fill alpha (0–255, default: 128 = 50%). Set `0` for outline-only |
| `--highlight-labels / --no-highlight-labels` | Draw labels on highlighted rectangles (default: on). Uses custom `LABEL` when provided, else `tx0,ty0,tx1,ty1` |
| `--map-num N` | Map number to render: `0` = default world at the map-data root; `1`+ = its `mapNN/` subdirectory for IFIX and U7MAP. The map-data root is `static` by default or `--map-root` when supplied |

> **U7 and roof tiles:** U7's `TFA.DAT` does not have a dedicated roof flag
> (unlike U8's `TYPEFLAG.DAT`).  Use `--exclude no_building` to remove all
> shapes with shape class 14 (roofs, windows, mountain tops).  For a
> narrower filter, `--exclude no_transparent` removes only the 8 shapes
> marked as transparent (mostly interior rooftops and windows).  Extended
> roof metadata is only present in Exult's supplementary `shapeinf.dat`.

> **Frame bit 5 and object footprints:** Titan derives map-object footprint
> orientation from both `TFA.DAT` and the effective `SHAPES.VGA` archive.
> For shapes with 32 or fewer real frames, frame bit 5 (`0x20`, frames 32+)
> denotes a generated reflection and swaps the stored X/Y tile dimensions.
> For shapes containing more than 32 real frames, bit 5 belongs to the real
> archive frame number, so Titan does not swap X/Y. This matches Exult commit
> [`ac51a798`](https://github.com/exult/exult/commit/ac51a7985f3a9ed65006f230fbd41e30d7176046)
> and fixes extended mod shapes such as SI door shape 376. This rule affects
> footprint/depth interpretation only; it does not change door state or the
> separate `frame % 4 < 2` open-door classification.

> **Sparse mod graphics:** Exult mod `patch/SHAPES.VGA` files may contain only
> changed records, leaving the remaining Flex slots empty. When `static` points
> to such a patch, Titan overlays its populated records on the base archive
> configured for `--game bg|si`, entirely in memory. If the game is not
> configured, Titan looks upward from the patch for the nearest base
> `STATIC/` directory. A complete archive, a render using configured base
> defaults, or a renderer without a separate base directory keeps the existing
> direct-load behavior. An explicit `--palette` is never replaced.

**Examples**
```bash
# Use config defaults for Black Gate (no STATIC path required)
titan u7 map-render --game bg --sc 85 -o britain_bg.png

# Use config defaults for Serpent Isle
titan u7 map-render --game si --superchunk 0x55 -o moonshade_si.png

# Render superchunk 85 / 0x55 (Britain area) — decimal and hex both work
titan u7 map-render STATIC/ --superchunk 0x55 -o britain.png
titan u7 map-render STATIC/ --sc 85 -o britain.png

# Override config with explicit STATIC + palette
titan u7 map-render STATIC/ --game si --palette STATIC/PALETTES.FLX --sc 85

# Render a chunk range with grid overlay
titan u7 map-render STATIC/ --cx0 56 --cy0 80 --cx1 63 --cy1 87 --grid

# Flat (pure top-down) view, excluding water shapes
titan u7 map-render STATIC/ --sc 85 --view flat --exclude no_water

# Remove building-class shapes (roofs, windows, mountain tops)
titan u7 map-render STATIC/ --sc 85 --exclude no_building -o britain_no_roofs.png

# Remove only transparent shapes (narrower than no_building)
titan u7 map-render STATIC/ --sc 85 --exclude no_transparent

# Include dynamic objects from a savegame's gamedat/
titan u7 map-render STATIC/ --sc 85 --save gamedat/ --view classic

# Render the entire world map (25% by default; --resolution full for ~25000 px)
titan u7 map-render STATIC/ --full -o u7_world.png
titan u7 map-render STATIC/ --full --resolution 50 -o u7_world_half.png

# Highlight three world-tile regions with per-rectangle colour
titan u7 map-render STATIC/ --full \
   --highlight-tile-rect "2054,1698,2589,2386,#00BFFF,Moonshade" \
   --highlight-tile-rect "895,1604,1172,1959,#FF6B35,Fawn" \
   --highlight-tile-rect "670,2430,1134,2799,#7CFC00,Monitor" \
   --highlight-width 4 \
   --highlight-fill-alpha 128 \
   --highlight-lift 8 \
   --highlight-labels \
   -o u7_world_highlighted.png

# Load SI zone profile and render only selected IDs
titan u7 map-render STATIC/ --full \
   --zone-profile si_zones \
   --zone-id 3 --zone-id 13 --zone-id 14 \
   -o u7_si_zone_ids_03_13_14.png

# Load all BG guard-region zones from profile
titan u7 map-render STATIC/ --full \
   --zone-profile bg_zones --all-zones \
   -o u7_bg_guard_regions.png

# Render a BG mod's alternate map. Sparse patch SHAPES.VGA records inherit
# from the configured BG base archive.
titan u7 map-render "mods/MyMod/patch" --game bg \
  --map-num 1 --sc 0x08 -o mod_map1_sc08.png

# Render scratch map04 while reusing Serpent Isle graphics and type metadata
titan u7 map-render "C:/Ultima/ultima7si/SERPENT/STATIC" \
  --map-root "D:/_Repos/tgwUltima/u7data/maps/u3map" \
  --game si --map-num 4 --full --view classic -o u3map_full_classic.png

# Mod map with IREG dynamic objects (gamedat must contain map01/ subdir)
titan u7 map-render "mods/MyMod/patch" --map-num 1 --sc 0x08 \
  --save "mods/MyMod/gamedat" -o mod_map1_sc08_ireg.png
```

---

#### `u7 shape-browse`

Browse the selected game's or Exult mod's graphics without changing its archives.
Uses the same game/world picker and arrow-key menus as the other U7 wizards.

```bash
titan u7 shape-browse
titan u7 shape-browse --game si
titan u7 shape-browse GUMPS.VGA --game si --shape 0
```

**T** opens a paged shape-properties view with frame geometry, tile dimensions,
class/flags, weight and volume (stored game units), obstacle dimensions,
weapon/ammo/armour records, ready-slot preferences, container gump mappings,
and supported Exult field/barge/mountain properties. Source paths identify
where each record came from. **E** in that view exports a new JSON report
outside the game/mod folders.

**O** in the shape list or frame actions filters by class, physical flag,
weapon/ammo/armour data, ready slots, container mappings, or unknown TFA data.
Search and next/previous shape navigation follow the active filter. Choose
All populated shapes to clear it. Sparse combat patch records inherit the
base, including explicit deletions. Generic and unowned archives show frame
properties; world physics/combat metadata applies to the owner's SHAPES.VGA.

Choose SHAPES, GUMPS, FACES, SPRITES, FONTS, PAPERDOL, or another VGA/Flex
library. The browser combines the selected owner's base and sparse patch;
custom archives outside that patch use only the selected file unless you supply
`--base-archive`. Search by decimal/hex shape number or, for SHAPES.VGA, item
name. Empty slots are omitted and lists are paged. **N/B** move between pages,
**F** searches, and **Q** returns to archive selection. These keys act immediately;
choose individual shapes with the arrow keys and Enter.

The current frame appears in colour in Windows and Linux terminals using solid
background-colour cells to avoid font seams. Frames are reduced to fit when
needed. A checkerboard shows transparency; ground tiles keep index 255 opaque.
Redirected output
contains metadata without terminal artwork. Open the current frame at full
detail in the image viewer, or a colour sheet of up to twelve frames on the
current frame page. You can also navigate individual frames.
Dimensions, Exult origins, palette source, cycling colours and available SHAPES
type flags accompany the preview.

While a shape is open, the menu displays hotkeys. Press a key to act immediately,
or use the arrow keys and Enter. **F/B** move to the next/previous frame,
**N** chooses a frame number, **S** chooses another shape, and **J/K** move to
the next/previous shape. **P** plays frames directly in the terminal; **C** cycles
the current frame's palette colours when it has cycling pixels. **L** changes
the palette, **E** exports PNGs, and **G** opens GIF preview/export options.
**I/V** open the current frame/frame sheet; **A/W** change archive/world;
**Q** quits. Redirected input accepts the same keys followed by Enter.

Live playback repaints in place and preserves frame drawing anchors.
**Space** pauses/resumes, **+/-** changes playback speed, and **Q**, **Esc**,
**Enter**, or **Ctrl+C** returns to browsing. Palette cycling advances independently
of frame loops, and pausing freezes both. Large artwork is reduced to fit the
terminal; GIF/image-viewer previews remain available.

Export the current frame or every frame as PNGs. Indexed PNGs preserve original
indices and object transparency; RGBA PNGs contain rendered colours. Filenames
`shape_NNNN_fNNNN.png` sort in frame order and can be used as a frame directory
in `shape-create`. Use a separate directory for each shape. Exports require save
confirmation and explicit approval before replacing existing files.

Preview a GIF of all frames, available TFA animation, or the current frame's
palette cycling before saving. Frames align at their Exult drawing anchors.
TFA previews start at frame 0, advance random/freeze animations deterministically,
and simulate one game hour per step for hourly animations. Translucency previews
use approximate RGBA blending; GIFs flatten partial alpha onto grey.

`--palette` / `-p` and `--palette-index` override the selected world's palette.
Palette 0 is the main palette; absent/empty automatic patch records inherit the same
owner's base record. Changing worlds resets palette overrides.

---

#### `u7 palette-browse`

Browse a selected game's or mod's palettes with the same menus and hotkeys as
the shape and NPC browsers.

```bash
titan u7 palette-browse
titan u7 palette-browse --game si
titan u7 palette-browse PALETTES.FLX --game si --index 2
titan u7 palette-browse custom.pal --encoding 8bit
```

The selected world combines base and patch palette records, inheriting empty
patch slots. Record numbers stay unchanged; empty and invalid records appear in
the record selector. A supplied file is browsed on its own.

Colour pages show readable indices and native terminal swatches. **N/B** change
colour page, **I** inspects RGB/hex and stored components, **L** chooses a record,
**J/K** browse populated records, and **V** shows all 256 colours. **R** switches
primary/secondary components when a record contains an Exult double palette.
**U** changes component encoding for ambiguous dark standalone palettes.

**C** previews Exult's six cycling ranges, with live terminal playback or manual
steps. Playback uses Space to pause, +/- to change speed, and Q/Esc to return.
**G** tests the font gradient presets or custom RGB hex stops (for example,
`6F263D, 236192`). Matching uses palette-aware ramp selection, excludes indices
224–255 by default, and prints resolved indices for the font wizard. Cycling
colours 224–254 can be enabled; 255 remains excluded.

**E** exports a PNG swatch sheet, CSV/JSON colour table, or exact original record
bytes. Exports create new files outside game/mod folders. Raw exports preserve
the complete original record, including both components of a double palette.
**A/W/Q** change source, change world, or quit. Browsing never changes palettes.

---

<a id="u7-npc-save-browsers"></a>

#### `u7 npc-browse` / `u7 save-browse`

Browse NPCs and saves interactively using the same game/world selector and menus
as shape browsing. The selected world's Exult configuration supplies its live
GAMEDAT and save folder, including a mod's separate `savegame_path`.
Titan mod settings can override the save folder with `paths.savegame`.

```bash
titan u7 npc-browse
titan u7 npc-browse --game si
titan u7 npc-browse gamedat/ --game si --npc 1
titan u7 save-browse
titan u7 save-browse exult00si.sav --game si
```

Choose new-game `INITGAME.DAT`, current GAMEDAT, a save from the selected world's
folder, or another source path. Retail Flex and Exult ZIP saves are supported;
retail new-game NPC fields are interpreted separately from Exult runtime fields.
Initial schedules can come from the selected world's STATIC/patch files; missing
saved/live schedules never inherit new-game data. Incomplete records are reported.

NPC lists support number/name search, paging, and party/alive/dead/unused filters.
Selection menus show hotkeys, including **N/B** for next/previous pages,
**S** for NPC search, and **F** for filters. Long record IDs use arrows and Enter
or the search prompt; short numbered menus accept their displayed digit immediately.
In a detail view, **N/B** move between NPCs in the current filter; a text/number
search only limits the selection list. The menu identifies the next and previous
NPCs by name and ID. **S** returns to selection,
**I** shows nested inventory, **T** shows daily schedules, and **E** exports reports.
Opening an NPC shows its corresponding `SHAPES.VGA` artwork at **frame 16**,
using the same colour terminal preview and transparency checkerboard as the shape
browser. Artwork and palette record 0 come from the selected world's base/patch
archives. Missing artwork or frame 16 leaves the details usable and displays a
short message. Redirected output skips image loading and terminal artwork.
**O** opens the source overview, **D** chooses another source, **W** changes world,
and **Q** quits. These action keys work immediately in interactive terminals;
arrow keys and Enter also work. Plain-input fallback requires Enter. In inventory,
select an item to inspect it, **C** opens its contents, and **U** returns to its parent.

Save overviews show available identity, timestamp, game clock, party roster,
world state, and stored files. Report exports include NPC CSVs, inventory/schedule
CSVs, individual NPC JSON, and overview text. Inventory ready slots are shape
preferences, not proof of equipped positions. Sources are read-only; exports
cannot replace existing files or write into STATIC, patch, or GAMEDAT folders.

---

#### `u7 monster-browse`

Browse monster definitions or saved/live monster instances using the same
game/mod selector, hotkeys and colour previews as NPC and shape browsing.

```bash
titan u7 monster-browse
titan u7 monster-browse --game si
titan u7 monster-browse gamedat/ --game si
titan u7 monster-browse exult00si.sav --game si
```

An optional source argument selects `MONSTERS.DAT`, a save, GAMEDAT directory,
or loose `monsnpcs.dat`; `--shape N` opens the first matching monster shape.
The source menu also offers the selected world's save folder. Definition records
combine the owner's base and sparse patch, including explicit deletions.
An external definition file is read on its own. Missing saved monster data
does not inherit from another source.

Search by name, decimal/hex shape number, or `#number` for a saved/live instance.
**N/B** navigate pages or monsters; **S** searches; list **F** filters by alignment
or alive/dead status. After opening a monster, **F** advances preview frames and
**P** plays the shape. Preview frame 16 is used when available, otherwise frame 0.
Search narrows the selection list; next/previous navigation follows the filter.

**T** shows possible spawn equipment, including item chances, quantity ranges
and generated ammunition. **I** browses an instance's actual nested inventory.
Base definition stats and current actor stats are displayed separately.
**G** lists related spawn eggs on a selected map, using the selected save's
IREG files or live GAMEDAT, including Exult spawn shapes above 1023.
**E** exports CSV, JSON or a source overview;
reports use new files outside game data folders. **D/W** change source/world;
**Q** quits. Known BG/SI identity mismatches disable foreign world metadata.

---

#### `u7 map-inventory`

Counts every shape and frame a map uses, from every place the world is
stored, and ranks them by placements with cumulative coverage:

- **terrain:** flat ground cells (shapes below 150) in the `U7CHUNKS`
  templates, multiplied by how often `U7MAP` uses each template;
- **chunk:** objects stored inside chunk templates (shapes 150 and up), one
  placement per template cell. A multi-tile shape is stored once, at its
  anchor;
- **ifix:** fixed objects (`U7IFIXnn`);
- **ireg:** the starting world's movable objects, top level only (`u7iregNN`
  in `STATIC/INITGAME.DAT`, or a `--save` folder);
- **contents:** objects inside containers and bodies (`--contents`).

```
titan u7 map-inventory [STATIC] [--game bg|si] [--map-num N] [-o DIR]
                       [--save DIR | --initgame FILE] [--no-ireg] [--contents]
                       [--no-previews] [--palette N]
                       [--base-static DIR] [--patch DIR] [--mod-data DIR] [--text FILE]
                       [--sc N ...] [--tile-rect tx0,ty0,tx1,ty1 ...]
                       [--cx0 X --cy0 Y [--cx1 X --cy1 Y]]
```

Writes to `<data folder>/u7/exports/map-inventory/<game>-map<NN>/` by default:
- `objects.csv` and `flats.csv`, one row per shape:frame. Each row has its
  name, TFA class and flags, footprint, placements, share, cumulative
  coverage, per-source counts, lift range, superchunk spread and a sample
  tile;
- `shapes.csv`, rolled up per shape;
- `summary.json`, with totals and coverage of the top 10/25/50/100/200/400;
- `sprites/` and `index.html`: a filterable page with a preview of every
  shape:frame (skip with `--no-previews`).

Paths, mods and names resolve as in `u7 world-query`.

To audit part of the map, use these options (any mix combines):
- `--sc` (repeatable, hex or decimal) for superchunks;
- `--tile-rect` (repeatable) for tile rectangles;
- `--cx0/--cy0[/--cx1/--cy1]` for a chunk or chunk range.

Every source is limited to the area, including objects stored in chunk
templates and ground cells. An object counts when its footprint overlaps the
area. U7 anchors objects at their south-east tile, so a wall anchored just
outside the area can still reach into it.

An area run also writes `placements.csv`, with one row per placement:
- source, shape, frame and name;
- kind, class and footprint;
- `tx`/`ty`/`tz` and a preview path.

Rows are sorted by lift, then north to south. The default folder gets the
area appended, e.g. `bg-map00-sc55` or `bg-map00-c60_72_62_74`. Superchunk
0x55 takes about 6 seconds: 1,076 objects and 64,690 ground cells.

Black Gate (retail, map 0):
- objects: 232,994 placements (chunk 166,573, fixed 37,542, movable
  28,879) over 681 shapes and 2,992 shape:frames;
- the top 100 shapes cover 88% of placements, the top 200 cover 96%;
- ground: 9,270,611 cells over 123 flat shapes.

Serpent Isle: 292,162 object placements over 657 shapes; ground uses 146
flat shapes.

#### `u7 world-query`

Search IFIX (static) and optionally IREG (runtime) world object placements
by shape class, name, shape/frame number, TFA flags, and area. Runs as an
interactive wizard when no filter flags are supplied; runs non-interactively
when any filter flag or a TOML recipe is present. Requires `questionary>=2.0`
for wizard mode. The wizard supports repeated refinement and recipe saving.

```
titan u7 world-query [STATIC] [OPTIONS]
```

| Argument / Option | Description |
|-------------------|-------------|
| `STATIC` | Path to STATIC directory. Defaults to configured path from `titan.toml`. |
| `--game bg\|si` | Use config section for Black Gate or Serpent Isle (default: `bg`) |
| `-c, --config FILE` | Run a world-query TOML recipe without prompts; explicit CLI options override recipe values |
| `--base-static DIR` | Original game STATIC for a selected mod patch (otherwise inferred from the game layout or Titan config) |
| `--patch DIR` | Mod patch overriding files in the base STATIC |
| `--mod-data DIR` | Additional mod `textmsg.txt` and `shape_info.txt` for shape/frame names |
| `--save DIR` | Path to GAMEDAT directory for IREG dynamic objects |
| `--text FILE` | Path to `TEXT.FLX` for shape name lookup (auto-discovered from STATIC if omitted) |
| `--class NAME` | Shape class filter, repeatable (e.g. `container`, `human`, `monster`) |
| `--shape N` | Shape number filter, hex or decimal, repeatable (e.g. `522`, `0x20A`) |
| `--frame N` | Frame number filter, hex or decimal, repeatable (0–255; matches the stored frame including any reflection bit) |
| `--name TEXT` | Shape name substring filter, case-insensitive (e.g. `"locked chest"`) |
| `--flag NAME` | TFA flag filter, repeatable (e.g. `solid`, `animated`, `door`) |
| `--tile-rect tx0,ty0,tx1,ty1` | Restrict search to a tile rectangle (0–3071 per axis) |
| `--sc N` | Superchunk number filter, hex or decimal, repeatable (e.g. `0x55`) |
| `--ireg / --no-ireg` | Force-include or force-exclude IREG objects |
| `--ifix / --no-ifix` | Include/exclude fixed objects (default: included) |
| `--map-num N` | Map number: `0` = default world (root `STATIC/` and root `gamedat/`, default), `1`+ = `mapNN/` subdirectory inside `STATIC` for IFIX and inside `gamedat` for IREG |
| `-f, --format TEXT` | Output format: `summary` (default), `full_text`, `csv` |
| `-o, --output FILE` | Write output to a file instead of stdout |
| `--force` | Replace an existing results file; exports must be outside game data directories |

**Notes:**
- Containers, NPCs, eggs, and monsters live in IREG only. The wizard auto-defaults
  `--ireg` to Yes when those classes are selected.
- `--tile-rect` coordinates are normalised (top-left is always the smaller value).
- `--name` and `--shape` can be combined; both filters must match.
- Frame, class, name, shape, flag and area filters combine with AND. Multiple
  shapes/frames/classes/superchunks are alternatives; every selected flag is required.
- Invalid IDs, flags, formats, and coordinates are rejected. Interactive numeric
  fields re-prompt; a malformed filter never silently broadens the search.
- Mod IFIX files replace the corresponding base superchunk file as a whole;
  absent files inherit from base STATIC. Property files and `TEXT.FLX` use
  patch-first file resolution. `textmsg.txt` and `shape_info.txt` supply mod names.
- Missing name/property data prevents searches requiring that data. Placements
  without TFA entries are excluded from class/flag filtering with a warning.
  Placements without names are excluded from name filtering with a warning.
  Warnings go to stderr, keeping CSV output clean.
- When `TEXT.FLX` is available, shape names appear in all output as `522 (locked chest)`.
- If `titan setup` has been run, `TEXT.FLX` is recorded in `titan.toml` and resolved automatically.
- `--map-num` applies to both IFIX and IREG lookups simultaneously. For mod maps, pass the mod patch dir as `STATIC` — the patch dir contains the `mapNN/` subdirectory with IFIX files for that map. The `gamedat` path should point to the mod's live gamedat, which also has `mapNN/` subdirs for each additional map.

**Interactive wizard steps** (no filter flags supplied; context options such as
`--map-num` still apply):

First choose BG/SI flavour, then a base game, installed mod, registered custom
Exult world, or manual folder. **Current supplied world** preserves explicitly
provided paths. Selecting another target replaces its STATIC, patch, names,
and GAMEDAT context; a mod never defaults to the retail game's GAMEDAT. The map
picker lists discovered `mapNN` folders and accepts another map number.

1. Shape class checkbox — leave blank for no filter.
2. Include IREG? — auto-defaults to Yes for IREG-only classes.
3. Name search — substring; matching shape numbers shown as hints.
4. Shape and frame numbers — comma-separated, hex or decimal; leave blank for all.
5. TFA flag checkbox — leave blank for no filter.
6. Area — entire world, superchunk list, or tile rectangle (`x0,y0,x1,y1`).
7. Review the game, mod, map number, sources and filters; confirm the search.
8. Review grouped counts, then choose **Refine filters**, **Change area**,
   **Show placements** for one shape, **Export results**, **Save recipe**,
   **New search**, **Change world/map**, or **Finish**. Refinement preserves the preceding choices;
   changing only the area does not re-ask the filters. New search clears the
   filters while keeping the world context. Cancellation exits cleanly.

**Repeatable TOML searches:**

Save a recipe from the wizard, or create one using this schema. Paths inside
recipes are relative to the recipe file; explicit CLI paths are relative to
the current directory. Omitted filters match everything. IFIX defaults to
included, IREG to excluded, and output to a grouped summary on stdout.

```toml
[world]
game = "si"
static = "game/STATIC"
# patch = "mods/MyMod/patch"
# base_static = "game/STATIC"  # useful for an external patch directory
# mod_data = "mods/MyMod/data"
gamedat = "mods/MyMod/gamedat"
map_num = 1
# text = "game/STATIC/TEXT.FLX"  # explicit name-table override

[filters]
classes = ["container"]
shapes = [522]
frames = [0]
name = "chest"
flags = []
superchunks = [85, 86]
# tile_rect = [512, 512, 2048, 2048]

[sources]
ifix = true
ireg = true

[output]
format = "csv"
path = "results/chests.csv"  # omit to write to stdout; parent must exist
```

```bash
titan u7 world-query --config chest-search.toml
titan u7 world-query --config chest-search.toml --frame 1 -o frame-one.csv
```

Recipe sections and keys are checked: misspellings and values of the wrong
type fail with an error. When both superchunks and a tile rectangle are set,
only those superchunks are scanned and placements must also lie in the rectangle.
Recipes are saved to new files; result-file replacement requires `--force`
or an explicit confirmation in the wizard. Game files are read-only throughout.

**Non-interactive examples:**
```bash
# All containers in a tile rectangle (the large central area of the BG world).
titan u7 world-query STATIC/ --save gamedat/ --class container --tile-rect 512,512,2048,2048

# All placements of shape 522 (locked chest) across the entire world, CSV output.
titan u7 world-query STATIC/ --save gamedat/ --shape 522 --ireg -f csv -o locked_chests.csv

# All shapes whose name contains "chest" (any variant), full text.
titan u7 world-query STATIC/ --save gamedat/ --name chest --ireg -f full_text

# All doors in superchunk 0x55 (Britain area).
titan u7 world-query STATIC/ --flag door --sc 0x55

# Containers and humans in two adjacent superchunks, saved to a file.
titan u7 world-query STATIC/ --save gamedat/ --class container --class human --sc 0x55 --sc 0x56 -o area_objects.txt

# Configured BG paths — wizard mode.
titan u7 world-query --game bg

# Explicit paths — wizard mode.
titan u7 world-query STATIC/ --save gamedat/

# Mod map query — IFIX from patch/map01/, IREG from gamedat/map01/.
titan u7 world-query "mods/MyMod/patch" --save "mods/MyMod/gamedat" \
  --map-num 1 --class container --ireg

# Mod map query, all objects, CSV output.
titan u7 world-query "mods/MyMod/patch" --save "mods/MyMod/gamedat" \
  --map-num 1 --ireg -f csv -o mod_map1_objects.csv
```

**Output formats:**

- `summary` — total match count + unique shape count + per-shape count table with names.
- `full_text` — one line per placement: source, shape name, hex, tile coords, lift, class, flags.
- `csv` — columns: `source, shape, shape_hex, shape_name, frame, quality, quality_raw, object_flags, tx, ty, tz, shape_class, shape_class_name, flags`.

---

#### `u7 container-browse`

Browse and inspect container contents from IREG with full nesting support (e.g. Ship's Hold → Backpack → Bag → items). With no filter flags, launches an interactive wizard; supply any filter flag to run non-interactively.

```
titan u7 container-browse [STATIC] [OPTIONS]
```

| Option | Description |
|---|---|
| `STATIC` | Path to STATIC directory (positional, optional if configured) |
| `--game bg\|si` | Use config section for BG or SI (default: `bg`) |
| `--save PATH` | Path to gamedat/ directory — required |
| `--text PATH` | Explicit TEXT.FLX path for shape name lookup |
| `--exult-flx PATH` | Path to `exult_bg.flx` or `exult_si.flx` for per-frame item names |
| `--mod-data PATH` | Path to a mod's `patch/` or `data/` directory; overlays mod-specific shape names and per-frame names on top of the base game data |
| `--map-num N` | Map number to query: `0` = default world map (root gamedat), `1`+ = `mapNN/` subdirectory inside gamedat (default: `0`) |
| `--container-shape N` | Container shape filter, hex or decimal (repeatable) |
| `--container-name STR` | Container name substring filter (case-insensitive) |
| `--contains-shape N` | Only show containers holding item with this shape (repeatable) |
| `--contains-name STR` | Only show containers holding item matching name substring |
| `--tile-rect tx0,ty0,tx1,ty1` | Restrict to tile rectangle |
| `--sc N` | Restrict to superchunk, hex or decimal (repeatable) |
| `-f / --format` | Output format: `tree` (default) or `csv` |
| `-o / --output FILE` | Write output to file instead of stdout |

**Notes:**
- Containers must be in IREG (runtime gamedat), not IFIX.
- Empty containers (no items recorded at runtime) are included by default; use `--contains-*` to require specific contents.
- Tree format shows the full nesting hierarchy with `├─`/`└─`/`│` branches, item counts, and quality multipliers.
- CSV format emits one row per item at any nesting depth with a `path` column like `819 (barrel) > 801 (backpack) > item`.
- Shape names come from TEXT.FLX (auto-discovered from STATIC if not given via `--text`).
- `--exult-flx` enables per-frame item names for multi-frame shapes (e.g. shape 675 "desk item" breaks down into `675:1 (quill)`, `675:2 (inkwell)`, `675:6 (document)`, etc.). The path can also be set permanently via `titan setup`, which writes it to `[exult.paths] bg_flx` in titan.toml. Without `--exult-flx` or a configured path, items display by shape name only.
- `--mod-data` reads `textmsg.txt` and `shape_info.txt` from the given directory. `textmsg.txt %%section shapes` overlays shape names on top of TEXT.FLX; `%%section miscnames` extends the per-frame name string table. The mod's `shape_info.txt %%section framenames` overlays frame-to-name mappings on top of the base Exult FLX data. Both files are optional — if only one is present, titan uses what it can. `--exult-flx` and `--mod-data` are independent and complement each other: `--exult-flx` provides the base framename mappings, `--mod-data` overlays the mod's additions.
- `--map-num` selects which set of IREG files to query. Mods with multiple maps store each map's IREG in a `mapNN/` subdirectory inside gamedat (e.g. `gamedat/map01/u7ireg*`). Map 0 uses the root gamedat directory. Only the IREG for the selected map is scanned; `--contains-*` filters operate within that map's data.

**Interactive flow:**
1. Choose BG/SI, a game/mod, GAMEDAT and the map (including discovered `mapNN` folders).
2. Browse the captured map's containers immediately; nested and empty containers have distinct browser IDs.
3. **S** searches; **F** edits container/contents name and shape filters, direct/any-depth matching, map, superchunks and tile rectangle.
4. Select an inventory for compact details and a breadcrumb. **T** shows its contents tree, **D** the native record, **U/P** its parent, and **B** the results list.
5. **V** previews its sprite; **G** opens its gump with direct contents, **H** empty artwork and **L** random/saved IREG placement. **S** inside an inventory opens an owner-scoped frame browser that returns to the inventory.
6. **E** on the list exports current results or all captured inventories; **E** inside an inventory exports it and its nested containers.

Interactive bundles use fresh folders under `<data folder>/u7/exports/container-browse`
and include `containers.csv`, `contents.csv` with named paths, `tree.txt`,
`inventory.json`, linked HTML pages and native PNGs. Batch `-f tree/csv` and
`-o FILE` retain their existing behavior. Interactive IREG IDs identify records
within this captured scan; they are not native persistent save IDs. U7 currently
captures the selected map's IREG containers; NPC inventories remain in the NPC
browser. Both games compose native gumps with direct item sprites; U8 also
provides NPC/map links. U7 inherits owner-scoped `CONTAINER.DAT`/Exult mappings,
`gump_info.txt` storage overrides, GUMPS/SHAPES graphics and palettes. New
container HTML reports attach gump PNGs; JSON records placement evidence.
Locked-chest artwork substitutions are labelled and never modify the save.

See [the U7 container browser reference](reference/u7/container_browser/u7_container_browser.md).

**Non-interactive examples:**

```bash
# All containers in the entire world (wizard mode).
titan u7 container-browse STATIC/ --save gamedat/

# All containers in a tile rectangle.
titan u7 container-browse STATIC/ --save gamedat/ --tile-rect 512,512,2048,2048

# Show only locked chests (shape 522).
titan u7 container-browse STATIC/ --save gamedat/ --container-shape 522

# Show containers whose name includes "chest".
titan u7 container-browse STATIC/ --save gamedat/ --container-name chest

# Show containers that hold at least one sword (by name).
titan u7 container-browse STATIC/ --save gamedat/ --contains-name sword

# Export to CSV, only in superchunk 0x27.
titan u7 container-browse STATIC/ --save gamedat/ --sc 0x27 -f csv -o sc27_containers.csv

# Configured BG paths — wizard mode.
titan u7 container-browse --game bg

# Per-frame item names from an Exult installation (base game, no mod).
titan u7 container-browse STATIC/ --save gamedat/ --container-name desk \
  --exult-flx "<Exult install>/data/exult_bg.flx"

# Mod query — map 0 (default world) with mod-specific names overlaid.
# --exult-flx provides base frame mappings; --mod-data overlays the mod's additions.
titan u7 container-browse STATIC/ --save mods/MyMod/gamedat \
  --exult-flx "<Exult install>/data/exult_si.flx" \
  --mod-data "mods/MyMod/patch" --game si

# Mod query — alternate map (map 1) inside the same mod gamedat.
titan u7 container-browse STATIC/ --save mods/MyMod/gamedat \
  --exult-flx "<Exult install>/data/exult_si.flx" \
  --mod-data "mods/MyMod/patch" --game si --map-num 1
```

**Output format (tree), shape names only:**

```
Container browse: 3 container(s) found.

  522 (locked chest)              0x020A  @ (649,856)  lift=1  sc=0x26  [4 item(s), depth=1]
    ├─ 573 (plate armour)
    ├─ 340 (potion)
    ├─ 340 (potion)
    └─ 549 (lightning whip)

  522 (locked chest)              0x020A  @ (2081,581)  lift=0  sc=0x20  [3 item(s), depth=1]
    ├─ 815 (stone chips)
    ├─ 815 (stone chips)
    └─ 549 (lightning whip)

  802 (bag)                       0x0322  @ (1204,2805)  lift=0  sc=0x7C  [7 item(s), depth=1]
    ├─ 644 (gold coin)  ×228
    ├─ 627 (lockpick)  ×134
    └─ 549 (lightning whip)  ×8
```

**Output format (tree), with `--exult-flx` (per-frame names):**

```
Container browse: 1 container(s) found.

  283 (desk)                      0x011B  @ (1027,1118)  lift=0  sc=0x34  [3 item(s), depth=1]
    ├─ 675:6 (document)
    ├─ 675:13 (document)
    └─ 675:16 (mirror)
```

When `--contains-*` is active, each result is the container that **directly** holds
the matching item. Without `--contains-*`, results are all root-level IREG containers
shown with their full contents tree.

**CSV columns:** `sc, container_shape, container_hex, container_name, tx, ty, tz, depth, item_shape, item_hex, item_name, item_frame, item_quality, path`

---

#### `u7 ireg-rewrite`

Apply a guarded JSON edit plan to a standalone IREG stream. The source stays
unchanged; the output must be a new file. `--format` is required and selects
the source grammar, without converting between retail and Exult.

```powershell
titan u7 ireg-rewrite u7ireg55 --format exult --edits edits.json -o repaired/u7ireg55
# Quality/flag edits require matching class metadata:
titan u7 ireg-rewrite u7ireg55 --format exult --edits edits.json --static STATIC --game si -o repaired/u7ireg55
```

An edit plan contains `source_sha256` (the complete source's SHA-256) and an
`edits` array. Each edit requires its original record `offset`, the **entire
record's** `expected_hex` including prefix/length, and exactly one operation:

- `fields`: `frame`, `lift`, `x_byte`, `y_byte`, `quality_byte`, `invisible`,
  `okay_to_take` or `temporary`, within the supported existing class/layout.
- `special_payload_hex`: replace a special record's payload; its stored
  length is recalculated and known types receive structural validation.
- `index_word`: replace an Exult saved inventory index's raw unsigned word.

For example, generate a plan for a deliberately selected record in Python:

```python
import hashlib
import json
from pathlib import Path
from titan.u7.ireg_rewrite import read_ireg_wire_records

raw = Path("u7ireg55").read_bytes()
records = read_ireg_wire_records(raw)
record = next(r for r in records if r.kind == "object")  # inspect before choosing
plan = {
    "source_sha256": hashlib.sha256(raw).hexdigest(),
    "edits": [{"offset": record.offset, "expected_hex": record.raw.hex(),
               "fields": {"frame": 0}}],
}
Path("edits.json").write_text(json.dumps(plan, indent=2), encoding="utf-8")
```

All offsets refer to the original input, even when a special grows or shrinks.
Unedited records, unknown bytes, padding, localized text and controls are
preserved verbatim. The JSON report on stdout includes source/output hashes,
original/output offsets and before/after record bytes. Stale plans, duplicate
offsets, truncation and unsupported field/layout combinations fail before an
output file is created. No edits produces a byte-identical copy.

Coordinates are stored bytes, not world-coordinate conversion. Retail edits
must preserve their high nibble because chunk regrouping is not implemented.
Semantic flag edits are Exult-only; a flag without a stored representation
is rejected. Ordinary records cannot silently promote to wider formats.
`quality_byte` is the raw stored byte, including any class-specific flag bits.
This command does not add/delete/reparent objects, rewrite NPC headers, repack
saves or validate runtime fit, script execution or the existence of a frame
in the graphic archive. Work on extracted streams and review the changes.

---

#### `u7 ireg-tree` and `u7 ireg-tree-edit`

Inspect and edit **Exult standalone world IREG** with matching shape metadata.
The tree retains original object bytes, nested lists, terminators, scoped index
controls, padding, opaque records and owned/orphan specials. Actor streams and
retail structural editing are outside this command's scope.

```powershell
titan u7 ireg-tree u7ireg55 --static STATIC --game bg --superchunk 85 -o tree.json
titan u7 ireg-tree-edit u7ireg55 --static STATIC --game bg --plan tree-plan.json --dry-run
titan u7 ireg-tree-edit u7ireg55 --static STATIC --game bg --plan tree-plan.json -o edited/u7ireg55
# Inspect a world member in a save by occurrence path, including nested saves:
titan u7 ireg-tree original.sav --static STATIC --superchunk 85 --member-path 7,2 -o saved-tree.json
```

Both commands accept `--patch-dir DIR`, `--game bg|si` (default BG) and
`--custom-game`. Select the same metadata during inspection and editing.
`--superchunk` is decimal 0..143; the filename suffix `55` is hexadecimal 85.

Inspection JSON includes source/context hashes, `objects` with original
offsets and `record_sha256`/`owned_sha256`, scoped `lists`, `wire_records` and
`special_owners`. Build a separate plan from these inspected identities:

```json
{
  "source_sha256": "<source_sha256 from inspection>",
  "context_sha256": "<context_sha256 from inspection>",
  "superchunk": 85,
  "operations": [
    {
      "action": "reparent",
      "offset": 123,
      "expected_sha256": "<owned_sha256 of object 123>",
      "parent_offset": 456,
      "parent_sha256": "<record_sha256 of destination 456>",
      "x": 8, "y": 9, "lift": 0,
      "index_word": 255,
      "flag_policy": "preserve"
    }
  ]
}
```

Replace the illustrative offsets and hash placeholders with inspected values.
Every operation uses original input offsets. Supported operations:

- `delete`: requires `offset`, `expected_sha256` (owned hash) and boolean
  `cascade`. Nonempty lists, including opaque/control events, require `true`.
- `reparent`: requires all placement/policy fields shown above. Destination
  is an ordinary container/body, or `parent_offset: null` with
  `parent_sha256: null` for the world. Contained x/y are gump bytes 0..255;
  world x/y are absolute tiles within the same superchunk. Lift must fit the
  existing record. Egg/barge moves and class-specific receivers are rejected.

`index_word` is an explicit saved-slot request: low byte 0..17 or 255 for no
slot; the high byte is preserved. It does not certify runtime fit. Moves append
to the destination list with an explicit index control, leaving original
persistent controls in place for siblings. Specials move/delete with their
owner; unrelated opaque bytes remain verbatim. `flag_policy: "preserve"`
retains decoded invisible/take/temporary flags where their existing layout
can encode them, otherwise fails. `"inherit"` permits and reports resulting
flag changes. Subtree cycles, overlapping source subtrees, stale hashes and
unresolved class dispatch fail before output creation.

To edit a saved member directly, add the inspection's `save` object to the
plan, containing the archive `source_sha256` and `member_path` array. The
plan's top-level source hash continues to identify the IREG member. Run
`ireg-tree-edit original.sav ... -o edited.sav`; it validates the edited tree
before embedding the exact member occurrence with the save repacker.
Duplicate/empty members and unrelated payloads retain their identities.

`--dry-run` validates in memory and reports changes without writing. Otherwise
`-o` must name a new file. The report includes old/new object offsets, raw
record changes, effective flag changes and hashes. Empty operations produce
byte-identical output. Creation, class conversion and promotion use the
additional operations below. Actor headers use `actor-rewrite`; engine-load
validation remains separate.

Creation adds an `object_id` (unique nonempty string), `record_hex` containing
exactly one empty object record, and all the explicit placement/policy fields
shown for reparenting. For `parent_offset`, use an original container/body
offset, another creation's string ID, or null for the world. New-parent IDs
can refer forward in the plan and require `parent_sha256: null`. Existing
parents require their original record hash. Results include `created_offsets`.
For example, a new empty container of shape 200 at superchunk 85:

```json
{"action":"create", "object_id":"new_box", "record_hex":"0c0000c8000000000000000000",
 "parent_offset":null, "parent_sha256":null, "x":300, "y":1800, "lift":0,
 "index_word":255, "flag_policy":"inherit"}
```

That record assumes matching metadata identifies shape 200 as an ordinary
container. Use `create_ireg_record(shape, context=..., frame=0, lift=0)` from
`titan.u7.ireg_authoring` to generate a record for the actual target metadata.
It initializes class state to zero; explicit record bytes can supply body,
egg, spellbook or other class-specific state. Child lists are built through
creation IDs, rather than packed into `record_hex`.

`convert` and `promote` require `offset` and `expected_sha256` (owned hash).
Their optional fields are `shape`, `frame`, `lift`, `record_format`
(`auto`, `ordinary`, `fd`, `fe`), `simple_length` (6 or 10), `body_npc`,
`replacement_hex`, `allow_data_loss` (default false), and `flag_policy`
(default preserve). Both action names use the same validated operation.

```json
{"action":"promote", "offset":123, "expected_sha256":"<owned hash>",
 "frame":200, "lift":80, "record_format":"auto"}
```

Auto selects FE when the shape exceeds 1023 or the frame exceeds 63, and FD
when only lift exceeds 15. Existing extended width is retained. Simple 6-byte
records can grow to 10 bytes with zero-initialized extension bytes; `body_npc`
can promote a 12-byte body to the 13-byte word-NPC form. Demotion is rejected.
Compatible shape changes retain class payload/reserved bytes. Different
class-layout families require an explicit `replacement_hex` record and
`allow_data_loss: true`; before/after record hex remains in the report.
Converting a nonempty container to a non-container requires moving/deleting
its contents in a preceding guarded transaction. Lists, specials and opaque
events stay intact. Promotion from an ordinary record with nonzero ignored
lift bits also requires explicit loss consent, since those bits become
meaningful in extended lift encoding.

#### `u7 actor-headers` and `u7 actor-rewrite`

Inspect and write complete NPC/monster headers while retaining inventories,
actor specials, unknown bytes, count groups and trailing data. Source game
and flavor are explicit; original-new-game bytes are not converted to Exult.

```powershell
titan u7 actor-headers npc.dat --static STATIC --game si --flavor runtime -o actors.json
titan u7 actor-headers original.sav --static STATIC --game si --flavor runtime --member-path 7 -o saved-actors.json
titan u7 actor-headers monsnpcs.dat --static STATIC --game si --flavor runtime --kind monsters
titan u7 actor-rewrite npc.dat --static STATIC --plan actor-plan.json --dry-run
titan u7 actor-rewrite npc.dat --static STATIC --plan actor-plan.json -o edited/npc.dat
```

Both commands accept `--patch-dir` and `--custom-game`. `actor-headers`
requires `--game bg|si` and `--flavor runtime|original-new-game`; monster
streams require runtime. The edit plan copies source/context hashes, game,
kind and flavor from inspection. Each edit selects an actor ordinal and its
complete-record hash, then either named `fields` or a complete `header_hex`:

```json
{
  "source_sha256":"<inspected actor-stream hash>",
  "context_sha256":"<inspected metadata hash>",
  "game":"si", "kind":"npc", "flavor":"runtime",
  "edits":[{"index":0, "expected_sha256":"<actors[0].sha256>",
            "fields":{"health":20, "strength":25, "usecode_name_hex":"6d795f6e7063"}}]
}
```

Named fields cover packed position/shape/frame/lift/usecode, stats, status
words, schedule fields, 16-bit shape/polymorph extensions, flags, food,
names and raw documented header fields. `shape` edits the low ten packed
bits; `shape16` is the separate runtime override. `extended_skin` writes the
saved byte; iflag1 bit 4 controls whether the engine uses it. Strength preserves BG's
two high bits and SI's three high bits. Other masked stats preserve their
status bits. Overlapping raw/masked edits are rejected.
`name` encodes Latin-1 with a 16-byte limit; `name_hex` supplies exactly 16
bytes for localized/raw names. `usecode_name_hex` inserts/resizes/removes the
runtime named-function area and updates its flag; empty hex removes it.
`header_hex` can replace every header byte, including reserved regions.
The replacement must have the exact prefix length implied by its flags.

Header edits cannot add/remove inventory or actor-special framing. All tails
are preserved and independently reparsed. Runtime extension field edits are
rejected with original-new-game flavor. For direct save embedding, copy the
inspection's `save` block into the plan; the leaf must be `NPC.DAT` or
`MONSNPCS.DAT` matching `kind`. Output is a new file, with archive/member/actor
hash guards. `--dry-run` validates the entire edit and repack in memory.
This does not add/remove actors, move objects between actors, simulate load
corrections or certify engine behavior.

---

#### `u7 egg-query`

Query egg trigger objects from IREG. Surfaces each egg's type, usecode function number, trigger probability, distance, criteria, and flags. With no filter flags, launches an interactive wizard; supply any filter flag to run non-interactively.

```
titan u7 egg-query [STATIC] [OPTIONS]
```

| Option | Description |
|---|---|
| `STATIC` | Path to STATIC directory (positional, optional if configured) |
| `--game bg\|si` | Use config section for BG or SI (default: `bg`) |
| `--save PATH` | Path to gamedat/ directory — required |
| `--type NAME` | Egg type filter (repeatable): `monster`, `usecode`, `teleport`, `jukebox`, `soundsfx`, `voice`, `missile`, `weather`, `path`, `button`, `intermap` |
| `--fn N` | Usecode function number filter, hex or decimal (only matches type=usecode) |
| `--tile-rect tx0,ty0,tx1,ty1` | Restrict to tile rectangle |
| `--sc N` | Restrict to superchunk, hex or decimal (repeatable) |
| `-f / --format` | Output format: `table` (default) or `csv` |
| `-o / --output FILE` | Write output to file instead of stdout |

**Wizard steps (interactive):**
1. BG/SI flavour, then a base game, installed mod, custom Exult game, or manual folder
2. The target's GAMEDAT directory and map (including discovered `mapNN` folders)
3. Egg type checkbox (leave blank for all types)
4. Usecode function number filter (shown only when usecode type is selected or no type filter)
5. Area: entire world, specific superchunks, or tile rectangle
6. Output format + optional file save

**Non-interactive examples:**

```bash
# All eggs in the world.
titan u7 egg-query STATIC/ --save gamedat/

# All usecode eggs.
titan u7 egg-query STATIC/ --save gamedat/ --type usecode

# Find every placement of a specific function.
titan u7 egg-query STATIC/ --save gamedat/ --fn 0x06BC

# Monster eggs in a tile region.
titan u7 egg-query STATIC/ --save gamedat/ --type monster --tile-rect 512,512,2048,2048

# Export all usecode eggs to CSV.
titan u7 egg-query STATIC/ --save gamedat/ --type usecode -f csv -o usecode_eggs.csv

# Configured BG paths — wizard mode.
titan u7 egg-query --game bg
```

**CSV columns:** `sc, tx, ty, tz, egg_type, egg_type_name, fn, probability, distance, criteria, criteria_name, once, nocturnal, auto_reset, hatched, data1, data2`

---

### U7 Flex archive commands

Shape archive commands (`shape-export`, `shape-animate`, `shape-batch`,
`shape-cycle-scan`, `shape-frame-report`, and `flex-add-shape`) share sparse
Exult patch resolution. They discover the matching retail VGA in the nearest
game `STATIC/` above a `mods/` or `patch/` tree, then use `--game bg|si` config
fallbacks. For a copied or renamed patch, pass `--base-archive FILE` explicitly.
Empty patch entries inherit the base shape; absent records beyond the patch
table also inherit. If a recognized patch's base is unavailable, the command
fails rather than treating inherited shapes as empty/free.
Custom mod libraries without a retail counterpart remain standalone.

---

#### `u7 flex-create`

Create a new empty U7/Exult Flex archive. The result contains a valid
128-byte U7 Flex header and zero records, ready for later population by
shape/archive tooling.

This command uses the U7 writer (`magic1 = 0xFFFF1A00`), which is the format
used by archives such as `SHAPES.VGA`. The root-level `titan flex-create`
rebuilds extracted archives in their recorded format, and can create a new
populated U7 archive with `--archive-format u7`.

```
titan u7 flex-create <output.VGA|output.FLX> [-t TITLE] [--force]
```

| Argument | Description |
|----------|-------------|
| `output` | New U7 Flex archive path. The filename must end in `.VGA` or `.FLX` |
| `-t TEXT`, `--title TEXT` | Optional title stored in the 80-byte U7 Flex header |
| `--force` | Replace an existing output file. Without this flag, the command refuses to overwrite |

**Examples**
```bash
# Create an empty custom shape archive with zero records
titan u7 flex-create U7O.VGA --title "U7O Dynamic Shapes"

# Deliberately replace an earlier generated archive
titan u7 flex-create U7O.VGA --title "U7O Dynamic Shapes" --force
```

---

#### `u7 flex-add-shape`

Add a standalone U7 `.shp` to a U7/Exult Flex archive. By default, the command
uses SHAPES.VGA slot rules regardless of the filename: RLE objects use the
lowest record at or above 150 that is empty in both patch and base archives,
or append after the combined inventory if those records are occupied.
Pass `--index N` to select a specific zero-based shape
record instead. If `N` is beyond the current table, the archive grows and all
intervening records are left empty. An occupied specific record is protected
unless `--replace` is also supplied, including records inherited from the base.
Writes retain empty patch entries rather than copying inherited data into the
patch. The assigned record index is the shape
number reported after a successful write.

Choose exactly one output mode. `--output` leaves the source archive unchanged;
`--in-place` atomically replaces it only after the complete updated archive has
been written. Existing separate output files require `--force`.
Before writing, Titan rejects truncated archive tables, records outside the
archive data area, and malformed input shape frames or RLE spans. Inspection
commands can still recover readable records from damaged archives.
Every imported shape frame must have width at most 320 and height at most 200,
including shapes produced outside Titan.

```
titan u7 flex-add-shape <archive.VGA|archive.FLX> <shape.shp>
                        (-o OUTPUT | --in-place) [--force]
                        [--index N [--replace]]
                        [--archive-kind shapes|generic] [--flat]
                        [--base-archive FILE] [--game bg|si]
```

| Argument | Description |
|----------|-------------|
| `archive` | Existing U7/Exult `.VGA` or `.FLX` archive |
| `shape` | Standalone U7 `.shp` containing at least one valid frame |
| `-o FILE`, `--output FILE` | Write a separate updated `.VGA`/`.FLX`, leaving the source unchanged |
| `--in-place` | Atomically update the source archive |
| `--force` | Replace an existing `--output` file; not needed with explicit `--in-place` |
| `--index N` | Write to this specific zero-based shape record; omitted means lowest permitted empty record or append |
| `--replace` | Permit replacement when the selected `--index` is occupied; requires `--index` |
| `--archive-kind shapes\|generic` | Default `shapes` applies terrain/object slot rules even to renamed copies. `generic` permits record 0 for other archives such as faces, gumps, or custom shape libraries |
| `--flat` | Explicitly insert raw 8×8 flat frames into slots 0–149; requires `shapes` archive kind |
| `--base-archive FILE` | Original archive for sparse patch inheritance; required for copied/renamed patches that cannot be discovered automatically |
| `--game bg\|si` | BG or SI config fallback for discovering the original archive (default: BG) |

**Examples**
```bash
# Write a separate SHAPES.VGA copy; object allocation starts at 150
titan u7 flex-add-shape SHAPES.VGA ranger.shp -o SHAPES_updated.VGA

# Explicitly update the source archive
titan u7 flex-add-shape U7O.VGA ranger.shp --in-place

# Create empty records through 459 and put the shape at record/shape 460
titan u7 flex-add-shape U7O.VGA ranger.shp --index 460 --in-place

# Deliberately replace an occupied record 460
titan u7 flex-add-shape U7O.VGA ranger.shp --index 460 --replace --in-place

# Other shape libraries can use record 0
titan u7 flex-add-shape U7O.VGA ranger.shp --archive-kind generic -o U7O_updated.VGA

# Explicit flat import and insertion into terrain slot 12
titan u7 shape-import flat_frames/ -p STATIC/PALETTES.FLX --flat -o terrain.shp
titan u7 flex-add-shape SHAPES.VGA terrain.shp --flat --index 12 --replace -o SHAPES_updated.VGA
```

Under the default `shapes` rules, object imports cannot use slots 0–149,
including explicit `--index`/`--replace` requests. `--flat` requires raw 8×8
frames and confines both automatic and explicit placement to slots 0–149.
If that flat range has no free record, automatic insertion fails rather than
appending an object slot. An ordinary 8×8 RLE shape remains an object and uses
slot 150 or higher. `--flat` cannot be combined with `--archive-kind generic`.

---

### U7 shape commands

---

#### `u7 shape-export`

Export frames from a U7 shape file (individual `.shp` or a record inside
`SHAPES.VGA`) to PNG. Handles both 8×8 ground tiles (shapes 0–149) and
RLE-compressed sprites.

```
titan u7 shape-export <file> [-p PAL] [-o DIR] [--shape N] [--frame N]
                      [--indexed] [--cycle-phase MS]
                      [--translucent | --translucent-bg FILE] [--static DIR]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to `.shp` file **or** `SHAPES.VGA` Flex archive |
| `-p FILE`, `--palette FILE` | Path to `PALETTES.FLX` or raw `.pal` (default: greyscale) |
| `-o DIR`, `--output-dir DIR` | Output directory (default: `./<name>/`) |
| `--shape N` | Shape index to export when `file` is a VGA Flex (e.g. `SHAPES.VGA`). Required for Flex input |
| `--frame N` | Single frame number to export (default: all frames) |
| `--indexed` | Export palette-indexed (`P`-mode) PNGs instead of flattening to RGBA — preserves the exact original pixel indices, including cycling/translucency-range values |
| `--cycle-phase MS` | Preview the palette rotated to this elapsed time in milliseconds (Exult's six colour-cycling ranges) instead of its base colours |
| `--translucent` | Treat this shape as TFA-translucent for the RGBA preview (shape-export has no STATIC dir to look this up automatically — assert it explicitly). Requires `--static` |
| `--translucent-bg FILE` | Indexed (`P`-mode) PNG background — e.g. produced by `--indexed` — for *exact* translucency compositing through the real xform table, rather than the approximate RGBA preview blend colour. Implies `--translucent`. Requires `--static` |
| `--static DIR` | `STATIC/` directory to load real `XFORM.TBL`/`BLENDS.DAT` from (required together with `--translucent` or `--translucent-bg`) |

Exporting with `--cycle-phase` or `--translucent`/`--translucent-bg` but
without `--indexed` prints a note to stderr: RGBA export flattens that
dynamic state into fixed colours and cannot reproduce it losslessly.

**Examples**
```bash
# Export from a standalone .shp
titan u7 shape-export POINTERS.SHP -p PALETTES.FLX -o pointers/

# Export shape 150 (first non-ground object) from SHAPES.VGA
titan u7 shape-export SHAPES.VGA --shape 150 -p PALETTES.FLX -o shape_150/

# Preserve exact palette indices instead of flattening to RGBA
titan u7 shape-export SHAPES.VGA --shape 177 -p PALETTES.FLX --indexed -o shape_177_indexed/

# Preview the palette rotated 500ms into its colour-cycling animation
titan u7 shape-export SHAPES.VGA --shape 177 -p PALETTES.FLX --cycle-phase 500 -o shape_177_cycled/

# Approximate RGBA preview of a translucent shape (real XFORM.TBL/BLENDS.DAT via --static)
titan u7 shape-export SHAPES.VGA --shape 177 -p PALETTES.FLX --translucent --static STATIC/ -o shape_177_trans/

# Exact indexed translucency compositing against a background exported with --indexed
titan u7 shape-export SHAPES.VGA --shape 177 -p PALETTES.FLX \
  --translucent-bg shape_177_indexed/shape_0177_f0000.png --static STATIC/ -o shape_177_exact/
```

---

#### `u7 shape-import`

Create one standalone U7 `.shp` file from all PNG files directly inside
a directory. This command only writes the requested `.shp`; it does not open,
patch, or otherwise modify `SHAPES.VGA` or another Flex archive.

Frames are assigned indices in Windows Explorer-style Name A-Z order:
sorting is case-insensitive and numeric runs are compared numerically
(`frame2.png` precedes `frame10.png`). Subdirectories and non-PNG files are
ignored.

```
titan u7 shape-import <directory> -o OUTPUT.shp [--game bg|si]
                      [-p PALETTE] [--palette-index N]
                      [--allow-cycling] [--flat]
```

| Argument | Description |
|----------|-------------|
| `directory` | Directory containing the PNG frame images |
| `-p FILE`, `--palette FILE` | Path to U7 `PALETTES.FLX` or a raw `.pal` file. Overrides the selected game's configured palette |
| `-o FILE`, `--output FILE` | Required standalone output path; must end in `.shp` |
| `--palette-index N` | Palette record to use when `--palette` is a Flex archive (default: `0`, the main daytime palette) |
| `--game bg\|si` | Select the `u7bg` or `u7si` palette configured by `titan setup` when `--palette` is omitted (default: `bg`) |
| `--allow-cycling` | Let RGB conversion choose indices 224–254, which cycle in-game; default conversion uses only 0–223 |
| `--flat` | Write raw flat frames instead of RLE objects. Every PNG must be exactly 8×8 and fully opaque |

Indexed PNGs preserve their original pixel indices when their used colours
match the selected U7 palette at those indices. This preserves duplicate
colours and cycling/translucency indices; index 255 remains RLE transparency.
Other source colours are mapped to the nearest RGB entry in palette indices
0–223 using bounded batches, or 0–254 with `--allow-cycling`. Matching indexed
PNGs retain their explicit indices independently of this conversion flag.
Pixels with alpha below 128 become U7 transparency index 255; opaque pixels
undergoing RGB conversion are never mapped to index 255.
With `--flat`, frames are raw 64-byte tiles; transparent or partially transparent
PNGs are rejected. Index 255 in a matching opaque indexed PNG remains an opaque
flat colour. Without `--flat`, even 8×8 frames are RLE objects.
Frames wider or taller than 72 pixels produce a warning and are imported at
their original size, up to a hard import cap of width 320 and height 200 per frame.
Oversized PNGs are rejected before colour conversion and leave the output
unchanged. The cap applies to dimensions independently; frames are not resized
or rotated to fit. This is a Titan import policy; Exult can render larger images.
Every RLE frame uses origin
X/Y `(0, 0)` (`xright = 0`, `ybelow = 0`), which places the drawing anchor at
the bottom-right pixel. This initial importer does not read frame metadata, so
a 1×1 placeholder also receives origin `(0, 0)`. WIHH.DAT weapon
attachment coordinates are separate data and are not stored in the `.shp`.
An existing output `.shp` is replaced.

**Examples**
```bash
# Pack alphabetically named actor frames into one standalone shape
titan u7 shape-import actor_frames/ --game bg -o ranger_variant7.shp

# Select another palette record from PALETTES.FLX
titan u7 shape-import frames/ -p STATIC/PALETTES.FLX --palette-index 3 -o night_shape.shp
```

---

#### `u7 shape-frame-report`

Export one combined inventory of every shape record and every decoded frame
in a U7 shape Flex archive. The report separates the three coordinate
concepts that are easy to confuse:

- `origin_x`/`origin_y` are the signed `xright`/`ybelow` values Exult Studio
  displays as Origin X/Y.
- `hotspot_x_from_left`/`hotspot_y_from_top` are the same drawing anchor
  converted to PNG top-left-relative coordinates.
- `attachment_x`/`attachment_y` and their raw counterparts come from
  `WIHH.DAT` and position a held weapon or item.

```
titan u7 shape-frame-report <archive> -o REPORT [-f csv|json] [--wihh FILE]
```

| Argument | Description |
|----------|-------------|
| `archive` | Required U7 shape Flex archive, such as `SHAPES.VGA`, `FACES.VGA`, or a custom `.VGA`/`.FLX` |
| `-o FILE`, `--output FILE` | Required output report path |
| `-f csv|json`, `--format csv|json` | Output format (default: `csv`) |
| `--wihh FILE` | Explicit `WIHH.DAT` path. When omitted, Titan looks for `WIHH.DAT` beside the archive. If none is found, the report is still written with blank/null attachment fields |

Every real frame receives one row. Empty archive records, records that decode
to no frames, and malformed records receive one diagnostic row so every Flex
record remains represented. Diagnostic state is reported in `shape_status`
and `parse_error`.

Raw 8x8 ground tiles have no RLE extent header. Their width, height, and frame
number are reported, but their origin and hotspot fields are blank/null rather
than exposing Titan's internal synthetic tile values. WIHH only contains 32
attachment pairs for shapes that have a table record; frames without a
corresponding pair also have blank/null attachment fields.

**Examples**

```powershell
# WIHH.DAT is discovered automatically because both files are in STATIC.
titan u7 shape-frame-report C:\Ultima\ultima7bg\ULTIMA7\STATIC\SHAPES.VGA `
  -o C:\temp\shapes_frame_report.csv

# Report a custom archive while explicitly combining the base-game WIHH table.
titan u7 shape-frame-report C:\temp\U7O.VGA `
  --wihh C:\Ultima\ultima7bg\ULTIMA7\STATIC\WIHH.DAT `
  -f json -o C:\temp\u7o_frame_report.json
```

---

#### `u7 shape-batch`

Batch-export shapes from a VGA Flex archive, **or standalone `.shp`
files from a directory** (e.g. `titan u8 shape-convert-u7-all`'s own
output -- one file per shape rather than one combined archive), to
PNG. Auto-detected from whether `file` is a directory or a file;
directory input skips VGA-only options (`--range-start`/`--range-end`)
and auto-detects ground-tile vs. RLE-sprite framing per file (no VGA
shape-index context needed there).

```
titan u7 shape-batch <file-or-dir> [-p PAL] [-o DIR] [--range-start N] [--range-end N]
                     [--indexed] [--cycle-phase MS]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to a VGA Flex archive (e.g. `SHAPES.VGA`, `FACES.VGA`), or a directory of standalone `.shp` files |
| `-p FILE`, `--palette FILE` | Path to `PALETTES.FLX` or raw `.pal` (default: greyscale) |
| `-o DIR`, `--output-dir DIR` | Output directory (default: `<name>_png/`) |
| `--range-start N` | First shape index to export (VGA archive input only; default: 0) |
| `--range-end N` | Last shape index, exclusive (VGA archive input only; default: all) |
| `--indexed` | Export palette-indexed (`P`-mode) PNGs instead of flattening to RGBA |
| `--cycle-phase MS` | Preview the palette rotated to this elapsed time in milliseconds |

Per-shape translucency compositing (`--translucent`/`--translucent-bg`) is
only available on `shape-export`, not `shape-batch` — a single background
doesn't generalize across a batch of unrelated shapes.

**Examples**
```bash
titan u7 shape-batch SHAPES.VGA -p PALETTES.FLX -o shapes_png/
titan u7 shape-batch FACES.VGA -p PALETTES.FLX -o faces_png/ --range-start 0 --range-end 50
titan u7 shape-batch SHAPES.VGA -p PALETTES.FLX --indexed -o shapes_indexed/

# Directory of standalone .shp files (e.g. converted from U8).
titan u7 shape-batch u7_converted/ -p PALETTES.FLX -o u7_converted_png/
```

---

#### `u7 shape-animate`

Render a shape's animation to an animated GIF. U7 shapes animate two
different ways, and this command auto-detects which applies:

- **Frame-sequence animation** — the shape's TFA animation type switches
  between different *frames* over time (e.g. a moongate cycling through
  its 12 frames). Requires `--static` (and `--shape`, for VGA input) to
  look up the real TFA animation type; falls back to Exult's own default
  timing for that type when no `shape_info.txt` override applies (see
  `titan u7 typeflag-dump` for a shape's raw animation type).
- **Colour-cycle animation** — the shape has no TFA animation type, but
  a single frame's pixels fall in Exult's palette-cycling ranges
  (224–254), so it animates by rotating *colours* on one fixed frame
  instead (e.g. a weapon's glowing "power stroke"). Renders `--frame`
  (default 0) at a sequence of palette-cycle phases instead of switching
  frames.

```
titan u7 shape-animate <file> [-p PAL] [-o FILE.gif] [--shape N] [--frame N]
                       [--static DIR] [--mode auto|frames|cycle]
                       [--steps N] [--duration MS] [--hour-start N]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to `.shp` file **or** `SHAPES.VGA` Flex archive |
| `-p FILE`, `--palette FILE` | Path to `PALETTES.FLX` or raw `.pal` (default: greyscale) |
| `-o FILE`, `--output FILE` | Output `.gif` path (default: `<name>.gif`) |
| `--shape N` | Shape index for VGA input (required); also used as the TFA shape number for `--mode frames`/`auto` when `--static` is given |
| `--frame N` | Frame to animate in `--mode cycle` (default: 0) |
| `--static DIR` | `STATIC/` directory for TFA animation-type lookup and real `XFORM.TBL`/`BLENDS.DAT` translucency data |
| `--mode auto\|frames\|cycle` | `auto` (default) picks frame-sequence if `--static` resolves a TFA animation type, else colour-cycle. `frames`/`cycle` force one — `frames` errors clearly if no animation type resolves |
| `--steps N` | Number of animation steps. Default: the type's real frame count (`frames` mode) or 24 — one full synchronized wrap of all six colour-cycle ranges (`cycle` mode) |
| `--duration MS` | Milliseconds per GIF frame. Default: `100 × frame_delay` for most `frames`-mode types, 200ms for `HOURLY`, 100ms for `cycle` mode |
| `--hour-start N` | Starting in-game hour (0–23) for `HOURLY`-type animations |

If a `cycle`-mode target frame doesn't actually contain any colour-cycling
pixels, a note is printed to stderr rather than silently producing a
static-looking GIF. A shape's true visual cycle period can be shorter
than the 24-step default (e.g. if it only uses one short cycle range) —
the output still loops correctly either way, just with some repeated
frames; pass a smaller `--steps` once you've seen the pattern if you want
a smaller file.

**Examples**
```bash
# Moongate: auto-detects TFA frame-sequence animation (12 frames, 100ms each)
titan u7 shape-animate SHAPES.VGA --shape 777 -p PALETTES.FLX --static STATIC/ -o moongate.gif

# Weapon glow: auto-detects colour-cycle animation on frame 0 (no TFA animation type)
titan u7 shape-animate SHAPES.VGA --shape 557 --frame 0 -p PALETTES.FLX --static STATIC/ -o hammer.gif

# Force colour-cycle mode without needing --static at all
titan u7 shape-animate SHAPES.VGA --shape 557 --frame 0 -p PALETTES.FLX --mode cycle -o hammer.gif

# Shorter, tighter loop once you know the shape's real cycle period
titan u7 shape-animate SHAPES.VGA --shape 557 --frame 0 -p PALETTES.FLX --mode cycle --steps 3 -o hammer_tight.gif
```

---

#### `u7 shape-cycle-scan`

Inventory an entire VGA archive for colour-cycling, translucency, and TFA
frame-animation content in one pass. For every *affected* shape (any
frame-sequence animation, ordinary colour-cycling pixels, or
translucency-blend pixels), exports palette-indexed PNGs for every frame
plus a combined descriptor listing what was found — the same underlying
classification used by `shape-animate`'s auto-detection, run in bulk
across a whole archive instead of one shape at a time.

```
titan u7 shape-cycle-scan <file> --static DIR [-p PAL] [-o DIR]
                          [--range-start N] [--range-end N] [-f json|csv]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to a VGA Flex archive (e.g. `SHAPES.VGA`) |
| `--static DIR` | `STATIC/` directory for TFA animation-type and real `XFORM.TBL`/`BLENDS.DAT` translucency lookup (**required**) |
| `-p FILE`, `--palette FILE` | Path to `PALETTES.FLX` or raw `.pal` (default: greyscale) — only affects the exported indexed PNGs' attached palette, not which pixel values are exported |
| `-o DIR`, `--output-dir DIR` | Output directory (default: `<data folder>/u7/exports/shape-cycle-scan`) |
| `--range-start N` | First shape index to scan (default: 0) |
| `--range-end N` | Last shape index (exclusive; default: all) |
| `-f json\|csv`, `--format json\|csv` | Descriptor format (default: `json`) |

Each affected shape gets its own `<outdir>/<NNNN>/` subdirectory of
indexed frame PNGs (`<NNNN>_f<FFFF>.png`), plus one combined
`<outdir>/descriptor.json` (or `.csv`) with one row per affected shape:

| Field | Description |
|-------|-------------|
| `shape`, `name` | Shape index and name (resolved from `TEXT.FLX` when present under `--static`) |
| `frame_count` | Total frames in this shape |
| `is_tile_shape` | Flat ground tile (`true`) vs RLE sprite (`false`) — determines whether an index-255 pixel means transparent (RLE only) or an ordinary opaque colour (tiles never have transparency) |
| `is_animated`, `anim_type`, `anim_type_name` | Raw TFA animation flag/nibble, as-is (see below for why a nonzero `anim_type` doesn't always mean the shape actually animates) |
| `resolved_ani_type`, `resolved_nframes`, `recycle`, `freeze_first_chance`, `frame_delay` | The *resolved* animation parameters actually used to render this shape's motion (ported from Exult's `Animation_info::create_from_tfa`) — all `null` when the shape isn't really frame-animated. `resolved_nframes` can differ from `frame_count` for one animation type that only cycles a subset of frames |
| `is_translucent` | TFA translucency flag |
| `has_any_cycle`, `has_any_translucency` | Whether any frame has ordinary colour-cycling / translucency-blend pixels, respectively (never both for the same pixel — see the module note above) |
| `cycle_frame_indices`, `translucent_frame_indices` | Which frame indices contain each kind of pixel |
| `cycle_indices`, `translucent_indices` | The actual palette index values used, unioned across all frames |
| `index_255_frame_indices` | Which frame indices contain palette index 255 at all — combine with `is_tile_shape` to know whether those pixels are transparent |

A shape's raw `anim_type` can be nonzero while `resolved_ani_type` is
`null`: a handful of real Black Gate shapes carry a leftover animation
nibble despite the TFA `is_animated` flag being false, and Exult's
`Frame_animator` bails out immediately for those, never consulting the
nibble — so Titan reports the raw value for transparency but does not
resolve or act on it.

A shape flagged TFA-translucent but whose frames contain no pixels at all
in the cycle/translucency range (224–254) is *not* considered affected —
its translucency flag has no visible effect since there's nothing there
to composite or cycle.

**Examples**
```bash
# Full-archive inventory (Black Gate: ~241 affected shapes out of 1024)
titan u7 shape-cycle-scan SHAPES.VGA --static STATIC/ -p PALETTES.FLX -o cycle_scan/

# Just the object-shape range (skip ground tiles 0-149), CSV descriptor
titan u7 shape-cycle-scan SHAPES.VGA --static STATIC/ --range-start 150 -f csv -o cycle_scan_objects/
```

---

### U7 palette commands

---

#### `u7 palette-export`

Export palettes from `PALETTES.FLX` as PNG colour swatches and text dumps.

```
titan u7 palette-export <file> [-o DIR] [--index N] [--encoding auto|6bit|8bit] [--patch-dir DIR]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to `PALETTES.FLX` or a standalone `.pal` file |
| `-o DIR`, `--output-dir DIR` | Output directory (default: titan's export folder) |
| `--patch-dir DIR` | A mod's `patch` folder: the palettes its `PALETTES.FLX` has replace the ones in `<file>`, as in Exult |
| `--index N` | Export only palette N (default: every populated slot in the archive) |
| `--encoding auto\|6bit\|8bit` | Component encoding (default: `auto`-detect). Force `6bit`/`8bit` instead of guessing from byte values — useful for standalone files where auto-detection is ambiguous (e.g. a uniformly dark palette) |

`PALETTES.FLX` typically declares 16 slots but only populates 12 (Black
Gate) or 13 (Serpent Isle) of them — empty slots are skipped automatically
with a note; requesting an empty slot explicitly via `--index` is a clean
error, not a crash. See `u7 palette-info` below to inspect slot occupancy
without exporting anything. Palette 0 is the main daytime palette used by
most graphics.

**Examples**
```bash
# Export every populated palette (skips empty slots automatically)
titan u7 palette-export PALETTES.FLX -o palettes/

# Export only the main daytime palette
titan u7 palette-export PALETTES.FLX --index 0 -o palettes/

# Force 8-bit interpretation of an ambiguous standalone .pal file
titan u7 palette-export mystery.pal --encoding 8bit -o palettes/
```

---

#### `u7 palette-info`

Inspect a `PALETTES.FLX` archive without exporting any files: slot
occupancy (populated/empty/invalid), semantic slot names, raw 6-bit/8-bit
encoding, and Exult's six colour-cycling ranges.

```
titan u7 palette-info <file> [-o FILE] [-f FORMAT]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to `PALETTES.FLX` or a standalone `.pal` file |
| `-o FILE`, `--output FILE` | Write the info dump to this file |
| `-f FORMAT`, `--format FORMAT` | Output format: `summary` (default), `detail`, `csv`, `json` |

Named slots (`day`, `night`, `invisible`, etc.) come from Exult's original
palette constants; unnamed/custom slots are reported without a name
rather than being treated as invalid. `detail` format additionally lists
the six cycling ranges (`magic`, `fire`, `green`, `magenta`, `yellow`,
`ryb`) that apply to every populated palette.

**Examples**
```bash
# Quick occupancy + semantic name summary
titan u7 palette-info PALETTES.FLX

# Full per-slot detail plus colour-cycling ranges
titan u7 palette-info PALETTES.FLX -f detail

# Machine-readable dump
titan u7 palette-info PALETTES.FLX -f json -o palette_info.json
```

---

### U7 music commands

---

#### `u7 music-export`

Extract music tracks from a U7 music Flex archive as standard MIDI files.
Handles both archives of standard MIDI (`ADLIBMUS.DAT`, `MT32MUS.DAT`,
`INTROADM.DAT`, `INTRORDM.DAT`) and standalone XMIDI files (`ENDSCORE.XMI`).

```
titan u7 music-export <file> [--target mt32|gm] [-o DIR]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to a U7 music archive or XMIDI file |
| `--target mt32|gm` | Output style: MT-32 (`.MID`, default) or General MIDI rewrite (`.MID`) |
| `-o DIR`, `--output-dir DIR` | Output directory (default: `<name>_midi/`) |

U7 music archives contain standard MIDI tracks. By default Titan preserves
them as `.MID` (MT-32 oriented). With `--target gm`, Titan rewrites for
General MIDI playback (SC-55/SC-88 style): it translates the instruments,
removes source SysEx, injects GM reset, and writes `.MID` files. An XMIDI
file with several songs, like `ENDSCORE.XMI`, becomes one file per song
(`ENDSCORE_0.MID`, ...).

**Examples**
```bash
# Extract MT-32 music (54 tracks)
titan u7 music-export MT32MUS.DAT -o music_mt32/

# Extract AdLib music
titan u7 music-export ADLIBMUS.DAT -o music_adlib/

# Convert the endgame XMIDI score to MIDI
titan u7 music-export ENDSCORE.XMI -o endscore/

# Export MT-32 archive rewritten for General MIDI synths
titan u7 music-export MT32MUS.DAT --target gm -o music_gm/

# Extract intro music
titan u7 music-export INTRORDM.DAT -o intro_mt32/
```

---

### U7 voice / speech commands

---

#### `u7 voc-export`

Decode a standalone Creative Voice File (`.voc`) to WAV.

```
titan u7 voc-export <file> [-o DIR]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to a `.voc` file (e.g. `INTROSND.DAT`) |
| `-o DIR`, `--output-dir DIR` | Output directory (default: `./<name>/`) |

Supports uncompressed 8-bit PCM and 4-bit ADPCM compression, multi-block
VOC files with continuation and silence blocks.

**Example**
```bash
# Decode the Guardian's intro speech
titan u7 voc-export INTROSND.DAT -o speech/
```

---

#### `u7 speech-export`

Extract and decode all Creative Voice records from a U7 speech Flex
archive to WAV. Also handles a single VOC file.

```
titan u7 speech-export <file> [-o DIR]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to `U7SPEECH.SPC` (Flex of VOC records) or a single VOC file |
| `-o DIR`, `--output-dir DIR` | Output directory (default: `<name>_wav/`) |

`U7SPEECH.SPC` is a Flex archive containing ~25 VOC speech samples.
Non-VOC records (e.g. text) are saved alongside in their original format.

**Examples**
```bash
# Extract all speech samples
titan u7 speech-export U7SPEECH.SPC -o speech_wav/

# Also works on a single VOC file
titan u7 speech-export INTROSND.DAT -o speech/
```

---

### U7 map commands

---

#### `u7 map-create`

Create an empty secondary Exult map namespace, or materialize a complete
native map from Titan's universal U7 map JSON. The command always requires an
explicit destination and map number; it does not consult configured game paths
or choose PATCH/GAMEDAT locations for the user.

```
titan u7 map-create --output-dir DIR --map-num N
                    [--from-json FILE] [--gamedat-root DIR]
                    [--materialize-empty] [--overwrite-map]
                    [--update-chunks] [--dry-run]
```

| Argument | Description |
|----------|-------------|
| `--output-dir DIR` | Required PATCH-like root. Titan creates `mapNN` here and, for JSON-backed maps, creates or reuses the shared `u7chunks` file here |
| `--map-num N` | Required secondary map number from 1 through 255. Names use lowercase, two-digit hexadecimal: 1 = `map01`, 3 = `map03`, 16 = `map10` |
| `--from-json FILE` | Materialize terrain definitions, the 192x192 chunk layout, and fixed objects from a `titan.u7.map` JSON document |
| `--gamedat-root DIR` | Also create the matching empty `mapNN` namespace under an explicitly supplied GAMEDAT-like root |
| `--materialize-empty` | Without JSON, write a 73,728-byte all-zero `u7map`. The default `--directory-only` behavior matches Exult Studio's empty-map setup and leaves `u7map` absent |
| `--overwrite-map` | Permit replacement of an existing PATCH `mapNN` and/or GAMEDAT `mapNN`. Without this exact flag, Titan refuses to touch either existing namespace |
| `--update-chunks` | Permit appending missing terrain definitions to an existing shared `u7chunks`. Existing definitions are content-matched and reused; JSON layout references are remapped as needed |
| `--dry-run` | Parse, validate, merge, encode, and report the plan without creating or replacing files or directories |

JSON-backed creation writes native `u7map`, populated `u7ifixSS` archives,
and shared `u7chunks`, plus `mapNN/titan-map-create.json` containing creation
statistics and the source JSON SHA-256, and under `generation` what the map's
generator says about it, if it was made by one. Staged files are read back and checked
before installation. Existing `mapNN` content is replaced as one directory,
so stale IFIX archives cannot survive an explicitly authorized overwrite.

The destination may be a scratch folder, a mod's PATCH folder, or any other
directory. This makes it safe to build and inspect a map away from a live mod,
then rerun the same command against the final PATCH path or move the generated
files manually.

**Examples**

```bash
# Create an Exult-style empty map namespace in a scratch root
titan u7 map-create --output-dir "D:/work/maps" --map-num 1

# Preview a JSON-backed build without writing anything
titan u7 map-create --output-dir "D:/work/maps" --map-num 4 \
  --from-json u7_map.json --dry-run

# Build the native map in the scratch root
titan u7 map-create --output-dir "D:/work/maps" --map-num 4 \
  --from-json u7_map.json

# Existing shared terrain may require explicit append permission
titan u7 map-create --output-dir "mods/MyMod/patch" --map-num 4 \
  --from-json u7_map.json --update-chunks

# Replacing an existing map namespace is always explicit
titan u7 map-create --output-dir "mods/MyMod/patch" --map-num 4 \
  --from-json u7_map.json --update-chunks --overwrite-map
```

---

#### `u7 map-export-json`

Export a complete native U7 map into Titan's portable `titan.u7.map` JSON
format. The document contains every terrain definition, the complete 192x192
chunk layout, optional IFIX objects and shape/frame metadata, source hashes,
geometry, and usage statistics.

```
titan u7 map-export-json [static] [--game bg|si] [--map-num N]
                         [-o FILE] [--include-fixed | --no-fixed]
                         [--shape-metadata | --no-shape-metadata]
                         [--wrap-x | --no-wrap-x]
                         [--wrap-y | --no-wrap-y]
                         [--pretty | --compact]
```

| Argument | Description |
|----------|-------------|
| `static` | Source STATIC/map root containing shared `U7CHUNKS`, graphics metadata, and root map data or a selected `mapNN`; defaults to configured BG/SI STATIC |
| `--game bg\|si` | Select source format and configured path; default `bg` |
| `--map-num N` | Export map `0` from the source root or secondary map `N` from `mapNN`; default `0` |
| `-o FILE`, `--output FILE` | Output JSON path; default `<data folder>/u7/exports/map-export-json/u7_<game>_map<NN>.json` (`NN` the map number in hex) |
| `--include-fixed`, `--no-fixed` | Include or omit IFIX objects such as mountain faces; included by default |
| `--shape-metadata`, `--no-shape-metadata` | Include or omit dimensions, origins, names, and frame counts for referenced shapes; included by default |
| `--wrap-x`, `--wrap-y` | Declare horizontal or vertical wrapping in JSON metadata; both default off and do not alter source map data |
| `--pretty`, `--compact` | Write indented or compact JSON; compact is the default |

```bash
# Export the configured Serpent Isle main map
titan u7 map-export-json --game si -o serpent_isle_map.json --pretty

# Export secondary map04 from an explicit map/asset root
titan u7 map-export-json "mods/MyMod/patch" --map-num 4 \
  --no-shape-metadata -o map04.json
```

---

#### `u7 map-render-json`

Render directly from a `titan.u7.map` JSON document without consulting
`U7MAP`, `U7CHUNKS`, or `U7IFIX*`. Rendering still requires `SHAPES.VGA`,
palette, and type metadata from an explicit or configured STATIC directory.

```
titan u7 map-render-json JSON [--static DIR] [-p PALETTE]
                         [-o PNG] [--tiles-dir DIR]
                         [--superchunk N] [--overview-scale N]
                         [--view classic|flat|steep]
                         [--grid | --no-grid] [--grid-size N]
                         [--allow-asset-mismatch]
```

| Argument | Description |
|----------|-------------|
| `JSON` | Universal `titan.u7.map` JSON document to render |
| `--static DIR` | Graphics/type-data STATIC directory; defaults to configured game recorded by the JSON document |
| `-p FILE`, `--palette FILE` | Palette archive; defaults to configured palette and then `PALETTES.FLX` below `--static` |
| `-o PNG`, `--output PNG` | Single-superchunk PNG with `--superchunk`, otherwise the stitched full-world overview PNG |
| `--tiles-dir DIR` | Write all 144 full-resolution superchunk PNGs plus `render_manifest.json` |
| `--superchunk N`, `--sc N` | Render only superchunk 0 through 143; decimal and `0x` hexadecimal accepted |
| `--overview-scale N` | Full-render downscale divisor; default `8` produces a 3072x3072 overview |
| `--view classic\|flat\|steep` | Projection; default `classic` |
| `--grid`, `--no-grid` | Enable or disable chunk/superchunk grids; disabled by default |
| `--grid-size N` | Grid line width; default `1` |
| `--allow-asset-mismatch` | Permit rendering when required graphics/type-data hashes differ from JSON provenance |

Without `--superchunk`, at least one of `--output` or `--tiles-dir` is
required. Supplying both writes the overview and the 144 full-resolution tiles
in one pass.

```bash
# Render one full-resolution superchunk with grids
titan u7 map-render-json serpent_isle_map.json --sc 0x55 \
  --grid -o superchunk_085.png

# Render a 3072x3072 overview and retain every full-resolution superchunk
titan u7 map-render-json serpent_isle_map.json --static "SERPENT/STATIC" \
  -o serpent_isle_overview.png --tiles-dir serpent_isle_superchunks/
```

---

### U3 NES map commands

#### `u3 map-create`

Build deterministic, SI-sized native U7 map data from Titan's embedded 64x64
maps of the NES version's two lands, Sosaria and Ambrosia. The original 2,048
packed bytes of each and all U3-specific generation rules live under `titan.u3`.
Towns, castles, caves, shrines and doors aren't built: the ground around them goes
on there, and `mapNN/titan-map-create.json` lists where they were. Serpent Isle supplies
terrain definitions, biome samples, and rare-feature analysis; it does not
supply U3 map layout. Sosaria is a green land with forests of several kinds;
Ambrosia lies under snow, made of the snow, firs, icy coasts and icy mountains of
Serpent Isle's frozen north. The tops of its mountains, which Serpent Isle leaves
flat, are filled with peaks of the same rock. titan reads the terrain from the
configured install, so `titan u3 map-create --render` is all it takes: about half
a minute for the map and a picture of it.

```
titan u3 map-create [SI_SOURCE_JSON] [--output-dir DIR]
                    [--land sosaria|ambrosia] [--map-num N] [--seed N]
                    [--json-output FILE] [--json-only]
                    [--pretty | --compact]
                    [--gamedat-root DIR]
                    [--update-chunks] [--overwrite-map] [--dry-run]
                    [--render | --no-render] [--resolution full|75|50|25]
                    [--static DIR] [-p PALETTE] [--render-output PNG]
```

| Argument | Description |
|----------|-------------|
| `SI_SOURCE_JSON` | Optional: a universal export of the SI map (`titan u7 map-export-json --game si`) to take the terrain from instead of the game's own files |
| `--output-dir DIR` | Root receiving shared `u7chunks` and `mapNN`; default: a folder under titan's exports, where a new map replaces the last of the same number without `--overwrite-map` and `--update-chunks` |
| `--land` | Which land to make: `sosaria` (default) or `ambrosia` |
| `--map-num N` | Native secondary-map number from 1 through 255; default `4` (`map04`) for Sosaria and `5` for Ambrosia, so both fit in one folder |
| `--seed N` | Deterministic biome and terrain seed (in Ambrosia it only varies the details: every forest is of firs); default `42` |
| `--json-output FILE` | Optionally preserve intermediate universal U7 JSON |
| `--json-only` | Write `--json-output` without native map creation; requires `--json-output` and cannot be combined with `--dry-run` |
| `--pretty`, `--compact` | Write optional JSON indented or compact; compact is the default |
| `--gamedat-root DIR` | Optionally create matching empty GAMEDAT `mapNN` namespace |
| `--update-chunks` | Permit appending missing definitions to existing shared `u7chunks` |
| `--overwrite-map` | Permit replacement of existing `mapNN`; never implied for a folder of your own |
| `--dry-run` | Validate and report native output without writing |
| `--render`, `--no-render` | Force or suppress post-create classic rendering |
| `--resolution` | Size of the picture in percent of full size (24704x24704 pixels); default `25` |
| `--static DIR` | Serpent Isle's STATIC folder, for the terrain and the picture; default: the configured install |
| `-p FILE` | `PALETTES.FLX` for the picture; default: Serpent Isle's |
| `--render-output PNG` | Classic render path; defaults beside generated `mapNN` |

```bash
# The maps and a picture of each, in titan's exports folder
titan u3 map-create --render
titan u3 map-create --land ambrosia --render

# U3 Sosaria in the selected secondary-map slot of your own folder
titan u3 map-create --output-dir "D:/work/maps" --map-num 4 --seed 42
```

Native materialization uses the same guarded writer as `u7 map-create`.
Interactive terminals ask whether to render after successful creation.
Non-interactive use never prompts; pass `--render` explicitly. The generated
metadata records a checksum of the embedded packed U3 map bytes. `--render`
requires actual native creation and therefore cannot be combined with
`--json-only` or `--dry-run`.

---

### U7 map commands (continued)

#### `u7 map-sample`

Render a colour-sampled U7 world minimap. Samples the centre pixel of
each tile (or group of tiles at the given scale) and paints IFIX objects
on top sorted by Z order. RLE terrain shapes (mountains, etc.) are
promoted to overlay objects with a nearby-flat fill for correct ground
coverage. Much faster than full rendering.

```
titan u7 map-sample [static] [--game bg|si] [-p PAL] [-o FILE] [--scale N]
                    [--grid] [--sc N ...] [--exclude FLAG ...]
```

| Argument | Description |
|----------|-------------|
| `static` | Optional path to `STATIC/` directory (default from `[u7bg.paths]` / `[u7si.paths]`) |
| `--game bg|si` | Select config section for default STATIC/palette lookup |
| `-p FILE`, `--palette FILE` | Path to `PALETTES.FLX` (default: `STATIC/PALETTES.FLX`) |
| `-o FILE`, `--output FILE` | Output PNG path (default: auto-named) |
| `--scale N` | Tiles per output pixel: `1` = full 3072×3072, `4` = 768×768, `8` = 384×384 (default: 4) |
| `--grid / --no-grid` | Overlay grid lines (default: off). Blue chunk grid (only when scale ≤ 2, i.e. chunk spacing ≥ 8 px) with chunk coordinate labels; red superchunk grid with SC number labels. Matches `u7 map-render --grid` colours |
| `--grid-size N` | Grid line width in pixels (default: 1) |
| `--sc N` | Only sample these superchunks (repeatable). Superchunks are 0–143 (12×12 grid, each containing 16×16 chunks) |
| `--exclude FLAG` | Exclude shapes by TFA flag (repeatable) |

> **Grid detail vs scale:** At the default `--scale 4` the minimap is
> 768×768 px. Each superchunk maps to 64×64 px — large enough for SC
> labels. Chunk grid lines (each chunk = 4 px at scale 4) are too dense
> to be useful, so they appear only at `--scale 1` or `--scale 2`.

**Examples**
```bash
# Use config defaults (BG)
titan u7 map-sample --game bg -o minimap_bg.png

# Default 768×768 minimap of the whole world
titan u7 map-sample STATIC/ -o minimap.png

# 384×384 thumbnail with superchunk grid overlay
titan u7 map-sample STATIC/ --scale 8 --grid -o minimap_grid.png

# Full resolution (3072×3072) with chunk + superchunk grid
titan u7 map-sample STATIC/ --scale 1 --grid -o minimap_full.png

# Medium resolution with chunk grid visible
titan u7 map-sample STATIC/ --scale 2 --grid -o minimap_s2.png

# Override config with explicit STATIC path
titan u7 map-sample /games/u7si/STATIC --game si --scale 8 -o minimap_si.png
```

---

#### `u7 places-export`

Write one JSON file describing every named place in Black Gate: towns,
buildings, dungeons and caves, and outdoor areas. Buildings and dungeons are
found in your own game files (roofs, floors, doors, signs and plaques, and
which NPCs start or are scheduled there when a new game begins). Their names
and the town outlines come from place data bundled with Titan: the printed
town maps from the game box, plus a review of every building and dungeon.
Serpent Isle is not available yet.

```
titan u7 places-export [static] -o FILE [--game bg] [--pretty | --compact]
```

| Argument | Description |
|----------|-------------|
| `static` | Optional path to `STATIC/` (default from `[u7bg.paths]`) |
| `-o FILE`, `--output FILE` | JSON file to write (required) |
| `--game bg` | Game to export; `si` is refused until its place data is reviewed |
| `--pretty / --compact` | Indented or compact JSON (default: compact) |

The document (`"format": "titan-u7-places"`, version 1) holds:

| Key | Contents |
|-----|----------|
| `towns` | Each town's `name` and outline `rects` |
| `buildings` | `name`, `name_source` (`official` printed map, `review`, `sign` or `plaque`), `town`, legend `places`, `bbox`, `rects`, `center`, `doors`, `signs`, `npcs_at_start`, roof and room details. `detected: false` marks roofless ruins whose outline was drawn by hand |
| `dungeons` | `name`, `town`, `bbox`, `rects`, `entrances`, floor types, `signs`, `npcs_at_start` |
| `areas` | Outdoor places such as docks, orchards and cemeteries: `anchor` and `rects` |

Coordinates are inclusive world tiles (0–3071); `rects` and `bbox` are
`[x0, y0, x1, y1]`. NPC data is the start of a new game only: positions and
schedules change as the game is played.

**Examples**
```bash
# Configured Black Gate install
titan u7 places-export -o britannia_places.json

# Explicit STATIC folder, readable output
titan u7 places-export /games/ultima7/STATIC -o places.json --pretty
```

---

### U7 type flag commands

---

#### `u7 typeflag-dump`

Dump U7 shape flag data from `TFA.DAT`, `SHPDIMS.DAT`, `WGTVOL.DAT`,
and `OCCLUDE.DAT`.  Includes all per-shape flags, 3D dimensions, shape
class, pixel dimensions, weight, volume, occlusion, and animation type
(decoded from the TFA animation nibbles at offset 3072).

Three output formats:
- **summary** (default) — per-shape table with dimensions, weight, volume, and flag names
- **detail** — comprehensive reference with raw TFA hex, shape class names, animation types, statistics
- **csv** — machine-readable CSV with every decoded field as a column

> **BG vs SI:** Black Gate and Serpent Isle use the same TFA.DAT structure
> (3 bytes × 1024 shapes + 512 animation nibbles), but not the same binary.
> Static BG and SI TFA values differ.
> Run `typeflag-dump` on each game's `STATIC/` to compare.
>
> **Format note:** TITAN follows Exult's interpretation of the static metadata
> set: `TFA.DAT`, `SHPDIMS.DAT`, `WGTVOL.DAT`, `OCCLUDE.DAT`, and the
> 512-byte TFA animation tail at offset `3 * 1024`. Exult-only text metadata
> such as `shape_info.txt` flags is separate; for example `on_fire` is stored
> in Exult's `Shape_info::shape_flags`, not in `TFA.DAT`.
>
> **Archive-dependent dimensions:** TFA stores one base X/Y/Z footprint per
> shape; it does not record whether frame bit 5 is reflection or a real frame
> bit. Titan can resolve that distinction only when the effective
> `SHAPES.VGA` frame count is available. Raw `typeflag-dump` dimensions remain
> the stored base values; map rendering applies frame-specific orientation.

```
titan u7 typeflag-dump [static] [--game bg|si] [-o FILE] [-f FORMAT]
```

| Argument | Description |
|----------|-------------|
| `static` | Optional path to `STATIC/` directory containing `TFA.DAT` (default from `[u7bg.paths]` / `[u7si.paths]`) |
| `--game bg|si` | Select config section for default STATIC lookup |
| `-o FILE`, `--output FILE` | Write dump to this file |
| `-f FORMAT`, `--format FORMAT` | Output format: `summary` (default), `detail`, `csv` |

**Examples**
```bash
# Use config defaults for BG
titan u7 typeflag-dump --game bg

# Print statistics summary to terminal
titan u7 typeflag-dump STATIC/

# Save detailed per-shape reference to file
titan u7 typeflag-dump STATIC/ -f detail -o tfa_reference.txt

# Export as CSV for spreadsheet analysis
titan u7 typeflag-dump STATIC/ -f csv -o tfa_data.csv

# Compare Black Gate vs Serpent Isle
titan u7 typeflag-dump "<Black Gate install>/ULTIMA7/STATIC" -f csv -o tfa_bg.csv
titan u7 typeflag-dump "<Serpent Isle install>/SERPENT/STATIC" -f csv -o tfa_si.csv

# Use config defaults for SI
titan u7 typeflag-dump --game si -f csv -o tfa_si.csv
```

---

### U7 save commands

---

#### `u7 save-list`

List all entries inside an Exult U7 savegame with their sizes.
Supports both ZIP (modern) and FLEX (legacy) container formats.

```
titan u7 save-list <file>
```

| Argument | Description |
|----------|-------------|
| `file` | Path to an Exult `.sav` file (e.g. `exult00bg.sav`) |

**Example**
```bash
titan u7 save-list exult00bg.sav
```

---

#### `u7 save-extract`

Extract all (or a single named) entry from an Exult U7 savegame.

```
titan u7 save-extract <file> [-o DIR] [-e NAME]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to Exult `.sav` file |
| `-o DIR`, `--output-dir DIR` | Output directory (default: `./<savename>/`) |
| `-e NAME`, `--entry NAME` | Extract only this named entry, e.g. `flaginit` |

Common entries inside a U7 save: `npc.dat`, `monsnpcs.dat`, `usecode.dat`,
`usecode.var`, `flaginit`, `gamewin.dat`, `schedule.dat`, `identity`,
`scrnshot.shp`, `saveinfo.dat`, `notebook.xml`, `u7ireg00`–`u7ireg8f`.
Serpent Isle saves also include `keyring.dat`.

**Examples**
```bash
titan u7 save-extract exult00bg.sav -o save_bg/
titan u7 save-extract exult00bg.sav -e flaginit -o flags/
```

---

#### `u7 save-repack`

Replace selected member occurrences in a U7 named Flex or ZIP save/INITGAME
archive. Unedited payloads, duplicates, named empty members, sparse Flex slots,
raw names and container metadata are preserved. ZIP level-2 groups and
embedded map Flex archives are supported without flattening their storage.

```powershell
# Obtain occurrence paths and source/member SHA-256 guards.
titan u7 save-list original.sav --strict --format json > members.json
# Validate the entire replacement plan and resulting archive without writing.
titan u7 save-repack original.sav --plan repack.json --dry-run
# Write a new archive; existing output paths are rejected.
titan u7 save-repack original.sav --plan repack.json -o edited.sav
```

`repack.json` has this shape; replace the example path/hash values with those
from the member listing:

```json
{
  "source_sha256": "<64-digit source SHA-256>",
  "replacements": [
    {
      "member_path": [7],
      "expected_sha256": "<64-digit original member SHA-256>",
      "file": "edited/u7ireg55"
    }
  ]
}
```

Replacement file paths are relative to the plan file, unless absolute.
`member_path` uses zero-based **occurrence indices**, not names or sparse Flex
slot numbers. Duplicate names remain distinct. ZIP level-2 members use the
flattened indices from `save-list --format json`. For a member inside an embedded
Flex map, use a path such as `[7, 2]`: outer occurrence 7, then inner
occurrence 2. List an extracted inner archive separately to obtain its indices
and original payload hashes. Ancestor/descendant or duplicate path edits in one
plan are rejected.

Both source and member hashes are required by the CLI. All replacements and
the resulting container are validated before output creation. A report on
stdout records source/output hashes and each leaf member's before/after hash
and size. An empty replacement list, or byte-identical replacement content,
produces a byte-identical archive. Original archives are never overwritten.

Changed ZIP members retain their compression method (stored/deflated); other
compressed records are copied verbatim. Editing ZIP64, multidisk, aliased or
unsupported signed/container layouts is rejected rather than converted.
This command replaces existing payloads; it does not add/delete/rename
members, guess repairs for damaged archives, or certify that replacement game
state is semantically valid. Use `ireg-tree-edit` for guarded Exult world
deletion/reparenting with direct save embedding, or `ireg-rewrite` for field edits,
then embed its output through this plan.

---

#### `u7 gflag-dump`

Dump global flags from an Exult savegame or a loose `flaginit` file.
Flags are stored as one byte per flag index (0 = unset, nonzero = set).
The file is truncated at the last nonzero flag by Exult's
`compact_global_flags()` before save.

Three output formats:
- **summary** (default) — total/set counts
- **detail** — lists every nonzero flag with decimal & hex addresses and values
- **csv** — machine-readable CSV (`index,index_hex,value,value_hex`)

```
titan u7 gflag-dump <file> [-o FILE] [-f FORMAT]
```

| Argument | Description |
|----------|-------------|
| `file` | Exult `.sav` file **or** loose `flaginit` file |
| `-o FILE`, `--output FILE` | Write dump to this file |
| `-f FORMAT`, `--format FORMAT` | Output format: `summary` (default), `detail`, `csv` |

> Accepts either a `.sav` archive (flaginit is extracted automatically) or
> a loose `flaginit` file (e.g. extracted with `save-extract` or found in
> the `gamedat/` directory).

**Examples**
```bash
# Quick summary from a save
titan u7 gflag-dump exult00bg.sav

# Detailed flag listing
titan u7 gflag-dump exult00bg.sav -f detail

# Export as CSV
titan u7 gflag-dump exult00bg.sav -f csv -o bg_gflags.csv

# From a loose flaginit file
titan u7 gflag-dump gamedat/flaginit -f detail -o gflags.txt
```

---

#### `u7 flags-set`

Set or clear story flags in a **new copy** of a save. Works on Exult's saves (`exultNNbg.sav`,
`exultNNsi.sav`, packed or not) and on the original games' (`GAMEnn.U7`). The save it starts from is
never changed, an existing file is never replaced, and the new save differs from the old one only in
the flags and its title: titan reads it back to make sure before writing it.

```
titan u7 flags-set <SAVE> [--on LIST] [--off LIST] [--title TEXT]
                   [--game bg|si] [--mod MOD] [-o FILE] [--dry-run]
```

| Argument | Description |
|----------|-------------|
| `SAVE` | A save's path; or its file name or title, as `saveset-list` shows it |
| `--on LIST` | Flags to set, by number, e.g. `3,7-9`. `flagset-list global` shows what each is for |
| `--off LIST` | Flags to clear |
| `--title TEXT` | What the game's menu calls the new save (default: the same as the old one) |
| `--game bg\|si`, `--mod MOD` | Where to look for a save given by name (default `bg`), and whose names to show for the flags. For a path, titan finds both out itself |
| `-o FILE`, `--output FILE` | The new save (default: the next free slot beside the old one) |
| `--dry-run` | Only show what would change |

The original games have ten slots, `GAME00.U7` to `GAME09.U7`; if all are taken, give `-o`. Load the
new save from the game's own list of saves: going on with the last game (Journey Onward) doesn't use it.
Many flags only record that something has happened. Setting one doesn't give you the items, or move the
people, that go with it. Changed saves of both games have been loaded in Exult 1.13; one has yet to be
tried in the original games.

**Examples**
```bash
# What would change
titan u7 flags-set exult00bg.sav --on 6,7 --dry-run

# A new Exult save with a title of its own
titan u7 flags-set exult00bg.sav --on 6,7 --off 5 --title "In the Fellowship"

# The original Serpent Isle: writes GAME01.U7 if that is free
titan u7 flags-set "C:/ULTIMA7/SERPENT/GAME00.U7" --on 3
```

---

#### `u7 mods`

List the mods and Exult custom games titan finds for a game: the names
`--mod` takes, whether each has been played, and where its files are.

```
titan u7 mods [--game bg|si] [--format text|json]
```

| Argument | Description |
|----------|-------------|
| `--game bg|si` | Black Gate (`bg`, default) or Serpent Isle (`si`) |
| `--format text|json` | `text` (default): one line per mod; `json`: every path, plus problems with configured paths |

Mods come from their descriptions (`<mods>/<name>.cfg`), bare mod folders
with a `patch/` folder, `[u7bg.mods."<name>".paths]` / `[u7si.mods."<name>".paths]`,
and the custom game entries in `exult.cfg`. The mods folders are Exult's
(`exult.cfg`) and the install's `mods/`. A configured path wins over what is
found on disk; one that doesn't exist is listed as a problem.

```
BG mods and Exult games (pass the key to --mod):
  Keyring            mod         played      BLACK GATE KEYRING
  greatsoutnernland  Exult game  played      GREAT SOUTHN LAND O STRAYA
  islefaq            mod         not played  SourceForge Island
```

`--mod` also completes these names in shells set up with
`titan --install-completion`.

---

#### `u7 gamedat-info`

Inspect a loose Exult `GAMEDAT/` directory or Exult archive in one pass and
produce a consolidated report of the files TITAN currently understands.

This is the best starting command when you have extracted or copied a live
`GAMEDAT/` folder, or when a mod stores its initial data in
`patch/initgame.dat`, and want to see what can be read before running focused
exports.

```
titan u7 gamedat-info [GAMEDAT_DIR|ARCHIVE] [--game bg|si] [--mod NAME] [--static DIR] [-o FILE] [-f FORMAT]
```

| Argument | Description |
|----------|-------------|
| `GAMEDAT_DIR|ARCHIVE` | Directory containing loose Exult runtime files, or an Exult ZIP/FLEX archive containing GAMEDAT entries. Optional when config or user-profile discovery can resolve a source |
| `--game bg|si` | Select config section for default GAMEDAT/STATIC lookup (`bg` default) |
| `--mod NAME` | Read this mod's or Exult custom game's GAMEDAT, else its `initgame.dat` (names from `titan u7 mods`; case-insensitive). Stops with an error when the name is unknown or the mod has neither |
| `--static DIR` | Override STATIC directory for TFA container detection |
| `-o FILE`, `--output FILE` | Write report to this file |
| `-f FORMAT`, `--format FORMAT` | Output format: `summary` (default), `detail`, `csv` |

Currently reports:
- `identity`, `exult.ver`, `newgame.ver`
- `npc.dat` summary, including NPC sex decoded from Exult runtime
  `type_flags` bit 9
- `monsnpcs.dat` monster actor summary
- `schedule.dat` schedule counts
- `flaginit` global flag counts
- `saveinfo.dat` save timestamp and party size
- `gamewin.dat` camera/time state
- `usecode.dat` party/timer/saved-position summary
- `usecode.var` static variable summary
- `keyring.dat` key count
- `frames.flg` frame-flag counts
- `scrnshot.shp` screenshot shape dimensions
- `u7ireg00`–`u7ireg8f` partial simple-object counts

`titan setup` records mod save folders as `[u7*.mods."NAME".paths].saves`
when it can find `.sav` files. Because some mods save directly in the mod
profile root while others use a `saves/` child folder, setup scans the mod
profile recursively and chooses the folder containing the most `.sav` files.
Those `.sav` files are full Exult save archives for commands such as
`u7 save-info`, `u7 save-npcs`, `u7 save-schedules`, and `u7 save-extract`;
pass those commands a specific `.sav` file from the recorded folder.

`u7iregNN` files are mutable map-region object files. Static terrain and
fixed map layout come from install-side files such as `U7MAP`, `U7CHUNKS`,
`U7IFIX*`, and `SHAPES.VGA`; `u7iregNN` adds the current dynamic state for
objects that can be moved, created, removed, placed in containers, or otherwise
changed during play. `u7 gamedat-info` currently counts/parses simple loose
IREG entries as a partial model and reports archive IREG presence.

> `u7 gamedat-info` is a consolidated reader/report command, not yet a full
> byte-perfect extraction of every GAMEDAT format. IREG parsing is currently
> partial: simple object entries are counted, while extended records,
> containers, eggs, attributes, strings, and scheduled usecode still need a
> fuller data model.

**Examples**
```bash
# Quick loose GAMEDAT summary
titan u7 gamedat-info --game si
titan u7 gamedat-info gamedat/ --static STATIC/

# Mod runtime/archive summaries
titan u7 gamedat-info --game bg --mod Keyring
titan u7 gamedat-info --game si --mod sifixes
titan u7 gamedat-info --game si --mod <mod-name>
titan u7 gamedat-info mods/<mod-name>/patch/initgame.dat --static STATIC/

# Detailed file coverage report
titan u7 gamedat-info --game si -f detail -o gamedat_info.txt

# CSV inventory for analysis
titan u7 gamedat-info gamedat/ --static STATIC/ -f csv -o gamedat_info.csv
```

---

#### `u7 save-info`

Show consolidated save metadata: game identity, real-world save timestamp,
in-game clock, party roster with stats, game state (camera position, music,
combat flags), and schedule summary.

```
titan u7 save-info <file> [-o FILE]
```

| Argument | Description |
|----------|-------------|
| `file` | Exult `.sav` file |
| `-o FILE`, `--output FILE` | Write output to this file |

> Reads `identity`, `saveinfo.dat`, `gamewin.dat`, and `schedule.dat` from
> the save archive.  Any missing entry is skipped gracefully.

**Examples**
```bash
titan u7 save-info exult00bg.sav
titan u7 save-info exult01si.sav -o save_report.txt
```

---

#### `u7 npc-dump`

Dump NPC data from a loose Exult `npc.dat` file or a `GAMEDAT/` directory.
This is the non-save equivalent of `u7 save-npcs`.

```
titan u7 npc-dump <npc.dat|GAMEDAT_DIR> [--game bg|si] [--static DIR] [-o FILE] [-f FORMAT]
```

If a directory is supplied, TITAN reads `<dir>/npc.dat`. For reliable
inventory skipping, it uses `--static`, `titan.toml`, or a sibling `STATIC/`
directory to load `TFA.DAT`.

> **Format note:** This command is aimed at Exult-style loose `GAMEDAT/` plus
> `STATIC/` layouts. Exult runtime `npc.dat` stores NPC sex in `type_flags`
> bit 9, matching `get_npc_prop(SEX_FLAG)`. Original new-game data embedded in
> `INITGAME.DAT` uses Exult's first-load normalization path and is decoded by
> passing `INITGAME.DAT` to this command.

**Examples**
```bash
titan u7 npc-dump gamedat/ -f detail
titan u7 npc-dump gamedat/npc.dat --static STATIC/ -f csv -o npcs.csv
```

---

#### `u7 save-npcs`

Dump NPC data from `npc.dat` inside an Exult savegame.  Parses each NPC's
fixed-header fields: name, shape, position, health, strength, dexterity,
intelligence, combat, magic, mana, experience, food, schedule type,
alignment, attack mode, and status flags.

IREG inventory sections are skipped. For reliable container nesting
detection, TITAN loads `TFA.DAT` from `--static` (or from `titan.toml`
`[u7bg.paths]` / `[u7si.paths]` when `--static` is omitted) so it can
identify container shapes (class 6). If neither is available, it falls
back to a heuristic that treats 12-byte IREG entries with type ≠ 0 as
containers.

Three output formats:
- **summary** (default) — counts: total, named, in-party, alive
- **detail** — one line per NPC with key stats and flags
- **csv** — full machine-readable CSV

```
titan u7 save-npcs <file> [--game bg|si] [--static DIR] [-o FILE] [-f FORMAT]
```

| Argument | Description |
|----------|-------------|
| `file` | Exult `.sav` file |
| `--game bg|si` | Select config section for default STATIC lookup (`bg` default) |
| `--static DIR` | Override STATIC directory (for TFA container detection) |
| `-o FILE`, `--output FILE` | Write dump to this file |
| `-f FORMAT`, `--format FORMAT` | Output format: `summary` (default), `detail`, `csv` |

**Examples**
```bash
# Use config default STATIC from [u7bg.paths]
titan u7 save-npcs exult00bg.sav --game bg

titan u7 save-npcs exult00bg.sav
titan u7 save-npcs exult00bg.sav --static "<Black Gate install>/ULTIMA7/STATIC" -f detail
titan u7 save-npcs exult00bg.sav -f csv -o bg_npcs.csv

# Use SI config default STATIC
titan u7 save-npcs exult01si.sav --game si -f detail
```

---

#### `u7 schedule-dump`

Dump NPC daily schedules from a loose Exult `schedule.dat` file or a directory.
If a sibling `npc.dat` is present, NPC names are resolved automatically.

> **Format note:** This command is aimed at Exult-style loose `GAMEDAT/`
> schedule files. Original 4-byte schedule entries are decoded through the
> same Exult-compatible flow used by the NPC schedule export tooling.

```
titan u7 schedule-dump <schedule.dat|DIR> [--npc-file NPC_DAT] [--game bg|si] [--static DIR] [-o FILE] [-f FORMAT]
```

**Examples**
```bash
titan u7 schedule-dump gamedat/ -f detail
titan u7 schedule-dump STATIC/schedule.dat --npc-file gamedat/npc.dat -f csv -o schedules.csv
```

---

#### `u7 save-schedules`

Dump NPC daily schedules from `schedule.dat` inside an Exult savegame.
Auto-detects the schedule format: original U7 4-byte entries, Exult 8-byte
entries, or Exult 8-byte with script names.

NPC names are automatically resolved from `npc.dat` in the same save archive
when possible.

Each schedule entry specifies a 3-hour time period (0 = midnight–2am …
7 = 9pm–11pm), an activity type (e.g. `sleep`, `eat`, `tend_shop`,
`patrol`), and a target tile position.

Three output formats:
- **summary** (default) — NPC count and total entry count
- **detail** — per-NPC schedule listing with activity names and positions
- **csv** — machine-readable CSV

```
titan u7 save-schedules <file> [--game bg|si] [--static DIR] [-o FILE] [-f FORMAT]
```

| Argument | Description |
|----------|-------------|
| `file` | Exult `.sav` file |
| `--game bg|si` | Select config section for default STATIC lookup (`bg` default) |
| `--static DIR` | Override STATIC directory for reliable `npc.dat` inventory parsing |
| `-o FILE`, `--output FILE` | Write dump to this file |
| `-f FORMAT`, `--format FORMAT` | Output format: `summary` (default), `detail`, `csv` |

**Examples**
```bash
titan u7 save-schedules exult00bg.sav
titan u7 save-schedules exult00bg.sav -f detail -o schedules.txt
titan u7 save-schedules exult00bg.sav -f csv -o schedules.csv
```

---

### Configuration commands (shared)

---

#### `setup`

Interactive first-time setup wizard. Detects your Ultima 8 (and optionally
Ultima 7) installation, detects third-party engine saves, and writes
`titan.toml` in the current directory, or the file selected by the global
`--config` option. Missing parent directories are created.

Desktop terminals use path completion and Questionary confirmations, matching
the U7 interactive workflows. Ctrl+C cancels the current prompt; redirected
input retains the line prompts.

```
titan setup
titan --config path/to/config.toml setup
```

No arguments. Prompts, each auto-detected from common GOG, Steam, EA, Heroic
and manual locations where possible, and all optional:
1. **Ultima 8 base path** and **language folder** (`ENGLISH`, `FRENCH`, `GERMAN`, or flat).
2. **Ultima 7 Black Gate base** and **Serpent Isle base**.
3. **Ultima IX base**, **Ultima VI base**, **Savage Empire base** (the `SAVAGE` folder or
   its parent), **Ultima Underworld base** and
   **Ultima Underworld II base**. A GOG "Ultima Underworld 1+2" folder is
   searched for both games; `W64.TR` marks UW1 data and `T64.TR` UW2.
4. **Martian Dreams base** (the `MARTIAN` folder or its parent).
5. **Ultima Online Classic Client base**.
6. **Third-party engine save folder** (Pentagram), if found, for U8.
7. **Exult `exult_bg.flx` / `exult_si.flx`** paths.

The wizard writes one section per game found: `[u8.*]`, `[u7bg.*]`, `[u7si.*]`,
`[u9.*]`, `[u6.*]`, `[se.*]`, `[uw1.game]`, `[uw2.game]`, `[md.*]`, `[uo.game]` and
`[exult.paths]`.

Front ends can run the same detection without the prompts through
`titan._meta`: `find_installs(game_id)`, `inspect_install(game_id, path)`,
and `configure_install(install, path)` to save one game's install in a `titan.toml`
(`install_config(install)` returns the section alone).

Rerunning setup retains existing values, including custom paths, mod settings,
and sections for other games, and fills in missing entries. If a configured
folder no longer has the game (moved or deleted) and setup finds it elsewhere, it
offers that folder instead. Base corrections and explicitly selected manual
STATIC paths are shown for confirmation and applied when saving. Custom relative
paths retain their original locations when a U7 base changes, and absolute paths
inside a moved folder move with it. Legacy U8 configs
are retained without introducing a new `[u8]` section. To change existing values,
use `titan config --edit` (with the same global `--config` option when needed).
Before updating an existing config, setup saves its original contents, including
comments, to `<file>.bak`; subsequent backups use `.bak.1`, `.bak.2`, etc.
The updated TOML is reformatted.

U8 discovery supports language-folder layouts and flat layouts with `FIXED.DAT`
directly in the game base. U7 launcher-root scans also recognize Roman-numeral
folder names such as `Ultima VII - Complete`.

U7 discovery searches candidate folders to a maximum depth of two, visiting
at most 128 directories per candidate and skipping mods, patches, saves, and
symlinked child directories. It recognizes nested `ULTIMA7/STATIC` and
`SERPENT/STATIC` layouts, including both games in a complete collection, and
also consults Exult's configuration. A verified installation requires readable
`SHAPES.VGA`, `PALETTES.FLX`, and `TEXT.FLX` archives; setup checks record bounds
and decodes palette record 0. Incomplete or damaged installs are reported and
can still be entered manually. The actual folder containing `STATIC` becomes
`game.base`, and generated resource paths use the discovered filename casing.

U7 CLI commands and the font/shape workflows share path resolution: configured
resources, discovered files below the game base, then the game's Exult settings.
A missing configured resource cannot prevent a valid automatic fallback.
Explicit command-line or recipe palette selections remain authoritative.

After setup, U8 map commands require no path flags:
```bash
titan setup
titan u8 map-render -m 5
```

---

#### `config`

Show or edit the active `titan.toml` configuration.

```
titan config [--edit | --fix]
titan --config FILE config
```

| Flag | Description |
|------|-------------|
| `--edit` | Open `titan.toml` in the system editor (`$VISUAL`, `$EDITOR`, `notepad`, or `nano`) |
| `--fix` | Apply the automatic fixes for the problems `titan config` lists, backing up each file it edits |

Without either, prints:
- Config file path
- Multi-game sections when present: `[u8.*]`, `[u7bg.*]`, `[u7si.*]`
- Legacy `[game]`/`[paths]` only when using legacy config format
- File status and the full resolved path. U7 relative paths are checked against
  their game's `base`; absolute paths retain their own location. U7 shapes,
  palette, and text entries report damaged archives as `INVALID`.

The inspector reports the configured locations, so a broken setting remains
visible even when a workflow can find a fallback through Exult.

**Examples**
```bash
titan config                        # show resolved paths
titan config --edit                 # open in editor
titan --config /other/titan.toml config  # inspect a specific config
```

---

## Ultima 6 commands (`titan u6`)

All commands below are invoked as `titan u6 <command>`. Most accept
`-g`/`--game-dir` (a directory containing the standard, fixed U6
filenames -- `MASKTYPE.VGA`, `MAPTILES.VGA`, `OBJTILES.VGA`, `U6PAL`,
`ANIMDATA`, `MAP`, `CHUNKS`) instead of per-file paths, since a real U6
install has no path variability to account for. Omit `--game-dir` to
fall back to `[u6.game] base` in `titan.toml`; unlike U7/U8, `titan
setup` does not yet auto-detect U6 installs, so set that key manually
(see [Configuration (titan.toml)](#configuration-titantoml)).

### Archive and library commands

---

#### `u6 lzw-decompress`

Decompress a single U6 LZW-compressed file to raw bytes.

```
titan u6 lzw-decompress <file> [-o DIR]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to a U6 LZW-compressed file |
| `-o DIR`, `--output-dir DIR` | Output directory |

**Example**
```bash
titan u6 lzw-decompress CHUNKS -o out/
```

---

#### `u6 lib-list`

List a U6 library file's items (index, offset, length, used/empty).

```
titan u6 lib-list <file> [--entry-size N] [--size-header]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to a U6 library file (e.g. `CONVERSE.A`) |
| `--entry-size N` | `2` for lib_16, `4` for lib_32 (default: `4`) |
| `--size-header` | File has a leading 4-byte size header (MD/SE) |

**Example**
```bash
titan u6 lib-list CONVERSE.A
```

---

#### `u6 lib-extract`

Extract one item from a U6 library file.

```
titan u6 lib-extract <file> <item> [--entry-size N] [--size-header] [-o DIR]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to a U6 library file |
| `item` | Item index to extract |
| `--entry-size N` | `2` for lib_16, `4` for lib_32 (default: `4`) |
| `--size-header` | File has a leading 4-byte size header |
| `-o DIR`, `--output-dir DIR` | Output directory |

**Example**
```bash
titan u6 lib-extract CONVERSE.A 42 -o out/
```

---

#### `u6 lib-extract-all`

Extract every non-empty item from a U6 library file.

```
titan u6 lib-extract-all <file> [--entry-size N] [--size-header] [-o DIR]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to a U6 library file |
| `--entry-size N` | `2` for lib_16, `4` for lib_32 (default: `4`) |
| `--size-header` | File has a leading 4-byte size header |
| `-o DIR`, `--output-dir DIR` | Output directory (default: `<file>_items/`) |

**Example**
```bash
titan u6 lib-extract-all CONVERSE.A -o converse_items/
```

---

### Graphics commands

---

#### `u6 tileflag-dump`

Parse `TILEFLAG` and dump all entries as a readable table.

```
titan u6 tileflag-dump <file> [-o DIR]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to `TILEFLAG` |
| `-o DIR`, `--output-dir DIR` | Output directory |

**Example**
```bash
titan u6 tileflag-dump TILEFLAG -o out/
```

---

#### `u6 palette-export`

Export palettes as PNG colour swatches plus text dumps: the game's (`U6PAL`), the eight of the
introduction, of creating a character and of the menu (`PALETTES.INT`), or the ending's
(`ENDPAL.LBM`).

```
titan u6 palette-export <file> [--index N] [-o DIR]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to one of these files, or the game's folder for the palettes of all three |
| `--index N` | Which palette of the file, from 0 (default: all it has) |
| `-o DIR`, `--output-dir DIR` | Output directory |

**Examples**
```bash
titan u6 palette-export U6PAL -o palette/
titan u6 palette-export PALETTES.INT --index 5 -o gypsy/
titan u6 palette-export "C:/Ultima/Ultima6" -o palettes/
```

---

#### `u6 tile-export`

Export one U6 tile to PNG.

```
titan u6 tile-export <tile_num> [-g DIR] [-p FILE] [-o DIR]
```

| Argument | Description |
|----------|-------------|
| `tile_num` | Tile number, decimal or `0x`-hex (`0`-`0x7FF`) |
| `-g DIR`, `--game-dir DIR` | U6 game directory |
| `-p FILE`, `--palette FILE` | Path to `U6PAL` |
| `-o DIR`, `--output-dir DIR` | Output directory |

**Example**
```bash
titan u6 tile-export 0x100 -g "C:/Ultima6" -o tiles/
```

---

#### `u6 tile-export-all`

Batch-export a range of U6 tiles to PNG.

```
titan u6 tile-export-all [-g DIR] [-p FILE] [--start N] [--end N] [-o DIR]
```

| Argument | Description |
|----------|-------------|
| `-g DIR`, `--game-dir DIR` | U6 game directory |
| `-p FILE`, `--palette FILE` | Path to `U6PAL` |
| `--start N` | First tile number, inclusive (default: `0`) |
| `--end N` | Last tile number, inclusive (default: the last tile) |
| `-o DIR`, `--output-dir DIR` | Output directory (default: `<data folder>/u6/exports/tile-export-all`) |

**Example**
```bash
titan u6 tile-export-all -g "C:/Ultima6" -o tiles_png/
```

---

### Map commands

---

#### `u6 map-render`

Render the U6 surface world or a dungeon level to PNG, with animated
tiles and optional world-object overlay.

With `--objects`, a crop includes visible sprite cells even when the object's
anchor lies just beyond its right or bottom edge. Object layering and animation
ticks use the existing U6 rules. See the [crop audit](reference/u6/render/u6_map_crop_reference.md).
Objects with the invisibility flag are hidden by default; `--show-invisible`
includes them and requires `--objects`. The z-order audit accepts the same
visibility option. Crop x/y must be nonnegative, width/height must be positive,
and the entire region must fit the selected 1024×1024 surface or 256×256
underground map. Invalid regions report an error without writing the output.

```
titan u6 map-render [-g DIR] [-p FILE] [--region x,y,w,h] [--dungeon N]
                     [--full] [--tick N] [--objects] [--show-invisible] [-o FILE]
```

| Argument | Description |
|----------|-------------|
| `-g DIR`, `--game-dir DIR` | U6 game directory |
| `-p FILE`, `--palette FILE` | Path to `U6PAL` |
| `--region x,y,w,h` | Crop to a tile-coordinate rectangle |
| `--dungeon N` | Render dungeon level 0-4 instead of the surface |
| `--full` | Render the entire surface (very large image) |
| `--tick N` | Animation tick, for water/animated tiles (default: `0`) |
| `--objects` | Overlay world objects (furniture, items, etc.) from `LZOBJBLK`/`LZDNGBLK` |
| `--show-invisible` | Include invisible world objects; requires `--objects`; default is hidden |
| `--resolution full\|75\|50\|25` | Output size in percent of full resolution (default: `25` for the surface or a dungeon, `full` for a `--region` crop) |
| `-o FILE`, `--output FILE` | Output PNG path (default: `<data folder>/u6/exports/map-render/surface[_<P>pct].png` or `dungeon_N[_<P>pct].png`) |

**Examples**
```bash
# One surface superchunk, with object overlay.
titan u6 map-render -g "C:/Ultima6" --region 0,0,64,64 --objects -o chunk0.png

# A dungeon level.
titan u6 map-render -g "C:/Ultima6" --dungeon 0 --objects -o dungeon0.png

# The entire surface world.
titan u6 map-render -g "C:/Ultima6" --full -o u6_world.png
```

---

#### `u6 map-audit-zorder`

Inspect ordered object overlaps in `map-render --objects` at animation tick zero.
Uses the renderer's original U6 cell-stack rules, without object/tile/coordinate
exceptions. Ordinary cells prepend, foreground anchors insert before existing
foreground cells, and foreground overflow appends. Background cells replace the
selected ground tile. Earlier ordinary records therefore appear above later ones.

Rows show distinct named overlays with intersecting opaque pixels: `UNDER`,
`OVER`, `order` and `overlap_pixels` describe the actual draw order. The header is
`total ordered overlap candidates`. These are deterministic overlaps to inspect,
not unresolved ties or confirmed rendering errors. Backgrounds are not competing
overlays. See the [U6 layer policy](reference/u6/render/u6_object_layering_reference.md) for validation and scope.

```
titan u6 map-audit-zorder [-g DIR] [--min-winner-opacity F] [--min-loser-opacity F]
                           [--limit N] [--dungeons] [--show-invisible]
```

| Argument | Description |
|----------|-------------|
| `-g DIR`, `--game-dir DIR` | U6 game directory |
| `--min-winner-opacity F` | Minimum opacity of the top overlay (default: `0.60`) |
| `--min-loser-opacity F` | Minimum opacity of an underlying overlay (default: `0.10`) |
| `--limit N` | Max rows to print, `0` = unlimited (default: `200`) |
| `--dungeons` | Also scan all 5 dungeon levels |
| `--show-invisible` | Include invisible world objects in the audit, matching that render mode |

**Examples**
```bash
# Surface only, default thresholds.
titan u6 map-audit-zorder -g "C:/Ultima6"

# Include dungeons, print everything.
titan u6 map-audit-zorder -g "C:/Ultima6" --dungeons --limit 0
```

---

### World object and actor commands

---

#### `u6 object-list`

List world objects in a surface block or dungeon level.

```
titan u6 object-list [-g DIR] [--block N] [--dungeon N] [--limit N]
```

| Argument | Description |
|----------|-------------|
| `-g DIR`, `--game-dir DIR` | U6 game directory |
| `--block N` | Surface superchunk block number (0-63) |
| `--dungeon N` | Dungeon level (0-4) instead of a surface block |
| `--limit N` | Max rows to print (default: `200`) |

**Example**
```bash
titan u6 object-list -g "C:/Ultima6" --block 5
```

---

#### `u6 egg-list`

List every egg (object spawner) in a surface block or dungeon level,
with what it spawns.

```
titan u6 egg-list [-g DIR] [--block N] [--dungeon N] [--limit N]
```

| Argument | Description |
|----------|-------------|
| `-g DIR`, `--game-dir DIR` | U6 game directory |
| `--block N` | Surface superchunk block number (0-63) |
| `--dungeon N` | Dungeon level (0-4) instead of a surface block |
| `--limit N` | Max rows to print (default: `200`) |

**Example**
```bash
titan u6 egg-list -g "C:/Ultima6" --dungeon 2
```

---

#### `u6 actor-list`

List the NPC/actor identity table (position, appearance, stats).

```
titan u6 actor-list [-g DIR] [--all]
```

| Argument | Description |
|----------|-------------|
| `-g DIR`, `--game-dir DIR` | U6 game directory |
| `--all` | Show all 256 actor slots, including inactive/unused ones |

**Example**
```bash
titan u6 actor-list -g "C:/Ultima6"
```

---

### Story and save state commands

---

#### `u6 gamestate-dump`

Show party roster, player state, and game clock/weather from `objlist`.

```
titan u6 gamestate-dump [-g DIR]
```

| Argument | Description |
|----------|-------------|
| `-g DIR`, `--game-dir DIR` | U6 game directory |

**Example**
```bash
titan u6 gamestate-dump -g "C:/Ultima6/SAVEGAME"
```

---

#### `u6 flags-dump`

Dump every actor's `talk_flags` plus `quest_flag`/`knows_gargish`.

```
titan u6 flags-dump <source> [--all]
```

| Argument | Description |
|----------|-------------|
| `source` | A gamedir (`LZDNGBLK`) or a save's `SAVEGAME` folder (`OBJLIST`) |
| `--all` | Show every actor, including all-zero `talk_flags` |

**Example**
```bash
titan u6 flags-dump "C:/Ultima6/SAVEGAME"
```

---

#### `u6 flags-compare`

Diff story-flag state (`talk_flags`, `quest_flag`, `knows_gargish`)
between two sources.

```
titan u6 flags-compare <source_a> <source_b>
```

| Argument | Description |
|----------|-------------|
| `source_a` | First gamedir or `SAVEGAME` folder |
| `source_b` | Second gamedir or `SAVEGAME` folder |

**Example**
```bash
titan u6 flags-compare "C:/Ultima6" "C:/Ultima6/SAVEGAME"
```

---

#### `u6 flags-set`

Set/clear one actor's talk flag, or the quest/gargish global flag, in
a save's `OBJLIST`.

```
titan u6 flags-set <savegame> [--actor N] [--flag N] [--value 0|1]
                    [--quest-flag N] [--gargish 0|1] [-o FILE] [--in-place]
```

| Argument | Description |
|----------|-------------|
| `savegame` | A save's `SAVEGAME` folder (containing `OBJLIST`); GOG's version saves into `cloud_saves/SAVEGAME` |
| `--actor N` | Actor ID (0-255) whose talk flag to set |
| `--flag N` | Talk-flag bit index (0-7); requires `--actor` |
| `--value 0\|1` | `0` to clear, `1` to set; requires `--actor`/`--flag` |
| `--quest-flag N` | Set the global `quest_flag` byte |
| `--gargish 0\|1` | Set whether the player knows Gargish |
| `-o FILE`, `--output FILE` | Write the modified `OBJLIST` here instead of alongside the original |
| `--in-place` | Overwrite the save's own `OBJLIST` (backed up to `OBJLIST.bak` first) |

**Examples**
```bash
# Set talk flag bit 3 for actor 42, writing a new file.
titan u6 flags-set "C:/Ultima6/SAVEGAME" --actor 42 --flag 3 --value 1 -o OBJLIST.new

# Clear the quest flag in place (backs up OBJLIST.bak first).
titan u6 flags-set "C:/Ultima6/SAVEGAME" --quest-flag 0 --in-place
```

---

### Dialogue commands

---

#### `u6 converse-dump`

Disassemble one or all scripts from a `CONVERSE.A`/`CONVERSE.B` library file.

```
titan u6 converse-dump <file> [--item N] [--entry-size N] [--size-header] [-o DIR]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to a U6 conversation library file (`CONVERSE.A` or `CONVERSE.B`) |
| `--item N` | Single item index to disassemble (default: every non-empty item) |
| `--entry-size N` | `2` for lib_16, `4` for lib_32 (default: `4`) |
| `--size-header` | File has a leading 4-byte size header |
| `-o DIR`, `--output-dir DIR` | Output directory; omit to print to stdout |

**Example**
```bash
titan u6 converse-dump CONVERSE.A --item 5
```

---

### Text and reference data commands

---

#### `u6 font-export`

Export the English and runic/gargoyle fonts from `U6.CH` as contact sheets.

```
titan u6 font-export <file> [--text STR] [--scale N] [-o DIR]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to `U6.CH` |
| `--text STR` | Also render this text in both fonts, for comparison |
| `--scale N` | Pixel scale factor for the exported images (default: `3`) |
| `-o DIR`, `--output-dir DIR` | Output directory |

**Example**
```bash
titan u6 font-export U6.CH --text "Lord British" -o fonts/
```

---

#### `u6 look-dump`

Dump `LOOK.LZD`'s tile-number -> object-name table.

```
titan u6 look-dump <file> [-o DIR]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to `LOOK.LZD` |
| `-o DIR`, `--output-dir DIR` | Output directory |

**Example**
```bash
titan u6 look-dump LOOK.LZD -o out/
```

---

#### `u6 book-dump`

Dump one or all book/sign texts from `BOOK.DAT`.

```
titan u6 book-dump <file> [--book N] [-o DIR]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to `BOOK.DAT` |
| `--book N` | Single book/sign index to print (default: dump every text) |
| `-o DIR`, `--output-dir DIR` | Output directory |

**Example**
```bash
titan u6 book-dump BOOK.DAT --book 0
```

---

#### `u6 schedule-dump`

Dump one or all actors' schedules from `SCHEDULE`.

```
titan u6 schedule-dump <file> [--actor N] [-o DIR]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to `SCHEDULE` |
| `--actor N` | Single actor ID (0-255) (default: every actor with a schedule) |
| `-o DIR`, `--output-dir DIR` | Output directory; omit to print to stdout |

**Example**
```bash
titan u6 schedule-dump SCHEDULE --actor 0
```

---

## Savage Empire commands (`titan se`)

Worlds of Ultima: The Savage Empire, for DOS, runs on Ultima VI's engine. Besides the commands
below, it has those that are [the same in every game](#sprites-of-any-game): sprites, tiles,
gumps, story pictures, animations, fonts, music, archives, what is on the maps, people, saves
and flags, object types, names, scenes and conversations.

All of them take the install that `titan setup` found, `[se.game] base` in `titan.toml`; it is
the game's `SAVAGE` folder or the one it is in.

### `map-render`

```text
titan se map-render --region 396,276,36,28 --objects --actors -o village.png
titan se map-render --dungeon 1 --objects --resolution full
titan se map-render --full --objects --actors
```

| Option | Description |
|---|---|
| `-g`, `--game-dir DIR` | The `SAVAGE` folder or the one it is in; defaults to `[se.game] base` |
| `-p`, `--palette FILE` | Palette file; defaults to the game's `SEPAL` |
| `--region x,y,w,h` | Crop in tiles; must fit within the map |
| `--dungeon 0-4` | An underground level instead of the surface. The game uses 0 to 2; 3 is empty, and 4 has bits of ground side by side |
| `--full` | The whole surface, 1024x1024 tiles |
| `--objects`, `--actors` | Draw the things on the map, and the people and creatures |
| `--save DIR` | The things and people of a `SAVEGAME` folder instead of a new game's |
| `--show-invisible` | Also eggs and what else the game hides; requires `--objects` |
| `--tick N`, `--palette-tick N` | How far moving tiles and moving colours have got |
| `--resolution full\|75\|50\|25` | Output size; a whole map defaults to `25`, a crop to `full` |
| `-o`, `--output FILE` | Output PNG |

Everything is drawn lit and seen from everywhere: the game's darkness isn't.

### `palette-export`

```text
titan se palette-export [FILE] [--index N] [--palette-tick N] [--swatch-size N] [-o DIR] [-g DIR]
```

Export palettes of 256 colours as a PNG swatch grid plus text. Without a file it takes the
game's `SEPAL`. `SAVAGE.PAL` has three, for the introduction and the menu (`--index 0`), the
story and the ending (`1`) and the title (`2`). The game's folder stands for all four.

### `actor-list`, `gamestate-dump`, `converse-dump`

All accept `-g/--game-dir` and `-o/--output FILE`; without a file they print to the screen.

| Command | Selection | Output |
|---|---|---|
| `actor-list` | `--actor 0-255`; defaults to those in use; `--save DIR` | JSON: names, places, strengths and all sixteen flags of each |
| `gamestate-dump` | `--save DIR`; defaults to a new game | JSON: party, clock, who leads, how drunk the party is |
| `converse-dump` | `--item N`; defaults to all | The instructions of the conversations in `TALK.LZC` |

---

## Martian Dreams commands (`titan md`)

### `map-render`

Render the MD surface or an underground level using the shared U6 format
readers and MD-specific resource wrappers, palette and animation defaults.

```text
titan md map-render -g <MARTIAN-or-parent> --region 385,596,64,64 --objects --actors -o md_start.png
titan md map-render -g <MARTIAN> --dungeon 0 --objects -o underground.png
titan md map-render -g <MARTIAN> --full --objects -o world.png
```

| Option | Description |
|---|---|
| `-g`, `--game-dir` | MARTIAN directory or installation parent; defaults to `[md.game] base` |
| `-p`, `--palette` | Palette path; defaults to the game's `MDPAL` |
| `--region x,y,w,h` | Crop in tiles; must fit within the selected map |
| `--dungeon 0-4` | Select an underground level instead of the surface |
| `--full` | Entire selected map; cannot be combined with `--region` |
| `--objects` | Overlay visible world objects with multi-tile footprints |
| `--actors` | Overlay MD party/NPC/creature appearances between ordinary objects and foreground cells |
| `--save DIR` | Read DOS `OBJLIST` clock/world flags and any selected actor/object overlays |
| `--show-markers` | Include MD marker tiles 2041-2047; requires `--objects` |
| `--show-invisible` | Include invisible world-object sprites; requires `--objects`; default is hidden |
| `--tick N` | Nonnegative animation tick for automatically animated tiles |
| `--palette-tick N` | VGA palette update phase, independent of tile tick; `0` keeps original colors |
| `--lighting` | Apply DOS lighting/dither masks, visible wall faces and object-cell clipping to a region up to 11x11 tiles, viewed from its center; default atlas output is full bright |
| `-o`, `--output` | Output PNG; defaults to `md_surface.png` or `md_underground_N.png` |

Specify `--region`, `--dungeon` or `--full`. The surface produces a
16384x16384 image; a complete underground level produces a 4096x4096 image.
Objects and actors default to the packaged initial world. Actor 118 talk flag 5
selects the filled cistern; canals require both flags 5 and 6 (opened valves).
Both use fixed dry/wet art, independent of `--tick`. Power flags control
machinery animations and restore load-time lamp/furnace frames and steam leaks;
watches follow the saved hour. See [power-state reference](reference/md/animation/md_power_animation_reference.md) for the
verified stop/start ranges and timing.
Invisible NPCs are hidden, while invisible party members retain outlines.
`--show-invisible` controls world objects; actor overlays retain their existing
NPC visibility and party-outline rules. Marker inclusion still uses `--show-markers`,
and `--lighting` still applies normal visibility and wall-corner clipping.
Cistern filling/release cutscenes and transient effects are not simulated.
`--lighting` reads the selected save's clock, dream illumination, readied party
lights and selected actor's brown-berry timer. Nearby powered lamp posts and
other local light sources contribute through the surrounding view context.
Visible brick, interior and iron wall faces follow neighboring visibility;
objects are clipped per footprint cell at unseen wall corners. See the
[viewport compositor trace](reference/md/render/md_viewport_reference.md) for wall families and native checks.
See [lighting and palette reference](reference/md/palette/md_lighting_palette_reference.md) for original
clock thresholds, palette ranges, bounded-view semantics and executable checks.
See [water-state reference](reference/md/animation/md_water_animation_reference.md) for water-state evidence.
No MD save-editing commands are exposed.

### `palette-export`

```text
titan md palette-export [FILE] [--palette-tick N] [--swatch-size N] [-o DIR] [-g DIR]
```

Export a palette of 256 colours as a PNG swatch grid plus text. Without a file it
reads the configured install's `MDPAL`; `STRAX.PAL` and `MD_TITLE.PAL` have the colours
of the scenes and the menu, and the game's folder stands for all three. `--palette-tick` gives the colours after
that many VGA palette updates, as in `map-render`.

### Actor, save-state and reference commands

All commands below accept `-g/--game-dir` (or `[md.game] base`) and
`-o/--output FILE`. Output is UTF-8; omit the file for stdout.

| Command | Selection | Output |
|---|---|---|
| `actor-list` | `--actor 0-255`; defaults to active slots; `--save DIR` selects saved actors | JSON actor names, positions, appearance, stats and raw flags |
| `gamestate-dump` | `--save DIR`; defaults to initial state | JSON party, game clock, gender, dream flags, berry timers, power, cistern pressure, opened valves and resulting canal state |
| `converse-dump` | `--item N`; defaults to all NPC scripts | `TALK.LZC` bytecode disassembly, retaining unknown opcodes and operands |
| `converse-report` | All NPC scripts | JSON coverage and unknown opcode locations |
| `look-dump` | `--tile 0-2047`; defaults to stored name records | JSON raw/singular/plural names and range-end tile numbers |
| `book-dump` | `--book N`; defaults to all text records | `MDTEXT.LZC` text with line/page markers preserved |

The MD actor tables use base appearance `0x16f1`, talk flags `0x18f1`,
movement flags `0x1af1`, combat mode `0x13f1`, movement points `0x15f1`,
and worktype `0x11f1`. The byte at `0x12f1` is retained as raw `magic`,
matching Nuvie's loader; its MD gameplay semantics are not established.
Cold is status bit 0, replacing U6's protection meaning.

MD game time starts at `0x1cf3`. Canal restoration is actor 118 talk flag 6
(retail Trippet script, item 53, offset 2038); power is actor 115 flag 2.
These inspections never interpret U6 karma, sacred-quest or Gargish bytes
as MD state. `TALK.LZC` record 0 is non-NPC build text and is excluded from
normal dialogue exports. MD `0xdf` at Dr. Blood's offsets 2243 and 2710 is
`SET_YSTRING`: evaluate an actor expression, apply the game's actor-ID
resolution, and assign `"you"` for resolved actor 1 or the actor's name to
string variable `0x22` (`$Y`). Unlike `0xd8` (`SETNAME`), it special-cases
actor 1. The MD-specific name was verified in retail `GAME.EXE` and bounded
machine-code emulation; the context-free U6 opcode table remains unchanged.
See [the investigation](reference/md/converse/md_converse_opcode_df_reference.md) for addresses and reproduction.

## Ultima 9 commands (`titan u9`)

All commands below are invoked as `titan u9 <command>`. Ultima 9's file
formats are still an early work in progress compared to U7/U8 -- FLX
archive reading, `TYPENAME.FLX`, `sound/*.flx` (Speech/sfx/music) decoding,
`sappear.flx` 3D models, `runtime/nonfixed.<region>` dynamic world data,
`static/triggers.flx` trigger scripts, `static/activity.flx` NPC activity
sequences, `static/highway.dat` NPC navigation data, the `runtime/NPC.FLX` NPC table, and
the `static/sdInfo*.flx` texture metadata tables, and the `static/text.flx` and
`static/misctext.flx` text archives, and `static/fixed.<region>` static world
geometry, `static/dimension.dat` model culling geometry, and `static/anim.flx`
skeletal transform clips are supported so far.

### FLX archive commands

---

#### `u9 flx-list`

List an Ultima 9 FLX archive's directory entries (offset, length, used/empty).

```
titan u9 flx-list <file>
```

| Argument | Description |
|----------|-------------|
| `file` | Path to a U9 `.flx`/`.FLX` file |

**Example**
```bash
titan u9 flx-list sound/Speech.flx
```

---

#### `u9 flx-extract`

Extract one entry from an Ultima 9 FLX archive as a raw `.bin` file.

```
titan u9 flx-extract <file> <index> [-o DIR]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to a U9 `.flx`/`.FLX` file |
| `index` | Entry index to extract |
| `-o DIR`, `--output-dir DIR` | Output directory (default: `.`) |

**Example**
```bash
titan u9 flx-extract sound/sfx.flx 42 -o out/
```

---

#### `u9 flx-extract-all`

Extract every used entry from an Ultima 9 FLX archive as raw `.bin` files.

```
titan u9 flx-extract-all <file> [-o DIR]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to a U9 `.flx`/`.FLX` file |
| `-o DIR`, `--output-dir DIR` | Output directory (default: `<file>_entries/`) |

**Example**
```bash
titan u9 flx-extract-all sound/sfx.flx -o sfx_entries/
```

---

### Metadata commands

---

#### `u9 typename-dump`

List named object types from `static/TYPENAME.FLX`, including their linked
readable-text and object-icon IDs.

```
titan u9 typename-dump <file>
```

| Argument | Description |
|----------|-------------|
| `file` | Path to `static/TYPENAME.FLX` |

**Example**
```bash
titan u9 typename-dump static/TYPENAME.FLX
```

---

#### `u9 typename-csv`

Export all 8,192 object-type metadata entries, including unnamed entries and
lossless raw bytes.

```
titan u9 typename-csv <file> [-o OUTPUT]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to `static/TYPENAME.FLX` |
| `-o PATH`, `--output PATH` | CSV output path (default: `TYPENAME_metadata.csv`) |

**Example**
```bash
titan u9 typename-csv static/TYPENAME.FLX -o typenames.csv
```

The CSV contains `type_id`, Titan's `record_representation` label, warnings,
signed `readable_text_id`, `object_icon_id`, optional `display_name`, trailing
bytes, and `raw_hex`. Hex storage fields use a `0x` prefix.

---

#### `u9 typename-import`

Rebuild a type-name archive with the display names from an edited
`typename-csv` CSV.

```
titan u9 typename-import <file> <CSV> [-o OUTPUT]
```

| Argument | Description |
|----------|-------------|
| `file` | The original archive: `TYPENAME.FLX` or a `Tnbrk.*` dialect copy |
| `CSV` | The edited CSV; only the `type_id` and `display_name` columns are read |
| `-o PATH`, `--output PATH` | Output archive (default: `<stem>_imported<ext>` beside the original) |

**Examples**
```bash
titan u9 typename-csv static/TYPENAME.FLX -o typenames.csv
# edit display_name in typenames.csv, then:
titan u9 typename-import static/TYPENAME.FLX typenames.csv
```

```
static/TYPENAME.FLX — 8192 row(s) read, 1 label(s) changed
  Written : static/TYPENAME_imported.FLX (134210 bytes, slot count 8192)
```

Only the names change: each entry keeps its readable-text and icon references,
and entries without a row are untouched. An empty `display_name` removes a
name. Names are single-byte text (Windows-1252), so Western European letters
such as `é` or `ü` work, while letters outside that set (Cyrillic, Greek,
Asian scripts) are rejected. Every changed name is read back before writing.

---

#### `u9 types-csv`

Export the header-selected active records in `static/TYPES.DAT`, with corrected
Titan field names and complete 16-byte forensic values.

```
titan u9 types-csv <file> [-o OUTPUT] [--typenames TYPENAME.FLX] [--all-slots]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to `static/TYPES.DAT` |
| `-o PATH`, `--output PATH` | CSV output path (default: `TYPES_records.csv`) |
| `--typenames PATH` | Optional `static/TYPENAME.FLX` used to add display names |
| `--all-slots` | Export all 8,192 physical slots, including inactive capacity |

**Examples**
```bash
titan u9 types-csv static/TYPES.DAT --typenames static/TYPENAME.FLX
titan u9 types-csv static/TYPES.DAT --all-slots -o types_all_slots.csv
```

Without `--all-slots`, only the count declared in the file header is exported.
The CSV distinguishes active records from inactive capacity, reports loader-
rebuilt cells and unmapped object-flag bits, and retains each complete record
in `raw_hex`.

---

#### `u9 dimension-info`, `u9 dimension-show`, `u9 dimension-csv`

Inspect or export the fixed model-ID-indexed geometry cache in
`static/dimension.dat`.

```text
titan u9 dimension-info <file> [--models SAPPEAR.FLX]
titan u9 dimension-show <file> <id> [--models SAPPEAR.FLX]
titan u9 dimension-csv <file> [-o DIR] [--models SAPPEAR.FLX]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to `static/dimension.dat` |
| `id` | Model ID from `0` through `7999` |
| `--models PATH` | Optional `static/sappear.flx` same-ID comparison |
| `-o DIR`, `--output-dir DIR` | CSV output directory (default: `<data folder>/u9/exports/dimension-csv`) |

The parser follows the retail four-block layout. The two final 32,000-byte
blocks are prefixes of vector arrays: complete bound triplets exist through ID
2665, ID 2666 stores only X/Y, and later IDs store no bound bytes. Missing
components remain empty rather than being synthesized. `dimension-csv` writes
`u9_dimensions.csv` with the four discontiguous raw fragments and optional
model-comparison columns.

---

#### `u9 spaces-info`, `u9 spaces-show`, `u9 spaces-csv`

Inspect or export the enclosed visibility/acoustics volumes in
`static/spaces.flx`. Each used entry is one volume: a 56-byte header followed
by a linked list of 40-byte boundary planes, each of which may own a list of
68-byte visibility portals.

```text
titan u9 spaces-info <file>
titan u9 spaces-show <file> <id>
titan u9 spaces-csv <file> [-o DIR]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to `static/spaces.flx` |
| `id` | Space ID (the FLX entry index) |
| `-o DIR`, `--output-dir DIR` | CSV output directory (default: `<data folder>/u9/exports/spaces-csv`) |

`spaces-info` totals the volumes, boundary planes and portals and reports
lifecycle anomalies: entries the game rebuilds at runtime, nonzero flag cells
that the loader resets, and links to volumes that do not exist. Retail 1.19F
has 239 volumes, 1,592 planes and 489 portals. `spaces-show` prints one volume with its
nested planes and portals. `spaces-csv` writes `u9_spaces.csv`,
`u9_space_planes.csv` and `u9_space_portals.csv`, keyed by space, plane and
portal index, with each record's raw bytes.

The stored list pointers are only zero/nonzero markers on disk; Titan follows
them but never treats their values as addresses. Every byte, including stale
pointer values and reserved cells, is kept, so a parsed archive writes back
unchanged.

---

#### `u9 treedat-info`, `u9 treedat-show`, `u9 treedat-csv`

Inspect or export `static/treedat.flx`, the per-map lookup cache that the game
derives from `spaces.flx`. Each used entry is one map: a versioned header
listing the map's volume IDs, then a flat table of binary partition nodes
whose leaves list the volumes to test.

```text
titan u9 treedat-info <file> [--spaces SPACES.FLX]
titan u9 treedat-show <file> <id>
titan u9 treedat-csv <file> [-o DIR] [--spaces SPACES.FLX]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to `static/treedat.flx` |
| `id` | Map ID (the FLX entry index) |
| `--spaces PATH` | Optional `static/spaces.flx`, to check each map's volume list against the volumes that name that map |
| `-o DIR`, `--output-dir DIR` | CSV output directory (default: `<data folder>/u9/exports/treedat-csv`) |

`treedat-csv` writes `u9_treedat_maps.csv`, `u9_treedat_nodes.csv` and
`u9_treedat_node_volumes.csv` (leaf membership). With `--spaces`, maps whose
cache no longer matches `spaces.flx`, and that the game would therefore
rebuild, are flagged, and maps present only in `spaces.flx` are included.

The cache is not authoritative geometry. Titan reports structural warnings and
never repairs cached data. Retail 1.19F caches 65 maps (56 of them empty);
checked against `spaces.flx`, maps 105, 122, 153, 201, 202 and 230 would be
rebuilt.

---

#### `u9 areas-info`, `u9 areas-show`, `u9 areas-csv`

Inspect or export the gameplay zones in `static/areas.flx`. Each used entry
starts with a signed 32-bit kind. Kind 1, the only kind the retail archive
uses, holds a zone header, an optional 12-slot encounter table, and up to eight
axis-aligned world boxes. Entries of any other kind are kept as opaque records.

```text
titan u9 areas-info <file>
titan u9 areas-show <file> <id>
titan u9 areas-csv <file> [-o DIR]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to `static/areas.flx` |
| `id` | Gameplay-zone ID (the FLX entry index) |
| `-o DIR`, `--output-dir DIR` | CSV output directory (default: `<data folder>/u9/exports/areas-csv`) |

`areas-info` counts zones, world boxes, trigger-enabled zones, encounter
tables and unsupported records, and lists structural warnings. Retail 1.19F
has 74 zones with 85 boxes; 54 are trigger-enabled and 13 have an encounter
table. `areas-show`
prints one zone with its boxes and encounter slots. `areas-csv` writes
`u9_areas.csv`, `u9_area_boxes.csv` and `u9_area_encounter_choices.csv`, with
stored-ID and flag status columns and each record's raw bytes.

Inactive encounter slots, structure padding, reserved cells and stale values
are kept as stored, so the archive writes back byte for byte.

---

### Sound commands

---

#### `u9 sound-category-list`

List the used master sound categories from `sound/sfxcat.flx`.

```
titan u9 sound-category-list <file>
```

| Argument | Description |
|----------|-------------|
| `file` | Path to `sound/sfxcat.flx` |

**Example**
```bash
titan u9 sound-category-list sound/sfxcat.flx
```

---

#### `u9 sound-category-csv`

Export every used 40-byte master sound-category record and its raw bytes.

```
titan u9 sound-category-csv <file> [-o OUTPUT]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to `sound/sfxcat.flx` |
| `-o PATH`, `--output PATH` | CSV output path (default: `sfxcat_categories.csv`) |

**Example**
```bash
titan u9 sound-category-csv sound/sfxcat.flx
```

The CSV includes the archive slot, stored category ID, display name, Titan's
`record_representation` label, warnings, name-termination state, fixed name
cell and padding, alignment bytes, following-reference count, and `raw_hex`.
Hex storage fields use a `0x` prefix.

---

#### `u9 sound-environment-list`

List the used listener-reverb presets from `sound/sfxenv.flx`.

```
titan u9 sound-environment-list <file>
```

| Argument | Description |
|----------|-------------|
| `file` | Path to `sound/sfxenv.flx` |

The FLX slot is the environment ID referenced by `spaces.flx`. The stored
profile code printed beside it is an acoustic property, not a second copy of
that ID.

---

#### `u9 sound-environment-csv`

Export every used fixed 80-byte `sfxenv.flx` record and its forensic storage.

```
titan u9 sound-environment-csv <file> [-o OUTPUT]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to `sound/sfxenv.flx` |
| `-o PATH`, `--output PATH` | CSV output path (default: `sfxenv_environments.csv`) |

The CSV includes the slot and display name, four acoustic values, standard
profile label, range and standard-preset statuses, warnings, the complete
64-byte name cell, inactive bytes after its first terminator, archive-capacity
diagnostics, and `raw_hex`. Titan flags the shipped slot-13 profile-code
mismatch but does not alter it.

---

#### `u9 sound-template-csv`

Export every used `SFXTMPL.FLX` template, embedded action, and weighted sound
choice with complete forensic bytes.

```
titan u9 sound-template-csv <file> [-o OUTPUT]
  [--categories sfxcat.flx] [--sounds sfx.flx]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to `sound/SFXTMPL.FLX` |
| `-o PATH`, `--output PATH` | CSV output path (default: `SFXTMPL_templates.csv`) |
| `--categories PATH` | Optional `sound/sfxcat.flx` names and validation |
| `--sounds PATH` | Optional `sound/sfx.flx` descriptions and validation |

**Examples**
```bash
titan u9 sound-template-csv sound/SFXTMPL.FLX
titan u9 sound-template-csv sound/SFXTMPL.FLX \
  --categories sound/sfxcat.flx --sounds sound/sfx.flx -o templates.csv
```

The flattened CSV emits one `sound_choice` row per weighted choice, an
`action` row when an action has no choices, and a `template` row when a
template has no actions. It includes cone angles, distance limits, time
windows, volumes, pitch variation, selection weight, alignment cells, warning
columns, and raw hex for the template, action, and choice levels. Joins are
read-only and never alter stored values.

---

#### `u9 sound-association-csv`

Export the direct object-type links stored in `sound/sfxassoc.flx`, or resolve
the direct-then-base lookup used by the game.

```
titan u9 sound-association-csv <file> [-o OUTPUT]
  [--templates SFXTMPL.FLX] [--types TYPES.DAT]
  [--typenames TYPENAME.FLX] [--effective]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to `sound/sfxassoc.flx` |
| `-o PATH`, `--output PATH` | CSV output path (default: `sfxassoc_associations.csv`) |
| `--templates PATH` | Optional `sound/SFXTMPL.FLX` used for template labels and validation |
| `--types PATH` | Optional `static/TYPES.DAT` object/model join |
| `--typenames PATH` | Optional `static/TYPENAME.FLX` display labels |
| `--effective` | Export direct and inherited links; requires `--types` |

**Examples**
```bash
titan u9 sound-association-csv sound/sfxassoc.flx -o direct.csv
titan u9 sound-association-csv sound/sfxassoc.flx --effective \
  --types static/TYPES.DAT --typenames static/TYPENAME.FLX \
  --templates sound/SFXTMPL.FLX -o effective.csv
```

In retail 1.19F the stored view has 281 rows. The effective view has 620:
those 281 `direct` links plus 339 types that inherit a link from their base
type (`link_source = base_type`).

Without `--effective`, the CSV contains the physically stored records only.
The effective view checks each active type's direct slot first and then its
one-step `base_type_id` fallback. It does not create or normalize records.
Every row identifies the matched physical slot and retains its four bytes in
`raw_hex`.

---

#### `u9 sound-list`

List sound record headers (id, description, format, encoding) in a
`sound/*.flx` archive.

```
titan u9 sound-list <file>
```

| Argument | Description |
|----------|-------------|
| `file` | Path to a U9 `sound/*.flx` file (`Speech.flx`, `sfx.flx`, `music.flx`) |

**Example**
```bash
titan u9 sound-list sound/sfx.flx
```

---

#### `u9 sound-extract-pcm`

Extract every PCM-encoded entry in a `sound/*.flx` archive as a playable WAV.

```
titan u9 sound-extract-pcm <file> [-o DIR]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to a U9 `sound/*.flx` file |
| `-o DIR`, `--output-dir DIR` | Output directory (default: `<file>_wav/`) |

**Example**
```bash
titan u9 sound-extract-pcm sound/sfx.flx -o sfx_pcm_wav/
```

---

#### `u9 sound-extract`

Extract decoded WAV, native codec payload, or complete U9 sound records. WAV
supports PCM, mono/stereo EA-XA ADPCM, and mono EA MicroTalk. Native output is
useful for lossless replacement when Titan has no encoder for the codec.

```
titan u9 sound-extract <file> [-o DIR] [--entry ID] [-f wav|payload|record]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to a U9 `sound/*.flx` file |
| `-o DIR`, `--output-dir DIR` | Output directory (default: `<file>_wav/`) |
| `--entry ID` | Extract only one FLX entry |
| `-f`, `--format` | `wav` (default), `payload`, or `record` |

**Examples**
```bash
# All 7,010 Speech.flx entries decode (EA MicroTalk)
titan u9 sound-extract sound/Speech.flx -o speech_wav/

# All 1,750 sfx.flx entries decode (PCM + mono/stereo ADPCM)
titan u9 sound-extract sound/sfx.flx -o sfx_wav/

# All 40 music.flx entries decode (stereo ADPCM)
titan u9 sound-extract sound/music.flx -o music_wav/

# Preserve entry 1322's native ADPCM payload or complete record
titan u9 sound-extract sound/sfx.flx --entry 1322 -f payload -o native/
titan u9 sound-extract sound/sfx.flx --entry 1322 -f record -o records/
```

---

#### `u9 sound-report`

Export record sizes, payload lengths, codecs, sample counts, durations, and
dynamic companion metadata to CSV or JSON. A sound directory reports
`Speech.flx`, `sfx.flx`, and `music.flx` together. When `SFXTMPL.FLX`,
`sfxassoc.flx`, `sfxcat.flx`, `TYPES.DAT`, and `TYPENAME.FLX` are discoverable,
the report adds template/action/category links plus separate direct, inherited,
and effective object-type sets. Effective links follow the game's direct-first,
one-step base-type fallback.

```
titan u9 sound-report <source> -o FILE [-f csv|json] [--entry ID]
```

| Argument | Description |
|----------|-------------|
| `source` | One audio FLX, its `sound/` directory, or a root containing `sound/` |
| `-o FILE`, `--output FILE` | Required CSV or JSON destination |
| `--entry ID` | Limit each discovered archive to one entry ID |
| `-f`, `--format` | `csv` (default) or `json` |

```bash
titan u9 sound-report sound/ -o u9_sound_records.csv
titan u9 sound-report sound/sfx.flx --entry 1322 -o sound_1322.csv
```

---

#### `u9 sound-import`

Replace one existing audio record and write a rebuilt FLX copy. Input may be a
compatible uncompressed PCM WAV, a native `.payload.bin`, or a complete
`.record.bin`. WAV must be signed 16-bit little-endian PCM at the target's
existing rate and channel count (22,050 Hz in all shipped records). WAV import
is disabled for MicroTalk speech because Titan has no MicroTalk encoder.

```
titan u9 sound-import <archive> <entry-id> <audio> [-o FILE] [--description TEXT]
```

```bash
ffmpeg -i replacement.ext -ar 22050 -ac 1 -c:a pcm_s16le 1322_EASports.wav
titan u9 sound-import sound/sfx.flx 1322 1322_EASports.wav -o sfx_patched.flx
```

The default output is `<stem>_patched.flx`; Titan does not overwrite the
source. WAV creates a type-0 PCM record. This encoding is proven in `sfx.flx`;
PCM replacement of shipped ADPCM-only music still requires in-game testing.

---

#### `u9 sound-import-batch`

Validate multiple replacement files, then rebuild the target FLX once. Files
must begin with the numeric target entry ID, for example `1322.wav`,
`1322_EASports.payload.bin`, or `1322_EASports.record.bin`.

```
titan u9 sound-import-batch <archive> <directory> [-o FILE]
```

```bash
titan u9 sound-import-batch sound/sfx.flx replacements/ -o sfx_patched.flx
```

---

### Palette commands

---

#### `u9 palette-info`

Inspect `static/ankh.pal` without exporting it. Reports its byte layout,
distinct and duplicate colour counts, non-zero reserved fourth bytes, and the
exact index-254 texture transparency key. `--duplicates` also prints every
repeated RGB value and all of its indices.

```
titan u9 palette-info <file> [-d|--duplicates]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to `static/ankh.pal` |
| `-d`, `--duplicates` | List every repeated colour and its indices |

```bash
titan u9 palette-info static/ankh.pal --duplicates
```

---

#### `u9 palette-export`

Export `static/ankh.pal` as a 16x16 RGB PNG swatch and a complete text table.
The table includes each index's RGB, preserved reserved fourth byte, texture
alpha, and hex colour. Only index 254 has texture alpha zero; the stored fourth
byte is not alpha and remains zero in the shipped file.

```
titan u9 palette-export <file> [-o DIR] [--swatch-size N]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to `static/ankh.pal` |
| `-o DIR`, `--output-dir DIR` | Output directory (default: current directory) |
| `--swatch-size N` | Pixel width and height of each colour square (default: `16`) |

```bash
titan u9 palette-export static/ankh.pal -o palette/
```

The Python API additionally supports exact parse/write round trips with
`U9Palette.to_bytes()`, creation through `U9Palette.from_colors()`, RGBA lookup,
duplicate inventory, flat-RGB export, swatch rendering, and nearest-colour
quantization.

---

### 3D model commands

---

#### `u9 model-info`

Print a model's record type and limb/LOD/material/texture summary: header
bounds, sphere, LOD thresholds, and a per-limb table (parent, root, position,
plus each LOD's render and connection triangle/vertex counts, material count,
and texture IDs). The command follows the retail hierarchical loader. It
rejects the sixteen orphaned indexed-geometry records rather than presenting
them as game-recognized models. With
`--types`/`--typenames` both given, also prints any possible name(s)
for the model (see `titan.u9.model_naming`'s module docstring for why
there can be zero, one, or several).

```
titan u9 model-info <file> <model_id> [--types TYPES] [--typenames TYPENAMES]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to `static/sappear.flx` |
| `model_id` | Model ID (0-7999) to inspect |
| `--types FILE` | Path to `static/TYPES.DAT` (with `--typenames`, shows possible name(s)) |
| `--typenames FILE` | Path to `static/TYPENAME.FLX` (with `--types`, shows possible name(s)) |

**Example**
```bash
titan u9 model-info static/sappear.flx 2 --types static/TYPES.DAT --typenames static/TYPENAME.FLX
```

---

#### `u9 model-material-report`

Export one row per model limb/LOD/material and join each `texture_id` to every
texture tier found beside `sappear.flx`. Pass either `sappear.flx` or its
`static` directory. `--model` limits the scan to one model.

The CSV schema is discovery-driven. Core model/material columns always lead;
model collision/physics fields, limb transforms, connection geometry, sorted-
face metadata, reserved storage, and raw material fields follow. Alignment
padding is labelled and retained as raw hex; it does not drive animation.
Each material row also reports its `nonfinite_uv_corner_count`; `--only errors`
includes rows with affected corners.
For each texture archive actually found, a corresponding `texture_<tier>_*`
column family is added with presence, frame count, dimensions, encoding,
compression, mip, and matching `sdInfo` data. Model names are added only when
both `TYPES.DAT` and `TYPENAME.FLX` are available. JSON contains the same row
dictionaries with lists retained as arrays.

Changing material ranges are reported as `confirmed` only when the range fits
every readable texture tier. Missing textures and out-of-range declarations
remain visible as `missing-texture` or `invalid-range` rather than being
dropped. Each of the sixteen orphaned indexed records produces one
`non-runtime-record` diagnostic row and is never expanded into material rows.

```
titan u9 model-material-report <source> -o REPORT [-f csv|json]
    [--model ID] [--textures PATH] [--types FILE] [--typenames FILE]
    [--only animated|textured|unresolved|errors]
```

| Argument | Description |
|----------|-------------|
| `source` | Path to `static/sappear.flx` or its `static` directory |
| `-o FILE`, `--output FILE` | Required CSV or JSON destination |
| `-f`, `--format` | `csv` (default) or `json` |
| `--model ID` | Limit output to one model ID |
| `--textures PATH` | Texture archive or directory; defaults to the directory beside `sappear.flx` |
| `--types FILE` | Optional `TYPES.DAT` override |
| `--typenames FILE` | Optional `TYPENAME.FLX` override |
| `--only VALUE` | Keep only `animated`, `textured`, `unresolved`, or `errors` rows |

```bash
# One model, with all three texture tiers and naming helpers auto-discovered.
titan u9 model-material-report static --model 3306 -o television_materials.csv
```

---

#### `u9 model-export`

Export one model to OBJ+MTL(+PNG textures) and/or binary STL, then
(by default) render two preview images: `preview.png` at PyVista's
default isometric angle, and `preview_front.png` at that same angle
rotated 180 degrees. There's no way to know a model's actual "front"
direction from the exported data alone, but the default angle
consistently turned out to be a rear-ish view on the humanoid models
checked, so the rotated shot reliably ends up front-ish instead --
hence the naming. The 3,748 retail hierarchical records are parseable and
exportable. The sixteen orphaned indexed records are reported and skipped;
their explicit forensic recovery is not silently exported as game geometry.
The limb hierarchy is flattened to one shared world space (OBJ/STL have no
node/parent concept); winding is reversed by
default to match real stored face normals (see
`titan.u9.mesh_export`'s module docstring). STL is geometry-only by
format limitation -- pass `--textures` for a textured OBJ+MTL+PNG
result.

There is no file that names a `sappear.flx` model directly -- with
`--types`/`--typenames` both given, the output folder/file stem is
named via the indirect `TYPES.DAT`/`TYPENAME.FLX` link (e.g.
`model_01805_lord-british`) wherever a name can be found (about 45% of
models in this project's test copy of the game); otherwise it falls
back to the bare numeric ID, same as without those options.

Preview rendering (`--preview`, on by default) requires the optional
`pyvista` package (`pip install pyvista`) -- if it isn't installed,
`model-export` still succeeds and just prints a one-line note that the
preview was skipped, rather than failing.

```
titan u9 model-export <file> <model_id> [-t TEXTURES] [-p PALETTE] [--types TYPES] [--typenames TYPENAMES] [--lod N] [-f FORMAT] [-o DIR] [--preview/--no-preview]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to `static/sappear.flx` |
| `model_id` | Model ID (0-7999) to export |
| `-t FILE`, `--textures FILE` | Path to a texture archive: `bitmap16.flx`, `bitmapsh.flx` or `bitmapC.flx` -- all three decode and hold the same textures |
| `-p FILE`, `--palette FILE` | Path to `static/ankh.pal` -- colors 8-bit textures (default: flat grayscale) |
| `--types FILE` | Path to `static/TYPES.DAT` (with `--typenames`, names the output folder/files) |
| `--typenames FILE` | Path to `static/TYPENAME.FLX` (with `--types`, names the output folder/files) |
| `--lod N` | LOD level to export (default: `0`, highest detail) |
| `-f FORMAT`, `--format FORMAT` | `obj`, `stl`, or `both` (default: `obj`) |
| `-o DIR`, `--output-dir DIR` | Output directory (default: `model_<id>[_<name>]/`) |
| `--preview` / `--no-preview` | Also render `preview.png` + `preview_front.png` (default: `--preview`; needs `pyvista`) |

**Examples**
```bash
# Textured OBJ (+ MTL + PNG textures) + preview.png/preview_front.png for a humanoid NPC model.
titan u9 model-export static/sappear.flx 2 -t static/bitmap16.flx -o model_2/

# Also color 8-bit textures with the real palette instead of grayscale.
titan u9 model-export static/sappear.flx 2 -t static/bitmapsh.flx -p static/ankh.pal -o model_2/

# Same, but with a human-readable name in the output folder/file names
# (e.g. model_01805_lord-british.obj) wherever TYPES.DAT/TYPENAME.FLX has one.
titan u9 model-export static/sappear.flx 1805 -t static/bitmap16.flx \
  --types static/TYPES.DAT --typenames static/TYPENAME.FLX

# Both OBJ and STL, LOD 1.
titan u9 model-export static/sappear.flx 2 -t static/bitmap16.flx --lod 1 -f both -o model_2_lod1/

# Geometry-only STL, no textures needed, skip the preview render.
titan u9 model-export static/sappear.flx 2 -f stl -o model_2_stl/ --no-preview
```

---

#### `u9 model-export-all`

Batch version of `model-export`: exports every used model in a
`sappear.flx` archive, one subfolder each, with the exact same options
(textures, palette, naming, LOD, format, preview). Prints periodic
progress and a final summary (parse failures, no-geometry models,
exported/named counts, preview stats).

```
titan u9 model-export-all <file> [-t TEXTURES] [-p PALETTE] [--types TYPES] [--typenames TYPENAMES] [--lod N] [-f FORMAT] [-o DIR] [--preview/--no-preview]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to `static/sappear.flx` |
| `-t FILE`, `--textures FILE` | Path to a texture archive: `bitmap16.flx`, `bitmapsh.flx` or `bitmapC.flx` -- all three decode and hold the same textures |
| `-p FILE`, `--palette FILE` | Path to `static/ankh.pal` -- colors 8-bit textures (default: flat grayscale) |
| `--types FILE` | Path to `static/TYPES.DAT` (with `--typenames`, names each output folder/files) |
| `--typenames FILE` | Path to `static/TYPENAME.FLX` (with `--types`, names each output folder/files) |
| `--lod N` | LOD level to export (default: `0`, highest detail) |
| `-f FORMAT`, `--format FORMAT` | `obj`, `stl`, or `both` (default: `obj`) |
| `-o DIR`, `--output-dir DIR` | Output directory (default: `<data folder>/u9/exports/model-export-all`) |
| `--preview` / `--no-preview` | Also render a preview for each model (default: `--preview`; needs `pyvista`) |

**Example**
```bash
titan u9 model-export-all static/sappear.flx -t static/bitmap16.flx -p static/ankh.pal \
  --types static/TYPES.DAT --typenames static/TYPENAME.FLX -o model_export/
```

---

#### `u9 texture-info`

Inspect one texture-set entry without decoding its pixels. This exposes the
reserved set byte, storage and packed playback flags, frame directory, full
32-bit per-frame flags, anchor coordinates, encoding, and every stored mip
dimension. It accepts the three `bitmap*.flx`
archives and the extensionless-FLX terrain panels `Texture8.<region>` and
`texture16.<region>`.

```
titan u9 texture-info <textures> <entry_id>
```

| Argument | Description |
|----------|-------------|
| `textures` | `bitmap*.flx`, `Texture8.<region>`, or `texture16.<region>` |
| `entry_id` | Texture-set entry ID to inspect |

**Examples**

```bash
titan u9 texture-info static/bitmap16.flx 568
titan u9 texture-info static/Texture8.9 1087
```

---

#### `u9 texture-frame-report`

Export one row per stored texture frame. A single `bitmap*.flx` source reports
that archive; a `static` directory discovers `bitmapsh.flx`, `bitmap16.flx`,
and `bitmapC.flx` and reports all available tiers. `--entry` limits the report
to one index while retaining one row for each tier and frame.

The CSV columns are the deterministic union of data actually found. Core FLX,
texture-set, and frame fields lead the file. These include forensic raw hex for
both fixed headers and the complete row table, decoded playback/format/depth
fields, anchors, reserved-bit status, row-table status, and non-destructive
`out_of_range` playback diagnostics. Matching `sdInfo*.flx` fields,
including all twelve raw descriptor words, appear only when that helper is
available; `sdinfo_matches_frame_format` exposes the two known damaged frame
headers without changing them. If `sappear.flx` is available, model/material references, animation
ranges, and optional indirect model names are added.
Forensic byte columns use a `0x` prefix.

`confirmed` means a model material declares a changing range that fits the
stored frames. A multi-frame entry without such playback evidence is
`multiframe-unresolved`; multiple stored frames alone are not treated as proof
that the game automatically plays them. Malformed and empty explicitly
selected entries produce diagnostic rows.

```
titan u9 texture-frame-report <source> -o REPORT [-f csv|json]
    [--entry ID] [--sappear FILE] [--types FILE] [--typenames FILE]
    [--only animated|multiframe|static|unresolved|errors]
```

| Argument | Description |
|----------|-------------|
| `source` | One texture archive or a directory containing the texture tiers |
| `-o FILE`, `--output FILE` | Required CSV or JSON destination |
| `-f`, `--format` | `csv` (default) or `json` |
| `--entry ID` | Limit output to one FLX entry ID |
| `--sappear FILE` | Optional `sappear.flx` override for material-backed animation evidence |
| `--types FILE` | Optional `TYPES.DAT` override used with `--typenames` |
| `--typenames FILE` | Optional `TYPENAME.FLX` override used with `--types` |
| `--only VALUE` | Keep only the requested animation/diagnostic category |

```bash
# Produces 30 rows for the ten-frame TV across all three shipped tiers.
titan u9 texture-frame-report static --entry 7344 -o television_frames.csv
```

---

#### `u9 texture-export`

Export any texture frame or one of its stored mip levels to RGBA PNG. The
8-bit archives need `ankh.pal` for their real colours; it is discovered
automatically when beside the archive. Paletted index 254 exports with zero
alpha only when the frame enables keyed transparency; its RGB-identical index
247 remains opaque.

```
titan u9 texture-export <textures> <entry_id> [--frame N] [--mip N]
                        [-p PALETTE] [-o DIR]
```

| Argument | Description |
|----------|-------------|
| `textures` | `bitmap*.flx`, `Texture8.<region>`, or `texture16.<region>` |
| `entry_id` | Texture-set entry ID to export |
| `--frame N` | Frame index within the entry (default: `0`) |
| `--mip N` | Stored mip level; `0` is the base image (default: `0`) |
| `-p FILE`, `--palette FILE` | Path to `static/ankh.pal` for 8-bit palette indices |
| `-o DIR`, `--output-dir DIR` | Output directory (default: current directory) |

**Examples**

```bash
titan u9 texture-export static/bitmapC.flx 568 --mip 2 -o textures/
titan u9 texture-export static/Texture8.9 1087 -p static/ankh.pal -o panels/
```

---

#### `u9 texture-export-all`

Export every texture entry and animation frame as RGBA PNG. With no source,
use the configured U9 STATIC directory. Directory sources select only the
highest-quality available tier: `bitmap16`, then `bitmapC`, then `bitmapsh`.
Only base-resolution images (mip 0) are exported by default.

```bash
titan u9 texture-export-all [SOURCE] [-o DIR] [-p PALETTE]
                            [--all-mips] [--all-tiers] [--entry ID]
```

| Argument | Description |
|----------|-------------|
| `SOURCE` | Optional texture FLX, STATIC folder or U9 installation root; defaults to `[u9.paths].static` |
| `-o DIR`, `--output-dir DIR` | Output root (default: `<data folder>/u9/exports/texture-export-all`), with one subfolder per archive |
| `-p FILE`, `--palette FILE` | Palette override; otherwise use configured or adjacent `ankh.pal` |
| `--all-mips` | Include smaller stored mip levels; does **not** enable other quality tiers |
| `--all-tiers` | Export every available bitmap tier from a directory; does **not** enable smaller mip levels |
| `--entry ID` | Export only this entry ID in each selected archive |

Palettes and matching `sdInfo` tables follow the same config/explicit-source
rules as other U9 commands. Missing palettes cause errors for paletted frames;
they do not produce grey fallback images. Empty slots are skipped, entries with
zero frames are recorded, and decode errors are retained in each archive's
`manifest.json`. Other entries continue, and any error produces a nonzero exit
status. Source archives are read only; matching output PNGs are replaced.

For example, the default export writes
`texture-export-all/bitmap16/texture_04423_frame_000_mip_00.png` under the U9 exports
folder. A standard-library
progress bar reports processed entries and PNG counts.

```bash
titan u9 texture-export-all -o textures/
titan u9 texture-export-all --all-mips -o textures_with_mips/
titan u9 texture-export-all --all-tiers --all-mips -o every_tier_and_mip/
titan u9 texture-export-all bitmapC.flx -o compressed_textures/
```

---

#### `u9 icon-list`

List candidate 2D UI icon entries in a texture archive: entries **not**
referenced by any 3D model material in `sappear.flx` (see
`titan.u9.icon`'s module docstring for how this split works and its
known limitation -- it's a solid subset of the real icon art, not a
provably exhaustive one). Kept logically separate from the mesh/texture
commands above: its own module, its own `icon-*` command group, its
own default output directory.

```
titan u9 icon-list <file> <textures> [--limit N]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to `static/sappear.flx` |
| `textures` | Path to a texture archive, e.g. `bitmap16.flx` or `bitmapsh.flx` |
| `--limit N` | Max rows to print, `0` = unlimited (default: `200`) |

**Example**
```bash
titan u9 icon-list static/sappear.flx static/bitmapsh.flx --limit 50
```

---

#### `u9 icon-export`

Export one texture archive entry to PNG, regardless of whether any 3D
model references it -- a low-level, single-entry tool (unlike
`model-export`, this needs no `sappear.flx`).

```
titan u9 icon-export <textures> <entry_id> [--frame N] [-p PALETTE] [-o DIR]
```

| Argument | Description |
|----------|-------------|
| `textures` | Path to a texture archive, e.g. `bitmap16.flx` or `bitmapsh.flx` |
| `entry_id` | Entry ID (0-7999) to export |
| `--frame N` | Frame index within the entry (default: `0`) |
| `-p FILE`, `--palette FILE` | Path to `static/ankh.pal` -- colors 8-bit textures (default: flat grayscale) |
| `-o DIR`, `--output-dir DIR` | Output directory (default: current directory) |

**Example**
```bash
titan u9 icon-export static/bitmapsh.flx 568 -p static/ankh.pal -o icon_568/
```

---

#### `u9 icon-export-all`

Batch-export every candidate 2D UI icon (see `icon-list` above) to
PNG, one file per entry (`icon_<id>.png`), into its own output
directory -- separate from `model-export-all`'s.

```
titan u9 icon-export-all <file> <textures> [-p PALETTE] [-o DIR]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to `static/sappear.flx` |
| `textures` | Path to a texture archive, e.g. `bitmap16.flx` or `bitmapsh.flx` |
| `-p FILE`, `--palette FILE` | Path to `static/ankh.pal` -- colors 8-bit textures (default: flat grayscale) |
| `-o DIR`, `--output-dir DIR` | Output directory (default: `<data folder>/u9/exports/icon-export-all`) |

**Example**
```bash
titan u9 icon-export-all static/sappear.flx static/bitmapsh.flx -p static/ankh.pal -o icon_export/
```

---

### Runtime region commands

Ultima 9 keeps its *dynamic* world data -- the objects whose state the game
may change and write back -- in `runtime/nonfixed.<region>`, one file per
region. Each is a grid of 4096-unit chunks holding entity records with
position, type, mesh, rotation, flags and trigger association.

These commands read that format. The parser is verified against 166 real
region files; see `reference/u9/nonfixed/u9_nonfixed_reference.md` for the
byte layout and allocator evidence. All 3,198 pages balance exactly across
entity, extra-data, and free slots. The live 4x4 spatial index names 96,995
entities; allocator enumeration additionally exposes 436 unlinked records.

---

#### `u9 nonfixed-info`

Summarize one region: chunk grid, page count, spatial/allocated entity totals,
extra-data totals, and allocator consistency.

```
titan u9 nonfixed-info <file>
```

| Argument | Description |
|----------|-------------|
| `file` | Path to a `runtime/nonfixed.<region>` file |

**Example**
```bash
titan u9 nonfixed-info runtime/nonfixed.22
```

Reports a `NOTE:` line only when a truncated or inconsistent page prevents
the allocator from balancing.

---

#### `u9 nonfixed-chunks`

List every populated chunk with its grid position, base coordinate, page
count, spatially indexed and allocated entity counts, unlinked count,
extra-data count, and allocator completeness.

```
titan u9 nonfixed-chunks <file>
```

| Argument | Description |
|----------|-------------|
| `file` | Path to a `runtime/nonfixed.<region>` file |

**Example**
```bash
titan u9 nonfixed-chunks runtime/nonfixed.22
```

The `Full` column shows whether both allocator record classes balance against
the page headers and free lists.

---

#### `u9 nonfixed-entities`

List the dynamic objects in a region, optionally restricted to one chunk
and optionally named from `static/TYPENAME.FLX`.

```
titan u9 nonfixed-entities <file> [-c X,Y] [-t TYPENAME.FLX] [-n LIMIT] [--include-unlinked]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to a `runtime/nonfixed.<region>` file |
| `-c X,Y`, `--chunk X,Y` | Restrict to one chunk by grid coordinate |
| `-t FILE`, `--typenames FILE` | Path to `static/TYPENAME.FLX` -- adds a `Name` column |
| `-n N`, `--limit N` | Maximum rows to print |
| `--include-unlinked` | Include allocated records absent from the live spatial index |

**Example**
```bash
titan u9 nonfixed-entities runtime/nonfixed.22 -c 1,0 -t static/TYPENAME.FLX -n 20
```

Positions are world coordinates -- the chunk's base plus the entity's
stored offset. The `State` column distinguishes `indexed` objects from the
retained `unlinked` records shown by `--include-unlinked`.

`Link` is the entity's link (the word at `+0x1A`, which earlier versions
showed as `Trig`). `Triggers` lists the trigger IDs the object runs by phase,
`phase0/phase1/phase2/phase3` with 0 for none, read from its extra-data tags
62 and 59; `-` when it has none.

---

#### `u9 nonfixed-diff`

Compare two region files entity by entity: which objects changed, which
were removed, which were added, and which fields differ. Useful for
inspecting what a patch or a mod did to a region.

```
titan u9 nonfixed-diff <left> <right> [-t TYPENAME.FLX]
```

| Argument | Description |
|----------|-------------|
| `left` | First `runtime/nonfixed.<region>` file |
| `right` | Second `runtime/nonfixed.<region>` file |
| `-t FILE`, `--typenames FILE` | Path to `static/TYPENAME.FLX` -- names each changed object |

**Example**
```bash
titan u9 nonfixed-diff originals/nonfixed.22 nonfixed.22 -t static/TYPENAME.FLX
```

```
  397 vs 397 entities  |  2 changed, 0 removed, 0 added

Changed:
  chunk 0,0 @0x003ec0 type 2946 Rune of Spirituality
      z: 4252 -> 3812
  chunk 0,0 @0x003ee0 type 5291 Ankh of Spirituality
      z: 4231 -> 3807
```

Entities are matched by chunk and record offset, so this reports real
field-level edits rather than raw byte deltas. Both files must have the
same chunk grid.

---

### Highway navigation commands

`static/highway.dat` is Ultima 9's NPC navigation network: a graph of
*highway points* -- invisible world markers, the U9 analogue of Ultima 7's
patheggs -- plus precomputed routes through that graph, so the engine can
look up a long path instead of solving one.

Points are keyed by the **link** value their marker object carries
(`U9Entity.link`, the `Link` column of `nonfixed-entities`), not a trigger
ID. The physical markers are
entities of type 1134 (unnamed in `TYPENAME.FLX`): 815 of the 817 points sit
at exactly the coordinates this file declares. See
`reference/u9/highway/u9_highway_reference.md`.

---

#### `u9 highway-info`

Summarize the navigation graph: point and route counts, link range,
world extent, connectivity, and the longest precomputed route.

```
titan u9 highway-info <file>
```

| Argument | Description |
|----------|-------------|
| `file` | Path to `static/highway.dat` |

**Example**
```bash
titan u9 highway-info static/highway.dat
```

Warns if the route block does not parse completely or if any route
references a point the file does not declare.

---

#### `u9 highway-points`

List navigation points by link with their absolute world positions, how many
graph neighbours each has (`Edges`), and how many routes visit it.

```
titan u9 highway-points <file> [-i ID] [-n LIMIT]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to `static/highway.dat` |
| `-i ID`, `--id ID` | Show only the point with this link |
| `-n N`, `--limit N` | Maximum rows to print |

**Example**
```bash
titan u9 highway-points static/highway.dat -i 53504
```

To find the marker itself in the world, look for an entity whose `Link`
column holds that link with `titan u9 nonfixed-entities`.

---

#### `u9 highway-routes`

List the precomputed routes, optionally only those visiting one point, and
optionally with each route's full node path.

```
titan u9 highway-routes <file> [-i ID] [-p] [-n LIMIT]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to `static/highway.dat` |
| `-i ID`, `--id ID` | Only routes whose path visits this link |
| `-p`, `--paths` | Print each route's full node path |
| `-n N`, `--limit N` | Maximum routes to print |

**Example**
```bash
titan u9 highway-routes static/highway.dat -i 53504 -p
```

```
  53508 -> 53501  nodes 8, hops 7, distance 82
      53508 -> 53507 -> 53506 -> 53505 -> 53504 -> 53503 -> 53502 -> 53501
```

A route's path is self-inclusive -- its first and last nodes are the route's
own endpoints -- so `hops` is one fewer than the node count.

---

### Trigger script commands

`static/triggers.flx` holds U9's trigger scripts, and **the FLX entry index is
the trigger ID**. A world object names the triggers it runs in its extra-data
tags 62 and 59 (the `Triggers` column of `nonfixed-entities`).

A trigger body is a list of 6-byte `opcode / arg0 / arg1 / arg2` records ending
at the first record whose opcode is `0xFF`. Records after that terminator are
slack left behind by a trigger that shrank. Titan excludes them from the
semantic body while preserving their bytes and offsets for research.

**Opcode meanings are not decoded.** These commands expose the record stream
and container structure so the language can be worked out incrementally; see
`reference/u9/triggers/u9_triggers_reference.md`.

---

#### `u9 trigger-list`

List trigger scripts with their record counts and leading opcodes.

```
titan u9 trigger-list <file> [-a] [-n LIMIT]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to `static/triggers.flx` |
| `-a`, `--all` | Include empty triggers (those whose body is just a terminator) |
| `-n N`, `--limit N` | Maximum rows to print |

**Example**
```bash
titan u9 trigger-list static/triggers.flx -n 20
```

The `Term` column flags the two shipped triggers that carry no terminator; the
`Slack` column counts stale records behind it.

---

#### `u9 trigger-show`

Dump one trigger's records.

```
titan u9 trigger-show <file> <id>
```

| Argument | Description |
|----------|-------------|
| `file` | Path to `static/triggers.flx` |
| `id` | Trigger ID -- a value in a runtime entity's `Triggers` column |

**Example**
```bash
titan u9 trigger-show static/triggers.flx 308
```

```
    #  Opcode   Arg0    Arg1    Arg2  Meaning
  ------------------------------------------------------------------------------
    0    0x33     16    2220     238  play an audio sample
                                        sample=238 sound=0
    1    0x1b     26     679    9413  move objects over time
                                        targets link +10, type 679; duration=5 no_vertical=1 destination_link=36; unread 0x0080
    2    0x1b     24     679    9925  move objects over time
                                        targets link +8, type 679; duration=5 no_vertical=1 destination_link=38; unread 0x0080
    3    0x1b     14    3660    8839  move objects over time
                                        targets link -2, type 3660; duration=7 no_vertical=0 destination_link=34; unread 0x0080
```

Under each record, an indented line decodes its operands: the target search
for commands that act on every object found (`link` relative to the firing
object's, object `type` or `any type`), any branch (`go to label N`, with its
condition), and the named `arg2` fields. `unread` bits are set in the data but
never read by the retail game; `unclassified` bits belong to a layout not yet
traced end to end. A closing note lists branches to labels the trigger does
not contain, which end the script. See the
[trigger reference](reference/u9/triggers/u9_triggers_reference.md#operands).

To find which world objects fire a trigger, list a region's entities with
`titan u9 nonfixed-entities` and match on the `Triggers` column.

---

#### `u9 trigger-opcodes`

Report how often each opcode appears across the whole archive -- the natural
starting point for decoding the language.

```
titan u9 trigger-opcodes <file> [-n LIMIT]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to `static/triggers.flx` |
| `-n N`, `--limit N` | Maximum opcodes to print |

**Example**
```bash
titan u9 trigger-opcodes static/triggers.flx -n 15
```

Also names any trigger whose record list runs off the end without a
terminator.

---

### Animation clip commands

`static/anim.flx` stores one reusable skeletal transform clip per used FLX
entry. Each clip has its LightWave authoring path and inclusive authoring-frame
range, a part-ID manifest, named part tracks, and timestamped quaternion,
position, and scale transforms. All 857 used entries parse and round-trip
exactly. Titan distinguishes the active registry prefix from serialized
capacity residue and the last stored sample from the controller playback
length.

The archive does not use `sappear.flx` model IDs as animation IDs. Titan labels
each clip from its stored authoring path: the folders below `motions` (or
`objects`) and the file stem, without the `lws` folder, so entry 174 is
`humanoid/movement/walkfoward_avatar_none`. The 857 retail clips have 853
distinct labels; four labels belong to two IDs each.
Titan can rank registry-backed structural model candidates and authoring-name
evidence, but it does not claim those candidates are the engine's runtime binding. See
`reference/u9/anim/u9_anim_flx_reference.md` for the verified layout and open
linkage questions.

---

#### `u9 animation-list`

List animation IDs with frame, part and event counts, last sample time,
controller playback length, clip label, and authoring path.

```
titan u9 animation-list <file> [-n LIMIT]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to `static/anim.flx` |
| `-n N`, `--limit N` | Maximum rows to print |

**Example**
```bash
titan u9 animation-list static/anim.flx -n 20
```

---

#### `u9 animation-show`

Show one clip's label, authoring timing, runtime playback length, structural
status and part list, or dump one part's transform frames with `--part`.

```
titan u9 animation-show <file> <id> [-p PART_ID] [-n LIMIT]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to `static/anim.flx` |
| `id` | Animation ID -- the FLX entry index |
| `-p ID`, `--part ID` | Print timestamped transforms for this part ID |
| `-n N`, `--limit N` | Maximum parts or frames to print |

**Examples**
```bash
titan u9 animation-show static/anim.flx 172
titan u9 animation-show static/anim.flx 172 --part 1 -n 10
```

The second form identifies part 1 as `BIP01` and prints frames as
`time_ms`, quaternion `(w,x,y,z)`, position `(x,y,z)`, and scale `(x,y,z)`.
Animation events are displayed with time, numeric type, event name confirmed
by runtime analysis, and parameter.

---

#### `u9 animation-model-report`

Export one row per used animation clip, joining `anim.flx`, `registry.txt`,
`sappear.flx`, `TYPES.DAT`, and `TYPENAME.FLX`. The CSV/JSON includes authoring
family/action hints, stored-ID/range/registry/track/timestamp/transform/event
statuses, both timing measures, complete registry storage and inactive residue,
raw source/part name bytes, tracks, authoring-only nodes, structural model candidates, model/type/usecode
metadata, typed events, clip labels, candidate ambiguity,
and a targeted research question. Companion game files are found beside
`anim.flx` unless overridden.

Known non-runtime `sappear.flx` records are identified and skipped separately
from malformed model records; neither category is used as an animation/model
candidate.

```
titan u9 animation-model-report <anim.flx> -o <report.csv> [options]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to `static/anim.flx` |
| `-o PATH`, `--output PATH` | Required CSV or JSON output path |
| `--animation ID` | Limit the report to one animation ID |
| `--sappear PATH` | Override the companion `sappear.flx` path |
| `--registry PATH` | Override the companion `registry.txt` path |
| `--types PATH` | Override the companion `TYPES.DAT` path |
| `--typenames PATH` | Override the companion `TYPENAME.FLX` path |
| `-f FORMAT`, `--format FORMAT` | `csv` (default) or `json` |

**Examples**
```bash
titan u9 animation-model-report static/anim.flx -o animation_models.csv
titan u9 animation-model-report static/anim.flx --animation 172 -o avatar_idle.json -f json
```

`full-structural` means that one model contains every clip track ID known to
occur as a model limb anywhere in the shipped archive. `partial-best` is only
the maximum overlap after no full candidate was found. Authoring-path/name matches
are a second evidence layer. Neither result proves runtime selection; the
`runtime_binding_status` remains `unresolved` until engine tables or code are
traced.

New report consumers should use `research_priority` and `research_question`.
The older `ghidra_priority` and `ghidra_question` columns remain equivalent
compatibility aliases so existing reports and scripts continue to work.

---

#### `u9 animation-pose-export`

Sample one explicitly selected clip and apply it to one hierarchical model,
then export the resulting static pose as OBJ, STL, or both. Matching tracks
replace local rotations; only `PELVIS`/`HIPS` receives local translation. Root
translation is reported separately as object motion. Unmatched model limbs
retain their base transforms, authoring-only tracks are ignored, and stored
track scale is not applied, matching verified runtime behavior.

```
titan u9 animation-pose-export <anim.flx> <animation-id> <sappear.flx> <model-id> [options]
```

| Option | Description |
|---|---|
| `--time-ms N` | Clip time to sample; clamps to the stored sample range |
| `-t PATH`, `--textures PATH` | Optional U9 bitmap texture archive |
| `-p PATH`, `--palette PATH` | Optional `ankh.pal` |
| `--lod N` | Model LOD, default 0 |
| `-f FORMAT`, `--format FORMAT` | `obj` (default), `stl`, or `both` |
| `-o DIR`, `--output-dir DIR` | Output directory |
| `--preview` / `--no-preview` | Toggle OBJ preview rendering |

```bash
titan u9 animation-pose-export static/anim.flx 172 static/sappear.flx 3223 \
  --time-ms 500 \
  -t static/bitmap16.flx -p static/ankh.pal -o avatar_breathe/
```

This is a single-clip static pose, not the full layered game controller. Actor
state selection, upper/lower locksets, transition blending, root-axis masks,
reverse playback and event dispatch remain future layers.

---

#### `u9 animation-bundle-export`

Export one selected hierarchical model and animation as a portable inspection
bundle. Every visible limb at the selected LOD becomes a separate OBJ in native
limb-local coordinates. The versioned JSON sidecar is authoritative and keeps
all model parts, parent IDs, resolved parent indices, pivots, rest transforms,
all clip keys, complete registry storage plus its active count and retained
residue, original timestamps, controller playback length, interpolation and
runtime-application rules, root motion, events, material metadata, and SHA-256
input hashes. Tracks without a matching model limb remain in the JSON as
`authoring_only`.

The command also writes an animated Y-up GLB by default. Its rigid node tree
uses `(x,y,z) -> (x,z,-y)` and the same `1/40` scale as other Titan U9 GLB
exports. Matched rotations animate their limb nodes, `PELVIS`/`HIPS`
translation remains local, and implicit-root translation is placed on a
separate root-motion node. The JSON retains the exact U9 quaternion order and
interpolation rule because GLB importers may reinterpret quaternion
interpolation.

```
titan u9 animation-bundle-export <anim.flx> <animation-id> <sappear.flx> <model-id> [options]
```

| Option | Description |
|---|---|
| `--registry PATH` | Node-name registry; discovered beside the animation archive by default |
| `-t PATH`, `--textures PATH` | Optional U9 bitmap texture archive |
| `-p PATH`, `--palette PATH` | Optional `ankh.pal` for 8-bit textures |
| `--lod N` | Model LOD, default 0 |
| `--coordinate-scale N` | GLB units per native U9 model unit, default `0.025` |
| `--glb` / `--no-glb` | Toggle generated animated GLB output; default on |
| `-o DIR`, `--output-dir DIR` | Output bundle directory |

```bash
titan u9 animation-bundle-export static/anim.flx 172 static/sappear.flx 3223 \
  --registry static/registry.txt \
  -t static/bitmap16.flx -p static/ankh.pal -o avatar_bundle/
```

The GLB is a generated presentation of the known single-clip runtime path. The
sidecar remains the loss-minimizing interchange record. Actor/state selection,
layered controller composition, locksets, transition blending, root-axis masks,
reverse playback and event dispatch are still unresolved.

---

#### `u9 animation-set-export`

Export a chosen set of clips for one explicit hierarchical model. Each clip
becomes an ordinary `animation-bundle-export` bundle under
`clips/animation_NNNNN/`, and a versioned manifest
(`model_NNNNN_animation_set.json`) lists them with their selection, timing and
events.

```
titan u9 animation-set-export <anim.flx> <sappear.flx> <model-id> --clip SELECTOR [--clip SELECTOR ...] [options]
```

| Argument | Description |
|---|---|
| `animations` | Path to `static/anim.flx` |
| `sappear` | Path to `static/sappear.flx` |
| `model_id` | Explicit hierarchical model ID |
| `--clip SELECTOR` | Clip to export; repeat for more. See below |
| `--registry PATH` | Node-name registry; discovered beside the animation archive by default |
| `-t PATH`, `--textures PATH` | Optional U9 bitmap texture archive |
| `-p PATH`, `--palette PATH` | Optional `ankh.pal` for 8-bit textures |
| `--lod N` | Model LOD, default 0 |
| `--coordinate-scale N` | GLB units per native U9 model unit, default `0.025` |
| `--glb` / `--no-glb` | Toggle one animated GLB per clip; default on |
| `-o DIR`, `--output-dir DIR` | Output directory (default: `model_NNNNN_animation_set`) |

A selector is one of:

- an animation ID, decimal or hex (`172`, `0x348`);
- a clip label, as shown by `animation-list` (`humanoid/idle/breathe_avatar`).
  Case does not matter and `\` may stand for `/`. Four labels belong to two IDs
  each; selecting one of those is an error that lists both IDs;
- an Avatar alias: `avatar:breathe` (or `avatar:idle`), `avatar:run`
  (`avatar:run-forward`), `avatar:walk` (`avatar:walk-forward`),
  `avatar:walk-back` (`avatar:walk-backward`), `avatar:run-left`,
  `avatar:run-right`, `avatar:walk-left`, `avatar:walk-right`,
  `avatar:turn-left` and `avatar:turn-right`. These name clips 172-181 and are
  checked against the labels in the archive being read.

```bash
titan u9 animation-set-export static/anim.flx static/sappear.flx 3223 \
  --clip avatar:breathe --clip avatar:walk --clip humanoid/movement/runleft_avatar_none \
  -t static/bitmap16.flx -p static/ankh.pal -o avatar_clips/
```

The export does not loop, trim, order or blend clips: request order is not
playback order, and every clip keeps its original duration. The aliases say
which clip carries a motion, not how the game's controller chooses between
clips.

---

#### `u9 avatar-animation-library-export`

Export every clip whose label carries the `avatar` token and that shares rigid
limb IDs with the given model. The model's meshes, materials and textures are
written once, and all clips go into one multi-action GLB plus one versioned
JSON sidecar.

```
titan u9 avatar-animation-library-export <anim.flx> <sappear.flx> <model-id> [options]
```

| Argument | Description |
|---|---|
| `animations` | Path to `static/anim.flx` |
| `sappear` | Path to `static/sappear.flx` |
| `model_id` | Explicit Avatar model ID |
| `--category NAME` | Keep only this label category (`movement`, `idle`, `combat`, ...); repeatable, case-insensitive |
| `--registry PATH` | Node-name registry; discovered beside the animation archive by default |
| `-t PATH`, `--textures PATH` | Optional U9 bitmap texture archive |
| `-p PATH`, `--palette PATH` | Optional `ankh.pal` for 8-bit textures |
| `--lod N` | Model LOD, default 0 |
| `--coordinate-scale N` | GLB units per native U9 model unit, default `0.025` |
| `--glb` / `--no-glb` | Toggle the multi-clip GLB; default on |
| `-o DIR`, `--output-dir DIR` | Output directory (default: `model_NNNNN_avatar_animation_library`) |

```bash
titan u9 avatar-animation-library-export static/anim.flx static/sappear.flx 3223 \
  --registry static/registry.txt -t static/bitmap16.flx -p static/ankh.pal -o avatar_library/
titan u9 avatar-animation-library-export static/anim.flx static/sappear.flx 3223 \
  --category movement --no-glb -o avatar_movement/
```

In retail 1.19F this exports 384 clips for model 3223, in 15 label categories.
Each clip's catalogue entry gives its family, category, action, variant (the
label text after `_avatar`), an equipment hint read from that variant (`none`,
`bow`, `handone`, ...) and, for clips 172-181, the matching alias. Runtime
selection is marked as not yet decoded for every clip. Clips with no shared
limb are counted as incompatible and left out.

---

#### `u9 animation-library-plan`

Group every clip into actor libraries in one discovery pass, and write the
result as a compact, versioned JSON plan
(`schema = "titan.u9.animation-library-plan"`). Companion files are found
beside `anim.flx` unless overridden.

```
titan u9 animation-library-plan <anim.flx> -o <plan.json> [options]
```

| Argument | Description |
|---|---|
| `file` | Path to `static/anim.flx` |
| `-o PATH`, `--output PATH` | Required JSON plan path |
| `--sappear PATH` | Override the companion `sappear.flx` path |
| `--registry PATH` | Override the companion `registry.txt` path |
| `--types PATH` | Override the companion `TYPES.DAT` path |
| `--typenames PATH` | Override the companion `TYPENAME.FLX` path |
| `--diagnostics PATH` | Also write the detailed per-clip evidence table |
| `--diagnostics-format FORMAT` | `csv` (default) or `json` |

```bash
titan u9 animation-library-plan static/anim.flx -o animation_libraries.json
titan u9 animation-library-plan static/anim.flx -o animation_libraries.json --diagnostics animation_models.csv
```

A library is an actor hint plus an exact set of model-used track IDs. Within it,
compatible models are grouped by an ordered hierarchy and rest-transform
fingerprint. A library is approved automatically only when an actor-name model
anchors it, or when exactly one model is a complete structural candidate.
Partial matches and unanchored multi-model groups are marked for review. Each
clip entry records its `animation_label`, category and action. The diagnostics
table carries the same per-clip evidence as `animation-model-report`, which it
replaces. No library claims a runtime binding.

---

#### `u9 animation-library-export`

Export the approved libraries of an `animation-library-plan`. Libraries that
share an actor and an exact skeleton are merged. Every clip's keys and events
are written once to a shared catalogue, and each actor/skeleton library gets a
compact binding sidecar and one multi-action GLB.

```
titan u9 animation-library-export <plan.json> <anim.flx> <sappear.flx> [options]
```

| Argument | Description |
|---|---|
| `plan` | Plan JSON written by `animation-library-plan` |
| `animations` | Path to `static/anim.flx` |
| `sappear` | Path to `static/sappear.flx` |
| `--library ID` | Export only this approved plan library; repeatable |
| `--actor-model SPEC` | Approve a model for chosen plan libraries, as `ACTOR=MODEL_ID:PLAN_LIBRARY[,PLAN_LIBRARY...]`; repeatable |
| `--registry PATH` | Node-name registry; discovered beside the animation archive by default |
| `-t PATH`, `--textures PATH` | Optional U9 bitmap texture archive |
| `-p PATH`, `--palette PATH` | Optional `ankh.pal` for 8-bit textures |
| `--lod N` | Model LOD, default 0 |
| `--coordinate-scale N` | GLB units per native U9 model unit, default `0.025` |
| `--glb` / `--no-glb` | Toggle one multi-action GLB per skeleton; default on |
| `-o DIR`, `--output-dir DIR` | Output directory (default: `<data folder>/u9/exports/animation-library-export`) |

```bash
titan u9 animation-library-export animation_libraries.json static/anim.flx static/sappear.flx \
  --registry static/registry.txt -t static/bitmap16.flx -p static/ankh.pal -o actor_libraries/
titan u9 animation-library-export animation_libraries.json static/anim.flx static/sappear.flx \
  --actor-model bandit=3285:humanoid,npc -o actor_libraries/
```

The output directory holds `animation_libraries.json` (the root manifest,
`schema = "titan.u9.animation-library-export"`),
`animation_catalogue.u9anim.json` (every raw key and event, once per clip), and
one folder per actor/skeleton library under `libraries/`. Binding sidecars
(`schema = "titan.u9.rigid-animation-skeleton-library"`) carry part targets
and root bindings but no repeated keyframes. Review-only plan libraries are
listed in the manifest and are not exported. `--actor-model` adds a specific
model as an actor appearance over the named clip groups; track-ID and skeleton
checks still apply. For example, `bandit=3285:humanoid,npc` approves the Bandit
model for the generic humanoid and NPC groups without approving the other
compatible human models.

---

### NPC activity commands

`static/activity.flx` holds U9's NPC activity sequences -- the named behaviour
scripts an NPC runs, with names like `Sequence 1`, `Stand`, `Loiter`,
`After Yew` and `walking in hse`. One FLX entry is one activity set.

Each record is `u8 ordinal`, a fixed 15-byte NUL-terminated name field, and a
list of 9-byte steps ending at a `0xFF` repeat/end marker. Each step is one
opcode plus four little-endian words: two command parameters, a scheduled
world-clock minute, and a duration code. All 214 v1.19H entries parse with
their bodies consumed exactly.

Retail 1.19F confirms all commands `0x00..0x0C`; `0x08` is supported but absent
from the shipped archives checked. Titan prints the command meaning and typed
words while retaining the raw nine bytes. See
`reference/u9/activity/u9_activity_reference.md`.

---

#### `u9 activity-list`

List activity sets with their record and step counts, and the names they hold.

```
titan u9 activity-list <file> [-n LIMIT]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to `static/activity.flx` |
| `-n N`, `--limit N` | Maximum rows to print |

**Example**
```bash
titan u9 activity-list static/activity.flx -n 20
```

Names any entry that did not parse cleanly. That list is empty on the shipped
archive; the pre-patch original reports entry 76, whose single record has no
terminator and which the v1.19H patch deletes.

---

#### `u9 activity-show`

Dump one activity set's named records and their steps.

```
titan u9 activity-show <file> <id>
```

| Argument | Description |
|----------|-------------|
| `file` | Path to `static/activity.flx` |
| `id` | Activity set ID -- the FLX entry index |

**Example**
```bash
titan u9 activity-show static/activity.flx 1
```

```
  7 of 7 declared record(s), 328-byte payload
  [1] Sequence 1
        0  opcode 0x04 begin NPC action: parameter_0=31 parameter_1=0 minute=0 duration_code=0 effective_duration=0  raw=04 1f 00 00 00 00 00 00 00
           action kind 31: sit_in_chair
  [2] After Yew
        0  opcode 0x03 relocate to a navigation point: parameter_0=52404 parameter_1=9 minute=0 duration_code=0  raw=03 b4 cc 09 00 00 00 00 00
        1  opcode 0x0a switch activity sequence: parameter_0=1 parameter_1=0 minute=0 duration_code=0  raw=0a 01 00 00 00 00 00 00 00
```

The bracketed number is the record's stored `ordinal`, which is a label rather
than a counter -- it does not always start at 1 and can contain gaps.

Begin-action steps (`0x04`) get a line naming the action kind; kinds the
retail game accepts but starts nothing for are marked. Notes at the end flag a
set whose first record is not ordinal 1 (the NPC is expected to run its
default activity instead) and call/switch steps naming an ordinal the set
lacks. See the
[activity reference](reference/u9/activity/u9_activity_reference.md#command-values).

---

#### `u9 activity-opcodes`

Report the complete runtime command catalogue, observed frequency, meaning,
and activity-name frequency across the archive.

```
titan u9 activity-opcodes <file> [-n LIMIT]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to `static/activity.flx` |
| `-n N`, `--limit N` | Maximum names to print (default 15) |

**Example**
```bash
titan u9 activity-opcodes static/activity.flx
```

---

#### `u9 script-research-export`

Export lossless trigger/activity evidence tables for external analysis.

```
titan u9 script-research-export <triggers> <activities> [-o DIRECTORY]
```

| Argument | Description |
|----------|-------------|
| `triggers` | Path to `static/triggers.flx` |
| `activities` | Path to `static/activity.flx` |
| `-o DIR`, `--output-dir DIR` | Output directory (default `<data folder>/u9/exports/script-research-export`) |

The command writes occurrence CSVs (including repeat/end markers, trigger slack, raw operands,
and entry-relative byte offsets), opcode summaries, resolved opcode-`0x31`
trigger/activity links, and a JSON manifest containing source hashes and corpus
counts. Activity rows include semantic names, the fixed parameter/time/duration
words, command-specific columns, the raw step, and parallel `u16`/`u32`
forensic views. `activity_opcodes.csv` includes all thirteen runtime commands,
including zero-count commands absent from the selected archive.

`activity_occurrences.csv` ends with `npc_action_name` and
`npc_action_performed` for begin-action steps.

`trigger_occurrences.csv` ends with the typed operand views, blank where a
view does not apply: `target_link_selector`, `target_link_delta`,
`target_type`, `target_any_type`, `branch_form`, `branch_label`,
`branch_compare`, `branch_compare_count`, `parameter_fields`
(`name=value;...`), `parameter_unclassified_hex` and `parameter_evidence`
(`retail_confirmed` or `retail_corroborated`). The earlier columns and their
order are unchanged.

**Example**
```bash
titan u9 script-research-export \
  static/triggers.flx static/activity.flx \
  -o u9-script-research
```

---

### NPC table commands

`runtime/NPC.FLX` holds U9's NPC table. It is the only U9 FLX archive with a
single used entry: its payload is a flat array of 352 fixed 316-byte records,
one per NPC. **The record index is the NPC's identity** — it is also the
activity set index, which is what ties an NPC to its behaviour scripts.

The Ultima Codex documents a 323-byte record; that is wrong. 323 leaves 120
bytes over, while 316 divides the payload exactly and makes every one of the
Codex's field offsets validate.

A savegame carries a live copy of the same array in `savegame/processes.dat`
and inside `savegame/u9game*.sav`. Pass `--save` to read that instead. The live
array has 512 slots: 352 authored records followed by 160 runtime clone slots.

---

#### `u9 npc-list`

List NPC records with combat behavior, region, stats and position.

```
titan u9 npc-list <file> [-s] [-r REGION] [-b PROFILE] [-a] [-n LIMIT]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to `runtime/NPC.FLX`, or a savegame file with `--save` |
| `-s`, `--save` | Read the live array from a savegame `processes.dat` or `.sav` |
| `-r N`, `--region N` | Only NPCs in this region |
| `-b N`, `--behavior-profile N` | Only NPCs with this combat behavior profile (`--class` remains an alias) |
| `-a`, `--all` | Include unnamed/empty slots |
| `-n N`, `--limit N` | Maximum rows to print |

**Example**
```bash
titan u9 npc-list runtime/NPC.FLX -r 9 -n 20
```

---

#### `u9 npc-show`

Print one NPC record's decoded fields.

```
titan u9 npc-show <file> <index> [-s]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to `runtime/NPC.FLX`, or a savegame file with `--save` |
| `index` | NPC record index — also the activity set index |
| `-s`, `--save` | Read the live array from a savegame file |

**Example**
```bash
titan u9 npc-show runtime/NPC.FLX 166
```

The output names the combat and movement behaviour, the active weapon
category and hit-sound material, lists any known spells, and shows the
routine's start and end times as clock times.

To see what that NPC actually does, feed the same index to
`titan u9 activity-show`.

---

#### `u9 npc-classes`

Group NPCs by combat behavior profile (shown with its name, for example
`49 thug`) and preview each group's members. The command name is retained for
compatibility with earlier Titan releases.

```
titan u9 npc-classes <file> [-s] [-m MEMBERS]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to `runtime/NPC.FLX`, or a savegame file with `--save` |
| `-s`, `--save` | Read the live array from a savegame file |
| `-m N`, `--members N` | Member names to preview per profile (default 8) |

**Example**
```bash
titan u9 npc-classes runtime/NPC.FLX -m 4
```

```
runtime/NPC.FLX -- 58 distinct combat behavior value(s)
               49 thug  x65   Shamino, Laszlo, Rand, Nameless, ...
             none (-1)  x58   Geoffrey, Captain Wolford, Bronwyn, Alara, ...
              34 human  x54   Amoranth, Aleena, Aidon, Emile, ...
```

The profile is a signed 32-bit value; `-1` means no combat behavior. It is not
an appearance or faction field.

---

#### `u9 npc-diff`

Compare the shipped NPC table against a savegame's live copy: which byte
offsets the engine writes, and which NPCs moved.

```
titan u9 npc-diff <file> <save_file> [-n LIMIT]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to the shipped `runtime/NPC.FLX` |
| `save_file` | Path to a savegame `processes.dat` or `u9game*.sav` |
| `-n N`, `--limit N` | Maximum moved NPCs to print |

**Example**
```bash
titan u9 npc-diff runtime/NPC.FLX savegame/processes.dat
```

```
  352 authored record(s) vs 512 live record(s)
  160 extra live slot(s), 29 named (runtime-spawned): Small Fish, Butterfly 3, ...
  5 NPC(s) moved:
      Avatar    region 9 98332,20480,0    ->  region 14 6110,9472,1746
      Dermot    region 9 60544,58819,2631 ->  region 9 60273,58746,2631
```

In the save examined, every NPC that walked landed exactly on a `highway.dat`
navigation point.

---

#### `u9 npc-csv`

Export the complete decoded NPC record plus lossless raw bytes.

```
titan u9 npc-csv <file> [-o OUTPUT] [-s] [-a]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to `runtime/NPC.FLX`, or a savegame file with `--save` |
| `-o PATH`, `--output PATH` | CSV output path |
| `-s`, `--save` | Read the live array from a savegame file |
| `-a`, `--all` | Include unnamed/empty slots |

**Examples**
```bash
titan u9 npc-csv runtime/NPC.FLX -o npc.csv
titan u9 npc-csv savegame/u9game1.sav --save -o npc_save1.csv
```

```
runtime/NPC.FLX -- wrote 351 NPC row(s) -> npc.csv
  113 columns; raw_hex carries the full 316-byte record
  Level codes outside -1..3: 42
  WARNING: 42 level code(s) marked out_of_range; see *_status columns
  WARNING: 7 health record(s) flagged; see health_status
  1 unnamed/blank slot(s) omitted; pass --all to include them
```

A save holds the live 512-slot array, so it yields more rows than the shipped
table: 393 named slots in one save examined, against 351 shipped.

The export includes stats, both flag sets, activity state, awareness settings,
equipment and attachment arrays, movement behavior, breath, proximity radii,
timers, activity-stack bytes, spell bytes, reserved and alignment cells, pool
linkage, and `raw_hex`. Each of the eight level cells leads with its interpreted
signed 32-bit code, followed by `status` (`out_of_range` or empty) and its
`0x`-prefixed raw bytes. Health, mana, and breath are each exported as their
three stored `u16` values plus raw bytes. `health_status` reports unreachable
no-combat-AI anomalies or values clamped on their first game write; it never
changes them. Each ID field is followed by a `*_name` column
(`combat_behavior_name`, `movement_behavior_name`, `active_weapon_category_name`,
`impact_material_name`), the routine times by `routine_start_clock` /
`routine_end_clock` (`HH:MM`), and `spellbook_flags_hex` by `known_spells`
(space-separated spell names). The command prints level and health warning
counts after export.
See
`reference/u9/npc/u9_npc_reference.md` for the exact column semantics and
offsets.

---

### Texture metadata commands

`static/sdInfo.flx`, `sdInfo16.flx` and `sdInfoC.flx` are per-texture metadata
tables, one beside each `bitmap*.flx` archive and **index-parallel** to it:
`sdInfo16.flx` entry *n* describes `bitmap16.flx` entry *n*.

Each used entry is a fixed 48-byte record giving frame-0 dimensions, the
largest frame's dimensions, the frame count and the mip level count — without
decoding any pixels. See `reference/u9/sdinfo/u9_sdinfo_reference.md`.

---

#### `u9 sdinfo-list`

List metadata records with dimensions, frame count and mip levels.

```
titan u9 sdinfo-list <file> [-a] [-n LIMIT]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to `static/sdInfo.flx`, `sdInfo16.flx` or `sdInfoC.flx` |
| `-a`, `--animated` | Only textures with more than one frame |
| `-n N`, `--limit N` | Maximum rows to print |

**Example**
```bash
titan u9 sdinfo-list static/sdInfo16.flx --animated -n 20
```

Flags textures whose frames differ in size, and those whose dimensions are not
powers of two.

---

#### `u9 sdinfo-show`

Print one texture's metadata record, decoded fields and raw dwords.

```
titan u9 sdinfo-show <file> <index>
```

| Argument | Description |
|----------|-------------|
| `file` | Path to a `static/sdInfo*.flx` table |
| `index` | Texture index — the same index as in the bitmap archive |

**Example**
```bash
titan u9 sdinfo-show static/sdInfo16.flx 512
```

Five of the twelve dwords are undecoded and are printed raw.

---

#### `u9 sdinfo-verify`

Cross-check a metadata table against its partner texture archive: same index
set, and agreement on max dimensions, frame count and mip levels.

```
titan u9 sdinfo-verify <file> <textures>
```

| Argument | Description |
|----------|-------------|
| `file` | Path to a `static/sdInfo*.flx` table |
| `textures` | Path to its partner `bitmap*.flx` archive |

**Example**
```bash
titan u9 sdinfo-verify static/sdInfoC.flx static/bitmapC.flx
```

```
  Same index set : yes
  Compared       : 6576 entries
  max dimensions : 6576/6576 (100.0%)
  frame count    : 6576/6576 (100.0%)
  mip levels     : 6576/6576 (100.0%)
```

Exits non-zero if any check falls short, so it works as a data-integrity gate.

---

### Text commands

`static/text.flx` and `static/misctext.flx` hold the game's writing. Both store
one NUL-terminated UTF-16LE string per FLX entry — no header, no length prefix.

`misctext.flx` is a flat list of 340 interface strings. `text.flx` holds 7,390
lines of conversation grouped into 266 blocks by `BEGIN FILE` markers naming
external analysis data; 90% of those names are NPCs, the rest are places. See
`reference/u9/text/u9_text_reference.md`.

---

#### `u9 text-list`

Print strings, optionally just one source block.

```
titan u9 text-list <file> [-b BLOCK] [-m] [-n LIMIT]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to `static/text.flx` or `static/misctext.flx` |
| `-b NAME`, `--block NAME` | Only this named block, e.g. `Raven` (case and extension ignored) |
| `-m`, `--markers` | Include the `BEGIN FILE` markers |
| `-n N`, `--limit N` | Maximum lines to print |

**Example**
```bash
titan u9 text-list static/text.flx -b Dermot
```

---

#### `u9 text-blocks`

List the source-file blocks and their line counts.

```
titan u9 text-blocks <file> [-s] [-n LIMIT]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to `static/text.flx` |
| `-s`, `--by-size` | Order by line count, largest first |
| `-n N`, `--limit N` | Maximum blocks to print |

**Example**
```bash
titan u9 text-blocks static/text.flx --by-size -n 10
```

```
static/text.flx -- 266 block(s), 7390 line(s)
 Marker   Lines  Name
   4676     470  Raven
   1453     165  LordBritish
```

On `misctext.flx` it reports that the archive carries no markers rather than
returning nothing.

---

#### `u9 text-search`

Find strings containing a substring, showing which block each belongs to.

```
titan u9 text-search <file> <needle> [-c] [-n LIMIT]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to `static/text.flx` or `static/misctext.flx` |
| `needle` | Substring to look for |
| `-c`, `--case-sensitive` | Match case exactly |
| `-n N`, `--limit N` | Maximum matches to print |

**Example**
```bash
titan u9 text-search static/text.flx "Guardian" -n 20
```

Markers are skipped, so searching for a path fragment returns nothing.

---

#### `u9 text-export`

Export an archive to CSV: index, block, marker flag, text.

```
titan u9 text-export <file> [-o OUT.csv]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to `static/text.flx` or `static/misctext.flx` |
| `-o FILE`, `--output FILE` | Output CSV path (default: `<file>_text.csv`) |

**Example**
```bash
titan u9 text-export static/text.flx -o text.csv
```

Also works on the joke-dialect copies (`Tbrk.*`, `Mbrk.*`).

---

#### `u9 text-import`

Rebuild a text archive with the texts from an edited `text-export` CSV, for
example to translate the game.

```
titan u9 text-import <file> <CSV> [-o OUTPUT]
```

| Argument | Description |
|----------|-------------|
| `file` | The original archive: `text.flx`, `misctext.flx`, `Tbrk.*` or `Mbrk.*` |
| `CSV` | The edited CSV; only the `index` and `text` columns are read |
| `-o PATH`, `--output PATH` | Output archive (default: `<stem>_imported<ext>` beside the original) |

Rows may cover every entry or only the ones you changed; entries without a row
keep their text. The slot count, unused slots and entry numbering are kept, so
conversation keys still find the right lines. The source-file marker lines
(`... : BEGIN FILE`) must stay unchanged. Text is stored as UTF-16, so any
character is accepted, but the command warns about characters beyond Latin-1
because the game's fonts may not draw them. The CSV may be saved with or
without a UTF-8 byte-order mark. Every changed entry is read back from the
new archive before it is written.

**Example: translating with a dialect slot**
```powershell
titan u9 text-export static\Mbrk.ns -o mbrk.csv
# edit the text column, then:
titan u9 text-import static\Mbrk.ns mbrk.csv -o static\Mbrk.ns.new
```
Replace `Mbrk.ns` (and likewise `Tbrk.ns`, `Tnbrk.ns`) with the new files and
set `Language=Ns` in `Options.ini` to show them; English stays untouched.

---

#### `u9 text-keys-info`

Summarize `static/text.dat`, the table the game uses to find a `text.flx` line
from a `"<speaker> : <line>"` key. With `--text`, also check every target
index and recover each item's key.

```
titan u9 text-keys-info <file> [-t TEXT.FLX] [--npcs NPC.FLX] [-s NAME ...]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to `static/text.dat` |
| `-t FILE`, `--text FILE` | Path to `static/text.flx`, to check targets and recover keys |
| `--npcs FILE` | Path to `runtime/NPC.FLX`; its record names are the speakers the game uses |
| `-s NAME`, `--speaker NAME` | Extra speaker name to try when recovering keys (repeatable) |

**Example**
```bash
titan u9 text-keys-info static/text.dat -t static/text.flx --npcs runtime/NPC.FLX
```

```
static/text.dat -- 7649 bucket(s), 7656 item(s)
  empty buckets     : 2773
  longest chain     : 6
  trailing bytes    : 0
  reachability      : reachable=7656
  text references   : valid=7656
  shared targets    : 0
  lines without key : 0
  reconstructed keys: file_marker=266, npc_name=7018, ui_prefix=311, unresolved=61
```

A key is counted as recovered only when it reproduces both the item's bucket
and its stored CRC. The game builds keys as an NPC record's name or the
constant `UI`, then `" : "` and the line. With `--npcs`, Titan tries `UI`, the
record names, and any `--speaker` names. Without it, the line's own block
name, `UI`, a few observed record names, `--speaker` names, and every other
block name stand in, which leaves 142 unresolved instead of 61. File markers
are keyed as `C:` plus the marker text.

---

#### `u9 text-key-lookup`

Look up one key exactly as the game does, and show the selected item.

```
titan u9 text-key-lookup <file> <key> [-t TEXT.FLX]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to `static/text.dat` |
| `key` | Full key, e.g. `'Avatar : Farewell.'` |
| `-t FILE`, `--text FILE` | Path to `static/text.flx`, to print the line |

**Example**
```bash
titan u9 text-key-lookup static/text.dat "Avatar : Farewell." -t static/text.flx
```

```
static/text.dat -- key 'Avatar : Farewell.'
  bucket 5853  crc 0x57bdb75f
  item 5853:1 at 0x16dd8 -> text index 873
  text: Farewell.
```

Exits with status 1 when the key is not found.

---

#### `u9 text-keys-export`

Export every stored item to CSV, one row per item in file order.

```
titan u9 text-keys-export <file> [-t TEXT.FLX] [--npcs NPC.FLX] [-s NAME ...] [-o OUT.csv]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to `static/text.dat` |
| `-t FILE`, `--text FILE` | Path to `static/text.flx`, to check targets and recover keys |
| `--npcs FILE` | Path to `runtime/NPC.FLX`; its record names are the speakers the game uses |
| `-s NAME`, `--speaker NAME` | Extra speaker name to try when recovering keys (repeatable) |
| `-o FILE`, `--output FILE` | Output CSV path (default: `<file>_keys.csv`) |

**Examples**
```bash
titan u9 text-keys-export static/text.dat -o text_keys.csv
titan u9 text-keys-export static/text.dat -t static/text.flx \
  --npcs runtime/NPC.FLX -o text_keys.csv
```

```
static/text.dat -- wrote 7656 row(s) -> text_keys.csv
  verified keys: 7595, unresolved: 61
```

Without `--text` and `--npcs`, `key_status` is `not_checked`. With both, Titan
recovers 7,595 of 7,656 retail keys.

Columns: `bucket`, `position`, `offset`, `stored_hash`, `stored_crc_hex`,
`text_index`, `reachability` (`reachable`, `unreachable_hash_mismatch`,
`shadowed_by_earlier_item`), `text_reference_status` (`valid`, `empty_slot`,
`out_of_range`, `not_checked`), `items_sharing_text_index`, `key_status`
(`verified`, `unresolved`, `not_checked`), `key_method` (`npc_name`,
`ui_prefix`, `file_marker`, `block_speaker`, `other_speaker`), `speaker`,
`key`, `text`.

---

### Authoring-tool colour tables (optional; not loaded by the game)

These four `static/` files were written by the authoring tool's palette tools.
**The retail game never loads them**; Titan reads them as historical data only
and does not use them for rendering. See the
[format reference](reference/u9/palette/u9_color_tables_reference.md).

#### `u9 shade-info`

Summarize `shade.tbl` (32 light levels × 256 palette indices) or
`shadegry.tbl` (four 16-step ramps and a 256-entry red tint). The two are told
apart by their fixed sizes, 8,192 and 320 bytes.

```
titan u9 shade-info <file> [-p ANKH.PAL]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to `static/shade.tbl` or `static/shadegry.tbl` |
| `-p FILE`, `--palette FILE` | Path to `static/ankh.pal`, to show colours |

**Example**
```bash
titan u9 shade-info static/shade.tbl -p static/ankh.pal
```

```
static/shade.tbl -- authoring-tool file; the retail game never loads it
  layout            : 32 light levels x 256 palette indices
  filler index      : 17 203,65,227
  shaded levels     : 16..31
  filler anomalies  : 0
```

---

#### `u9 shade-csv`

Export every cell to CSV: `section`, `position`, `source_index`,
`output_index`, `cell_kind` (`filler`, `shaded`, `ramp_step`, `translation`),
`source_rgb`, `output_rgb`.

```
titan u9 shade-csv <file> [-p ANKH.PAL] [-o OUT.csv]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to `static/shade.tbl` or `static/shadegry.tbl` |
| `-p FILE`, `--palette FILE` | Path to `static/ankh.pal`, to add RGB columns |
| `-o FILE`, `--output FILE` | Output CSV path (default: `<file>_shade.csv`) |

**Example**
```bash
titan u9 shade-csv static/shade.tbl -p static/ankh.pal
```

---

#### `u9 color-cube-info`

Summarize `rgbccube.dat` or `yiqccube.dat`: a 1,024-byte palette followed by
an octree of candidate palette indices.

```
titan u9 color-cube-info <file> [-p ANKH.PAL]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to `static/rgbccube.dat` or `static/yiqccube.dat` |
| `-p FILE`, `--palette FILE` | Path to `static/ankh.pal`, to compare the stored palette |

**Example**
```bash
titan u9 color-cube-info static/rgbccube.dat -p static/ankh.pal
```

---

#### `u9 color-cube-lookup`

Show the palette index the tool's colour match picks for one colour.

```
titan u9 color-cube-lookup <file> <red> <green> <blue> [-m rgb|yiq]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to `static/rgbccube.dat` or `static/yiqccube.dat` |
| `red`, `green`, `blue` | Colour components, 0–255 |
| `-m`, `--metric` | `rgb` or `yiq` (default: `yiq` when the file name contains `yiq`, else `rgb`) |

**Example**
```bash
titan u9 color-cube-lookup static/rgbccube.dat 200 40 40
```

```
static/rgbccube.dat -- colour (200, 40, 40), metric rgb
  leaf at 0x1920, depth 4, cube (192, 32, 32) size 16
  candidates: 35
  chosen index 35 = (203, 34, 23)
```

---

#### `u9 color-cube-csv`

Export every tree node in stored order: `order`, `offset`, `depth`, `path`,
`kind`, `cube_red`, `cube_green`, `cube_blue`, `cube_size`, `count`,
`candidates`.

```
titan u9 color-cube-csv <file> [-o OUT.csv]
```

**Example**
```bash
titan u9 color-cube-csv static/yiqccube.dat
```

---

### Save integrity commands

#### `u9 save-browse`

Open a U7/U8-style save browser with plain integrity findings, paged searchable
maps/NPCs/activities, archive members, hex inspection, and JSON/CSV exports.
Details retain the complete checker evidence. Findings and overall loading
advice come from the shipped `titan/u9/resources/save_wording.json`, keyed by
check ID and severity; map names include development/test qualifications.
Missing original map files leave a comparison note without raising the result;
actual map differences and integrity problems still do. Warning advice gives
the backup, try, recover and share-report path. Errors or unsafe results prohibit
trying the save, including advice on otherwise harmless findings.

```powershell
titan u9 save-browse [SOURCE] [--game-dir DIR] [--slot N]
                     [--static DIR] [--fixed-reference DIR] [-o DIR] [--report]
```

A folder checks the current working selection; an explicit `.sav` file checks
that archive independently, with loose-file custody N/A. `--slot` applies only
to folders. Without SOURCE the browser offers a save picker. Missing `start.dat`
shows “No save selected”; damaged existing selectors remain errors. Refresh
rereads selection unless `--slot` was explicit.

`--report` writes an offline HTML report without interactive prompts. The report
includes plain findings, Details expanders, Copy report, and complete JSON.
Interactive backups copy the selected archive and all current top-level loose
files, including `start.dat`, into a fresh `u9-save-slot-N-<UTC timestamp>` folder
with a verified manifest. Historical archives' loose files are identified as
today's working snapshot. Extracting a save creates a separate inspection copy.
Earlier exports and backups are preserved; source data cannot be an output.

```powershell
titan u9 save-browse --game-dir C:\Ultima\Ultima9
titan u9 save-browse C:\archives\u9game4.sav --static C:\Ultima\Ultima9\static --report -o C:\reports\u9
```

---

#### `u9 save-check`

Verify the selected save archive, its extracted working files, nonfixed/fixed
allocator structure, every serialized item handle's target arena/slot, and
fixed-file compatibility. The terminal display keeps custody, structure, and
compatibility as separate verdicts. It leads with a plain-language assessment,
lists distinct actionable problems and next steps before supporting evidence,
and separates informational confirmations from problems. Duplicate archive and
loose-file findings are grouped in the terminal display; `--output` retains every
finding in the complete machine-readable report.

Failed or uncertain handle targets include decoded slot evidence: handle IDs,
arena/map, heap offset, slot, page origin, local XYZ, type, quaternion words,
status flags, and allocation state. The terminal displays at most eight target
records per problem; JSON contains every record and also includes world XYZ and
numeric status. Fields decoded from a non-live slot may be stale allocator bytes
or zeros and describe physical contents, not a proven former object.

```
titan u9 save-check <install-or-savegame-dir> [--slot N] [--static DIR]
                    [--fixed-reference DIR] [--partial] [--output REPORT.json]
```

| Option | Description |
|--------|-------------|
| `--slot N` | Check a slot explicitly instead of the slot selected by `start.dat` |
| `--static DIR` | Directory containing the installed `fixed.<map>` files |
| `--fixed-reference DIR` | Trusted creation-time fixed files for byte-identity comparison. This may be the same path as `--static` when the save is known to belong to that installation |
| `--partial` | Treat omitted files as an intentional forensic subset, while checking every supplied artifact |
| `--output FILE` | Also write hashes, artifact statistics, verdicts, and findings as JSON |

Exit codes are `0` pass, `1` warnings, `2` errors, and `3` fatal findings.

**Examples**
```powershell
titan u9 save-check C:\Ultima\Ultima9 `
  --fixed-reference C:\Ultima\Ultima9\static `
  --output C:\temp\u9-integrity.json

titan u9 save-check D:\cases\broken-save --slot 631 --partial `
  --static D:\cases\broken-save `
  --fixed-reference C:\Ultima\Ultima9\static
```

---

### Static world commands

`static/fixed.<region>` holds U9's immovable objects — trees, buildings,
terrain clutter — one file per region. It is the static counterpart to
`runtime/nonfixed.<region>`; together they are the whole map.

The two formats are close siblings with three differences that matter: the
header is `0x20 + 4*w*h` rather than `36 + 4*w*h`, the row-major table starts
four bytes earlier, and an object's rotation is four `int16` components rather
than three plus a flags word. See
`reference/u9/fixed/u9_fixed_reference.md`.

---

#### `u9 fixed-info`

Summarize one region: chunk grid, page count and object total.

```
titan u9 fixed-info <file>
```

**Example**
```bash
titan u9 fixed-info static/fixed.22
```

---

#### `u9 fixed-chunks`

List populated chunks with grid position, base coordinate, page and object
counts.

```
titan u9 fixed-chunks <file> [-g] [-n LIMIT]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to a `static/fixed.<region>` file |
| `-g`, `--by-grid` | Order by grid position rather than table slot |
| `-n N`, `--limit N` | Maximum rows to print |

**Example**
```bash
titan u9 fixed-chunks static/fixed.9 --by-grid -n 20
```

The `Slot` and `Grid` columns differ, which is the point: the table is not in
row-major order.

---

#### `u9 fixed-objects`

List the immovable objects, optionally restricted to one chunk or one type.

```
titan u9 fixed-objects <file> [-c X,Y] [-t TYPE] [--typenames TYPENAME.FLX] [-n LIMIT]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to a `static/fixed.<region>` file |
| `-c X,Y`, `--chunk X,Y` | Restrict to one chunk by grid coordinate |
| `-t N`, `--type N` | Only objects of this type index |
| `--typenames FILE` | Path to `static/TYPENAME.FLX` — adds a `Name` column |
| `-n N`, `--limit N` | Maximum rows to print |

**Example**
```bash
titan u9 fixed-objects static/fixed.9 -c 14,14 --typenames static/TYPENAME.FLX
```

Positions are world coordinates: the chunk's base plus the object's offset.

---

#### `u9 fixed-types`

Report which object types a region uses, most common first.

```
titan u9 fixed-types <file> [--typenames TYPENAME.FLX] [-n LIMIT]
```

**Example**
```bash
titan u9 fixed-types static/fixed.9 --typenames static/TYPENAME.FLX -n 20
```

Only about a quarter of static object types carry a display name, so most rows
show a bare type index.

---

#### `u9 texture-import`

Replace one texture frame, or a batch of numbered frames, with same-size PNGs.
Each image is encoded the way that frame already was — BC1, RGB565, RGBA5551,
8-bit paletted, ALPHA_8, or ALPHA_INTENSITY_44 — and spliced in place, so the
entry keeps its exact length and every undecoded header field is preserved.

```
titan u9 texture-import <archive> <entry_id> <image.png> [--frame N] [-p ankh.pal] [-o OUT.flx]
titan u9 texture-import <archive> <entry_id> --frames-dir <directory> [-p ankh.pal] [-o OUT.flx]
```

| Argument | Description |
|----------|-------------|
| `archive` | `bitmap16.flx`, `bitmapsh.flx`, `bitmapC.flx`, `Texture8.<region>`, or `texture16.<region>` |
| `entry_id` | Entry to replace |
| `image.png` | One PNG; omit when using `--frames-dir` |
| `--frame N` | Frame index for the single-image workflow (default 0) |
| `--frames-dir DIR` | Batch-import `N.png`, mapping `N` to that existing frame index |
| `-p FILE`, `--palette FILE` | `static/ankh.pal` — found automatically when it sits beside the archive; pass this to override |
| `-o FILE`, `--output FILE` | Output archive (default: `<stem>_patched.flx`) |

**Example**
```bash
titan u9 texture-export static/bitmapC.flx 1 -o work/
# edit work/texture_00001_frame_000_mip_00.png
titan u9 texture-import static/bitmapC.flx 1 work/texture_00001_frame_000_mip_00.png -o bitmapC.flx

# Replace existing frames from sourceframes/0.png, sourceframes/1.png, ...
titan u9 texture-import static/bitmapC.flx 1 --frames-dir sourceframes -o bitmapC.flx
```

Batch PNG names must consist only of a decimal frame index and `.png` (the
extension is case-insensitive). Missing indices are allowed, making partial
batch replacement possible. Every named index must already exist; this command
does not add frames or enlarge the texture entry. All images are validated and
encoded before the output archive is written.

RGB565, 8-bit paletted, ALPHA_8, and ALPHA_INTENSITY_44 round-trip losslessly
from Titan-decoded pixels. BC1 is lossy by construction (2.77 RMSE mean on real
frames). Mip levels are regenerated, so a patched entry is not byte-identical
to the original even when the base image is unchanged.

The three archives are the game's texture-quality tiers: replacing a texture in
one leaves the other two holding the old image.

---

**Palettes and format tables are found automatically.** Every command that
reads or writes texture data looks beside the archive for two companions
the game keeps there, and reports which it used:

* `ankh.pal` -- without it, 8-bit paletted frames decode as scrambled greyscale
  rather than failing, because the palette is ordered by hue and not by
  brightness.
* the matching `sdInfo` archive (`bitmapsh.flx` / `sdInfo.flx`, `bitmap16.flx` /
  `sdInfo16.flx`, `bitmapC.flx` / `sdInfoC.flx`) -- it carries the engine's
  pixel-format selector, which is the only thing separating the three
  one-byte-per-texel formats. Without it the reader falls back to a frame-flag
  heuristic that cannot distinguish `ALPHA_8` from `ALPHA_INTENSITY_44`, and 42
  frames decode as flat masks.

Pass `-p` only when the archive has been copied away from `static/`, or to
supply a different palette.

### FLX packing commands

U9's FLX container can be written as well as read, so an archive can be
unpacked, edited and packed back. This covers the **container only**: entry
payloads pass through byte-for-byte, which is all that archives of opaque blobs
(`text.flx`, `BOOKS-EN.FLX`, `sappear.flx`, `TYPENAME.FLX`) need. Re-encoding a
*decoded* texture or model back into an entry has no implementation — see
`reference/u9/flx/u9_flx_container_reference.md`.

Round-tripping all 25 shipped archives gives 19 byte-identical, 6
content-equivalent, 0 broken. The six differ only by dropping bytes no
directory entry points at.

---

#### `u9 flx-pack`

Build an archive from a directory of `NNNNN.bin` entry files — the naming
`flx-extract-all` produces, so the two compose directly.

```
titan u9 flx-pack <directory> <output.flx> [-c COUNT] [--comment TEXT]
```

| Argument | Description |
|----------|-------------|
| `directory` | Directory of `NNNNN.bin` files; anything else is ignored |
| `output.flx` | Output archive path |
| `-c N`, `--count N` | Directory slot count (default: smallest that fits) |
| `--comment TEXT` | ASCII comment, max 76 bytes |

**Example**
```bash
titan u9 flx-extract-all static/misctext.flx -o unpacked/
titan u9 flx-pack unpacked/ misctext.flx --count 348
```

**Pass `--count` when rebuilding a real archive.** Shipped archives
over-allocate slots heavily — `sappear.flx` declares 8,000 for 3,764 entries —
and without it the count is inferred from the highest index present, which will
not match the original.

---

#### `u9 flx-repack`

Rebuild an archive in place, optionally swapping entries, and verify the
result.

```
titan u9 flx-repack <file> [-o OUT.flx] [-r DIR]
```

| Argument | Description |
|----------|-------------|
| `file` | An existing U9 FLX archive |
| `-o FILE`, `--output FILE` | Output path (default: `<stem>_repacked.flx`) |
| `-r DIR`, `--replace DIR` | Directory of `NNNNN.bin` files to swap in |

**Example**
```bash
titan u9 flx-repack static/TYPENAME.FLX -o out.flx
titan u9 flx-repack static/misctext.flx -r edited/ -o patched.flx
```

With no `--replace` this is a self-check: it reports whether the rebuild is
byte-identical and whether the contents match, and exits non-zero if the
contents ever differ. The slot count is always preserved.

---

### Book and sign commands

`static/BOOKS-EN.FLX` holds every readable object in U9 that is not spoken
dialogue — books, scrolls, signs, plaques, banners and quest note strings.
460 of its 4,096 slots are used.

Each entry is a length-prefixed title and body. The text is **single-byte**,
not the UTF-16LE used by `text.flx`. Bodies carry a backtick markup: `` `f1 ``
to `` `f5 `` select a font, `` `p `` breaks a page. See
`reference/u9/books/u9_books_reference.md`.

---

#### `u9 books-list`

List the books, scrolls and signs in the archive.

```
titan u9 books-list <file> [-s] [-n LIMIT]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to `static/BOOKS-EN.FLX` |
| `-s`, `--by-size` | Order by body size, largest first |
| `-n N`, `--limit N` | Maximum rows to print |

**Example**
```bash
titan u9 books-list static/BOOKS-EN.FLX --by-size -n 10
```

Entry 161 is marked `[embedded document]`: the shipped archive has a word
processor file there in place of its text.

---

#### `u9 books-show`

Print one book's text, by id or by name. Multi-page books are printed with
page markers.

```
titan u9 books-show <file> [-i ID] [-b NAME]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to `static/BOOKS-EN.FLX` |
| `-i N`, `--id N` | Book id as shown by `books-list` (default 1) |
| `-b NAME`, `--name NAME` | Look the book up by name instead |

**Example**
```bash
titan u9 books-show static/BOOKS-EN.FLX -b "History of Britannia"
```

---

#### `u9 books-search`

Find books whose text or title contains a substring, showing the matching
passage in context.

```
titan u9 books-search <file> <needle> [-c] [-n LIMIT]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to `static/BOOKS-EN.FLX` |
| `needle` | Substring to look for |
| `-c`, `--case-sensitive` | Match case exactly |
| `-n N`, `--limit N` | Maximum matches to print |

**Example**
```bash
titan u9 books-search static/BOOKS-EN.FLX "Guardian"
```

---

#### `u9 books-export`

Export the archive to CSV: id, index, name, byte count, page count, fonts used
and the markup-stripped text.

```
titan u9 books-export <file> [-o OUT.csv]
```

**Example**
```bash
titan u9 books-export static/BOOKS-EN.FLX -o books.csv
```

---

### Terrain commands

`static/terrain.<region>` is the ground surface under a U9 region — a height
map, one file per region, alongside that region's `static/fixed` and
`runtime/nonfixed`.

The region is a grid of 16×16-point **tiles**, each covering 8×8 world
coordinates, and each tile names a **chunk** of 256 packed 32-bit points.
Chunks are shared: a quarter of tiles point at a chunk another tile also uses,
which is how flat expanses are stored once. The header includes a signed water
level, floating-point wave amplitude and raw region flags. Each point packs a
12-bit height, hole flag, two-bit UV quarter-turn, quad split direction, 5-bit
animation frame and 10-bit ground texture index. The library can construct a
region, serialize an unchanged file byte-identically, redirect tiles and
replace validated points/chunks while preserving shared-chunk semantics and
trailing stale data. See
`reference/u9/terrain/u9_terrain_reference.md`.

---

#### `u9 terrain-info`

Summarize one region: environment header, point and tile grids, chunk sharing
and height range.

```
titan u9 terrain-info <file>
```

**Example**
```bash
titan u9 terrain-info static/terrain.9
```

Reports trailing slack when a file carries stale chunks past the last one its
header declares, and identifies the four unused region slots that are a bare
header and nothing else.

---

#### `u9 terrain-tiles`

Print the tile grid as the chunk index each tile refers to.

```
titan u9 terrain-tiles <file>
```

**Example**
```bash
titan u9 terrain-tiles static/terrain.9
```

Repeated indices across the grid are chunk sharing, not an error.

---

#### `u9 terrain-chunk`

Dump one chunk's 16×16 points as a grid.

```
titan u9 terrain-chunk <file> [-i INDEX | -t X,Y] [-f FIELD]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to a `static/terrain.<region>` file |
| `-i N`, `--index N` | Chunk index to dump (default 0) |
| `-t X,Y`, `--tile X,Y` | Dump the chunk that tile (X, Y) uses instead |
| `-f F`, `--field F` | `height` (default), `texture`, `frame`, `hole`, `swap`, `mirror`, `uv-rotation`, `split`, `spare` or `raw` |

**Example**
```bash
titan u9 terrain-chunk static/terrain.22 -t 1,1 -f height
```

---

#### `u9 terrain-textures`

Report which ground textures a region paints with, most used first.

```
titan u9 terrain-textures <file> [--sdinfo sdInfo16.flx] [-n LIMIT]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to a `static/terrain.<region>` file |
| `--sdinfo FILE` | Path to a matching `static/sdInfo*.flx` — adds size and frame-count columns |
| `-n N`, `--limit N` | Maximum textures to print |

**Example**
```bash
titan u9 terrain-textures static/terrain.9 --sdinfo static/sdInfo16.flx -n 20
```

Texture indices address the active `static/bitmapsh.flx` or `bitmap16.flx`,
index-parallel to the `sdInfo` archive of the same width. Counts cover the placed point grid:
shared chunks count once per tile placement, while unreferenced chunk templates
do not count.

---

#### `u9 terrain-heightmap`

Render a region's height map to a greyscale PNG, black at the region's lowest
point and white at its highest.

```
titan u9 terrain-heightmap <file> [-o OUT.png] [-s SCALE]
```

| Argument | Description |
|----------|-------------|
| `file` | Path to a `static/terrain.<region>` file |
| `-o FILE`, `--output FILE` | Output PNG path |
| `-s N`, `--scale N` | Nearest-neighbour magnification |

**Example**
```bash
titan u9 terrain-heightmap static/terrain.9 -o britannia.png
```

---

#### `u9 terrain-export`

Export every point of a region to CSV: region and tile coordinates, chunk
index, height, hole, UV swap/mirror and rotation, split and spare flags, frame,
texture and the raw word.

```
titan u9 terrain-export <file> [-o OUT.csv]
```

**Example**
```bash
titan u9 terrain-export static/terrain.9 -o terrain_9.csv
```

---

#### `u9 map-render`

Render one complete terrain region as a textured bird's-eye PNG. Texture
frames are decoded through the matching palette and `sdInfo` format selectors;
UV quarter-turns, holes and world-scale hillshade are applied. Optional
matching `fixed.<region>` and `nonfixed.<region>` files add distinct static and
authored-runtime object markers with bounds and chunk-alignment checks. An
optional model-aware layer resolves fixed types through `TYPES.DAT`, uses the
direct nonfixed `mesh_index`, and draws each rotated/scaled `sappear.flx` mesh
as textured, depth-tested triangles with `--objects`, or draws its bounding-box
footprint with `--object-footprints`. Footprints default to outline rendering and an
embedded key; repeatable type/model filters and a fixed/nonfixed source filter
make dense regions inspectable without discarding full resolution evidence.
The map-wide water surface uses the terrain header's signed `water_level` and
tiles `bitmap16.flx` entry 49 above terrain triangles at or below that raw Z.

```
titan u9 map-render <terrain> [--textures bitmap16.flx]
  [--fixed fixed.N] [--nonfixed nonfixed.N]
  [--objects] [--object-lod N]
  [--object-footprints] [--models sappear.flx] [--types TYPES.DAT]
  [--object-source all|fixed|nonfixed]
  [--object-type ID ...] [--object-model ID ...]
  [--object-footprint-style outline|fill]
  [--object-legend | --no-object-legend]
  [-p ankh.pal] [--sdinfo sdInfo16.flx]
  [--resolution full|75|50|25] [--pixels-per-cell 1..32]
  [--hillshade | --no-hillshade]
  [--water | --no-water] [--water-frame N]
  [--fixed-markers | --no-fixed-markers]
  [--nonfixed-markers | --no-nonfixed-markers]
  [--include-unlinked-nonfixed] [-o OUT.png]
```

`bitmap16.flx`, `ankh.pal` and `sdInfo16.flx` are found automatically when
they sit beside the terrain file. With `--objects` or `--object-footprints`, `sappear.flx`
and the `TYPES.DAT` needed by fixed objects are discovered there as well. The
command also writes a JSON report beside
the PNG containing texture-decode coverage, hole count, object bounds,
chunk-position mismatches, unlinked nonfixed allocations, incomplete allocator
chunks, model-resolution counts, and missing or malformed model IDs. It also
separates all resolved footprints from those displayed or filtered out, lists
the displayed model IDs, and records every active footprint option, along with
the water level, wave-amplitude field,
selected frame, and visible water cells/pixels. Missing textures are shown as
magenta diagnostic tiles and listed in that report; Titan does not synthesize
replacement ground.

`--resolution full` uses 28 pixels per terrain cell, producing a
28,672x28,672 Region 9 image; the default, `25`, uses 7. The `75`, `50`, and `25` presets use 21, 14, and
7 pixels per cell, producing 21,504x21,504, 14,336x14,336, and 7,168x7,168
Region 9 images. An explicit `--pixels-per-cell` value overrides the preset.

`--objects` uses an orthographic direct-overhead Z buffer. It flattens model
limb hierarchies, applies each placement's quaternion and scale, samples the
authored material frame, and tests object pixels against terrain, water and
other objects. The JSON reports selected/drawn placements, distinct drawn
models, considered/visible triangles, pixel writes, and missing model texture
frames. LOD 0 is the default because many U9 models do not carry every lower
detail level. Perfectly vertical faces have no area in this overhead view;
use `u9 map-export-glb` when full 3D inspection is required.

**Example**

```bash
titan u9 map-render static/terrain.9 --fixed static/fixed.9 \
  --nonfixed runtime/nonfixed.9 --object-footprints \
  --object-source fixed --object-model 561 --object-footprint-style fill \
  --pixels-per-cell 2 -o britannia_model_561.png
```

`--object-type` and `--object-model` may each be repeated; when both are
present an object must match both filters. `--object-type` tests the stored
type index in either object source. Empty filter lists mean all IDs. The legend
reports exact fixed, indexed-nonfixed and included-unlinked counts plus the
resolved/shown/filtered totals. Use `--no-object-legend` for clean downstream
compositing.

The renderer uses original raw U9 coordinates: 128 X/Y units per terrain
cell and four Z units per terrain height unit. `--flip-y` is enabled by default
to match the verified presentation transform; use
`--no-flip-y` to retain increasing U9 Y in increasing image rows.

Water is enabled by default. `--water-frame` selects one of water texture 49's
16 stored frames for a static map; it does not claim a gameplay animation
speed. `--no-water` retains a ground/seabed diagnostic render. Shoreline
coverage is depth-tested per output pixel against the terrain's selected
triangles, and terrain holes expose the lower water surface as separate meshes
do in the functioning editor. Local type-3030 water-marker reshaping and wave
animation are not applied yet.

Indexed nonfixed entities are cyan. Allocated records absent from the spatial
index are excluded by default because their lifecycle meaning is unresolved;
`--include-unlinked-nonfixed` draws them in gold. These positions are authored
placements. Moving actors may have different live positions held in memory,
so a savegame `nonfixed.N` overlay must not be read as an exact live-actor map.

Model footprints use the model header's full 3D bounds, transform all eight
corners by the placement quaternion and nonfixed scale properties, then draw
the convex X/Y hull beneath the optional anchor marker. Fixed footprints are
orange-red, indexed nonfixed footprints are cyan, and explicitly included
unlinked footprints are gold. Use `--no-fixed-markers --no-nonfixed-markers`
for a footprint-only diagnostic.

---

#### `u9 map-atlas`

Discover every `terrain.N` in a static directory, pair matching `fixed.N` and
runtime `nonfixed.N` files case-insensitively, and render a labelled contact
sheet plus one full PNG per region. Regions are sorted by numeric ID; Titan
does not infer geographic adjacency from those IDs.

```
titan u9 map-atlas <static-directory> [--runtime runtime-directory]
  [--region ID ...] [--textures bitmap16.flx]
  [--columns N] [--thumbnail-size N]
  [--resolution full|75|50|25] [--pixels-per-cell 1..32]
  [--cell-grid] [--tile-grid] [--tile-coordinates] [--chunk-labels]
  [--objects] [--object-lod N]
  [--object-footprints] [--models sappear.flx] [--types TYPES.DAT]
  [--strict] [-o OUTPUT-DIRECTORY] [--metadata atlas.json]
```

The default output directory is `<data folder>/u9/exports/map-atlas/`. It contains `atlas.png`,
`atlas.json`, and `regions/region_NNN.png`. The JSON manifest retains every
source path, render option, region name and dimensions, water/object/texture
diagnostic, and any per-region error. By default a malformed region becomes a
labelled error card so the rest of a large batch survives; `--strict` stops on
the first error. Repeat `--region` to make a focused atlas. The water,
hillshade, textured-object, marker, unlinked-nonfixed, footprint, filter, and Y-axis options
match `u9 map-render`.

Full region previews default to 28 pixels per terrain cell. Britannia's
1024x1024 cell grid therefore writes as 28,672x28,672 pixels; each 16x16-cell
tile/chunk-placement boundary remains aligned at an exact 448-pixel interval.
The contact-sheet card size is independent and remains 224 pixels by default.
Use `--pixels-per-cell` to select a smaller preview scale for exploratory
batches. The manifest records the chosen value under
`layout.pixels_per_cell`. A 28,672-pixel RGBA render requires several GiB of
working memory even when its compressed PNG is much smaller.
The equivalent named scales are `--resolution full`, `75`, `50`, and `25` (the
default), mapping to 28, 21, 14, and 7 pixels per cell. `--pixels-per-cell` remains an
explicit override.
The contact-sheet title and enabled grid legend entries wrap to the available
sheet width, so focused one-column atlases do not clip their header text.

Grid annotations are independent and disabled by default. `--cell-grid` draws
cyan boundaries around individual terrain cells. `--tile-grid` draws magenta
boundaries around each 16x16-cell tile placement; this is also the physical
footprint of the terrain chunk selected by that tile. `--tile-coordinates`
writes both the stored tile coordinate (`Ttile_x,tile_y`) and its first covered
cell (`Ccell_x,cell_y`) in green at the tile's top-left. Thus
`T63,0 / C1008,0` covers X cells 1008..1023 and ends at boundary 1024. The
values remain stored coordinates when `--flip-y` changes screen position.
`--chunk-labels` writes the selected stored chunk record ID in gold at the tile
centre; it is an ID such as `5158`, not a coordinate or count. Contact cards
state both dimensions, for example `1024x1024 cells = 64x64 tiles`. Cell lines
and tile coordinates require `--pixels-per-cell 4` or greater, and chunk labels
need at least 2. The 28-pixel default retains substantially more of each source
texture and grid interior.
On heavily downscaled contact-sheet cards only the coarser tile grid can remain
legible; the full `regions/region_NNN.png` previews retain all requested detail.
The manifest records each switch, spacing, colour, and label meaning.

**Example**

```powershell
titan u9 map-atlas static `
  --runtime runtime `
  --region 9 --region 22 `
  --pixels-per-cell 28 --cell-grid --tile-grid `
  --tile-coordinates --chunk-labels `
  --columns 2 -o region_atlas
```

`--objects` adds the actual textured `sappear.flx` triangles using the same
direct-overhead depth-tested backend as `map-render`. At eight pixels per cell,
Britannia is an exact 8192x8192 draft. The 28-pixel default produces
28,672x28,672 terrain previews, but combining that scale with object meshes is
not recommended until the raster backend is tiled because its color and depth
buffers require several GiB.

---

#### `u9 map-export-glb`

Export textured terrain, the global water surface, and supplied fixed/nonfixed
models as a standard Y-up binary glTF scene. A JSON manifest beside the GLB
records input paths, geometry counts, the complete model-resolution result,
crop/filter selection, missing textures/models, and every named object node.
Repeated placements reference shared glTF mesh payloads while retaining their
own node transforms and manifest records.

```
titan u9 map-export-glb <terrain> [--textures bitmap16.flx]
  [--fixed fixed.N] [--nonfixed nonfixed.N]
  [--models sappear.flx] [--types TYPES.DAT]
  [--cell-region x0,y0,x1,y1]
  [--terrain | --no-terrain] [--water | --no-water]
  [--water-frame N] [--objects | --no-objects]
  [--object-source all|fixed|nonfixed]
  [--object-type ID ...] [--object-model ID ...]
  [--include-unlinked-nonfixed] [--lod N]
  [--coordinate-scale 0.025] [-o OUT.glb] [--metadata OUT.json]
```

`--cell-region` is a half-open terrain-cell rectangle: `x0,y0` is included and
`x1,y1` is excluded. Omitting it exports the complete region. A bounded
rectangle remains useful for manageable viewer load times and texture counts.
Object cropping tests the authored placement anchor; geometry may extend
beyond the rectangle and is not clipped.

Native U9 `(x, y, z)` becomes local GLB `(x, z, -y)`, with the crop origin
removed and `--coordinate-scale 0.025` by default. This is the functioning
editor's Y-up presentation and the same `1/40` scale used by `u9 model-export`.
Terrain preserves holes, diagonal splits, texture frames and UV quarter-turns.
Water is a separately textured plane at the signed header `water_level`, so a
3D viewer's depth buffer naturally hides it below higher terrain.

Fixed models resolve through `TYPES.DAT`; nonfixed models use their direct
`mesh_index`. Limb hierarchy, corrected winding and UV V orientation, authored
rotation, and scale properties are applied. Invisible materials are omitted.
Each distinct model/LOD/effective-material group is written once and referenced
by every matching placement-part node using core glTF mesh reuse; no optional
instancing extension is required. The manifest reports unique mesh counts
separately from geometry-bearing node counts.
Core glTF has no exact additive blend mode, so additive U9 materials use an
emissive alpha-blended PBR approximation. Model animation and local type-3030
water reshaping remain outside this static bind-pose baseline.

The command requires the optional `trimesh` package. `bitmap16.flx`,
`ankh.pal`, `sdInfo16.flx`, `sappear.flx`, and fixed-object `TYPES.DAT` are
auto-discovered beside the terrain file when possible. Any missing texture is
made visibly magenta and listed in the manifest.

**Example**

```powershell
titan u9 map-export-glb static/terrain.9 `
  --fixed static/FIXED.9 `
  --nonfixed runtime/nonfixed.9 `
  --cell-region '448,480,480,512' `
  -o britannia_crop.glb
```

---

#### `u9 map-render-3d`

Render a reusable Titan U9 region GLB through VTK/OpenGL with the due-south,
approximately 48-degree `south-high` camera. The camera uses parallel
(orthographic) projection: real terrain and model geometry remains 3D, but
objects do not shrink with distance across the atlas.

```
titan u9 map-render-3d <scene.glb>
  [--resolution full|half]
  [--width 1..16384] [--height 1..16384]
  [--fit-margin N]
  [--anti-aliasing none|fxaa|ssaa]
  [--texture-filter nearest|linear]
  [--lighting | --no-lighting]
  [--ambient-strength 0..1] [--headlight-intensity N]
  [--background COLOR] [--background-top COLOR]
  [-o OUT.png] [--metadata OUT.json]
```

The scene should come from `u9 map-export-glb`; keeping scene construction and
rendering separate makes camera rerenders cheap and guarantees that VTK uses
the exporter’s original terrain, water, fixed/nonfixed placement, transform,
material, and model-instancing rules. Textures use mipmaps and anisotropic
filtering. The JSON manifest records camera values, projected bounds, actor
and texture counts, package versions, the render-window class, and OpenGL
capabilities including the selected GPU.
Lighting combines VTK's light kit with a white camera headlight and an ambient
material contribution; `--ambient-strength` and `--headlight-intensity` tune
those two additions for dark source textures.
Textures with holes (leaves, fences, banners, sails) are drawn solid with the
holes cut out; water, glass and glowing effects stay see-through.
`--resolution full` is the default 16,384x16,384 VTK window; `half` selects
8,192x8,192. Supplying either `--width` or `--height` creates a square custom
render at that edge, while supplying both allows an explicit rectangular
window.

PyVista and VTK are optional dependencies. Install them with
`pip install pyvista vtk`. The current 16,384-pixel edge guard matches the
practical single-window limit used by Titan's VTK renderers; larger future
outputs require overlapping camera tiles and stitching.

**Example**

```powershell
titan u9 map-render-3d region9_britannia.glb `
  --width 8192 --height 8192 `
  -o region9_britannia_south_high_8192.png
```

---

## Ultima Online Classic Client commands (`titan uo`)

All commands below are invoked as `titan uo <command>`. They read an installed
Classic Client directory and export reviewable files under `-o/--output`
(`uodata/` by default). The `client` argument is optional when `[uo.game] base`
is configured in `titan.toml`.

```
titan uo <command> [client] [-o DIR] [command options]
```

### Installs and output folders

CLIENT may be a directory or a name from `[uo.installs.<name>]` in
`titan.toml`; omitted, it is `[uo.game] install` (or the older
`[uo.game] base`). Without `-o`, output goes to that install's `output`
folder, else `<data folder>/uo/exports`. An install's `multis` and `maps` keys set the default
for `--container`.

### Core extraction commands

| Command | Output | Notes |
|---------|--------|-------|
| `art-export` | PNG + manifest CSV | Land and static/item art from UOP or MUL/IDX |
| `gump-export` | PNG + manifest CSV | UI gumps from UOP or MUL/IDX |
| `texture-export` | PNG + manifest CSV | Land textures |
| `light-export` | PNG + manifest CSV | Light masks |
| `font-export` | PNG atlases, optional glyph PNGs, CSV | ASCII fonts from `fonts.mul` |
| `sound-export` | WAV + manifest CSV | Sound effects from UOP or MUL/IDX |
| `animation-export` | PNG frames + manifest CSV | Legacy `anim*.mul/idx` frames; named/grouped/raw layouts |
| `map-tiles` | JPEG tile pyramid + `index.html` viewer | Whole facet at 1:1 client scale, zoomable offline; parallel and resumable |
| `map-render` | One PNG | Client-style isometric view centred on a cell: land art, stretched/shaded texmaps, statics in draw order, hues |
| `map-inventory` | CSVs, `summary.json`, art PNGs + `index.html` per facet | Every land and static tile a facet uses, ranked by placements, with statics rolled up by tiledata name |
| `map-export` | One PNG per facet + summary CSV | One pixel per tile from `mapN` (UOP or MUL) and `staidxN`/`staticsN`, coloured by `radarcol.mul` |

`map-export` exports every facet with a `staidxN.mul` unless `--facet`/`-f`
is repeated. `--container auto|uop|mul` picks the terrain source (auto prefers
`mapNLegacyMUL.uop`), `--suffix x` reads alternate sets such as
`map0x`/`staidx0x`/`statics0x`, `--patches` applies `mapdif`/`stadif` files,
`--no-statics` renders terrain only and `--heightmap` adds a greyscale
land-altitude PNG. Output goes to `<output>/maps/`.

`map-inventory` counts every land and static tile on each facet (all
facets with a `staidxN.mul` unless `--facet`/`-f` is repeated) and writes
`<output>/map-inventory/mapN/`; with `-o DIR` it writes `DIR/mapN/`. It takes
the same `--container`, `--suffix` and `--patches` options as `map-export`:
- `statics.csv` and `land.csv` have one row per tile ID with name, category,
  flags, height or texture, placements, coverage, altitude range, block
  spread and a sample cell;
- `names.csv` rolls statics up by tiledata name, since every orientation of
  a `plaster wall` is its own ID;
- `summary.json` holds the totals;
- `--no-previews` skips the art PNGs and `index.html`.

Classic facet 0 has 2,912,345 statics over 6,023 IDs but only 1,139 names;
the top 100 names cover 97%. See
[`reference/uo/map/uo_map_inventory.md`](reference/uo/map/uo_map_inventory.md).

`map-render --center X,Y[,Z]` draws a `--size` (default `1600x1200`) view of
facet `--facet`/`-f` to `<output>/maps/render/mapN_X_Y.png` (or `--name`).
It accepts the same `--container`, `--suffix` and `--patches` options plus
`--no-statics`, `--no-roofs`, `--no-shading` and `--no-hues`.

`map-tiles -f N` renders facet N at full resolution into
`<output>/maps/tiles/mapN/{level}/{x}/{y}.jpg` plus `index.html`, a viewer
that works straight from disk. It takes the same rendering switches as
`map-render` plus `--workers/-j` (default CPU count − 2, at most 16),
`--tile-size` (512) and `--quality` (JPEG, 85). Finished chunks are logged in
`chunks_done.txt`; re-running the command resumes. Delete the folder to
start over.

Common range/limit options are available on image/sound/animation exports:
`--limit`, `--range-start`, and `--range-end`. `animation-export` also accepts
`--set anim|anim2|anim3|anim4|anim5|anim6` and
`--layout named|grouped|raw`.

### Metadata commands

| Command | Output | Notes |
|---------|--------|-------|
| `hue-export` | Hue ramp PNGs + CSV | `hues.mul` color ramps used for item/mobile tinting |
| `radar-export` | Swatch PNG + CSV | `radarcol.mul`, the terrain/static color lookup used by radar/minimap rendering |
| `tiledata-export` | CSV | Land/static tile names, flags, dimensions, weights, animation IDs |
| `animdata-export` | CSV | Static-art animation metadata from `animdata.mul` |
| `artdef-export` | CSV | `art.def` art redirects |
| `def-export` | CSV | All supported `.def` redirects, including body/equipment/gump/sound/texture data |
| `localization-export` | CSV | `Cliloc.*`, speech, skills, and system text/name files |
| `multi-export` | CSV | Multi/component records from UOP or `multi.mul`; `--container auto\|uop\|mul` |
| `house-capacity` | JSON summary, packed CSV, overlay PNG, `viewer/index.html` | Legal centres, coverable cells and greedy packing for each `--multi` (default: smallest house); regions and houses from `--server-profile` or `server_profile` (else `--regions`/`regions_xml`; without either, no regions); `--window X0,Y0,X1,Y1` (default x < 5120 on facets 0/1) |
| `house-footprints` | CSV + JSON + PNG sheet | Occupied/foundation/border/yard cells per house, drawn at `--scale` px per tile; houses from `--server-profile`/`server_profile`, `--placement-source`, or the client's multis |
| `animation-resolution-export` | CSV | Body/action/direction resolution, DEF redirection, sequence replacements |
| `animation-body-names-export` | CSV | Packaged body-name metadata plus client DEF comments |

Animation naming uses packaged body-name clues installed with Titan and client
metadata from `Body.def`, `Bodyconv.def`, `Corpse.def`, `Equipconv.def`,
`mobtypes.txt`, and `AnimationSequence.uop` where present. This is enough to
turn many raw animation folders into names such as body/category/action/
direction, but the original client files still do not provide complete
human-readable names for every asset.

**Examples**

```bash
# With [uo.game] base configured
titan uo gump-export -o uodata/
titan uo animation-export --set anim --layout named --limit 20 -o uodata/
titan uo animation-resolution-export --body-start 0 --body-end 200 -o uodata/

# With an explicit client path
titan uo hue-export "C:/Program Files (x86)/Electronic Arts/Ultima Online Classic" -o hues/
```

---

## Configuration (titan.toml)

### File format

The legacy flat format is still supported (treated as Ultima 8 config).
The new multi-game format has sections for each game: `[u8.*]`, `[u7bg.*]`,
`[u7si.*]`, `[u6.*]`, `[uo.*]` and so on, named after their command groups
(`u7bg` and `u7si` for the two parts of Ultima 7). `titan setup` finds the
games and writes them. Akalabeth and Ultima 1 to 5, like Ultima 6, need just a `base`, such as
`[u4.game] base`.

#### Legacy format (Ultima 8 only)

```toml
[game]
base     = "<Ultima 8 install>"
language = "ENGLISH"      # language sub-folder; "" for flat mode

[paths]
fixed     = "FIXED.DAT"
palette   = "U8PAL.PAL"
typeflag  = "TYPEFLAG.DAT"
shapes    = "shapes/"
globs     = "globs/"
nonfixed  = "U8SAVE.000"
```

#### Multi-game format

```toml
[u8.game]
base     = "<Ultima 8 install>"
language = "ENGLISH"

[u8.paths]
fixed     = "FIXED.DAT"
palette   = "U8PAL.PAL"
typeflag  = "TYPEFLAG.DAT"
shapes    = "shapes/"
globs     = "globs/"
nonfixed  = "U8SAVE.000"

[u7bg.game]
base     = "<Black Gate install>/ULTIMA7"
variant  = "blackgate"

[u7bg.paths]
static   = "STATIC/"
shapes   = "STATIC/SHAPES.VGA"
palette  = "STATIC/PALETTES.FLX"
gamedat  = "gamedat/"

[u7si.game]
base     = "<Serpent Isle install>/SERPENT"
variant  = "serpentisle"

[u7si.paths]
static   = "STATIC/"
shapes   = "STATIC/SHAPES.VGA"
palette  = "STATIC/PALETTES.FLX"
gamedat  = "gamedat/"

[u6.game]
base     = "<Ultima 6 install>"

[uo.game]
base     = "<Ultima Online Classic Client install>"
```

U6 has just the one `base` key (unlike U7/U8, a real U6 install has no
path variability -- all commands look for the standard fixed filenames
directly under `base`). UO also uses one `base` key; every `titan uo`
command can omit its `client` argument when this value is configured.

### Search order

TITAN looks for a config file in this order, using the first one found:

1. `./titan.toml` (current working directory)
2. `~/.config/titan/config.toml` (Linux / macOS)
3. `%APPDATA%\titan\config.toml` (Windows)

Override with `titan --config <other config.toml> <command>`.

### Path expansion rules

| Key type | Expansion |
|----------|-----------|
| STATIC file (relative) | `<base>/<language>/STATIC/<name>` |
| SAVEGAME file (relative) | `<base>/cloud_saves/SAVEGAME/<name>` |
| U7 path (relative) | `<u7*.game.base>/<u7*.paths value>` |
| Any absolute path | Used unchanged |
| `shapes`, `globs` | Relative to titan's data folder: `%LOCALAPPDATA%\Titan\u8` (Windows), `$XDG_DATA_HOME/titan/u8` or `~/.local/share/titan/u8` (elsewhere); `TITAN_DATA` moves it. Default `shapes/` and `globs/` when a U8 base is set. Extractions in the current folder are not read. |
| Flat mode (`language = ""`) | STATIC and SAVEGAME expand directly to `<base>/` |

### Priority

`CLI flag > titan.toml > built-in default`

A value on the command line always wins.

---

## Quick reference table

| Command | Summary |
|---------|---------|
| `akalabeth map-list` | The world and the dungeon of a lucky number |
| `akalabeth map-render` | Draw them, for a saved game or any number |
| `akalabeth palette-export` | The VGA colours the game is drawn in |
| `u1` … `u5 map-list` | The maps of Ultima I to V |
| `u1` … `u5 map-render` | Draw worlds, towns, dungeons and battlefields with the game's tiles |
| `u1` … `u5 palette-export` | The EGA and CGA colours the first five games are drawn in |
| `<game> archive-list` | A game's archives, or the entries of one |
| `<game> archive-extract` | Extract an archive's entries, all or some |
| `<game> sprite-list` | A game's sets of sprites, or the sprites of one |
| `<game> sprite-export` | Export a set of sprites as PNG, all or some |
| `<game> tileset-list` | A game's sets of tiles and textures, or what is in one |
| `<game> tileset-export` | Export a set of tiles or textures as PNG, all or some |
| `<game> gumpset-list` | A game's sets of gumps (windows, buttons, pointers, menus), or the gumps of one |
| `<game> gumpset-export` | Export a set of gumps as PNG, all or some |
| `<game> sceneset-list` | A game's sets of story pictures (introduction, ending), or the pictures of one |
| `<game> sceneset-export` | Export a set of story pictures as PNG, all or some |
| `<game> fontset-list` | A game's fonts, or the characters of one |
| `<game> fontset-export` | Export a font's characters as PNG, all or some, or a text written with it |
| `<game> soundset-list` | A game's sets of sounds and speech, or the sounds of one |
| `<game> soundset-export` | Export a set of sounds as WAV or MP3, all or some |
| `<game> track-list` | A game's sets of music, or the songs of one |
| `<game> track-export` | Export a set of music as MIDI, MP3 or Ogg, all or some |
| `<game> objectset-list` | A game's maps, or the kinds of objects on one |
| `<game> objectset-export` | Export where a map's objects are as CSV or JSON, all kinds or some |
| `<game> containerset-list` | The containers on a map and what is in them |
| `<game> containerset-export` | Export a map's containers with their contents as CSV or JSON, all or some |
| `<game> eggset-list` | The eggs, triggers and traps on a map and what they do |
| `<game> eggset-export` | Export a map's eggs and triggers as CSV or JSON, all or some |
| `<game> npcset-list` | A game's sets of people, or who is in one with what they carry |
| `<game> npcset-export` | Export people with their strengths and belongings as CSV or JSON, all or some |
| `<game> scheduleset-list` | What people do, when and where |
| `<game> scheduleset-export` | Export people's schedules as CSV or JSON, all or some |
| `<game> monsterset-list` | The kinds of monsters, their strengths and what they may leave behind |
| `<game> monsterset-export` | Export monsters as CSV or JSON, all or some |
| `<game> typeset-list` | The kinds of things in a game: weight, size, what weapons and armour do |
| `<game> typeset-export` | Export the kinds of things as CSV or JSON, all or some |
| `<game> placeset-list` | The places titan knows of in a game: towns, buildings, rooms, zones, regions |
| `<game> placeset-export` | Export places with what they cover as CSV or JSON, all or some |
| `<game> saveset-list` | A game's saves, or what is in one: time, place, party, notes |
| `<game> saveset-export` | Export what is in a save as CSV or JSON, all or some |
| `<game> flagset-list` | A game's story flags, their values and which scripts use them |
| `<game> flagset-export` | Export story flags and their uses as CSV or JSON, all or some |
| `<game> bookset-list` | A game's books, scrolls and signs, or what is written in some |
| `<game> bookset-export` | Export books and signs as text, CSV or JSON, all or some |
| `<game> textset-list` | The names of things and a game's messages |
| `<game> textset-export` | Export names or messages as CSV or JSON, all or some |
| `<game> talkset-list` | Who one can talk with, or all that is said in some conversations |
| `<game> talkset-export` | Export conversations as text, CSV or JSON, all or some |
| `<game> scriptset-list` | A game's scripts, or some as a whole |
| `<game> scriptset-export` | Export scripts as text, CSV or JSON, all or some |
| `<game> modelset-list` | A game's sets of 3D models, or the models of one |
| `<game> modelset-export` | Export 3D models as GLB or as pictures, all or some |
| `<game> animset-list` | What moves in a game, or all that some figures do |
| `<game> animset-export` | Export animations as GIF or PNG, all or some |
| `flex-info` | Flex archive header details |
| `flex-list` | List Flex archive records |
| `flex-extract` | Extract all Flex records to a directory |
| `flex-create` | Build a Flex archive from a directory |
| `flex-update` | Replace one record in a Flex archive |
| `palette-export` | Export `.pal` as PNG swatch |
| `shape-export` | Export `.shp` frames to PNG |
| `shape-batch` | Batch export all shapes to PNG |
| `u8 shape-browse` | Interactive U8 frames, properties, actor actions/directions and weapon overlays |
| `u8 npc-animation-report` | Master animation CSV and per-NPC HTML reports with named contact sheets |
| `u8 npc-browse` | Interactive named NPC state, equipment, sprite/animation views and report exports |
| `u8 save-browse` | Native save/GAMEDAT state, entry extraction, embedded NPCs and snapshot comparisons |
| `u8 map-browse` | FIXED/NONFIXED maps, container records, named NPCs and image/data reports |
| `u8 world-query` | All-map live/stored item search, inventory ownership and paged report exports |
| `u8 egg-query` | Egg/trigger definitions, hatch ranges, usecode classes and teleport target links |
| `u8 container-browse` | All-map stored/live inventories, named NPC owners, composed gumps and inventory reports |
| `shape-import` | Import PNGs back into a shape file |
| `shape-convert-u7` | Convert a U8 shape into a U7/Exult-compatible shape |
| `shape-convert-u7-all` | Batch version of `shape-convert-u7`, over every used shape |
| `sound-export` | Decode one Sonarc `.raw` to WAV |
| `sound-batch` | Batch decode Sonarc `.raw` files to WAV |
| `music-export` | Convert one XMIDI `.xmi` to MIDI |
| `music-batch` | Batch convert XMIDI `.xmi` files to MIDI |
| `map-render` | Render one map to PNG (isometric or top-down) |
| `map-render-all` | Render all (or selected) maps in all (or selected) views |
| `map-sample` | Top-down colour-sampled minimap for one map |
| `map-sample-all` | Batch minimap render for all (or selected) maps |
| `fixed-dump` | Inspect complete FIXED.DAT records and nested inventory |
| `nonfixed-dump` | Inspect complete NONFIXED.DAT records, inventory and NPC registry |
| `typeflag-dump` | Dump `TYPEFLAG.DAT` shape physics data |
| `gumpinfo-dump` | Dump `GUMPAGE.DAT` container UI layout |
| `credits-decrypt` | Decrypt `ECREDITS.DAT` / `QUOTES.DAT` |
| `xformpal-export` | Export colour-transform palette |
| `save-list` | List entries in a U8 save archive |
| `save-extract` | Extract entries from a U8 save archive |
| `flags-dump` | Inspect packed global flag bits or verified named variables |
| `avatar-dump` | Inspect complete avatar extension state, settings and progression |
| `gumps-dump` | Inspect saved container UI records and screen rectangles |
| `kernel-dump` | Inspect native scheduler, matched clock/animation/usecode state and raw records |
| `save-info` | Summarize native save or GAMEDAT state and decoding coverage |
| `save-diff` | Compare verified save fields, contextual map records and opaque bytes |
| `unkcoff-dump` | Dump `UNKCOFF.DAT` code-offset table |
| `uw2 map-extract` | Decode UU2 map, object, automap, note, and light data |
| `uw2 map-render` | Render UU2 maps directly from original files |
| `uw2 model-render` | Render standalone `UW2.EXE` polygon models to PNG |
| `uw2 model-export` | Export individual UU2 models to OBJ/MTL/PNG/JSON |
| `uw2 palette-export` | Export one `PALS.DAT` palette |
| `uw2 shape-info` | Inspect one UU2 `.GR` archive |
| `uw2 shape-export` | Export one UU2 `.GR` image to PNG |
| `uw2 shape-batch` | Export every non-empty image from a UU2 `.GR` archive |
| `uw2 object-info` | Inspect one `COMOBJ.DAT` item record |
| `uw2 object-dump` | Export all `COMOBJ.DAT` item records |
| `u7 save-list` | List entries in an Exult U7 savegame |
| `u7 save-extract` | Extract entries from an Exult U7 savegame |
| `u7 gflag-dump` | Dump global flags from a U7 save or `flaginit` file |
| `u7 flags-set` | Set or clear story flags in a new copy of an Exult or original U7 save |
| `u7 gamedat-info` | Inspect loose Exult `GAMEDAT/` files in one consolidated report |
| `u7 save-info` | Show save metadata: identity, timestamp, party, game state |
| `u7 save-browse` | Browse a game/mod's saves, party, files, and NPCs interactively |
| `u7 npc-browse` | Browse NPC stats, schedules and nested inventory with game/mod selection |
| `u7 monster-browse` | Browse monster definitions, saved/live actors, equipment and spawn eggs |
| `u7 npc-dump` | Dump NPC data from loose Exult `npc.dat` / `GAMEDAT` |
| `u7 save-npcs` | Dump NPC data from an Exult U7 savegame |
| `u7 schedule-dump` | Dump schedules from loose Exult `schedule.dat` / `GAMEDAT` |
| `u7 save-schedules` | Dump NPC schedules from an Exult U7 savegame |
| `u7 font-create` | Interactive wizard for creating U7 font shapes from TTF |
| `u7 shape-create` | Guided PNG conversion, shape preview and safe FLX/VGA insertion |
| `u7 shape-browse` | Browse game/mod shape libraries, colour frames, PNGs and GIF previews |
| `u7 world-query` | Interactive wizard to filter IFIX/IREG world object placements |
| `u7 container-browse` | Browse container contents from IREG with full nesting support |
| `u7 egg-query` | Query egg trigger objects from IREG — type, usecode function, location |
| `u7 palette-browse` | Browse game/mod palettes, colour swatches, cycling and palette-aware gradient ramps |
| `u7 palette-info` | Inspect `PALETTES.FLX` slot occupancy, semantic names, encoding, and colour-cycling ranges |
| `u7 shape-animate` | Render a shape's frame-sequence or colour-cycle animation to an animated GIF |
| `u7 shape-frame-report` | Export every shape/frame origin, top-left drawing hotspot, and WIHH weapon attachment as CSV or JSON |
| `u7 shape-cycle-scan` | Inventory a VGA archive for colour-cycling/translucency/animation content; export indexed frames + descriptor |
| `dialogue prepare` | Generate dialogue runtime artifacts |
| `dialogue copy` | Optionally copy NPC JSON files and META sidecars to a destination folder |
| `dialogue validate` | Validate dialogue runtime artifacts (`--content-lint` is unfinished) |
| `dialogue launch` | Launch local dialogue web viewer (`--host/--port` optional advanced overrides) |
| `u6 lzw-decompress` | Decompress a single U6 LZW file to raw bytes |
| `u6 lib-list` | List a U6 library file's items |
| `u6 lib-extract` | Extract one item from a U6 library file |
| `u6 lib-extract-all` | Extract every non-empty item from a U6 library file |
| `u6 tileflag-dump` | Parse `TILEFLAG` and dump all entries as a readable table |
| `u6 palette-export` | Export `U6PAL` or the scenes' palettes as PNG swatches + text dumps |
| `u6 tile-export` | Export one U6 tile to PNG |
| `u6 tile-export-all` | Batch-export a range of U6 tiles to PNG |
| `u6 map-render` | Render the U6 surface world or a dungeon level to PNG |
| `u6 map-audit-zorder` | Inspect engine-ordered object pixel overlaps in `map-render --objects` |
| `u6 object-list` | List world objects in a surface block or dungeon level |
| `u6 egg-list` | List every egg (object spawner) in a surface block or dungeon level |
| `u6 actor-list` | List the NPC/actor identity table |
| `u6 gamestate-dump` | Show party roster, player state, and game clock/weather |
| `u6 flags-dump` | Dump every actor's talk flags plus quest/gargish state |
| `u6 flags-compare` | Diff story-flag state between two sources |
| `u6 flags-set` | Set/clear an actor's talk flag or the quest/gargish global flag in a save |
| `u6 converse-dump` | Disassemble scripts from a `CONVERSE.A`/`CONVERSE.B` library file |
| `u6 font-export` | Export the English and runic/gargoyle fonts from `U6.CH` |
| `u6 look-dump` | Dump `LOOK.LZD`'s tile-number → object-name table |
| `u6 book-dump` | Dump book/sign texts from `BOOK.DAT` |
| `u6 schedule-dump` | Dump actor schedules from `SCHEDULE` |
| `u9 flx-list` | List an Ultima 9 FLX archive's directory entries |
| `u9 flx-extract` | Extract one entry from a U9 FLX archive |
| `u9 flx-extract-all` | Extract every used entry from a U9 FLX archive |
| `u9 flx-pack` | Build a FLX archive from a directory of `NNNNN.bin` entries, as `flx-extract-all` writes them |
| `u9 flx-repack` | Rebuild a FLX archive, optionally swapping in entries from a directory; with none, a byte-identity self-check |
| `u9 dimension-info` | Summarize `dimension.dat` culling radii, centers, bound coverage, and optional model comparison |
| `u9 dimension-show` | Inspect one model ID's cached geometry and discontiguous raw fragments |
| `u9 dimension-csv` | Export all 8,000 model geometry slots with forensic bytes and optional `sappear.flx` joins |
| `u9 spaces-info` | Summarize `spaces.flx` volumes, boundary planes, portals, and lifecycle anomalies |
| `u9 spaces-show` | Inspect one `spaces.flx` entry with nested boundary and portal data |
| `u9 spaces-csv` | Export relational space, boundary-plane, and portal CSV tables with raw bytes |
| `u9 treedat-info` | Summarize the derived map-volume lookup cache, optionally joined to `spaces.flx` |
| `u9 treedat-show` | Inspect one map's cached volume list and flattened partition tree |
| `u9 treedat-csv` | Export map, partition-node, and leaf-membership CSV tables with raw bytes |
| `u9 areas-info` | Summarize `areas.flx` gameplay zones, boxes, encounter tables, and structural warnings |
| `u9 areas-show` | Inspect one gameplay-zone record with its stored boxes and encounter slots |
| `u9 areas-csv` | Export relational gameplay-zone, box, and encounter-choice CSV tables with raw bytes |
| `u9 typename-dump` | Dump type-ID → display-name pairs from `TYPENAME.FLX` |
| `u9 typename-csv` | Export all 8,192 type-name slots to CSV with raw bytes |
| `u9 typename-import` | Write a new `TYPENAME.FLX` with display names from an edited `typename-csv` CSV; text and icon references are kept and every changed name is read back |
| `u9 types-csv` | Export `TYPES.DAT` records to CSV, optionally named and including inactive slots |
| `u9 palette-info` | Inspect `ankh.pal` layout, duplicates, reserved bytes, and transparency key |
| `u9 palette-export` | Export `ankh.pal` as a PNG swatch and complete text table |
| `u9 sound-list` | List sound record headers in a `sound/*.flx` archive |
| `u9 sound-environment-list` | List fixed listener-reverb presets from `sfxenv.flx` |
| `u9 sound-environment-csv` | Export lossless `sfxenv.flx` records, statuses, residue, and raw bytes |
| `u9 sound-extract-pcm` | Extract PCM-encoded entries from a `sound/*.flx` archive as WAV |
| `u9 sound-extract` | Extract decoded WAV, native payload, or complete record data |
| `u9 sound-report` | Export dynamic audio record and SFX-link metadata to CSV/JSON |
| `u9 sound-import` | Replace one sound entry from compatible WAV/native data |
| `u9 sound-import-batch` | Replace many sound entries and repack once |
| `u9 sound-category-list` | List the sound categories in `sfxcat.flx` |
| `u9 sound-category-csv` | Export `sfxcat.flx` categories to CSV with raw bytes |
| `u9 sound-template-csv` | Export `SFXTMPL.FLX` templates, actions and weighted sound choices to CSV, optionally named from `sfxcat.flx` and `sfx.flx` |
| `u9 sound-association-csv` | Export object-type to sound-template links from `sfxassoc.flx`; with `--effective`, resolve each type's direct link or its base type's, as the game does |
| `u9 model-info` | Print a model's limb/LOD/material/texture summary |
| `u9 model-material-report` | Export dynamic model/material-to-texture metadata as CSV or JSON |
| `u9 model-export` | Export one model to OBJ+MTL(+PNG textures) and/or STL |
| `u9 model-export-all` | Batch version of `model-export`, over every used model in a `sappear.flx` |
| `u9 map-render` | Render textured terrain, water, depth-tested model meshes, anchors, and footprints to PNG+JSON |
| `u9 map-atlas` | Catalogue numbered terrain/fixed/nonfixed regions as labelled PNG previews plus JSON, with optional meshes and exact grids |
| `u9 map-export-glb` | Export bounded textured terrain/water/object scenes to GLB+JSON |
| `u9 map-render-3d` | Render a U9 region GLB through VTK/OpenGL with the south-high orthographic camera |
| `u9 texture-info` | Inspect one bitmap or terrain-panel texture set |
| `u9 texture-frame-report` | Export dynamic per-tier/per-frame metadata and animation evidence |
| `u9 texture-export` | Export one texture frame or stored mip to PNG |
| `u9 texture-export-all` | Export all frames from the highest-quality tier; optionally include all tiers and/or stored mips |
| `u9 texture-import` | Replace one texture frame or a batch of frames from same-size PNGs, re-encoded in each frame's existing format so the entry keeps its length and header |
| `u9 sdinfo-list` | List texture metadata records |
| `u9 sdinfo-show` | Show one texture metadata record |
| `u9 sdinfo-verify` | Cross-check a metadata table against its texture archive: entries, dimensions, frames and mips |
| `u9 animation-list` | List `anim.flx` clips with timing, part counts and authoring paths |
| `u9 animation-show` | Show one animation clip or dump one part's transform frames |
| `u9 animation-model-report` | Join clips, registry nodes, structural model candidates, types, usecode IDs, and research questions to CSV/JSON |
| `u9 animation-pose-export` | Sample a selected clip on a hierarchical model and export the static rigid-limb pose |
| `u9 animation-bundle-export` | Export local limb meshes, a versioned exact-track JSON sidecar, and an animated rigid-node GLB |
| `u9 animation-set-export` | Export chosen clips (by ID, label, or Avatar alias) for one model, with a neutral set manifest |
| `u9 avatar-animation-library-export` | Export every compatible Avatar-labelled clip with shared meshes in one multi-action GLB |
| `u9 animation-library-plan` | Group all clips into actor/skeleton libraries and write a compact JSON plan |
| `u9 animation-library-export` | Export approved plan libraries with one shared clip catalogue and one GLB per skeleton |
| `u9 icon-list` | List candidate 2D UI icon entries not referenced by any 3D model |
| `u9 icon-export` | Export one texture archive entry to PNG, regardless of mesh usage |
| `u9 icon-export-all` | Batch-export every candidate 2D UI icon to PNG |
| `u9 fixed-info` | Summarize a `fixed.<region>` file |
| `u9 fixed-chunks` | List a fixed region's populated chunks |
| `u9 fixed-objects` | List a fixed region's objects, optionally by chunk or type |
| `u9 fixed-types` | Count object types in a fixed region |
| `u9 nonfixed-info` | Summarize a `nonfixed.<region>` file and check its allocator |
| `u9 nonfixed-chunks` | List a nonfixed region's chunks with entity, extra-data and allocator counts |
| `u9 nonfixed-entities` | List a nonfixed region's objects, optionally by chunk and named |
| `u9 nonfixed-diff` | Compare two nonfixed region files: objects added, removed and changed, with the fields that differ |
| `u9 terrain-info` | Summarize a `terrain.<region>` file |
| `u9 terrain-tiles` | Print a region's tile-to-chunk grid |
| `u9 terrain-chunk` | Dump one terrain chunk's 16×16 points |
| `u9 terrain-textures` | Count ground textures used in a region |
| `u9 terrain-heightmap` | Render a region's height map to a greyscale PNG |
| `u9 terrain-export` | Export every terrain point of a region to CSV |
| `u9 highway-info` | Summarize the `highway.dat` navigation graph |
| `u9 highway-points` | List navigation points with world positions, edges and route visits |
| `u9 highway-routes` | List precomputed routes, optionally through one point or with full paths |
| `u9 npc-list` | List NPC records |
| `u9 npc-show` | Show one NPC record |
| `u9 npc-classes` | Group NPCs by combat behavior |
| `u9 npc-diff` | Compare shipped NPC records with a save's live copy: changed byte offsets and moved NPCs |
| `u9 npc-csv` | Export every decoded NPC field plus raw bytes to CSV, from `NPC.FLX` or a save, with level and health warnings |
| `u9 trigger-list` | List trigger scripts |
| `u9 trigger-show` | Dump one trigger's records |
| `u9 trigger-opcodes` | Count trigger opcodes across the archive |
| `u9 activity-list` | List activity sets |
| `u9 activity-show` | Dump one activity set's records and steps |
| `u9 activity-opcodes` | Report the activity command catalogue with frequencies and meanings |
| `u9 script-research-export` | Export lossless trigger and activity tables for analysis |
| `u9 text-list` | Print `text.flx` or `misctext.flx` strings |
| `u9 text-blocks` | List `text.flx` source blocks |
| `u9 text-search` | Find strings containing a substring |
| `u9 text-export` | Export a text archive to CSV |
| `u9 text-import` | Rebuild a text archive from an edited `text-export` CSV, e.g. for a translation |
| `u9 text-keys-info` | Summarize the `text.dat` key table; with `--text`, check targets and recover keys |
| `u9 text-key-lookup` | Look up one speaker/line key as the game does |
| `u9 text-keys-export` | Export every `text.dat` item to CSV, with recovered keys when `--text` and `--npcs` are given |
| `u9 books-list` | List books, scrolls and signs |
| `u9 books-show` | Print one book by ID or name |
| `u9 books-search` | Find books containing a substring |
| `u9 books-export` | Export all books to CSV |
| `u9 shade-info` | Summarize `shade.tbl` or `shadegry.tbl` (authoring-tool only) |
| `u9 shade-csv` | Export shade-table cells to CSV |
| `u9 color-cube-info` | Summarize `rgbccube.dat` or `yiqccube.dat` (authoring-tool only) |
| `u9 color-cube-lookup` | Show the palette index chosen for one colour |
| `u9 color-cube-csv` | Export colour-cube tree nodes to CSV |
| `u9 save-check` | Verify a save archive and its working files: allocator structure, every stored item handle's target, and fixed-file compatibility, reported as separate custody, structure and compatibility verdicts |
| `u9 save-browse` | Browse selected or historical saves, plain integrity findings, maps, NPCs and activities; export offline reports and verified preserving backups |
| `u5laz lazarus-check` | Check an Ultima V: Lazarus install and the Dungeon Siege under it |
| `u5laz region-list` | List the regions of the Lazarus map |
| `u5laz map-render` | Render the Lazarus overworld, Underworld or one region to PNG |
| `u5laz map-export-glb` | Export Lazarus maps as a textured 3D scene (GLB) |
| `uo art-export` | Export UO land/static art to PNG |
| `uo gump-export` | Export UO gumps to PNG |
| `uo texture-export` | Export UO land textures to PNG |
| `uo light-export` | Export UO light masks to PNG |
| `uo hue-export` | Export UO hue ramps to PNG/CSV |
| `uo radar-export` | Export UO radar/minimap color lookup data |
| `uo map-export` | Render UO facets as one-pixel-per-tile radar map PNGs |
| `uo map-render` | Render a client-style isometric view of a UO facet |
| `uo map-tiles` | Render a whole UO facet as a zoomable tile pyramid with an offline viewer |
| `uo map-inventory` | Inventory every land and static tile a UO facet uses, ranked by placements |
| `uo house-footprints` | Export house placement footprints from an emulator house table and client multis |
| `uo house-capacity` | Simulate legal house placement on a facet and greedily pack houses |
| `uo tiledata-export` | Export UO land/static tile metadata |
| `uo animdata-export` | Export UO static-art animation metadata |
| `uo artdef-export` | Export UO `art.def` redirect metadata |
| `uo def-export` | Export supported UO `.def` redirect metadata |
| `uo localization-export` | Export UO cliloc, speech, skills, and system text/name metadata |
| `uo multi-export` | Export UO multi component metadata |
| `uo font-export` | Export UO ASCII font atlases and glyph metadata |
| `uo sound-export` | Export UO sound effects to WAV |
| `uo animation-export` | Export UO legacy animation frames to PNG |
| `uo animation-resolution-export` | Export UO body/action/direction resolution metadata |
| `uo animation-body-names-export` | Export packaged/client UO animation body-name clues |
| `setup` | First-time setup wizard — creates `titan.toml` |
| `config` | Show or edit active `titan.toml` |
