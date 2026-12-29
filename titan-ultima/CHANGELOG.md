# Changelog

Notable user-visible features, fixes, documentation and compatibility changes
in **titan-ultima**, grouped by version. Entries marked **Unreleased** describe
work for the next release.

---

## [Unreleased]

### Added

- **Ultima I to V for DOS:** new groups `u1`, `u2`, `u4` and `u5`, and new commands in `u3`, which
  had only the conversion of the NES version's map. `titan setup` finds the games, also where GOG
  and the other launchers put them, and writes `[u1.game] base` and so on.
  - `map-list` and `map-render` list and draw every map with the game's own tiles: the worlds, the
    towns and castles with all their floors and people, the fields where fights are, and the
    dungeons of Ultima II to V as plans with a legend of what is in them, with the rooms of
    Ultima IV's and V's. `--graphics cga` draws with the CGA tiles, `--part` one floor, level or
    room, `--no-people` the place alone, and `u5 map-render --hour` puts people where they are at
    that hour.
  - `sprite-list`, `tileset-list`, `gumpset-list`, `sceneset-list`, `fontset-list` and their
    `-export` commands show and export the tiles, the people and monsters with their names, the
    monsters seen in dungeons, the pictures of the introductions and endings, and the fonts (I and
    II have none in a file). The CGA art is in sets of its own, such as `all-cga`.
  - `palette-export` writes the colours the games draw with: EGA's 16, the four of CGA, and what
    Ultima I makes of them for its title.
- `u5laz font-inspect` reports Siege font metrics and ink coverage. `u5laz font-compare`
  checks a scaled atlas against stock and previews point and linear sampling.

- **Ultima V: Lazarus:** `titan setup` now finds the Dungeon Siege remake of
  Ultima V. It looks up the first Dungeon Siege in Steam and the other
  launchers, then finds Lazarus in `u5ll\Lazarus` or `Lazarus` inside the game
  folder, or in `C:\Lazarus` (any drive). You can also give it either folder.
  It writes `[u5laz.game] base` and `[u5laz.paths] lazarus`. Dungeon Siege
  without Lazarus isn't listed.
- **`u5laz lazarus-check`:** checks every file Lazarus needs, its own and the
  base game's, against Lazarus 1.20 and Dungeon Siege build 1486, as text or
  JSON. A missing or damaged file fails the check; a file from another build is
  only reported as unrecognized.
- **Dungeon Siege font remaster** — `u5laz font-remaster` redraws marked font
  textures at a whole-number `--scale` (2× by default). Draft editable PNGs
  from an outline font and rebuild the RAW after editing. Titan can read
  `--fonts-gas` or infer the layout, including digit-only fonts. It pads
  truncated final rows and converts antialiased fallback ink to binary masks.
- **Lazarus maps:** `u5laz map-render` draws the Lazarus overworld, its Underworld
  or any region (or several: `--region uw-4,uw-5`) from the game's own 3D
  terrain and models, from above or
  (`--view south`) at an angle. Trees, crops, furniture, signs, ships and items
  on the ground are drawn (`--no-objects` for bare terrain), and so are the chests,
  crates and bookcases Lazarus keeps in its files of people; people and monsters aren't. `u5laz map-export-glb` writes the same as a textured 3D scene for
  Blender, and `u5laz region-list` lists the 94 regions. New library package
  `titan.dungeon_siege` reads Dungeon Siege tanks, GAS, SNO, ASP and RAW files
  and object templates.
- **Saves started before the Forgotten World patch:** `save-check` and the
  save browser now say when a save misses part of the 1.19G/1.19H fan patch.
  `FWP01` (INFO): the installed maps have the companion fix but the save's own
  copy of the main map does not, so Mariah and Jaana will not come. `FWP02`
  (INFO): Runes and virtue items still at their old floating heights, by
  shrine. Both advise a new game for every fix; neither changes the verdict,
  because the save loads normally. Read from the maps, not from file hashes
  (`titan.u9.fan_patch`).
- **One map size option everywhere:** `--resolution full|75|50|25` on U6,
  Martian Dreams and U8 `map-render`, U8 `map-render-all`, UW2 `map-render`
  and UO `map-export`, as on U7. Whole maps now default to 25% (a crop with
  `--region` stays full size), and file names say the size (`_25pct`). U9's
  `map-render` and `map-atlas` presets now default to `25` too. Pass
  `--resolution full` for the old size.
- **Ultima III's NES Ambrosia:** `titan u3 map-create --land ambrosia` makes an Ultima VII map of the other land too, laid
  out as in the NES version, which differs from the DOS one. Its shrines and doors aren't built: the ground goes on there,
  and `titan-map-create.json` lists where they were, as it does Sosaria's towns. It becomes map 5 unless you say otherwise.
  It lies under snow, and is built as Serpent Isle builds its frozen north: snowy plains, dense forests of snowy firs, icy
  coasts with floes, and icy mountains. Their tops are peaks of snow and rock, where Serpent Isle's own are flat white.
- **Ultima III's NES Sosaria in one step:** `titan u3 map-create --render` makes the Ultima VII map and a picture of it,
  with nothing to prepare. It takes the terrain straight from the configured Serpent Isle (or `--static`), so a JSON export
  of that map is no longer needed, though it still works. Without `--output-dir` the map goes to titan's exports folder,
  where a new one replaces the last of the same number. `--resolution` sets the size of the picture, now 25% unless you ask for more.
- **Maps of Ultima Underworld I:** `uw1 map-render` draws any of the nine levels from above, with
  walls, doors, stairs and what lies about; `uw1 map-3d-render` draws them in 3D from any side,
  `uw1 map-stack` the eight levels of the Abyss one below the other, and `uw1 map-grid` a flat grid
  with coordinates. `uw1 map-3d-export` writes a level for Blender (GLB) and `uw1 map-extract` its
  data as JSON. `--level` takes the game's own numbers, 1 to 9; the ninth is the Ethereal Void.
- **Stairs, passages, banners and windows on Underworld II's maps:** `uw2 map-render` left out the
  pictures that hang on walls. The 3D maps also show the game's few force fields.
- **Bridges on the maps of both Underworlds:** `uw1 map-render` and `uw2 map-render` draw walkways,
  docks and the stepping stones of the Ethereal Void. `--no-bridges` leaves them out, to see what is
  below.
- **Palettes for every game:** new `md palette-export` and `uw1 palette-export`.
  `u7 palette-export --patch-dir` exports a mod's palettes over the base game's,
  `u8 palette-export --effect` exports what the game turns its palette into for a
  storm, a flash and so on, and `uw2 palette-export --all` exports the whole file.
  `titan._meta.list_palettes` gives front ends every palette of a game or mod with
  its colours, the entries that are transparent or animated, and the animation.
- **Archives for every game:** `archive-list` and `archive-extract` are the same two
  commands in `u5laz`, `u6`, `md`, `uw1`, `uw2`, `u7`, `u8`, `uo` and `u9`. The first lists
  the game's archives and what each holds, or the entries of one; the second extracts
  an archive, or only the entries `--entries 3,7-9` names. New to titan are the
  contents of Ultima Underworld's `ARK` files, Ultima Online's `UOP` files, Dungeon
  Siege's tanks and Martian Dreams' libraries. Under `u7`, `--mod` adds a mod's own
  archives. In Python, `titan.archives.open_archive` reads all of them the same way and
  `titan._meta.list_archives` lists a game's for front ends. The existing `flex-*`,
  `lib-*` and `flx-*` commands stay.
- **Sprites for every game:** `sprite-list` and `sprite-export` are the same two commands
  in `u5laz`, `u6`, `md`, `uw1`, `uw2`, `u7`, `u8`, `uo` and `u9`. The first lists a game's sets of
  sprites (objects, portraits, effects, ...) or the sprites of one, with their names; the
  second writes a set as PNG, or only the sprites `--sprites 150,200-210` names, one image a
  frame or one a sprite (`--sheet`), enlarged (`--scale 4`) or in another palette
  (`--palette night`), with a table of names and anchors. New to titan are objects put
  together from Ultima VI's and Martian Dreams' tiles, those games' portraits and paper-doll
  figures, and Ultima Underworld's `GR` pictures. Under `u7`, `--mod` shows a mod's sprites
  over the game's. In Python, `titan.pictures` reads and exports all of them the same way
  and `titan._meta.list_pictures` lists a game's sets for front ends. The existing
  `shape-*`, `art-export` and `icon-*` commands stay.
- **Tiles and textures for every game:** `tileset-list` and `tileset-export` do the same for
  the ground, walls and floors, and the textures of 3D models: Ultima VI's and Martian
  Dreams' tiles (moving ones with all their frames), Ultima VII's ground, Ultima Underworld's
  walls and floors under the names the game gives them, doors and furniture, Ultima Online's
  land, slopes and shapes of light, and Ultima IX's ground, its models' textures named after
  the things that use them, and the picture of a whole region.
- **Gumps for every game:** `gumpset-list` and `gumpset-export` do the same for what a game
  draws on the screen itself: windows and panels, buttons, mouse pointers, the main menu.
  Ultima VII's and VIII's windows are named after the containers that open them, and Ultima
  Online's clothes on the paper doll after the item. New to titan are Ultima VI's and Martian
  Dreams' windows, menus and pointers and Ultima Underworld's full screens, each drawn in the
  colours the game shows it in.
- **Story pictures:** `sceneset-list` and `sceneset-export` do the same for the pictures a game's
  introduction, ending and other scenes are put together from, each in the colours the game shows it
  in: Ultima VI's introduction, gypsy and ending; Martian Dreams' title sequence, introduction, dreams
  and ending, and the events in the game with what is said there; the introduction of The Black Gate;
  the Guardian's face in Serpent Isle's; the backgrounds of Ultima Underworld II's cutscenes, put
  together as their scripts do; and the stills of Ultima V: Lazarus, whole again from their pieces. All
  of them are new to titan, and so are the palettes they need: `u6 palette-export` and
  `md palette-export` now read those of the scenes too (`PALETTES.INT`, `ENDPAL.LBM`, `STRAX.PAL`,
  `MD_TITLE.PAL`), or all of the game's when given its folder.
- **Sounds, speech and music for every game:** `soundset-list` and `soundset-export` are the
  same two commands in `u5laz`, `uw1`, `uw2`, `u7`, `u8`, `uo` and `u9`, `track-list` and
  `track-export` in those and in `u6` and `md`. The lists show every sound's number, length and,
  where titan knows it, its name: what is said in Ultima Underworld, Ultima VIII and Ultima IX,
  what an effect is, what a song is called. The exports write WAV and MIDI files, or the game's own
  MP3 and Ogg files, and a table of them. Music written for the MT-32 can be exported for General
  MIDI (`--gm`), which today's players have, with each game's own instruments matched by name.
  New to titan are the music of Ultima VI (its AdLib songs become MIDI), Martian Dreams and
  Ultima Underworld, Underworld's speech and effects, Ultima VII's effects (the recordings Exult
  plays) and the sounds of Dungeon Siege and Lazarus. Under `u7`, `--mod` adds what a mod
  changes and the recordings it brings. In Python, `titan.audio` reads and exports all of them
  the same way, `titan.midi` reads and rewrites MIDI files, and `titan._meta.list_sounds` lists
  a game's sets for front ends. The existing `sound-*`, `speech-*` and `music-*` commands stay.
- **Objects, containers, eggs and triggers for every game:** three pairs of commands are the same
  in `u5laz`, `u6`, `md`, `uw1`, `uw2`, `u7`, `u8` and `u9`. `objectset-list` shows the kinds of things
  on a map with how many there are, and `objectset-export` writes where each one is, also those
  inside others. `containerset-list` and `-export` show the containers with all that is in them, at
  any depth; `eggset-list` and `-export` the eggs, triggers and traps with what they do: which
  monster and how likely, where a teleport leads, which song, script or function. A door or lever
  that sets something off is listed there too. `--save` shows a map as it is in a save, `--mod` a
  mod's maps under `u7`. `uo` has the first pair, for the things a client's map files have on the
  ground. New to titan as tables are the objects of Ultima VI, Martian Dreams, both Ultima
  Underworlds, Ultima IX and Lazarus. In Python, `titan.placed` holds and exports all of them the
  same way and `titan._meta.list_placed` lists a game's for front ends. The existing `world-query`,
  `container-browse`, `egg-query` and `*-dump` commands stay.
