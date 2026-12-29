"""The Flags page: a game's story flags by town and person, what people say with each off and on,
and switches. A switch changes nothing in the save: what is switched is written into a copy of it,
which the page goes on with. A game titan knows less of has the same page with less on it."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from PySide6.QtCore import Property, QObject, Signal, Slot

from titan_desktop.adapter import flags as fg
from titan_desktop.adapter import screens as sc
from titan_desktop.backend.background import run_in_background
from titan_desktop.backend.entries import EntryList
from titan_desktop.backend.placed import PlacedScreen, PlacedView

SHOWING = ("all", "on", "changed")
"""What the list can be narrowed to besides a town."""


@dataclass
class Draft:
    """What is switched in a save, and not written yet."""

    changes: dict[int, bool] = field(
        default_factory=dict
    )  # only what isn't so in the save
    stages: tuple[
        int, ...
    ] = ()  # how far the story was brought: which of adapter.flags.stages were chosen
    past: list[tuple[dict[int, bool], tuple[int, ...]]] = field(
        default_factory=list
    )  # both, before each step
    title: str = (
        ""  # what the copy is to be called; "" = as titan_desktop.adapter.flags says
    )


drafts: dict[tuple[str, str], Draft] = {}
"""By the path of the save and the key of the set: two sets of a save can have a flag of the same number.
They are kept while the app runs: looking at another save or another game loses nothing."""


class FlagsScreen(PlacedScreen):
    flagsChanged = Signal()  # which flags there are, and which of them are listed
    changesChanged = Signal()  # what is switched, and what became of writing it
    talkChanged = Signal()  # what people say with the flags off and on
    currentChanged = Signal()  # the flag looked at: another one, or it is switched
    written = Signal(str)  # the path of a new save

    def __init__(
        self,
        command: tuple[str, ...] | None,
        view: PlacedView,
        parent: QObject | None = None,
        *,
        writes: bool = False,
    ) -> None:
        super().__init__(
            "flags",
            command,
            view,
            parent,
            entries=EntryList(
                search=lambda flag: flag.search,
                narrow=self._is_shown,
                section=lambda flag: flag.section if self._grouped else "",
                note=lambda flag: flag.note,
                amount=self._amount,
                on=self._is_on,
                was=self._was,
                switch=lambda flag: self._can_switch(flag),
            ),
        )
        self._writes = writes  # titan can write this game's saves, when one is open
        self._town: str | None = None  # "" = all of them; None = nobody has chosen yet
        self._town_before = ""  # where a search started
        self._showing = SHOWING[0]
        # What the page is laid out by. It stays while another save is read, so nothing jumps.
        self._towns: list[str] = []
        self._sections: dict[str, dict] = {}
        self._counts: dict[str, dict] = {}
        self._valued = self._switchable = self._staged = False
        self._talk: Any = None  # titan's FlagTalk
        self._talk_of: tuple | None = None  # whose it is: it's the same in every save
        self._talk_error = ""
        self._hearing = False  # it's being read
        self._copy: dict = {}  # adapter.flags.copy_to_write
        self._copies = 0  # which read or write of a copy counts: the latest
        self._writing = False
        self._news: dict = {}  # what became of the last one written
        self._written_from = ""  # the path of the save that one is a copy of
        self._closed = False
        self.contentsChanged.connect(self._show_flags)
        self.previewChanged.connect(self.currentChanged)
        self.talkChanged.connect(self.currentChanged)
        self.talkChanged.connect(self.changesChanged)
        self.changesChanged.connect(self.currentChanged)
        self.changesChanged.connect(self.setChanged)

    # -- the flags ---------------------------------------------------------
    @property
    def _flags(self) -> fg.Flags | None:
        return self._contents if isinstance(self._contents, fg.Flags) else None

    @property
    def _grouped(self) -> bool:
        return bool(self._flags and self._flags.grouped)

    @property
    def _writer(self) -> Any:
        return (
            self._item.writer
            if self._flags and isinstance(self._item, sc.PlacedSet)
            else None
        )

    @property
    def _draft(self) -> Draft:
        return (
            drafts.setdefault((self._item.path, self._item.key), Draft())
            if self._writer
            else Draft()
        )

    def _is_on(self, flag: fg.Flag) -> bool:
        return self._draft.changes.get(flag.number, bool(flag.value))

    def _was(self, flag: fg.Flag) -> str:
        """What a switched flag is in the save; ``""`` for the others."""
        return (
            ""
            if flag.number not in self._draft.changes
            else "was on"
            if flag.value
            else "was off"
        )

    def _can_switch(self, flag: fg.Flag) -> bool:
        return self._writer is not None and flag.value is not None

    def _amount(self, flag: fg.Flag) -> str:
        """What a flag holds, if it's on and no switch says so; also if it is another number than 1."""
        told = self._can_switch(flag) and (
            flag.value == 1 or flag.number in self._draft.changes
        )
        return flag.value_text if flag.value and not told else ""

    def _is_shown(self, flag: fg.Flag) -> bool:
        if self._town and flag.town != self._town:
            return False
        if (
            self._showing == "on"
        ):  # one that is switched off stays, to be switched on again
            return flag.value is None or bool(flag.value) or self._is_on(flag)
        return self._showing == "all" or flag.number in self._draft.changes

    def _load(self, item: sc.PlacedSet) -> fg.Flags:
        return fg.open_set(item)

    def _look(self, item: sc.PlacedSet, contents: fg.Flags, entry: fg.Flag) -> dict:
        return fg.preview(contents, entry, item.units)

    def _settle(self, contents: fg.Flags) -> None:
        """The town to begin with: the one of the flag looked at last. What was switched may be so in
        the save by now."""
        if self._town is None or self._town not in ("", *contents.towns):
            first = contents.by_number.get(self._first()) or next(
                iter(contents.entries), None
            )
            self._town = first.town if first and contents.towns else ""
        if self._writer is None and self._showing == "changed":
            self._showing = SHOWING[0]
        draft = self._draft
        draft.changes = {
            n: on
            for n, on in draft.changes.items()
            if n in contents.by_number and on != bool(contents.by_number[n].value)
        }
        draft.stages = draft.stages if draft.changes else ()

    def _show_flags(self) -> None:
        if self._reading_contents:
            return
        flags = self._flags
        self._towns, self._sections = (
            (list(flags.towns), flags.sections) if flags else ([], {})
        )
        self._valued, self._switchable = (
            bool(flags and flags.valued),
            self._writer is not None,
        )
        self._staged = self._switchable and bool(flags and flags.stages)
        self._counts = {}
        self.flagsChanged.emit()
        self.changesChanged.emit()
        self._read_talk()
        self._read_copy()

    def _facts(self) -> list[str]:
        on = sum(map(self._is_on, self._flags.entries)) if self._flags else 0
        return super()._facts() + (
            [f"{on or 'none'} on"] if self._flags and self._flags.valued else []
        )

    def close(self) -> None:
        self._closed, self._talk_of = True, None
        self._copies += 1
        super().close()

    # -- what people say -----------------------------------------------------
    def _read_talk(self) -> None:
        """All conversations are read once for each flavor: they are the same in every save."""
        if self._flags is None or self._asked is None:
            return
        of = (*self._asked, self.key)
        if of == self._talk_of:
            return
        self._talk_of, self._talk, self._talk_error = of, None, ""
        self._hearing = self._flags.talk is not None
        self.talkChanged.emit()

        def done(talk: Any, error: str = "") -> None:
            if of is self._talk_of:
                self._talk, self._talk_error, self._hearing = (
                    talk,
                    error.split("\n\n")[0],
                    False,
                )
                self.talkChanged.emit()

        if self._flags.talk is not None:
            run_in_background(self._flags.talk, done, lambda error: done(None, error))

    # -- writing -------------------------------------------------------------
    def _read_copy(self) -> None:
        """What a copy of the open save would be called, off the UI thread: that reads the save."""
        self._copies += 1
        writer, reading = self._writer, self._copies

        def done(found: dict) -> None:
            if reading == self._copies:
                self._copy = found
                self.changesChanged.emit()

        if writer is None:
            done({})
        else:
            run_in_background(
                lambda: fg.copy_to_write(writer),
                done,
                lambda error: done({"error": error.split("\n\n")[0]}),
            )

    @Slot()
    def write(self) -> None:
        """Write a copy of the save with what is switched. The save itself stays as it is."""
        writer, item, draft = self._writer, self._item, self._draft
        if writer is None or self._writing or not draft.changes:
            return
        changes, title = dict(draft.changes), self.copy.get("title", "").strip()
        self._writing, self._news = True, {}
        self.changesChanged.emit()

        def done(path: str) -> None:
            drafts.pop((item.path, item.key), None)
            # The page goes on with the copy, and so does what is switched in the save's other sets.
            for save, key in [of for of in drafts if of[0] == item.path]:
                drafts[path, key] = drafts.pop((save, key))
            if self._closed:
                return
            self._writing, self._news = (
                False,
                {"file": Path(path).name, "title": title, "then": writer.then},
            )
            self._written_from = item.path
            self._entries.filter_again()
            self.changesChanged.emit()
            self.written.emit(path)

        def failed(error: str) -> None:
            if not self._closed:
                self._writing, self._news = False, {"error": error.split("\n\n")[0]}
                self.changesChanged.emit()

        run_in_background(lambda: fg.write(writer, changes, title), done, failed)

    def go_on_in(self, slot: str) -> None:
        """Show the save that was just written, unless another one is open by now."""
        if (
            isinstance(self._item, sc.PlacedSet)
            and self._item.path == self._written_from
        ):
            self._view.set_save(slot)
            self._read_again()

    # -- QML API ---------------------------------------------------------
    @Property("QVariantList", notify=flagsChanged)
    def towns(self) -> list:
        """The towns flags belong to, in the order of the story; [] = titan doesn't know."""
        return self._towns

    @Property("QVariantMap", notify=changesChanged)
    def counts(self) -> dict:
        """By town, and as ``""`` for all of them, how many flags are ``on`` and how many there are
        (``all``)."""
        if self._flags:
            self._counts = counts = {
                town: {"on": 0, "all": 0} for town in ("", *self._towns)
            }
            for flag in self._flags.entries:
                for town in {"", flag.town} & counts.keys():
                    counts[town]["on"] += self._is_on(flag)
                    counts[town]["all"] += 1
        return self._counts

    @Property(str, notify=flagsChanged)
    def town(self) -> str:
        """The town whose flags are listed; ``""`` = all flags."""
        return self._town or ""

    @Slot(str)
    def setTown(self, town: str) -> None:
        if town != self._town:
            self._town = town
            self._entries.filter_again()
            self.flagsChanged.emit()

    @Property(str, notify=flagsChanged)
    def showing(self) -> str:
        """Which flags are listed: one of ``SHOWING``."""
        return self._showing

    @Slot(str)
    def setShowing(self, showing: str) -> None:
        if showing != self._showing:
            self._showing = showing
            self._entries.filter_again()
            self.flagsChanged.emit()

    @Slot(str)
    def search(self, text: str) -> None:
        """Filter the list. Words are looked for in all towns; without any, the list is again one of
        the town of the flag that is looked at."""
        looking, before = bool(text.strip()), bool(self._entries.filter.strip())
        if looking and not before:
            self._town_before, self._town = self._town or "", ""
        elif before and not looking and not self._town:
            current = self._entries.current
            self._town = (
                current.town if current and self._town_before else self._town_before
            )
        self._entries.setFilter(text)
        self.flagsChanged.emit()

    @Property("QVariantMap", notify=flagsChanged)
    def sections(self) -> dict:
        """The list's headings by a row's ``section`` (``adapter.flags.Flags.sections``)."""
        return self._sections

    @Property(bool, notify=flagsChanged)
    def valued(self) -> bool:
        """Whether titan can tell which flags are on."""
        return self._valued

    @Property(bool, notify=flagsChanged)
    def switchable(self) -> bool:
        """Whether flags can be switched, and a copy of the save be written."""
        return self._switchable

    @Property(bool, constant=True)
    def writes(self) -> bool:
        """Whether they can be once a save is open."""
        return self._writes

    @Property("QVariantMap", notify=talkChanged)
    def talk(self) -> dict:
        """What titan makes of the game's conversations: whether it can tell what people say with a flag
        off and on (``known``), whether they are being read (``reading``), why they can't be (``error``), and
        what people say of their job (``jobs``, by name)."""
        return {
            "known": bool(self._flags and self._flags.talk),
            "reading": self._hearing,
            "error": self._talk_error,
            "jobs": dict(self._talk.jobs) if self._talk else {},
        }

    @Property("QVariantMap", notify=currentChanged)
    def reactions(self) -> dict:
        """What people do with the current flag off and on (``adapter.flags.reactions``)."""
        current = self._entries.current
        return (
            fg.reactions(self._talk, current.number)
            if current
            else {"lines": [], "topics": []}
        )

    @Property("QVariantMap", notify=currentChanged)
    def current(self) -> dict:
        """The switch of the current flag: whether it's ``on``, and whether it can be ``switched``; {} = none."""
        flag = self._entries.current
        return (
            {
                "number": flag.number,
                "on": self._is_on(flag),
                "known": flag.value is not None,
                "switch": self._can_switch(flag),
            }
            if flag
            else {}
        )

    @Property("QVariantList", notify=changesChanged)
    def changes(self) -> list:
        """What is switched: each flag's ``number``, ``name`` and whether it is ``on`` now."""
        named = self._flags.by_number if self._flags else {}
        return [
            {"number": number, "name": named[number].name or f"Flag {number}", "on": on}
            for number, on in self._draft.changes.items()
            if number in named
        ]

    @Property("QVariantList", notify=changesChanged)
    def differing(self) -> list:
        """Who talks differently with what is switched, by name."""
        return fg.concerned(self._talk, self._draft.changes)

    @Property(bool, notify=changesChanged)
    def canUndo(self) -> bool:
        return bool(self._draft.past)

    def _change(self, changes: dict[int, bool], stages: tuple[int, ...] = ()) -> None:
        draft = self._draft
        self._put(changes, stages, [*draft.past, (draft.changes, draft.stages)])

    def _put(
        self, changes: dict[int, bool], stages: tuple[int, ...], past: list
    ) -> None:
        draft = self._draft
        touched = draft.changes.keys() ^ changes.keys()
        draft.changes, draft.stages, draft.past, self._news = changes, stages, past, {}
        self._entries.touch(touched)
        self.changesChanged.emit()

    @Slot(int)
    def flip(self, number: int) -> None:
        """Switch a flag, or take that back."""
        flag, draft = (
            self._flags.by_number.get(number) if self._flags else None,
            self._draft,
        )
        if flag is None or not self._can_switch(flag) or self._writing:
            return
        changes = {n: on for n, on in draft.changes.items() if n != number}
        if number not in draft.changes:
            changes[number] = not flag.value
        self._change(changes, draft.stages if changes else ())

    @Slot()
    def undo(self) -> None:
        draft = self._draft
        if draft.past and not self._writing:
            self._put(*draft.past[-1], draft.past[:-1])

    @Slot()
    def startOver(self) -> None:
        """Take back all that is switched. That can be undone too."""
        draft = self._draft
        if draft.changes and not self._writing:
            self._change({})

    # -- how far the story is
    @Property(bool, notify=flagsChanged)
    def staged(self) -> bool:
        """Whether the story can be brought to a stage: titan knows some, and flags can be switched."""
        return self._staged

    @Property("QVariantList", notify=changesChanged)
    def stages(self) -> list:
        """The stages, with what is switched now (``adapter.flags.stages``)."""
        return (
            fg.stages(self._flags, self._draft.changes, self._draft.stages)
            if self._flags
            else []
        )

    @Property("QVariantMap", notify=changesChanged)
    def story(self) -> dict:
        """The stages chosen: their ``titles``, the optional ones last, and whether one can play on
        (``playable``); {} = none."""
        chosen = (
            sorted(
                (self._flags.stages[n] for n in self._draft.stages),
                key=lambda stage: stage.optional,
            )
            if self._flags
            else []
        )
        return (
            {
                "titles": [stage.title for stage in chosen],
                "playable": all(stage.playable for stage in chosen),
            }
            if chosen
            else {}
        )

    @Slot(int)
    def bringTo(self, number: int) -> None:
        """Switch what the stage *number* needs, as one step."""
        if (
            self._writer is None
            or self._writing
            or not 0 <= number < len(self._flags.stages)
        ):
            return
        changes, stages = fg.brought_to(
            self._flags, self._draft.changes, self._draft.stages, number
        )
        if changes != self._draft.changes:
            self._change(changes, stages)

    @Property("QVariantMap", notify=changesChanged)
    def copy(self) -> dict:
        """The save that would be written (``adapter.flags.copy_to_write``), and whether it is being
        (``writing``)."""
        title = {"title": self._draft.title} if self._draft.title else {}
        return {**self._copy, **title, "writing": self._writing}

    @Slot(str)
    def setTitle(self, title: str) -> None:
        self._draft.title = title

    @Property("QVariantMap", notify=changesChanged)
    def news(self) -> dict:
        """What became of the last copy: its ``file`` and ``title``, and what to do ``then``; or the
        ``error``; {} = nothing new."""
        return self._news

    @Slot()
    def dismiss(self) -> None:
        self._news = {}
        self.changesChanged.emit()

    @Slot(str)
    def setSave(self, slot: str) -> None:
        self._news = {}
        super().setSave(slot)
