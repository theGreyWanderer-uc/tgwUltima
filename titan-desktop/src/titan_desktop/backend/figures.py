"""The 3D models and Animations pages: the flavor's sets, what is in the chosen one as
thumbnails, what a figure does and from where it can be seen, the current one on the stage
(``backend.stage``), and which of them to export."""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import Property, QObject, Signal, Slot

from titan_desktop.adapter import figures as fg
from titan_desktop.adapter import screens as sc
from titan_desktop.adapter.pictures import shelf
from titan_desktop.backend.contents import ContentsScreen
from titan_desktop.backend.entries import EntryList
from titan_desktop.backend.pictures import address_of
from titan_desktop.backend.player import SoundPlayer
from titan_desktop.backend.soundtrack import Soundtrack
from titan_desktop.backend.stage import Stage

MANY = 1000
"""An export of more animations than this is asked about first. One of a 3D model takes titan a
second or so, and counts as five."""


class ModelScreen(ContentsScreen):
    """A set of 3D models."""

    setChanged = Signal()  # the set, or how far reading it is

    PARAM = "numbers"

    def __init__(self, *args) -> None:
        super().__init__(
            *args,
            entries=EntryList(
                search=lambda figure: f"{figure.name} {figure.note}",
                note=lambda figure: figure.note,
                amount=self._amount,
            ),
        )
        self._stage = Stage(self)
        self._stage.eyeChanged.connect(self.exportChanged)
        self._token = ""
        self.contentsChanged.connect(self._put_on_show)

    # -- what the set is of ------------------------------------------------
    def _load(self, item: Any) -> Any:
        return fg.open_models(item)

    def _look(self, item: sc.Choice, contents: fg.Models, entry: fg.Figure) -> dict:
        return fg.look_at_model(contents, entry)

    def _amount(self, figure: fg.Figure) -> str:
        return ""

    def _nouns(self) -> tuple[str, str]:
        noun = getattr(self._item, "noun", "") or "model"
        return noun, f"{noun}s"

    # -- showing it --------------------------------------------------------
    def _put_on_show(self) -> None:
        """Give the set's thumbnails an address; the one before is gone."""
        shelf.take_off([self._token])
        self._token = shelf.put(self._contents) if self._contents is not None else ""
        self.setChanged.emit()

    def _show_preview(self, preview: dict) -> None:
        self._stage.show(preview.get("show"))
        super()._show_preview({k: v for k, v in preview.items() if k != "show"})

    @Slot()
    def open(self) -> None:
        super().open()
        self._stage.enter()

    def leave(self) -> None:
        self._stage.leave()

    def close(self) -> None:
        super().close()
        self._stage.close()
        shelf.take_off([self._token])

    # -- what a run works on -------------------------------------------------
    def _item_args(self) -> dict[str, str]:
        """Pictures of a 3D model are made from where it's seen here."""
        args = super()._item_args()
        seen = (
            {"turn": str(self._stage.turn), "tilt": str(self._stage.tilt)}
            if args and self._turns
            else {}
        )
        return {**args, **seen}

    @property
    def _turns(self) -> bool:
        return True

    # -- QML API -----------------------------------------------------------
    @Property(QObject, constant=True)
    def stage(self) -> Stage:
        return self._stage

    @Property("QVariantMap", notify=setChanged)
    def figureSet(self) -> dict:
        """The chosen set: its ``path``, ``facts``, whether it's being read (``reading``), why it
        can't be (``error``), what is in it (``entryNoun``, ``entryNouns``), whether they are 3D
        models (``solid``), whether any has more than one move (``moves``), and ``images``, the
        address of its thumbnails (``<images>/<number>/first``); {} = none."""
        item = self._item
        if not isinstance(item, (sc.ModelSet, sc.AnimationSet)):
            return {}
        noun, nouns = self._nouns()
        return {
            **item.to_qml(),
            "path": item.path,
            "error": self._error,
            "reading": self._reading_contents,
            "facts": self._facts(),
            "entryNoun": noun,
            "entryNouns": nouns,
            "solid": self._turns,
            "moves": isinstance(self._contents, fg.Animations)
            and not self._contents.single,
            "images": address_of(self._token) if self._token else "",
        }

    def _facts(self) -> list[str]:
        return [self._count(self._all_there())] if self._contents else []


