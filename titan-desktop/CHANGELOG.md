# Changelog

Notable user-visible changes in **titan-desktop**, grouped by version. Entries marked
**Unreleased** describe work for the next release.

---

## [Unreleased]

- Options with a fixed list of choices, such as what to leave out of an Ultima VII map, show the list
  again. With the newest version of Typer, a package titan is built on, some were plain text boxes.

---

## [0.1.1]

- **Two more games to open:** Akalabeth and The Savage Empire.
- From a saved game, the app only offers to open the pages that the game has.
- It needs `titan-ultima` 0.8.2 or newer, which comes with the update.

---

## [0.1.0]

The first release: an app for Windows and Linux to look around in your own Ultima games. See their
maps, people and pictures, hear their music and read their books without typing a command. It is
built on [TITAN](https://github.com/theGreyWanderer-uc/tgwUltima) (`titan-ultima`), which reads the
games' files.

### Your games

- **All in one place:** Ultima I to IX, Ultima V: Lazarus, both Ultima Underworlds, Martian Dreams
  and Ultima Online, in order of release. Akalabeth and The Savage Empire are shown too, but titan
  can't read them yet.
- **Finds what you have:** games installed through Steam, GOG and other launchers show up by
  themselves. You can set up any other from its card by choosing its folder.
- **Mods and versions:** if you have a game more than once, or with mods, you choose which to
  open: Exult or the original for Ultima VII, a mod, or one of your Ultima Online clients.

### Explore

Every game has the same pages, for whatever it has to show. Pick something, look at it or listen to
it, and export it if you like.

- **Maps:** draw towns, dungeons and whole worlds, and save them as pictures.
- **Pictures:** sprites, portraits, tiles, windows and buttons, and the scenes of introductions and
  endings. Write your own words in a game's font and save them as a picture.
- **3D models and animations:** turn and zoom the models, and watch people and creatures move. The
  films of Ultima IX and Ultima Online play with their sound.
- **Music, sounds and speech:** listen to them in the app.
- **People and monsters:** who they are, what they carry, how they spend their day, and what
  monsters may leave behind.
- **Things in the world:** every object, what is in each container, and what eggs, triggers and
  traps do. Jump from them to the map they are on.
- **Conversations, books and scripts:** read them, follow a conversation from answer to answer, and
  search all of them for a word.
- **And more:** palettes, places and zones, weapons, armour and spells, and the games' archives.

### Saved games and the story

- **Look into a save:** see its party, belongings and notes, and the world and its people as they
  are in that save.
- **Story flags:** see what the story remembers, by town and person. For Ultima VII, you also read
  what each flag does and what people say with it off and on.
- **Change the story:** in Ultima VI, Martian Dreams and Ultima VII you can switch flags and write
  them to a new copy of your save. Your own save is never changed.
- **Story up to…:** bring an Ultima VII save to a point in the story. There are 17 for The Black Gate
  and 20 for Serpent Isle, and the app says from which of them you can play on.

### Good to know

- The **Advanced** switch adds a page with all of titan's commands as forms, and a search over them
  (Ctrl+K).
- You need your own copies of the games; none of their files come with the app.
- It needs Python 3.10 or newer and `titan-ultima` 0.8.1 or newer. On Linux, Qt also needs the
  `libxcb-cursor0` package.
- Windows plays WAV, MP3 and MIDI by itself. Ogg files, and any sound on Linux, need `ffplay` or
  `mpv`. MIDI plays only on Windows. What can't play in the app opens in your own player.