- **People, schedules and monsters for every game:** three more pairs of commands that are the same
  in every group. `npcset-list` and `-export` say who is in a game and where, with their strengths
  and all they carry (`u5laz`, `u6`, `md`, `uw1`, `uw2`, `u7`, `u8`, `u9`); `scheduleset-list` and
  `-export` what they do, when and where (`u5laz`, `u6`, `md`, `u7`, `u9`); `monsterset-list` and
  `-export` what each kind of monster is like and what it may leave behind, with how likely that is
  (`u5laz`, `u6`, `md`, `uw1`, `uw2`, `u7`, `u8`, `u9`). `--save` lists the people of a save and `--mod` a mod's
  under `u7`. New to titan are the people, days and monsters of Lazarus, the creatures of both Ultima
  Underworlds with their attacks and loot (`OBJECTS.DAT`), those of Ultima VI and Martian Dreams with
  their strengths, spells and belongings (from your own `GAME.EXE`, the only file that has them),
  those of Ultima VIII with what hurts them and what they leave (from your own `U8.EXE`), and
  Ultima IX's days with the places people walk to. The existing `npc-*`, `actor-*`, `schedule-dump`,
  `activity-*` and `monster-*` commands stay.
- **Saves and story flags for every game with saves titan reads:** two more pairs of commands
  that are the same in `u6`, `md`, `u7`, `u8` and `u9`. `saveset-list` and `-export` say what is in
  a save: the date and time in the game, where the Avatar is, who is in the party with their
  strengths and belongings, and the notes in Ultima VII's notebook and Ultima IX's diary.
  `flagset-list` and `-export` show the story flags of a save (`--save`) or a new game with what
  the game's own scripts do with each one: who sets it, who checks it, what one has to say for it
  and what is said then. Flags have names where there are any to find: from Exult's own lists, from
  Ultima VIII's scripts, or after the person or thing that sets them. Nothing is changed in a save.
  The existing `save-*`, `gamestate-dump`, `flags-*` and `gflag-dump` commands stay.
- **What Ultima VII's story flags do:** `u7 flagset-list` and `-export` now say in plain words, of 822 flags
  of The Black Gate and all 698 of Serpent Isle, what each one does in the story: when it is set, and what
  that changes. 118 get a clearer name as well, such as "Finnigan Asked Deep Forest Latitude". What isn't
  certain begins with "Probably". Each flag also has the `town` or place it belongs to. A mod's flag that it
  uses for something else gets no note.
- **Serpent Isle's zones have their real names:** `placeset-list zones`, `map-render --zone-profile si_zones`
  and the like call them what the game's own spell In Wis does. Many had a guessed name or none: zone 0 is the
  Castle of the White Dragon, not Monitor, and "Unnamed Subregion 17" is the Temple of Discipline. Their
  numbers and borders are as before.
- **What people say while a flag is off, and once it is on:** `u7 flagset-list global --flags 67` shows
  how each conversation in The Black Gate or Serpent Isle changes with a flag: what somebody says
  instead, what one can ask them about then, and what else has to be so for it. It is read from the
  game's own scripts, so it holds for a mod too. Flags also name the `person` they are about, as do
  Ultima VI's and Martian Dreams'.
- **How far the story of Ultima VII is, by its flags:** titan now knows 17 points of the story of The Black Gate,
  from the murder in Trinsic to the Black Gate, and which flags are on by then. Two are optional: joining the
  Fellowship, and following Elizabeth and Abraham. Flags that would keep somebody from handing over what you
  need are left off, and each point says what flags alone don't bring. Up to the Ethereal Ring one can play
  on from them; the last five only show what people say. Serpent Isle has 20, from the banquet in Monitor
  to Sunrise Isle. One can play on from the first six, up to Captain Hawk's fine; from the crossing to
  Moonshade on they only show what people say. Front ends read them from `PlacedSet.stages`.
- **`u7 flags-set`:** sets or clears story flags (`--on 5,7-9 --off 12`) in a new copy of a save of The
  Black Gate or Serpent Isle, Exult's or the original game's `GAMEnn.U7`. The new save goes to the next free
  slot, or where `-o` says, and can get a title of its own (`--title`). The save it starts from is never
  changed, and nothing but the flags and the title differs. `--dry-run` only shows what would change.
- **Notes on Martian Dreams' flags:** `md flagset-list talk --flags 922` now also says when the game itself
  turns a flag on, what it does then, and what switching the flag in a save doesn't do: the canals have
  water only while two flags are on, and the cable at the tower isn't mended by one. There are notes on 85
  flags, nearly all that the game's program sets or checks, and names for 59 (`Tesla: the capsule is open`),
  also in the conversations. Five of them no conversation uses, such as the one for the game's debug keys.