class AnimationScreen(ModelScreen):
    """A set of figures that move."""

    movesChanged = (
        Signal()
    )  # the sides the current move can be seen from, or the chosen one
    movesListed = Signal()  # another figure's moves are listed, and all of them

    def __init__(self, *args, player: SoundPlayer) -> None:
        self._moves = EntryList(
            search=lambda move: f"{move.name} {move.note}",
            note=lambda move: move.note,
            amount=lambda _move: "",
        )
        super().__init__(*args)
        self._moves.setParent(self)
        self._figure: fg.Figure | None = None  # whose moves are listed
        self._move = self._side = (
            ""  # the move and side to look for on another figure too
        )
        self._every_side = False  # Export writes a move from each side
        self._moves.selectionChanged.connect(self._another_move)
        self._soundtrack = Soundtrack(self._stage, player, self)

    def _load(self, item: Any) -> Any:
        return fg.open_animations(item)

    @property
    def _turns(self) -> bool:
        return bool(getattr(self._item, "solid", False))

    def _amount(self, figure: fg.Figure) -> str:
        return f"{len(figure.moves):,} moves" if len(figure.moves) > 1 else ""

    def _facts(self) -> list[str]:
        if not self._contents:
            return []
        moves = sum(len(figure.moves) for figure in self._contents.entries)
        return super()._facts() + (
            [f"{moves:,} moves"] if moves > self._all_there() else []
        )

    # -- which move, from where ------------------------------------------------
    def _read_preview(self) -> None:
        figure = self._entries.current
        if figure is not self._figure:
            self._figure = figure
            self._list_moves(figure.moves if figure else ())
        super()._read_preview()

    def _list_moves(self, moves: tuple[fg.Move, ...]) -> None:
        """List what another figure does, and stay at what the last one did."""
        like = next((move.number for move in moves if move.name == self._move), None)
        self._moves.set_entries(moves, keep_filter=True, first=like)
        if moves and not self._moves.count:  # none is called that: show them all
            self._moves.set_entries(moves, first=like)
            self.movesListed.emit()

    def _another_move(self) -> None:
        if self._moves.filling:
            return
        if self._moves.current is not None:
            self._move = self._moves.current.name
        super()._read_preview()
        self.movesChanged.emit()
        self.exportChanged.emit()

    @property
    def _seen_from(self) -> str:
        """The side the current move is seen from; ``""`` = there is only one."""
        sides = self._moves.current.sides if self._moves.current else ()
        return self._side if self._side in sides else sides[0] if sides else ""

    def _look_key(self, item: sc.Choice, entry: fg.Figure) -> tuple:
        move = self._moves.current
        return (
            *super()._look_key(item, entry),
            move.number if move else -1,
            self._seen_from,
        )

    def _look(self, item: sc.Choice, contents: fg.Animations, entry: fg.Figure) -> dict:
        move = self._moves.current
        if (
            move is None or move not in entry.moves
        ):  # another figure by now: nobody waits for this
            return {"number": entry.number, "name": entry.name}
        return fg.look_at_move(contents, entry, move, self._seen_from)

    def _show_preview(self, preview: dict) -> None:
        before, now = self._preview.get("key", ()), preview.get("key", ())
        self._stage.show(
            preview.get("show"), keep=bool(now) and before[:-1] == now[:-1]
        )
        super()._show_preview(preview)
        self.movesChanged.emit()

    # -- what a run works on -------------------------------------------------
    def _all_moves(self) -> bool:
        figure = self._entries.current
        return figure is None or self._moves.chosenCount == len(figure.moves)

    def _item_args(self) -> dict[str, str]:
        args = super()._item_args()
        if args and not self._every_side and self._seen_from:
            args["facing"] = self._seen_from
        return args

    @property
    def args(self) -> dict[str, str]:
        args = super().args
        if args and not self._all_moves():
            args["moves"] = sc.entries_text(move.number for move in self._moves.chosen)
        return args

    @property
    def run_title(self) -> str:
        moves = self._moves.chosen
        named = (
            f", {moves[0].name}"
            if len(moves) == 1 and not self._all_moves() and moves[0].name
            else ""
        )
        return super().run_title + named

    def _selection_note(self, chosen: list[fg.Figure]) -> str:
        """Which moves, and from where: “walk” from the south."""
        moves = self._moves.chosen
        if self._all_moves():
            what = (
                ""
                if len(moves) < 2
                else "all moves"
                if len(chosen) > 1
                else f"all {len(moves)} moves"
            )
        else:
            what = f"“{moves[0].name}”" if len(moves) == 1 else f"{len(moves):,} moves"
        side = self._seen_from
        where = (
            ""
            if not side
            else "from every side"
            if self._every_side
            else f"from the {side}"
        )
        return " ".join(part for part in (what, where) if part)

    # -- QML API -----------------------------------------------------------
    @Property(QObject, constant=True)
    def moves(self) -> EntryList:
        """What the current figure does. Export writes the selected ones."""
        return self._moves

    @Property(QObject, constant=True)
    def soundtrack(self) -> Soundtrack:
        """The sound of a film on the stage."""
        return self._soundtrack

    @Property("QVariantList", notify=movesChanged)
    def sides(self) -> list:
        """The sides the current move can be seen from, one after the other; [] = only one."""
        return list(self._moves.current.sides) if self._moves.current else []

    @Property(str, notify=movesChanged)
    def side(self) -> str:
        return self._seen_from

    @Slot(str)
    def setSide(self, side: str) -> None:
        if side != self._seen_from and side in self.sides:
            self._side = side
            super()._read_preview()
            self.movesChanged.emit()
            self.exportChanged.emit()

    @Slot(int)
    def turnSide(self, right: int) -> None:
        """Turn the figure to the right, by so many of its sides."""
        self.setSide(fg.side_after(tuple(self.sides), self._seen_from, right))

    @Property(bool, notify=movesChanged)
    def everySide(self) -> bool:
        """Whether Export writes a move from each side, rather than from this one."""
        return self._every_side

    @Slot(bool)
    def setEverySide(self, on: bool) -> None:
        if on != self._every_side:
            self._every_side = on
            self.movesChanged.emit()
            self.exportChanged.emit()

    @Slot(bool, result=int)
    def tooManyToWrite(self, everything: bool) -> int:
        """How many animations Export writes (*everything*: Export all), if they are so many
        that it's worth asking first; else 0."""
        if not isinstance(self._contents, fg.Animations):
            return 0
        some = (
            None
            if everything or self._all_moves()
            else frozenset(m.number for m in self._moves.chosen)
        )
        count = fg.written(
            self._contents.entries if everything else self._entries.chosen,
            some,
            "" if self._every_side else self._seen_from,
        )
        return count if count * (5 if self._turns else 1) > MANY else 0
