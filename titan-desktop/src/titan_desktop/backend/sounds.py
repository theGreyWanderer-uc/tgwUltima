"""The Sounds & speech and Music pages: the flavor's sets, the sounds in the chosen one, the
player, and which of them to export."""

from __future__ import annotations

from PySide6.QtCore import Property, QObject, Signal, Slot

from titan_desktop import platform
from titan_desktop.adapter import screens as sc
from titan_desktop.adapter import sounds as sn
from titan_desktop.backend.background import run_in_background
from titan_desktop.backend.contents import ContentsScreen
from titan_desktop.backend.entries import EntryList
from titan_desktop.backend.player import SoundPlayer


class SoundScreen(ContentsScreen):
    setChanged = (
        Signal()
    )  # the set, how far reading it is, or how its music is exported
    playerChanged = (
        Signal()
    )  # which of the set's sounds plays, or which one the player shows

    PARAM = "numbers"

    def __init__(self, *args, player: SoundPlayer) -> None:
        super().__init__(
            *args,
            entries=EntryList(
                note=lambda clip: clip.note,
                amount=lambda clip: sn.length_text(clip.seconds),
            ),
        )
        self._player = player
        self._gm = True  # music for the MT-32 is exported for today's players
        self.contentsChanged.connect(self.setChanged)
        self.contentsChanged.connect(self.playerChanged)
        self.previewChanged.connect(self.playerChanged)
        player.changed.connect(self.playerChanged)
        self.itemChanged.connect(self._hush)

    def _load(self, item: sc.SoundSet) -> sn.Sounds:
        return sn.open_set(item)

    def _look(self, item: sc.SoundSet, contents: sn.Sounds, entry: sn.Clip) -> dict:
        return {
            "number": entry.number,
            "name": entry.name,
            "note": entry.note,
            "seconds": entry.seconds or 0.0,
            "length": sn.length_text(entry.seconds),
        }

    def _nouns(self) -> tuple[str, str]:
        noun = self._item.noun if isinstance(self._item, sc.SoundSet) else "sound"
        return noun, f"{noun}s"

    def _selection_note(self, chosen: list[sn.Clip]) -> str:
        return sn.length_text(sum(clip.seconds or 0 for clip in chosen))

    def _item_args(self) -> dict[str, str]:
        args = super()._item_args()
        if args.get("gm") and not self._gm:
            args["gm"] = ""  # leave it out
        return args

    # -- playing -----------------------------------------------------------
    def _key(self, number: int) -> tuple:
        return self.page, self._shown.key if self._shown else "", number

    def _playing(self) -> int:
        """The number of the open set's sound the player has; -1 = none. One that couldn't be
        played counts until another one is looked at."""
        key, state = self._player.key, self._player.state
        if (
            not isinstance(key, tuple)
            or key[:2] != self._key(0)[:2]
            or state == "stopped"
        ):
            return -1
        current = self._entries.current
        return (
            -1
            if state == "failed" and (current is None or current.number != key[2])
            else key[2]
        )

    def _hush(self) -> None:
        """Another set: what plays isn't in sight any more. (A set read again plays on.)"""
        key = self._player.key
        if isinstance(key, tuple) and key[0] == self.page and key[1] != self.key:
            self._player.stop()

    def leave(self) -> None:
        """Another page is open: nothing here could stop the sound any more."""
        key = self._player.key
        if isinstance(key, tuple) and key[0] == self.page:
            self._player.stop()

    def close(self) -> None:
        super().close()
        self.leave()

    def _clip(self, number: int) -> sn.Clip | None:
        entries = self._contents.entries if self._contents else ()
        return next((clip for clip in entries if clip.number == number), None)

    @Slot(int)
    def play(self, number: int) -> None:
        """Play the set's sound *number* from its start."""
        clip, contents = self._clip(number), self._contents
        if clip is not None and contents is not None:
            self._player.play(self._key(number), lambda: contents.file(clip))

    @Slot(int)
    def toggle(self, number: int) -> None:
        """The play button of sound *number*: play it, or hold it and go on."""
        if number == self._playing() and self._player.state in ("playing", "paused"):
            self._player.toggle()
        elif number != self._playing() or self._player.state != "loading":
            self.play(number)

    @Slot(int)
    def openOutside(self, number: int) -> None:
        """Open sound *number* with the program the system has for such files."""
        clip, contents = self._clip(number), self._contents
        if clip is None or contents is None:
            return
        self._player.stop()

        def ready(path) -> None:
            if not platform.open_file(str(path)):
                self.message.emit(f"Nothing is set up to open {path.suffix} files")

        run_in_background(
            lambda: contents.file(clip),
            ready,
            lambda error: self.message.emit(error.split("\n\n")[0]),
        )

    # -- QML API ---------------------------------------------------------
    @Property(QObject, constant=True)
    def player(self) -> SoundPlayer:
        return self._player

    @Property(int, notify=playerChanged)
    def playing(self) -> int:
        """The number of the sound that plays, is held or couldn't be played; -1 = none."""
        return self._playing()

    @Property("QVariantMap", notify=playerChanged)
    def shown(self) -> dict:
        """The sound the player is about: the one it plays, else the current one (``number``,
        ``name``, ``note``, ``seconds``, ``length``); {} = none."""
        clip = self._clip(self._playing())
        if clip is not None and self._item is not None:
            return self._look(self._item, self._contents, clip)
        return self.preview

    @Property("QVariantMap", notify=setChanged)
    def soundSet(self) -> dict:
        """The chosen set: its ``path``, ``facts``, whether it's being read (``reading``), why it
        can't be (``error``), what its sounds are called (``entryNoun``, ``entryNouns``), and
        whether it is music for the MT-32 (``mt32``); {} = none."""
        item = self._item
        if not isinstance(item, sc.SoundSet):
            return {}
        count = self._all_there()
        facts = [self._count(count)] if count else []
        if isinstance(self._contents, sn.Sounds) and count > 1:
            facts.append(
                sn.length_text(
                    sum(clip.seconds or 0 for clip in self._contents.entries)
                )
            )
        noun, nouns = self._nouns()
        return {
            **item.to_qml(),
            "path": item.path,
            "error": self._error,
            "reading": self._reading_contents,
            "facts": [fact for fact in facts if fact],
            "entryNoun": noun,
            "entryNouns": nouns,
            "mt32": item.mt32,
        }

    @Property(bool, notify=setChanged)
    def generalMidi(self) -> bool:
        """Whether music for the MT-32 is exported with the instruments today's players have."""
        return self._gm

    @Slot(bool)
    def setGeneralMidi(self, on: bool) -> None:
        if on != self._gm:
            self._gm = on
            self.setChanged.emit()
            self.exportChanged.emit()