- **Notes on Ultima VI's flags:** `u6 flagset-list` now says what the game itself does with five flags: the
  castle key (while it's off, guards let the party go), the Orb of the Moons, the sacred quest, knowing
  Gargish, and one that does nothing. No other flag matters outside the conversations, but for who has met whom.
- **Ultima VI as its program has it:** the Avatar has the face the player chose (a horse has the first
  portrait), and wisps, guards and gargoyles have theirs. Eggs say whether they hatch by day or by night, and
  whose side what comes is on. Gold, reagents and other light things have their real weight, a tenth of
  what the file says. Conversations name what they ask about rightly (how many *others* are in the party,
  the player's name), and people's days say `sit` and `come up to talk`. Martian Dreams has its own
  weights, activities and counts.
- **Faces in Martian Dreams:** people who share a portrait in the game have it in titan's lists too, such as
  Lowell and Melies in their dreams. The Conveyor and the Tower no longer have the Avatar's, which is
  called that now in `sprite-list portraits`, and an Avatar who is a woman has a woman's. Those whose looks
  change in the story, such as Chsheket, have the one of the save.
- **Saves of GOG's Ultima VI and Martian Dreams:** titan now finds the save you play on. GOG's version
  keeps it in `cloud_saves`, where only the parts of the world you have been to are written; titan
  reads the rest from the game's own folder. Copies of a save beside it whose names begin with
  `SAVEGAME`, such as `SAVEGAME.001`, are listed as well.
- **Books, names, conversations and scripts for every game:** four more pairs of commands that
  are the same in every group. `bookset-list` and `-export` show what one can read: books, scrolls,
  signs, plaques and gravestones, page by page. `textset-list` and `-export` show the names of
  things and the game's messages. `talkset-list` and `-export` show what people say: what one can
  ask, what is answered, when, and what it sets off, with a jump to where the talk goes on.
  `scriptset-list` and `-export` show the game's own code. Every list takes `--find WORDS`, to look
  through one set or all of them. New to titan are the books and conversations of Ultima VII and
  VIII, read by following their scripts and with who says each line, both Ultima Underworlds'
  conversations, books and
  signs, all of those of Lazarus, Ultima IX's conversations with who says each line, and Ultima
  VIII's usecode and Ultima IX's triggers as text. Under `u7`, `--mod` shows a mod's. In Python,
  `titan.texts` holds, searches and exports all of them the same way and `titan._meta.list_texts`
  lists a game's for front ends. The existing `converse-dump`, `book-dump`, `books-*`, `look-dump`,
  `text-*`, `localization-export`, `usecode-*` and `credits-decrypt` commands stay.
- **3D models for every game that has them:** `modelset-list` and `modelset-export` are the same
  two commands in `u5laz`, `uw1`, `uw2` and `u9`. The first lists a game's sets of models with what the
  game calls each one, and the size, parts and textures of some (`--models 3,7-9`); the second
  writes them with their textures as GLB files, which Blender and Windows open, or as pictures from
  any side (`--format png --turn 45 --tilt 20`). New to titan are the furniture and doors inside
  Ultima Underworld I's program, and Lazarus's models one by one: people and creatures, weapons and
  armour, things and pieces of ground. In Python, `titan.models` reads, draws and exports all of
  them the same way, without a graphics card, and `titan._meta.list_models` lists a game's for front
  ends. The existing `model-*` commands stay.
- **Animations for every game:** `animset-list` and `animset-export` are the same two commands in
  `u5laz`, `u6`, `md`, `uw1`, `uw2`, `u7`, `u8`, `uo` and `u9`. The first lists who and what moves in a
  game (people and creatures, things, effects, water and lava, cutscenes) and what each one does
  (`--figures`); the second writes that as moving GIFs, or every picture as PNG (`--format png`),
  for some moves (`--moves`), from one side (`--facing south`) or, for 3D models, from any
  (`--turn`, `--tilt`). New to titan are Ultima Underworld's creatures and cutscenes, how people and
  creatures walk in Ultima VI and Martian Dreams, Ultima VII's people from all four sides,
  Ultima VIII's introduction and ending, the newer creatures in Ultima Online's
  `AnimationFrame*.uop`, and the motions of Dungeon Siege and Lazarus (`.prs`). Ultima IX's
  creatures have the moves its program gives their class, with what each one is for (`walks
  forward`, `turns left`). Under `u7`,
  `--mod` shows a mod's. In Python, `titan.animations` reads and exports all of them the same way and
  `titan._meta.list_animations` lists a game's for front ends. The existing `animation-*`,
  `anim-dump` and `shape-animate` commands stay.
- **Ultima VII's films:** `u7 animset-list cutscenes` and `u7 animset-export cutscenes` show and
  export the films of Black Gate's ending (3, from `ENDGAME.DAT`) and of Serpent Isle's
  introduction and ending (14, from `INTRO.DAT`), at the speed the files give; `--mod` shows a
  mod's. They are FLIC films. In eight of them the first picture gives a length that is a byte too
  long, which titan corrects as it reads. The voices, words and fades the game adds aren't in them.
- **The voices of Ultima VII's films:** `u7 soundset-list scenes` and `u7 soundset-export scenes`
  show and export what is said in Black Gate's ending (3 recordings, from `ENDGAME.DAT`) and in
  Serpent Isle's introduction and ending (14, and the thunder, from `INTRO.DAT`), each with its first
  words and who says them; `--mod` shows a mod's.
- **Ultima IX's and Ultima Online's films:** `u9 animset-list cutscenes` lists the 12 films in
  `Movies` (MPEG-1, though they are called `.dat`) and `uo animset-list cutscenes` the introduction
  (`Music/Intro.bik`, a Bink film). `animset-export` writes a film as a video with its sound:
  Ultima IX's unchanged as `.mpg`, Ultima Online's converted to `.mp4`. `--format gif` and `png`
  still write pictures without sound. In Python, `Animation.sound` gives a film's sound and
  `Animation.video` writes it as a video.
- **New dependency:** PyAV (`av`), which reads films with the FFmpeg libraries it brings. `pip`
  installs it with titan; it's a download of about 30 MB.
- **Fonts for every game:** `fontset-list` and `fontset-export` are the same two commands in
  `u5laz`, `u6`, `md`, `uw1`, `uw2`, `u7`, `u8`, `uo` and `u9`. The first lists a game's fonts, or the
  characters of one with how wide each is; the second writes them as PNG, one image a character or
  all in one (`--sheet`), with a table of where each goes, or writes your own words in the font
  (`--text "Hail, Avatar"`). New to titan are the fonts of Ultima VI's and Martian Dreams' story
  (`U6.SET`, `FONTS.LZC`), both Ultima Underworlds (`FONT*.SYS`), Ultima Online's Unicode fonts
  (`unifont*.mul`), and those of Ultima VII, VIII, IX, Dungeon Siege and Lazarus as fonts rather
  than as pictures. Under `u7`, `--mod` shows a mod's. The existing `font-*` commands stay.
- **Object types for every game:** `typeset-list` and `typeset-export` say what kinds of things
  there are in `u5laz`, `u6`, `md`, `uw1`, `uw2`, `u7`, `u8`, `uo` and `u9`, and what holds for each
  one: its weight and size, what a weapon does and armour protects, what a container takes, where
  it is worn, whether it gives light or can't be walked on. New to titan are what the weapons,
  armour, containers, lights and food of both Ultima Underworlds do (`OBJECTS.DAT`), Lazarus's
  and Dungeon Siege's weapons, armour, spells and things, and what weapons and armour do in
  Ultima VI, Martian Dreams (with how warm clothes are), Ultima VIII and Ultima IX (with its
  shields, special attacks and named pieces), which only your own `GAME.EXE`, `U8.EXE` or
  `u9.exe` has. The existing `typeflag-dump`, `tileflag-dump`, `typename-*` and
  similar commands stay.
- **The spells of Ultima VI:** `u6 typeset-list spells` and `typeset-export spells` have all 80:
  their circle, words of power and reagents from your own `GAME.EXE`, and what each one does, to
  whom, how far it reaches, how long it lasts and who can resist it.
- **The spells of both Ultima Underworlds:** `typeset-list spells` and `typeset-export spells` in `uw1`
  and `uw2` have all 53 and 69: their runes and circle from your own `UW.EXE` or `UW2.EXE`, the mana
  and level they take, and what each one does, with the damage, how long it lasts and what helps
  against it. Spells that last have the icon the game shows meanwhile. The lists also have the few
  spells without runes, and say which ones the program does nothing with.
- **The spells of Ultima VII:** `u7 typeset-list spells` and `typeset-export spells` have all 72 of The
  Black Gate and, with `--game si`, of Serpent Isle: their circle, mana and level, words of power,
  reagents and picture in the spellbook, and what each one does, to whom, how far it reaches, how long
  it lasts and what helps against it. The words of power are read from the scripts, so with `--mod` they are
  the mod's, and the list says which spells a mod has changed. Serpent Isle's Blink and Time Stop turn
  out never to work.
- **The spells and rituals of Ultima IX:** `u9 typeset-list spells` and `typeset-export spells` have all 36
  spells and nine rituals: their words of power and reagents from your own `misctext.flx`, circle, element,
  mana and picture in the spellbook, and what each one does, how much it harms or heals, and how long it
  lasts, by the caster's mana or from a scroll. The large stone that only creatures throw is there too. The
  spellbook's pictures have their spells' names in `gumpset-list windows`, which now also has the three that
  were among the textures of 3D models.
- **The spells of Ultima VIII:** `u8 typeset-list spells` and `typeset-export spells` have all 36 of the four
  schools: their words of power, reagents and mana, a picture of the token, focus or book, and what each one
  does, to whom, how much it harms or heals, and how long it lasts. For sorcery it also says where the red
  candles and the reagents go on the pentagram, and how many uses each focus holds. The names of the
  spells and reagents are read from your own usecode, so they are in its language: English, French or
  German.
- **The Magery spells of Ultima Online:** `uo typeset-list spells` and `typeset-export spells` have all 64,
  with their words of power, reagents, mana, the Magery and time casting takes, the spellbook's picture,
  and what each one does, to whom, how far it reaches, how much it harms or heals, and how long it lasts.
  The names are read from your own client; what the spells do is as on the official servers.
  `uo gumpset-list windows` names the pictures after their spells.
- **Places and zones:** `placeset-list` and `placeset-export` list the places titan knows of in
  `u5laz`, `u7`, `uo` and `u9`, with where they are: Ultima VII's towns, buildings and dungeons, with
  their signs and who is there, and Serpent Isle's zones; Ultima IX's rooms, its zones with the
  monsters that may turn up in them, and the points on its roads; the places Lazarus's makers named;
  Ultima Online's houses and ships, and with a server profile the regions of every map.
  `titan._meta.list_placed` lists both for front ends.
- **Ultima Online's houses and ships as pictures:** `uo sprite-list houses` and `uo sprite-export
  houses` show each one put together from its pieces.
- **Ultima V: Lazarus has pictures:** the same commands under `u5laz` show and export the
  textures of Dungeon Siege and Lazarus: things in the inventory, portraits, ground and
  buildings, things, people and creatures, effects, windows and buttons. Those the mod's
  makers left as Photoshop files, which the game reads too, are among them.
- **More outputs reported:** `TITAN_RESULTS_FILE` now also names the files that
  Ultima Online exports and the U6, U8, U9 and UW2 palette exports write when you
  don't choose a folder.
- **Set up one game from a front end:** `titan._meta.configure_install` saves one
  install in a `titan.toml`, keeping everything else and a backup, without
  running `titan setup`. `refresh_installs` looks for newly installed games.
- **Config problems, found and fixed:** `titan config` now ends with what's
  wrong with titan's config: an older copy that titan reads instead of your
  main config (e.g. a `titan.toml` in the folder you run titan from),
  entries only an older `titan setup` wrote, and paths that no longer
  resolve. `titan config --fix` applies the fixes titan knows: it renames a
  shadowing copy to `.old`, edits a file only after backing it up (`.bak`),
  and extracts U8's map data; it never deletes anything. Other commands print
  one warning line while a copy shadows your main config.
- **`u7 map-render --resolution full|75|50|25`:** renders at a fraction of
  full size. A full-world render (`--full`) now defaults to 25%, about 6000
  px square instead of 25000; pass `--resolution full` for the old size.
  The guided wizard asks for the size too, after the area, and saves at it
  (it used to save at full size only).
- **`u7 map-render` without an area renders the whole world:** given options
  but no `--superchunk`, chunk range or `--full`, it renders the full world at
  25% instead of stopping with an error. The guided wizard now offers the
  full world first when no area was supplied.
- **Front-end contract number:** `titan._meta.CONTRACT` versions what front ends
  such as titan-desktop use from titan, separately from the release number, so
  a front end can check one number instead of probing for features.
- **`u7 map-render --mod`:** renders a mod's or Exult custom game's map with
  its art fixes, without pointing `--map-root` at its folders by hand. The
  mod's map files replace the base game's one by one, as in Exult, so a mod
  that changes a few areas shows the rest of the world as the game has it.
- **Map lists, for front ends:** `titan._meta.list_maps()` lists the maps a
  flavor has and how to render each: Ultima 7's main world and Exult's
  extra maps (a mod's own maps included), Ultima 8's maps with items and
  Ultima 9's regions, by name ("Britannia", "Covetous Level 2") with the
  region number; development and test maps are marked.
  Ultima 6 and Martian Dreams (the surface and each underground level),
  Ultima Underworld II (each level in `LEV.ARK`, by name) and Ultima Online
  (each facet the client ships, exported whole by `uo map-export`) are listed
  too. The command category "Maps & world" is now called "World".
  Each of a mod's maps says what the mod does to it: edits the base game's
  map (with how many superchunks of layout and objects, and terrain chunks,
  it changes), replaces it, or adds a new one.
- **Flavors, for front ends:** `titan._meta.list_flavors()` lists every way
  a game can be worked on: for Ultima 7, each install as played by Exult
  or by the original DOS game, with Exult's mods and custom games under
  Exult; for Ultima 8, the DOS game's, Pentagram's and ScummVM's saves (with
  whether titan can read each); for Ultima Online, each configured client
  (for example the EA Classic Client and UO Forever), plus clients the
  registry records that no entry names; and for every game,
  the configured install plus copies a store or your `[search] folders`
  hold. Ultima 7's DOS saves (`GAMEnn.U7`) are now listed too.
- **Setup finds games where your launchers installed them:** `titan setup`
  now reads where Steam (every library), GOG (Galaxy and offline installers),
  EA's installer, Ultima Online clients registered the classic way (as UO
  Forever's installer does), Windows' installed-programs list, Heroic and
  Lutris installed each Ultima game, before looking in the usual
  folders, so games in custom libraries and folders are found. It says
  where it found each one (`Found Ultima 9 (Steam): ...`). Nothing goes
  online. A new optional `[search] folders` list in `titan.toml` adds your
  own folders to the search, and the usual folders are now checked on every
  fixed drive, not just C: to G:. For front ends,
  `titan._meta.store_installs()` lists each store's copy as verified,
  registered (listed but incomplete) or missing, and found installs say which
  store they came from.
- **Command categories for front ends:** every command now says what it's
  about (archives, palettes, shapes and art, models, audio, maps and world,
  characters, saves, text, data tables) through
  `titan._meta.command_metas()`, so a front end can group commands without
  guessing from their names.
- **The configured install, for front ends:** `titan._meta.configured_install()`
  returns the install your `titan.toml` selects for a game, with its files
  and any `[<game>.paths]` overrides, and the configured paths that are
  missing. Commands now take their default game folders from it in one
  shared place, now for U6, Martian Dreams, both Ultima Underworlds,
  Ultima 7 (both games), Ultima Online, Ultima 8 and Ultima 9; nothing changes in how the
  commands behave, except that some setup mistakes now exit 78 with the
  setup hint and the missing path, like other setup problems (was 1): a
  `[uo.game] install` naming a missing `[uo.installs.*]` entry, and a
  `[u8.paths]` map file or `[u9.paths]` file that doesn't exist.
- **U8 front-end metadata fix:** the browsers' and `npc-animation-report`'s
  `--shapes` (and `map-browse --globs`) are now described as the
  `U8SHAPES.FLX` / `GLOB.FLX` archives they take, not as extracted folders.
- **Every file and folder input is described for front ends:** each
  command's file and folder parameters now say what they take (a game file
  or folder from the install, the user's own file or folder, a save, a
  working folder or a palette) through `titan._meta.command_metas()`, and
  install inputs name the install file that fills them (`resources`, e.g.
  `u7 shape-export FILE` → `shapes`). A new `install-dir` kind covers
  `--gamedir`, U7 `--static` and similar folders. A test fails when a new
  file or folder parameter has no kind.
- **Update check:** `titan --version` now tells you when a newer titan is
  on PyPI, and how to update. It asks PyPI at most once a day, sends nothing
  about you, and gives up quickly when you're offline. Ordinary commands
  never check. Set `TITAN_NO_UPDATE_CHECK=1` to turn it off. Front ends can
  ask too, with `latest_release()` and `is_dev_build()` in `titan._version`.
- **Front-end metadata for every command:** the 70 commands that had no
  `@meta` tag now have one, so `titan._meta.command_meta()` describes every
  visible command. Most of them print a report (`results=("text",)`): the
  U9 `-info`/`-list`/`-show` inspectors, U6 `lib-list`, `object-list`,
  `actor-list` and `flags-*`, `u8 save-list`, `uw2 object-info`, and root
  `flex-info`, `flex-list` and `config`. Some also say what their
  parameters mean: `u9 save-check --json` is an output file, `u7 map-create
  --output-root` and `dialogue prepare --workdir` are output folders, and
  `dialogue validate`/`launch --workdir` read the folder `prepare` writes.
  A new test fails when a visible command has no tag.
- **Ultima Underworld in setup:** `titan setup` now finds Ultima Underworld
  and Ultima Underworld II installs, including both games inside a GOG
  "Ultima Underworld 1+2" folder, and writes `[uw1.game]` / `[uw2.game]`.
  `titan config` shows `[uw1.game]` too.
- **One way to find installs, for every game:** front ends can find and check
  installs without running setup's prompts. `titan._meta` now has
  `find_installs(game_id)`, `inspect_install(game_id, path)`,
  `discover_installs(game_id, path)` and `install_candidates(game_id)`, which
  return `Installation` records (root, resources found, problems, settings),
  and `install_config(install)`, which gives the `titan.toml` section to
  write. Every game with a config section supports them: U6, Martian Dreams,
  UW1, UW2, U7 Black Gate and Serpent Isle, U8, U9 and UO. Setup uses the same
  code, so the CLI and front ends agree on what counts as an install.

### Changed

- **Underworld colours use the full range:** textures, sprites, models and maps of both
  Ultima Underworld games come out up to 1.2 % brighter. Their palettes store 64 levels
  a channel, and titan scaled them to 0-252; white is now 255, as in the other games.
- **`u7 music-export --target gm` picks better instruments:** it translates all 128 of the
  MT-32's instruments (it knew eight and left the others' numbers as they were), leaves out the
  parts an MT-32 doesn't play, and bends notes as far as that device does.
- **`u7 music-export ENDSCORE.XMI` writes one file per song** (`ENDSCORE_0.MID` to
  `ENDSCORE_4.MID`). It used to put the five on top of each other in one file.
- **Ultima IX's compressed sounds and music decode twice as fast,** with the same result.
- **U9 3D map renders draw leaves and sails solid:** `u9 map-render-3d` used to
  draw trees, fences, banners and sails as if they were glass, in no particular
  order, so sails looked see-through and far branches could show in front of
  near ones. Water and glass are still see-through. `u9 map-export-glb` also
  stops hidden texture colours from tinting the edges of leaves; export a scene
  again to get that part.
- **No purple outlines on U9 maps:** U9's artists marked see-through areas in
  magenta, and some textures kept pixels a shade off it as a purple outline
  (snow on pines, sails, window panes). `u9 map-export-glb` and the object layer
  of `u9 map-render` now treat those pixels as see-through. Texture exports still
  give the game's exact pixels.
- **`titan setup` prepares U8's maps:** it extracts U8SHAPES.FLX and GLOB.FLX
  into titan's `u8/shapes` and `u8/globs` working folders when they're empty,
  so map commands (and front ends) find them ready.
- **U6 and Martian Dreams `map-render` write into titan's exports:** an
  omitted `-o` used to mean a file in the current folder; it is now
  `<data folder>/<game>/exports/map-render/` and is reported to front ends.
- **UW2 `map-render` and UO `map-export` report each PNG:** front ends that
  read `TITAN_RESULTS_FILE` get the images, not just the folder, also when
  the folder is titan's own default.
- **U7 map file names name the map:** `u7 map-render` and `u7 map-export-json`
  now name an omitted output after the game and map number
  (`u7_si_map01_full_classic_25pct.png`, `u7_bg_map00.json`), so renders of
  different maps no longer overwrite each other.

- **Library code no longer prints:** saving a Flex archive, reading a
  damaged one, importing an oversized U7 frame and writing animation
  metadata now report through logging, so code using titan as a library
  gets no stray output. The commands print the same lines as before, except
  that these warnings now start `Warning:` (was `WARNING:`), like titan's
  other warnings. Flex imports still ask whether multi-frame U7 shapes
  animate; library callers pass a `choose` callback or an explicit choice.
- **Font creation without the wizard:** the `u7 font-create` wizard now
  lives in `titan.fonts.wizard_ui`, and `titan.fonts.wizard` holds the work
  itself with no prompts or printing. Front ends and scripts can build a
  font from recipe values in memory (`config_from_recipe_data()`, then
  `create_font()`), or step by step (`render()`, `mapped_glyphs()` for a
  preview, `encode()`, `write_outputs()`). The command's output is
  unchanged. `font-create` also reports the shape and archive it writes
  through `TITAN_RESULTS_FILE`.
- **Option names now match across games.** The old spellings still work, and
  `--help` shows only the new ones:

  | Old | New | Where |
  |---|---|---|
  | `--gamedir` | `--game-dir` | U6, Martian Dreams, UW1, UW2 |
  | `--savegame` | `--save` | Martian Dreams |
  | `--nonfixed` | `--save` | U8 (U9's `--nonfixed`, a region file, is unchanged) |
  | `--gamedat` | `--save` | U7 commands that read a GAMEDAT folder or Exult save |
  | `--output` | `--output-dir` | Commands that write a folder of files; `-o` is unchanged |
  | `--output-root` | `--output-dir` | `u7 map-create`, `u3 map-create` |
  | `--json` | `--format json` | `uw1 texture-info`, `uw2 map-verify`, `uw2 shape-info`, `u7 save-list` |
  | `--json FILE` | `-o/--output FILE` | `u9 save-check` |

  Front ends reading `@meta`: parameter names are unchanged except the
  four `--format` commands above, whose `json_output` is now `output_format`.
- **U9 NPC commands' `--save` flag** is no longer tagged as a save for front
  ends: it's an on/off switch saying FILE is a save, not a save to pick.
- **Config loading:** titan's U8 code now reads `[u8]` directly, and loading
  a config without U8 settings no longer imports the U8 package. The
  top-level `[game]`/`[paths]` copy of `[u8]` is kept for older readers
  outside titan but is deprecated.
- **Clearer errors and exit codes.** titan's own errors now print as one
  `ERROR:` line instead of a traceback, and the exit status says what kind of
  problem it was: `78` titan isn't set up for this (no install configured, a
  missing configured folder, or an invalid `titan.toml`, with a hint to run
  `titan config` / `titan setup`), `65` a damaged or unexpected input file,
  `66` a missing file, `69` unsupported here (or an optional library is
  missing), `74` a read/write failure, and `70` a bug in titan (the traceback
  is still printed). Before, most of these exited `1`. An invalid
  `titan.toml` used to crash with a traceback; it's now reported. For code
  using titan as a library, every game's error class now derives from
  `titan.errors` (`TitanError`, `ConfigError`, `InvalidDataError`,
  `UnsupportedError`), and they keep the built-in types callers already catch.
- **Default export folders no longer depend on where you run titan.** The U7
  and U8 browsers, `u8 world-query`/`egg-query`, `u8 npc-animation-report`
  and `u9 save-browse` used to write to a `titan-out/` folder in the current
  directory when no `-o` is given; UO exports without a configured output
  used `uodata/` there. They now write to titan's data folder, under
  `<game>/exports/<command>` (`titan config` shows the data folder), and
  still print where things went. Passing `-o` works as before.

- **U7 wizards split into logic and terminal halves.** The interactive parts
  of `shape-create`, `map-render`'s guided mode, `world-query`, `egg-query`
  and `container-browse` now live in `titan.u7.shape_wizard_ui`,
  `map_wizard_ui`, `world_workflow_ui`, `eggs_ui` and `container_ui`; the
  original modules keep the conversion, rendering and query code, which no
  longer prints. What you see in the terminal is unchanged. For code that
  imported them: `run_wizard` (and `run_from_config`, `show_preview` for
  shapes) moved to the `_ui` modules.
- **`u7 places-export` takes half the time:** finding the dungeons takes 4 seconds in Black Gate
  and 10 in Serpent Isle, not 9 and 17. What it finds is the same.
- **Library progress and warnings go through `logging`.** titan's library
  code logs to `titan.*` loggers; the CLI shows INFO lines as before and
  warnings/errors as `Warning: ...` / `ERROR: ...` on stderr. A test now
  stops new `print`/`input`/terminal-toolkit use in library modules.

### Added (front ends)

- **Option sets:** `@meta(option_sets={title: options})` groups options with
  no parent of their own behind one titled switch (U8's `--no-*` type-flag
  exclusions, UW2's geometry tuning). U8, U9, UW2, UO and Martian Dreams map
  commands now lay their options out like U7's; U8 `map-render --view`, UW2's
  orientation, texture transform, model style, solid fill and grid
  coordinate options, and U9's object source and footprint style are now
  Choices.
- **Option layout:** `@meta` can say which options belong under another
  (`option_groups`), which replace a switch while it is off
  (`option_alternatives`) and what an omitted option amounts to (`defaults`),
  so front ends can nest them. `u7 map-render` is the first command tagged.

- **Run results file:** set `TITAN_RESULTS_FILE` to a path and titan writes
  `{"outputs": [...], "exit_code": N}` there when a command ends, listing what
  it wrote. `flex-extract` and `uw1 texture-export` report so far; more
  commands will follow. `titan._config.export_dir(game, name)` gives the
  default export folder.

### Fixed

- **Knowing Gargish in Ultima VI** was read and written at the wrong place in a save, so
  `u6 flags-set --gargish` did nothing in the game, and `flags-dump`, `flags-compare` and `gamestate-dump`
  could show it wrongly. It is at `0x1C4F` of `OBJLIST`; titan had it at `0x1C5F`, where the game keeps a
  counter for finding ways. A save changed that way before is unharmed: set the flag again.
- **`u6 converse-dump` and `md converse-dump`** put the names of known variables (`KARMA`,
  `PARTYLIVE`, ...) beside the wrong numbers. In these scripts a variable's number comes before
  the operator that reads it.
- **Names of things in Serpent Isle mods:** names a mod stores as nothing but a zero byte are no
  longer shown as one.
- **Ultima IX saves titan refused to read:** a save made while someone was finding a way around
  an obstacle, or when the game had only just set up a hanging object, could fail with "contains a non-finite
  value". The game saves three numbers there that it hasn't set. Titan now accepts any value in
  them.
- **Compressed Creative Voice recordings** (4 bits a sample) came out too loud and distorted.
  titan now decodes them as a Sound Blaster does. Of the games' recordings only the thunder in Serpent
  Isle's introduction is stored like that; the others are unchanged.
- **Ultima IX textures' anchors** can lie outside the picture (they are signed numbers). titan showed
  those as over four billion.
- **Colours of Ultima VII's introduction:** `u7 palette-export INTROPAL.DAT` gave garbled
  colours. Palettes stored in pairs, as in that file, are now read as the game does.
- **Underworld's `PANELS.GR`:** `uw2 shape-info`, `shape-export` and `shape-batch` can read
  it. Unlike the other `.GR` files it holds bare pixels, without a size for each picture.
- **Rooms hidden in Underworld II's 3D maps:** the game lowers some ceilings with bridges, and titan drew
  those even without `--include-ceilings`. It now leaves them out, mostly in the sewers and the Pits
  of Carnage.
- **Ragged edges of higher ground on Underworld II's maps:** on `uw2 map-render`, a lower floor could
  cover a strip of the higher one to its right or in front of it.
- **Full-size maps of Underworld II took minutes a level.** They now take a few seconds: walls are
  drawn many times faster.
- **Ultima Online's gumps decode four to fourteen times faster** from `UOP` files, in
  `uo gump-export` too.
- **Ultima Online's largest art:** map rendering left out items whose art is over
  128 KB, such as three in the UOForever client.
- **`u9 icon-list` and `u9 icon-export-all` start at once** instead of after seven
  seconds: titan reads only the materials of the 3D models to see which textures they use.
- **Ultima IX textures decode about ten times faster**, which every command that draws or
  exports them gains from.
- **An unreadable map note in Underworld II:** titan couldn't decompress one block of
  the retail `LEV.ARK` (318, a level's map notes) and called it damaged. The game's
  compression may copy from before the start of a block, where it finds zeros.
- **Flex files:** `flex-list` and `flex-extract` gave some of Serpent Isle's ground tiles
  names made up from their pixels; Ultima VII's files have no names. A file cut off
  in its record table is now reported as damaged instead of ending in a traceback.
- **A game that was moved or deleted:** `titan config` now says the game's
  folder is gone, once, and names the folder where titan found the game, if it
  did. It used to list every file in the old folder (39 for Ultima IX), or
  nothing for Ultima Online. `titan setup` then offers the folder it found
  instead of the old one, for every game, and moves mod and USECODE paths inside
  the old folder along with it. Setup could not change Ultima VIII's folder at
  all before.
- **`titan setup` with named Ultima Online clients:** it now asks about the one in
  use (`[uo.game] install`) and corrects that client's folder if it is gone. It
  used to set `[uo.game] base`, which a named client overrides.
- **`titan setup` without Ultima VIII:** it recorded the current folder as
  Ultima VIII's when it found none. It now leaves the game out. If your config
  has such an entry, `titan config` points it out.
- **Mistakes in `titan.toml`:** an entry of the wrong kind, such as `u6 = 5` or
  `search = "D:/Games"`, stopped some commands with a traceback and was ignored
  by others. Every command now names the entry and says what it should be.
- **U8 gumps and other archives exported under world-object names:**
  `u8 shape-batch` named every slot after the usecode class with the same
  number, whatever the archive, so `U8GUMPS.FLX` gave files such as
  `0037_FLOOR` (spellbook text) and `0117_CHEST_NS`. Those names now go only
  on shapes from `U8SHAPES.FLX`; other archives get plain slot numbers
  (`0037_f0000.png`). The same goes for a folder of `.shp` files that
  `extract_all` wrote from another archive (its `.meta.txt` names the source).
- **U8 maps with an old setup's default save:** early `titan setup` releases
  wrote `[u8.paths] nonfixed = "U8SAVE.000"` whether or not that save
  existed, so map commands failed with "No such file" on installs without
  slot 0. That default now means the base world unless the save is there. A
  missing `U8SAVE.000` set to a path outside the save folder is still an error.

- **U7 maps on Linux with a lowercase `palettes.flx`:** `u7 map-render`,
  `map-render-json` and `map-sample` stopped with "Palette not found" unless
  the file was named `PALETTES.FLX` exactly. They now find it in any casing,
  as they already did for the game's other files.
- **Map commands wrote into the current folder or the game install:** with no
  `--output`, Ultima 7's `map-render`, `map-render-json` and `map-sample`,
  Ultima 8's `map-render` and `map-sample`, and Ultima 9's `map-render` and
  `map-export-glb` wrote to the current folder (Ultima 9: beside the terrain
  file, inside the game's install). They now write to titan's exports folder
  for the command, like other commands, and front ends are told the file.
- **Exult custom games listed under both parts of Ultima 7:** a custom game
  (an `exult.cfg` game such as one made in Exult Studio) now appears only
  under the part its own data comes from, Serpent Isle when it has Serpent
  Isle's paperdolls or speech, the Black Gate when it has the Black Gate's
  endgame or speech, and under both only when its data says neither. The data
  is read from the game's `static_path` when `exult.cfg` sets one.
- **Ultima 7 installs found as the wrong game:** setup and install detection
  could list a Serpent Isle folder as a Black Gate install (or the reverse)
  when the folder's name didn't say which game it was, such as
  `ultima7si_no_exult`. titan now tells the two apart by files only one game
  ships (`SISPEECH.SPC` and `PAPERDOL.VGA` for Serpent Isle; `ENDGAME.DAT`
  and `U7SPEECH.SPC` for the Black Gate), then by Exult's settings and the
  folder name. A folder you choose yourself still counts as the game you
  asked for unless its files are the other game's: setup then says so and
  doesn't use it. If an older setup recorded the wrong game's folder,
  `titan config` now says so, and `titan config --fix` (or running
  `titan setup` again) replaces it, and its game files and GAMEDAT, with the
  right install when titan finds one.
- **`u7 monster-report --game si`:** the world-object part of the report
  (`monster_world_objects.csv`) was read with Black Gate's shape metadata;
  it now uses Serpent Isle's.
- **`u7 monster-report --mod` and `u7 gamedat-info --mod`:** a mod name that is
  not configured, or a mod with no saved game state yet, quietly used the base
  game's GAMEDAT. Both commands now stop with an error naming the mod (and, for
  an unknown name, the configured ones).
- **U7 mod save folders:** `titan setup` writes each mod's save folder as
  `saves` under `[u7bg.mods."<name>".paths]`, but the world picker only read
  `savegame`, so the setting was ignored. The picker now reads `saves` (and
  still accepts `savegame`), and `titan config` checks it as a save folder.
- **`u7 monster-report` and `u7 gamedat-info` without `--mod`:** when Exult's
  profile held a played game, they read it even if `[u7bg.paths] gamedat` /
  `[u7si.paths] gamedat` named another folder. A configured gamedat now wins, as
  in every other command.

### Added

- **`titan.protocols`:** small interfaces the games share, for cross-game tools.
  `Palette` (`colors`, `to_flat_rgb()`, `to_pil_image()`) is met by every
  game's palette (U6 and MD, U7, U8, U9, UW1, UW2); `IndexedArchive`
  (`entry_count`, `read(index)`, `None` for an empty slot) by the U8/U7 Flex
  readers, U9 FLX, U6 `.LIB` and UW2 `.ARK` archives.
- **`titan u7 mods`:** lists a game's mods and Exult custom games, with the
  names `--mod` takes, whether each has been played, and its paths
  (`--format json` for every path). `--mod` completes these names in the shell.

### Changed

- **Exit codes:** commands now exit with the kind of problem they hit instead
  of `1`: `65` for a damaged or unexpected input file (including a malformed
  plan or recipe), `66` for a missing file, `73` (new) for an output that
  already exists without `--force`/`--replace`, `74` for a read/write failure
  and `78` for setup problems. `1` now means an error of none of those kinds,
  usually a bad option value. The messages are the same. See "Errors and exit
  codes" in `cli_reference.md`.
- **`TITAN_RESULTS_FILE`:** every command with an output file or folder now
  reports what it wrote (the file, or the folder and the files written into
  it), not only the three that did before.
- **Old U8-only config layout:** top-level `[game]`/`[paths]` (titan's
  original U8-only `titan.toml`) are read as `[u8]`, and `titan setup` now
  moves them under `[u8]` (keeping a `.bak`). The loaded config no longer has a
  top-level `game`/`paths` copy of `[u8]`: code reading
  `get_config()["paths"]` should read `get_config()["u8"]["paths"]`
  (`titan._config.cfg()` already does). `titan config` notes a file that still
  uses the old layout.
- **Faster `import titan`:** the names `titan` re-exports (`FlexArchive`,
  `U8Shape`, `U7Palette`, ...) now load on first use, so importing any titan
  module no longer loads the U8 and U7 readers (`import titan._meta`: 0.35 s
  to 0.06 s). `from titan import U8Shape` works as before.
- **Deprecated:** the old top-level U8 modules `titan.palette`, `titan.map`,
  `titan.shape`, `titan.save`, `titan.credits`, `titan.sound`,
  `titan.typeflag` and `titan.xformpal` warn on import; import from `titan.u8.*`
  (or `from titan import ...`) instead.
- **UW1/UW2 palettes:** `to_flat_rgb()` (bytes) and `to_pil_image()`, as in the
  other games; `flattened_rgb()` and `to_swatch_image()` still work. U8 palette
  read errors are `U8PaletteError` (still a `ValueError`).
- **Code layout (no command changes):** U6 and UW2 commands moved from one
  `cli.py` into `cli/` packages split by topic; the loose U7, U8 and MD
  `*_cli.py` modules moved into their `cli/` packages; the U7 edit-plan readers
  (`ireg-tree-edit`, `actor-rewrite`, `save-repack`) are now
  `titan.u7.edit_plans`.
- **`titan setup` and Ultima Online:** setup now finds and checks the Classic
  Client the same way as the other games: your configured base is the default,
  a folder without client files is rejected (keeping the current setting), and
  a corrected base is proposed like any other. Before, it offered only the
  detected client and saved whatever path was typed.
- **Default output folders:** 24 commands that wrote to a folder (or file) of
  their own name in the current directory when `-o` was omitted now write to
  titan's export folder, `<data folder>/<game>/exports/<command>`, as the
  browsers already did, and print where. They are U6 `tile-export-all`; U7
  `map-export-json`, `map-inventory`, `palette-export`, `shape-cycle-scan`; U8
  `map-render-all`, `map-sample-all`, `shape-convert-u7-all`; U9
  `texture-export-all`, `icon-export-all`, `model-export-all`, `map-atlas`,
  `animation-library-export`, `script-research-export`, `dimension-csv`,
  `spaces-csv`, `treedat-csv`, `areas-csv`; UW2 `map-render`, `map-3d-render`,
  `map-3d-export`, `map-stack`, `model-render`, `model-export`. Pass `-o` to
  write somewhere else. Commands whose default is the current folder itself
  (most extract commands) are unchanged.
- **Ultima 7 mods, one list everywhere:** `--mod`, the world picker (shape,
  NPC, monster and palette browsers, the map, shape and font wizards) and
  `titan setup` now find mods the same way: their `.cfg` descriptions and
  folders in Exult's and the install's `mods` folders, `[u7xx.mods]` tables
  and Exult custom games.
  - `--mod` accepts Exult custom games too, and any letter case.
  - The picker shows each mod's title with the name `--mod` takes, e.g.
    "BLACK GATE KEYRING (Keyring)".
- **Ultima 7 GAMEDAT and saves, one rule everywhere:** with no
  `[u7bg.paths] gamedat` / `[u7si.paths] gamedat` set, every U7 command, the
  world picker and `titan setup` now use Exult's live game state (`exult.cfg`'s
  `gamedat_path`, else Exult's profile folder) when it holds a played game, then
  the install's own `gamedat`. Before, most commands used only the install's
  `gamedat`, and failed when there was none. Exult's save folder (`exult.cfg`'s
  `savegame_path`, else its profile folder) is now where Exult saves are listed
  from, so saves Exult wrote there are found even when GAMEDAT is configured
  elsewhere.

## [0.8.0]

### Added

#### Setup

- **Ultima 9 on Steam:** `titan setup` now finds Ultima 9 in Steam libraries
  on drives C to G, as well as GOG and manual installs.
- **One data folder for titan's working files:** files titan extracts for
  its own use now live in one place, `%LOCALAPPDATA%\Titan` on Windows or
  `~/.local/share/titan` elsewhere, whichever folder you run titan from.
  titan-desktop uses the same folder, so extracting once serves both. Set
  `TITAN_DATA` to move it; `titan config` shows where it is.

#### Ultima 7

- **Black Gate places:** `u7 places-export -o FILE` writes one JSON file
  naming every town, building, dungeon and outdoor area in Britannia: each
  building's town, outline, doors and signs, and the NPCs who live or work
  there at the start of a new game. Names follow the printed town maps.
  Serpent Isle will follow.
- **Read your Exult saves directly:** `u7 map-render`, `map-inventory`,
  `world-query`, `container-browse`, `egg-query` and `monster-report` take
  an Exult save file (`--gamedat exult00bg.sav`) as well as a GAMEDAT
  folder, so you can look at any saved game without loading it first.

#### Ultima 8

- **Pick saves by slot:** the map commands' `--nonfixed` and
  `u8 save-browse` take a slot number, so `--nonfixed 3` reads
  `U8SAVE.003` from your save folder. `u8 save-browse 3 --compare 0` compares
  two slots. File names and full paths still work.

### Changed

- **Python 3.10 or newer is required.** titan already needed it and
  wouldn't run on 3.9.
- **Ultima 8 maps set themselves up:** the first time a map command needs
  shapes or globs, it extracts `U8SHAPES.FLX` and `GLOB.FLX` from your
  install into titan's data folder without asking, and later runs reuse
  them. Before, it asked you to type the archive's path, and the folders
  only worked from the folder you extracted them in. Folders you named
  yourself with `--shapes`/`--globs` are still only filled after a yes.
  `titan flex-extract U8SHAPES.FLX` and `GLOB.FLX` from your install also go
  to the data folder; other archives extract to the current folder as
  before.
  - **If you extracted before:** your old `shapes`/`globs` folders are no
    longer read. The map commands extract again on first use, and you can
    delete the old folders.
- **Ultima 8 saves in `titan.toml`:** setup now records your save folder
  (`[u8.paths] savegame`) rather than one save. `nonfixed` is an optional
  default you set yourself; without it, the map commands draw the fixed
  world with no save's objects on it. `titan setup` also writes
  `glob = "GLOB.FLX"`.
- **`titan config` is clearer:** shapes and globs that haven't been extracted
  yet show as `[not extracted yet]` instead of `[NOT FOUND]`.

### Fixed

- **Cancelled wizards no longer look successful:** pressing Ctrl+C in a
  wizard or browser, or its input running out before it finished, now exits
  with status `130` and prints `Cancelled.` on stderr. Before, most wizards
  exited `0`, as if they had finished, and a few exited `1` with Typer's
  `Aborted!`. Choosing a wizard's Quit option still exits `0`. This covers
  every wizard and browser, `titan setup` and `dialogue copy`.
- **U7 query commands without a terminal:** `titan u7 egg-query`,
  `world-query` and `container-browse` crashed when their input or output
  was piped or captured. With no filter options they start a wizard, and the
  wizard can't prompt without a terminal. They now run unfiltered instead and
  print every egg, a world summary, or every container. Your terminal still
  gets the wizard.
- **Output that can't show some characters:** when titan's output goes to a
  file or pipe on Windows, characters such as the wizards' `─` separators
  now print as `?` instead of crashing the command. Set
  `PYTHONIOENCODING=utf-8` to keep the real characters.
- **Ultima 8 setup on GOG:** `titan setup` wrote `nonfixed = "U8SAVE.000"`
  without checking it existed, so on GOG installs, whose saves start at 001,
  the map commands failed. Re-running setup removes that value when the file
  is missing; a `nonfixed` you set yourself is kept.
- **Ultima 9 with newer Typer:** with Typer 0.29 or later, U9 commands that
  read game files (`u9 fixed-objects`, `u9 nonfixed-entities`, ...) stopped
  with an error at once. They now work with old and new Typer.

## [0.7.9]

### Added

#### Setup

- **Ultima 6 and Martian Dreams setup:** `titan setup` now finds U6 and
  Martian Dreams installs from GOG Galaxy, GOG offline, Heroic and common
  manual folders. `titan config` shows what was found and checks it is still
  there. U6 and MD commands use the configured game automatically;
  `--gamedir` still overrides it.
- **Ultima 9 setup:** `titan setup` finds common and nested U9 installs and
  checks the texture archives and palette before saving their paths.
  `titan config` shows the U9 settings.

#### Martian Dreams

- **Map rendering:** `md map-render` draws the surface and underground maps,
  with objects and characters, from a new game or a DOS save. Saved water and
  power states show the right artwork, and optional lighting and palette
  cycling match the original game.
- **Game data reports:** `md actor-list`, `md gamestate-dump`,
  `md converse-dump`, `md converse-report`, `md look-dump` and `md book-dump`
  show characters, game state, conversations, object names and books. They
  only read the game files and never change them.

#### Ultima 7

- **Save editing:** new tools edit U7 saves and world files without touching
  the originals:
  - `u7 ireg-tree-edit` moves, deletes and creates objects in the world and
    in containers, and can change an object's shape or frame.
  - `u7 ireg-rewrite` changes individual object details such as frame,
    height, position within a chunk, quality and flags.
  - `u7 actor-rewrite` edits NPC and monster stats, names, schedules, flags
    and other character details. Inventories are kept as they are.
  - `u7 save-repack` puts edited files back into a save archive (Flex or ZIP).
    The edit tools can also write directly into a save.

  You write the changes as a JSON plan, based on what `u7 ireg-tree` and
  `u7 actor-headers` report. Each plan is checked against the exact file it
  was made for, so an out-of-date plan is refused. `--dry-run` shows the
  changes without writing anything, and output always goes to a new file.
  These tools check the file structure, not whether the game will accept the
  result, so test edited saves in the game.
- **World object reports:** `u7 ireg-dump` exports one superchunk's objects
  with their scheduled scripts, attributes, text and readied slots, including
  bodies, spellbooks, virtue stones, barges and other special objects.
- **Game data inspection:** `u7 static-data-dump` covers container, gump,
  weapon, ammo, armour and paperdoll tables, with mod patches and original
  DOS tables (`--data-format retail`). `u7 usecode-disasm` can annotate and
  check scripts, export symbols and show the original version of a function
  a mod has replaced.
- **Map inventory:** `u7 map-inventory` counts every ground tile and object a
  map uses, including fixed objects, starting items and, optionally, container
  contents. Results are ranked by how often each shape and frame is used, and
  written to CSV, JSON and a filterable page with sprite previews. `--sc`,
  `--tile-rect` and `--cx0/--cy0/--cx1/--cy1` limit it to part of the map and
  list every placement there.
- **Container previews:** containers can be shown as their in-game inventory
  artwork, with saved or random item layouts and labels for locked
  containers. Works with BG, SI and mods, and exports HTML, PNG and JSON.
- **Animated imports:** when creating or importing shapes you can choose
  whether multi-frame artwork animates. Scripts use `--animate` /
  `--no-animate` or `conversion.animated` in recipes.

#### Ultima 8

- **Shape browser:** `u8 shape-browse` covers world, gump and font shapes and
  standalone shape files, with search, property filters, animation playback
  and weapon/glow overlays. Exports PNG, GIF, JSON and contact sheets.
- **NPC browser:** `u8 npc-browse` lists characters from saves, GAMEDAT or
  loose files, with names, search, filters, sprite previews, equipment and
  animations. Exports HTML, CSV and JSON.
- **NPC animation reports:** `u8 npc-animation-report` shows one NPC or all
  NPCs with named actions, contact sheets and offline HTML/CSV reports. You
  can supply your own character names in a CSV.
- **Save browser:** `u8 save-browse` lets you search, view and extract save
  contents, including NPCs, equipment, animations and saved game state.
  Compare two saves and export offline reports. Game graphics are not needed
  to inspect saved state.
- **Map browser:** `u8 map-browse` inspects maps, objects and containers,
  with filters, colour overviews and isometric previews. Exports HTML, PNG,
  CSV and JSON.
- **Container browser:** `u8 container-browse` shows nested inventories and
  who owns them on every map. Filter containers and their contents
  separately, check quantities and equipment, and preview items and
  container artwork with saved or random layouts. Exports HTML, CSV, JSON
  and images.
- **Inventory access:** NPC details open their inventories and container
  previews directly, including empty inventories.
- **World and egg search:** `u8 world-query` and `u8 egg-query` search all
  maps, including inside containers, with teleport links and monster spawn
  details. Jump to related shapes, NPCs and inventories, and export HTML,
  CSV, JSON and PNG previews.
- **Palette browser:** `u8 palette-browse` shows numbered colour swatches,
  RGB matching, gradients and palette effects. Exports HTML, CSV, JSON,
  effect sheets and the original palette data.
- **Saved-state reports:** `u8 flags-dump`, `u8 avatar-dump`, `u8 gumps-dump`,
  `u8 kernel-dump`, `u8 itemcach-dump` and `u8 npcdata-dump` show saved game
  state as text, JSON or CSV. `u8 save-info` gives an overview including the
  game clock, and `u8 save-diff` compares flags, items, NPCs, the Avatar, the
  interface and running processes between two saves. Some process details
  are only decoded for supported game versions.
- **Map data reports:** `u8 fixed-dump` and `u8 nonfixed-dump` list map
  objects, including nested inventories, with filters and text/JSON/CSV
  output.
- **Animation data reports:** `u8 anim-dump` and `u8 wpnovlay-dump` show
  character actions, directions, movement and weapon/glow overlays, with
  filters and text/JSON/CSV output.

#### Ultima 9

- **Save browser:** `u9 save-browse` lets you page through and filter save
  contents, view and extract files, and check maps, NPCs, saved activities
  and save problems. Exports offline reports. Backups include the save, its
  loose files and the save selector. Uses the configured game when no source
  is given.
- **Export all textures:** `u9 texture-export-all` exports every texture at
  full size from the best quality available, with numbered PNGs, a manifest
  per archive and a progress bar. `--all-mips` adds the smaller versions and
  `--all-tiers` adds the other quality levels.
- **Shorter commands:** U9 commands find game files from your settings, so
  you can type just a filename or leave out a known archive and give only the
  ID or search term. Files you name yourself are used exactly as given.

#### Ultima Online

- **Facet maps:** `uo map-export` draws each facet as an overview map, one
  pixel per tile, with optional map patches, terrain-only output and
  heightmaps.
- **Map views:** `uo map-render` draws any location the way the client
  does, with terrain, buildings, hues and see-through water. Roofs, statics,
  hues and shading can each be turned off.
- **Zoomable whole-facet maps:** `uo map-tiles` renders a whole facet at full
  client detail into a zoomable map with an offline viewer (pan, zoom, cell
  coordinates, go-to). Rendering uses several processor cores and can resume
  after an interruption.
- **Map inventory:** `uo map-inventory` counts every terrain and static tile a
  facet uses, ranked by how often each appears, with its name, a category
  (wall, floor, roof, door…), height, spread and an example location. Statics
  are also grouped by name, since one name such as `plaster wall` covers many
  tiles. Writes CSV, JSON and a filterable page with art previews.
- **House footprints:** `uo house-footprints` combines a RunUO/ServUO house
  list with the client's house designs and exports each house's footprint,
  foundation, border and yard, plus a sheet showing every footprint.
- **House capacity:** `uo house-capacity` applies RunUO/ServUO house placement
  rules and regions to a whole facet. It reports how much land allows a
  house, fills it with as many houses as fit, and draws an overlay map.
  Results match a live ServUO shard. An offline viewer shows legal ground,
  why each spot is refused, regions and placed houses. A second, mixed layout
  puts small houses near towns, larger ones further out and workshops near
  mountains.
- **Server profiles:** house tools can read a server's regions and house list
  from one JSON server profile (`--server-profile`, or `server_profile` in
  `titan.toml`). Without one, houses come from the client's designs and
  regions are skipped with a warning.
- **Several installs:** you can configure more than one client install as
  `[uo.installs.<name>]`, each with its own output folder and settings, and
  use the name in any `uo` command (`titan uo map-export uof`).
  `titan config` lists them.

### Changed

- **U6 and MD hidden objects:** map renders now leave out invisible objects by
  default. Add `--show-invisible` with `--objects` to include them; U6's
  overlap check accepts the same option.
- **U6 overlap check:** `map-audit-zorder` now reports which objects overlap,
  which drawing rule decides it and how many overlaps there are, matching the
  original game's drawing order.
- **U7 and U8 container browsing:** result lists stay in place while you open
  nested containers, containers and their contents can be filtered separately,
  and items are easier to tell apart. The existing U7 tree and CSV options
  still work.
- **U8 previews:** shape, NPC and equipment previews keep full detail when
  there is room and show their size. Animation playback fits the terminal and
  adjusts when it is resized, with fewer visible gaps between colours.
- **U8 labels:** browsers and exports show character names and explain more
  NPC and animation flags. Unknown values are still shown.
- **U9 save-check advice:** `save-check` now gives advice for each problem it
  finds, including in `--json` output. Its verdicts are unchanged. Map
  comparisons that can't run are shown as notes.
- **Exports never overwrite:** U7 and U8 browser reports are saved under new
  names instead of replacing earlier reports, and never change game files.

### Fixed

- **U6 map rendering:** objects, tiles and terrain now stack in the same order
  as the original game, replacing earlier special cases. Large sprites at the
  edge of a cropped map are no longer cut off, and invalid map areas are
  refused before anything is written.
- **U7 and U8 container menus:** menus show complete item IDs and keep your
  filter text, and U7 IDs work in upper or lower case. U8 exports include
  every active filter and record what was exported.
- **U8 shape import:** solid pixels no longer turn transparent when their
  closest palette colour is the last entry (index 255). Also fixes U8-to-U7
  conversion.
- **U8 archives built or edited by Titan:** archives Titan builds, repacks or
  edits now keep their internal checksum correct. U7/Exult archives keep
  their header information.
- **U8 maps and inventories:** the current map's live state takes priority
  over stored copies. Maps that only have movable objects are now included,
  items inside inventories no longer appear on world maps, and mirrored
  sprites are positioned and layered correctly.
- **U9 music in saves:** save reports label the saved music field as `key`
  (the trigger that started the music) instead of `track`; `track` still
  works as an alias. Trigger reports now show the 1.19H patch's Minoc music
  fix.
- **UO house designs:** Titan now works out the record layout of `multi.mul`
  once per file and warns when it can't tell, instead of guessing for each
  house, which could misread some files. `multi-export` adds
  `--container auto|uop|mul` and reports which file and layout it used.
- **Windows image previews:** minimised viewers are restored and previews
  come to the front, including reused Photos windows. If a viewer can't
  open, Titan says so and shows where the image was saved.

---

## [0.7.8]

### Added

- **U7 browsers:** expanded shape, palette, monster, NPC and save browsing
  with game/mod selection, search, filters, colour previews and report
  exports. Shape browsing includes physics/equipment properties, playback,
  PNG/GIF exports and JSON reports; NPC views include schedules and nested
  inventories; monster views include equipment and spawn eggs.
- **U7 map-render wizard:** added game/world and map selection, render
  options, a reduced preview before full rendering, progress and safe saving.
- **U9 translation imports:** added `text-import` and `typename-import` to
  rebuild archives from `text-export` and `typename-csv` CSVs, including
  dialect copies. Imports retain entry numbering and references; type-name
  text supports Windows-1252 characters. Library import methods are available
  as `U9TextArchive.rebuilt()` and `U9TypeNames.rebuilt()`.
- **U9 NPC details:** `npc-show`, `npc-classes` and `npc-csv` now include
  readable combat/movement categories, weapon/material names, known spells
  and routine hours. CSV adds `*_name`, `routine_*_clock` and `known_spells`
  columns; the library exposes matching names and clock-time helpers.
- **U9 save decoding:** expanded saved-process inspection to cover movement,
  pathfinding, spells, NPC activities, object animations, cameras and timers,
  plus subsystem state such as NPCs, combat, weather, lights, UI and sound.
  `save-check --json` adds `process_sections` details; `PRC02` warns when
  subsystem sections cannot be read. Temporary-camera parsing remains
  unverified against a save containing that record and is flagged by `PRC03`.
  `PRC04` notes the game's failure to resume saved creeper plant growth.
- **U9 trigger and activity inspection:** added decoded operands, target
  selection, branch diagnostics, named action kinds, durations and special
  actions to `trigger-show`, `activity-show` and `script-research-export`.
  `nonfixed-entities` adds a `Triggers` column; the library also exposes
  world-object trigger IDs. Activity reports flag missing action steps.
  Runtime execution of special actions remains unverified.
- **U9 dialogue keys:** added `text-keys-info`, `text-key-lookup` and
  `text-keys-export` for dialogue-key lookup, export and target checks.
- **U9 colour tables:** added `shade-info`, `shade-csv`, `color-cube-info`,
  `color-cube-lookup` and `color-cube-csv` for historical authoring data.
  These optional files are not loaded by the retail game.
- **U9 acoustic environments:** added inspection and CSV export for
  `sfxenv.flx`, including validation and reporting of unusual records.
- **U9 animation exports:** added clip labels, animation events, interpolated
  poses, single-clip OBJ/STL pose exports and animated-model bundles with GLB.
- **Ultima Underworld textures:** added `titan uw1` texture inspection and
  batch PNG export, with descriptions, contact sheets and CSV/JSON manifests.

### Changed

- **Interactive menus:** show action and paging hotkeys throughout browsers.
- **U7 previews:** solid colour cells reduce font seams in NPC and shape
  previews, including playback.
- **U9 trigger documentation:** corrected how the retail loader handles
  unterminated short triggers; exported diagnostics retain the on-disk data.

### Fixed

- **U7 NPC navigation:** next/previous navigation works after searching for
  an individual NPC.
- **U9 decoding:** corrected trigger operands, movement timing, activity
  arguments and combatant field labels, including saved NPC health values.
  Trigger reports use corrected field names including `time_per_unit`,
  `below`, `instance_id`, `subtract` and `source_only`; `search_radius`
  is reported in world units.
- **U9 save checking:** valid saves are no longer rejected for unused
  pathfinder values or particle-camera fields.
- **U9 JSON reports:** `IntegrityReport.to_dict()` and `save-check --json`
  produce strict JSON, representing non-finite saved values as `null`.
- **U9 animation records:** corrected signed fields, active-part reporting
  and playback length; unusual records and trailing data remain inspectable.
- **U9 model records:** corrected model, collision and material parsing;
  orphaned indexed records are explicitly identified as forensic data.
- **Flex updates:** archive updates retain comments and U7 header information,
  preserving compatibility with U7 palette inspection.

---

## [0.7.7]

### Changed

- Improved U7 game, mod, world, map and archive selection.
- Added moving menu highlights, Tab hints and path completion.
- Improved PNG shape previews and palette selection for Exult games.
- Added colour font previews, custom preview text, gradient swatches and
  palette-aware ramp selection.
- Simplified setup by removing the extraction prompt and closing command
  suggestions.

### Fixed

- Corrected nested U7 install detection and config path reporting.
- Font and world workflows use the selected game's base, patch and save data.
- Archive updates preserve formats and allocate shape slots against combined
  base and patch data.

---

## [0.7.6]

### Added

- **U9 world and maps:** added terrain, object and water inspection, textured
  2D maps and atlases with grids, GLB export, and 3D renders with resolution
  presets.
- **U9 graphics:** expanded model/animation inspection, material reports,
  texture decoding and replacement, terrain panels and palette tools.
- **U9 archives and audio:** added FLX pack/repack, audio metadata and link
  reports, WAV/native extraction, and single/batch sound replacement.
- **U9 scripts and saves:** added trigger/activity inspection, Ghidra research
  exports, NPC/savegame and highway tools, and book/text search and export.
- Added a `glb` installation extra for GLB exports.
- **Sparse U7 mod patches:** `titan u7 map-render` fills missing patch shapes
  from the configured BG or SI base archive.

### Fixed

- Corrected U9 archive/type detection, sparse fixed-map enumeration and
  texture selection. Improved handling of truncated textures, multi-frame
  icons, duplicate model limbs and Windows paths.
- Corrected GLB sea-level depth fighting and non-finite model UVs.

---

## [0.7.5]

### Added

- **U7 map JSON:** added `titan u7 map-export-json` for terrain, map layout,
  fixed objects and metadata, and `titan u7 map-render-json` to render those
  documents without the original map files. Supports cropped, tiled,
  overview, projection and grid views.
- **U7 map creation:** added `titan u7 map-create` for empty secondary maps
  or maps built from universal JSON. Existing maps require `--overwrite-map`;
  expanding shared terrain requires `--update-chunks`. Maps can also target
  GAMEDAT namespaces.
- **Ultima III NES conversion:** added `titan u3 map-create` to expand the
  original Sosaria layout into a U7 secondary map using a Serpent Isle JSON
  source, repeatable seeds and terrain rules. Optional outputs include
  universal JSON and a full-map render.

### Changed

- **Separate graphics sources:** `titan u7 map-render --map-root` renders map
  data using graphics, palettes and metadata from another directory.
- **Library map rendering:** `U7MapRenderer` accepts terrain definitions,
  map placement and fixed objects directly.

### Fixed

- U7 map rendering resolves native map filenames case-insensitively, including
  lowercase files on Linux.
- `u7 flex-add-shape` protects the flat-texture slots in `SHAPES.VGA` by
  starting automatic allocation at shape 150. Explicit `--index` remains
  available.
- `usecode-disasm` and `usecode-scan-intrinsic` read Exult-compiled mod files
  with symbol tables and extended function IDs.
- Corrected detection of Exult V2 IFIX records with ambiguous lengths.

---

## [0.7.4]

### Added

- **UU2 map views:** added native-resolution sizing, plan/south cameras,
  diagnostic grids and world cutaways.
- **UU2 diagnostics:** added `texture-catalog`, `texture-usage`, `map-verify`,
  `terrain-export` and archive contact sheets.
- **UU2 scenes:** doors, portcullises, bridges, walls, controls, levers,
  switches and writing now render and export with their placement and state.
  Scene metadata includes signs, triggers, textures and enchantment details.
- **U7 frame reports:** added `titan u7 shape-frame-report` CSV/JSON output
  distinguishing sprite origins, drawing anchors and weapon attachments.

### Changed

- UU2 `map-3d-render` gained camera, crop, output-size, zoom, supersampling,
  texture, backend and Pillow fallback controls. Ceiling textures and vertical
  scale are selectable for renders and exports.
- U7 shape frames expose explicit origin and drawing-anchor helpers;
  `WIHH.DAT` uses weapon-attachment terminology. `shape-import` can select
  BG/SI and discover the configured palette.

### Fixed

- Corrected UU2 model geometry, triangulation and shading.
- Corrected colours for chests, moongates, tables, owner-coloured beds and
  quest-state blackrock gems.
- Corrected sub-tile placement, bridges, doorways, wall decals and camera
  framing.
- Corrected texture orientation in 3D renders and GLB exports.
- Corrected wall-panel sizing, bridge visibility and open-portcullis height.

---

## [0.7.3]

### Added

- **U7 shape import:** added `titan u7 shape-import` to create standalone
  `.shp` files from PNG frames, with palette selection, transparency and
  default hotspots. Frames follow Windows Explorer-style Name A-Z order.
- **U7 Flex creation and insertion:** added `titan u7 flex-create` for empty
  archives and `titan u7 flex-add-shape` for automatic or indexed insertion.
  Archive creation requires `--force` to replace an existing file; insertion
  accepts `--index` and requires `--replace` for occupied records. Output can
  be separate or explicitly in place.
- **Ultima Underworld II tools:** added `titan uw2` commands `map-extract`,
  `map-render`, `palette-export`, `shape-info`, `shape-export`, `shape-batch`,
  `object-info` and `object-dump`. Map rendering includes world objects and
  effects, writes final PNGs by default, and optionally retains diagnostic
  exports with `--keep-intermediates`. Furniture defaults to bitmap artwork;
  `--model-style geometry` selects executable model geometry. Commands accept
  `-g`/`--gamedir` or `[uw2.game] base` in `titan.toml`.
- **UU2 model tools:** added `titan uw2 model-render` and `model-export` for
  individual models and batch OBJ/MTL/PNG/JSON exports. Special door, bridge,
  lever, switch and writing rules are not yet supported in this release.
- **UU2 3D maps:** added `titan uw2 map-3d-render` and `map-3d-export` for
  textured camera PNGs and GLB/JSON scenes with furniture, loose objects and
  animated effects. Tile crops support smaller scenes; model placement and
  dining-table item heights are aligned with the game.

### Fixed

- **Extended U7 shapes:** corrected reflected footprints and depth sorting
  for shapes with more than 32 frames, including mod doors.
- **U8 audio filenames:** `u8 music-export` and `u8 sound-export-all` use
  embedded track/SFX names when available, with numeric fallbacks.
- **U8 shape exports:** `u8 shape-export` uses bundled shape labels when
  available; `u8 shape-batch` also accepts an entire `U8SHAPES.FLX` archive.

---

## [0.7.2]

### Added

- **Ultima Online tools:** added `titan uo` for Classic Client asset export
  and metadata inspection: art, gumps, textures, lights, hues, fonts, sounds,
  multis, tiledata, text and legacy animations. Animation exports resolve
  client redirects and include body/action/direction metadata. Commands use
  an explicit client path or `[uo.game] base`; setup can detect/configure it.
- **U9 UI icons:** added `icon-list`, `icon-export` and `icon-export-all`,
  with separate icon output directories. Candidate detection uses textures
  not referenced by models and may not identify every UI icon; single-entry
  export accepts any texture entry.
- **U8-to-U7 conversion:** added `titan u8 shape-convert-u7` and
  `shape-convert-u7-all` for scenery shapes, with palette conversion, sizing
  and hotspot adjustment. Actor animation conversion is unsupported;
  conversion cannot change the viewing angle baked into a sprite.
- **U7 shape batches:** `titan u7 shape-batch` accepts directories of
  standalone `.shp` files as well as VGA archives.

---

## [0.7.1]

### Added

- **Ultima IX tools:** added `titan u9` with archive listing/extraction,
  type-name inspection, sound extraction and model exports.
- **U9 audio:** decode PCM, stereo/mono ADPCM music and effects, and
  MicroTalk speech to WAV.
- **U9 models and textures:** inspect model hierarchies and materials, decode
  paletted/16-bit textures, and export OBJ/MTL/PNG or geometry-only STL.
  Models without visible geometry are reported rather than exported.
- **U9 palette and names:** use `ankh.pal` for paletted texture colours;
  grayscale remains the fallback without a palette. Optional model names
  are inferred from type metadata and remain best-effort and non-unique.
- **U9 model previews:** exports include previews from two opposite angles when
  optional PyVista is installed, with support for multi-material textures.
- **U9 commands:** added `flx-list`, `flx-extract`, `flx-extract-all`,
  `typename-dump`, `sound-list`, `sound-extract-pcm`, `sound-extract`,
  `model-info`, `model-export` and `model-export-all`.
- **U6 render diagnostics:** added `titan u6 map-audit-zorder` to flag
  overlapping-object candidates in `map-render --objects` for manual review.

### Fixed

- Corrected U6 map object layering for signposts, plaques, cookfires,
  container contents, wall-mounted items, doors, floor tiles and dungeon
  loot, preventing objects from incorrectly hiding one another.

---

## [0.7.0]

### Added

- **U7 animation inventory:** added `titan u7 shape-cycle-scan` with indexed
  frames and JSON/CSV reports for colour cycling, translucency and frame
  animation, including resolved timing and animation parameters.
- **U7 metadata:** expanded shape and object properties, including contact
  effects and Exult-specific metadata. `has_contact_effect` retains
  `is_poisonous` and `is_field` as compatibility aliases. `world-query` and
  `container-browse` report corrected `quality_raw`, `quality` and `flags`.
- **Ultima VI tools:** added `titan u6` for graphics, world objects,
  inventories, actors, dialogue, books, fonts, schedules and saved state.
  Render maps with world objects and animation; inspect and compare quest
  and NPC talk flags, or explicitly write flag changes to saves.
- **U6 commands:** added `lzw-decompress`, `lib-list`, `lib-extract`,
  `lib-extract-all`, `tileflag-dump`, `palette-export`, `tile-export`,
  `tile-export-all`, `map-render`, `object-list`, `egg-list`, `actor-list`,
  `gamestate-dump`, `flags-dump`, `flags-compare`, `flags-set`,
  `converse-dump`, `font-export`, `look-dump`, `book-dump` and `schedule-dump`.
  `map-render` accepts `--objects` and `--tick`.

### Changed

- Animated U7 shapes without an explicit animation type now report the
  default time-synchronized animation rather than no animation.

### Fixed

- Corrected detection of palette cycling versus translucency in U7 scans.
- Corrected container/body quality, lift and object flags in U7 inventory
  data. Quantity suffixes now appear only on quantity-class items.
- U7 `shape-animate` frame playback now applies translucency data.
  `shape-export` detects translucency automatically with `--shape` and
  `--static`, with `--translucent` and `--translucent-bg` overrides for
  standalone input.
- Translucent GIF exports blend against a background before saving.

---

## [0.6.9.1]

### Added

- Added `titan u7 shape-animate` to export frame animations and palette
  colour cycling to GIFs with their game timing.

---

## [0.6.9]

### Added

- Added `titan u7 palette-info` for palette occupancy, names, encoding and
  cycling ranges.
- Added U7 colour-cycling and translucency exports through `shape-export`
  and `shape-batch`, with `--indexed`, `--cycle-phase`, `--translucent`
  and `--translucent-bg` options.
- Added interleaved double palettes and an `--encoding` override for
  ambiguous palettes.

### Changed

- Palette inspection distinguishes empty from invalid records and retains
  original palette bytes.
- U7 `map-render` translucency uses the selected game's
  `XFORM.TBL`/`BLENDS.DAT`.

### Fixed

- `palette-export` no longer crashes on unallocated archive slots.

---

## [0.6.8]

### Added

- **U7 monsters:** added `monster-defs`, `monster-dump`, `monster-report` and
  `monster-equipment` for definitions, live actors, spawn data and possible
  equipment with probabilities and quantities, including mod support.
- **U7 NPC equipment:** added `npc-equipment` to export saved inventories
  with readied, backpack and nested-container locations.
- **U7 static metadata:** added `wihh-dump` for weapon attachments and
  `static-data-dump` for equipment, containers, blends and usecode metadata.
  Missing loose data can fall back to installed Exult bundles; blend exports
  also have a standard translucency fallback.
- **U7 usecode:** added `usecode-scan-intrinsic` for intrinsic references and
  `usecode-disasm` for individual or complete bytecode disassembly.

### Changed

- Egg CSV exports include monster appearance, spawn count, schedule and
  alignment.
- Equipment reports use game-specific ready slots and account for generated
  monster ammunition.
- Typeflag statistics separate flags from shape classes and animation types.

### Fixed

- NPC inspection distinguishes original new-game data from Exult runtime
  files. Ambiguous loose files report unknown sex; `gamedat-info` correctly
  reports sex from original initgame data.
- Inventory exports no longer misidentify Exult combat-bark IDs as items.

---

## [0.6.7]

### Added

- Completed the U8 Spell Catalog with all 36 castable spells, including
  mana costs, incantations, reagents, focuses and source references.

### Changed

- BASEBOOK is the single book-icon library launcher and appears first in
  the Objects list.
- Improved library counts, spell labels, keyboard-accessible tabs and
  list/detail navigation.
- Readable Scrolls exclude consumable-effect handlers; their objects and
  effects remain available in dialogue data.

### Fixed

- Corrected Resurrection book text and duplicate dispatch; Resurrection
  remains outside the castable Spell Catalog.
- Corrected missing-content reports for metadata-backed spells.
- NPC, Object and Util counts agree between the sidebar and header.

---

## [0.6.6]

### Added

- Added `titan dialogue copy` to copy prepared NPC JSON and META sidecars
  to a selected destination.

---

## [0.6.5]

### Added

- Added `titan u7 world-query` for placement filtering, `egg-query` for
  trigger inspection and `container-browse` for nested inventories.
- U7 names combine base-game labels, per-frame Exult names and mod overrides.
- Setup detects Exult profile GAMEDAT, mod roots, saves and initgame sources,
  and records discovered paths in config.
- `world-query` and `map-render` support secondary maps through `--map-num`.
- Dialogue browsing reports random branch chances and alternate flag outcomes.
- `titan dialogue prepare` and `validate` generate a browsable library of
  books, scrolls, graves, plaques and spells.

### Fixed

- Corrected dialogue conditions combining random and string-based branches.

---

## [0.6.4]

### Added

- Added `titan u7 npc-dump` and `schedule-dump` for loose NPC and schedule
  files, with automatic NPC-name lookup.
- Added `u7 typeflag-dump --format detail` for expanded shape metadata.
- Setup discovers initialized Exult runtime and mod initgame data;
  `u7 gamedat-info --mod NAME` inspects mod sources. Path discovery was
  incomplete in this release and is expanded in 0.6.5.

### Fixed

- Corrected CSV escaping and removed duplicate raw flag columns.
- Corrected U7 NPC/inventory parsing and exports, including Avatar inventory
  and declared NPC counts.
- Corrected U7 animation, shape-dimension and NPC-sex decoding for original
  and Exult runtime data.
- Valid long U8 conversations no longer end after ten topic choices;
  runaway conversations remain capped.
- Added ZIP initgame support for Exult mods.

---

## [0.6.3]

### Added

- Setup configures U8 and U7 BG/SI together, shows a combined path summary
  and confirms before writing multi-game config sections.
- Added `titan dialogue prepare`, `validate` and `launch` for the local
  U8 dialogue viewer.
- Added runtime dialogue theme switching, palette previews and improved
  readability and book discovery. Custom themes use colour/font tokens such
  as `--bg-main`, `--font-heading` and `--text-soft`.

---

## [0.6.2]

### Added

- U7 `map-render` supports labelled rectangle highlights with configurable
  colour, opacity, outline width and lift through `--highlight-tile-rect`,
  `--highlight-width`, `--highlight-fill-alpha`, `--highlight-lift` and
  `--highlight-labels`.
- Added built-in BG/SI zone profiles through `--zone-profile`, `--zone-id`
  and `--all-zones`; profiles and manual highlights can be combined.

### Fixed

- `u7 music-export --target gm` improves SC-55/SC-88 playback by remapping
  MT-32-oriented instruments for General MIDI while retaining timing.

---

## [0.6.1]

### Fixed

- U7 `map-sample` produces more representative terrain colours, removing
  stray object dots and void-tile halos and improving dark interior floors.
- Added chunk/superchunk grid labels and corrected `--grid` help text for
  `map-render` and `map-sample`.

---

## [0.6.0]

### Added

- **Ultima VII support:** added `titan u7`, shared root commands and
  multi-game config sections alongside U8 support.
- **U7 shapes and palettes:** read/write RLE shapes and VGA archives;
  added `shape-export`, `shape-batch` and `palette-export`. Library shapes
  support round-trip encoding through `U7Shape.to_bytes()` and `.save()`.
- **U7 audio:** added XMIDI-to-MIDI conversion, VOC decoding and batch speech
  export through `music-export`, `voc-export` and `speech-export`. U8 gained
  `music-export` and `sound-export-all`.
- **U7 maps:** added `map-render` and `map-sample` with selectable projections,
  saved objects, typeflag filters, `--full` world renders and minimaps.
- **U7 metadata and saves:** added `typeflag-dump`, `save-list`, `save-extract`,
  `gflag-dump`, `save-info`, `save-npcs` and `save-schedules`.
- **Map grids:** added chunk coordinates and superchunk boundaries for U7/U8.
- **U7 font wizard:** added `titan u7 font-create` for TrueType-to-Exult
  fonts, with slot selection, palette/gradient previews, outlines and
  standalone or archive output. Batch mode accepts `--config recipe.toml`.
- **Bundled fonts:** added DOS VGA, Ophidean, Britannian and Gargish fonts;
  see [FONTS_CREDITS.md](FONTS_CREDITS.md).
- **Exult integration:** discovers game/font paths and mod patch directories;
  generated fonts include Exult Studio thumbnails for non-standard layouts.

### Changed

- U8 commands moved under `titan u8`; root-level aliases are deprecated.

### Fixed

- Corrected U7 palette scaling and hexadecimal `--sc` input.
- Corrected terrain anchoring, tall-sprite/roof ordering and depth ordering
  across superchunk boundaries.

### Known issues

- Some U7 MIDI exports differ in timing or instrument mapping from original
  game playback.

---

## [0.5.3] — 2026-03-22

### Added

- FLX extraction uses embedded names, adds `.meta.txt` sidecars and shows
  names in `flex-list`; the library adds `summary()` and `record_table()`.
- Added per-NPC speech archive extraction with transcripts and Sonarc audio.
- `detect_record_type()` identifies plain-ASCII text records.

### Changed

- Rebuild manifests use four columns for round-trip exports.

### Fixed

- Corrected false name-table detection in speech transcripts.
- Sidecars use `.meta.txt` instead of `.txt` to avoid overwriting data;
  `from_directory()` accepts the new names.

---

## [0.4.0] — 2026-03-20

First public release.

### Added

- CLI and library tools for U8 Flex archives, shapes, palettes, audio,
  music, maps, saves, credits, typeflags, gumps and colour transforms.
- Isometric and bird's-eye U8 map renders with typeflag filtering and
  saved-object support.
- Shape export to PNG and re-import after editing.
- `titan.toml` configuration, automatic path discovery, `titan setup`
  and `titan config`.
- Importable library APIs and `py.typed` typing support.
