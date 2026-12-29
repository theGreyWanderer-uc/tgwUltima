"""The Sprites, Tiles & textures, Gumps and Story pictures pages: the flavor's sets of pictures,
those in the chosen one with their frames, and which of them to export. The Fonts page is the same, with the
characters of a font as its pictures and a text written in it."""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import Property, QSize, Signal, Slot
from PySide6.QtGui import QImage
from PySide6.QtQuick import QQuickImageProvider

from titan_desktop.adapter import pictures as pc
from titan_desktop.adapter import screens as sc
from titan_desktop.backend.background import run_in_background
from titan_desktop.backend.contents import ContentsScreen
from titan_desktop.backend.entries import EntryList


def as_image(picture: Any) -> QImage:
    """A Pillow image (RGBA) for Qt. ``None``, or one without a pixel: an empty image, as Qt
    warns about none."""
    if picture is None or not picture.width * picture.height:
        image = QImage(1, 1, QImage.Format.Format_RGBA8888)
        image.fill(0)
        return image
    return QImage(
        picture.tobytes(),
        picture.width,
        picture.height,
        4 * picture.width,
        QImage.Format.Format_RGBA8888,
    ).copy()  # the bytes go with this call


class PictureImages(QQuickImageProvider):
    """``image://pictures/...``: what :data:`adapter.pictures.shelf` has at that address. Qt
    calls it on a thread of its own for images loaded asynchronously."""

    def __init__(self) -> None:
        super().__init__(QQuickImageProvider.ImageType.Image)

    def requestImage(self, address: str, size: QSize, requested: QSize) -> QImage:
        image = as_image(pc.shelf.image(address))
        size.setWidth(image.width())
        size.setHeight(image.height())
        return image


def address_of(token: str) -> str:
    """Where QML finds the pictures of what :data:`adapter.pictures.shelf` has under *token*."""
    return f"image://pictures/{token}"


OWN = {
    "key": "",
    "title": "The game's own",
}  # each picture in the palette the game shows it in


class PictureScreen(ContentsScreen):
    setChanged = Signal()  # the set, how far reading it is, or its palette

    PARAM = "numbers"

    def __init__(self, *args) -> None:
        super().__init__(
            *args,
            entries=EntryList(
                amount=lambda picture: (
                    f"{picture.frames} frames" if picture.frames > 1 else ""
                )
            ),
        )
        self._palette = ""  # the one chosen; "" = the set's own
        self._token = self._preview_token = ""
        self._sent_to = (
            "",
            0,
        )  # the set another page led to, and the number of the picture there
        self.contentsChanged.connect(self._put_on_show)

    def go_to(self, key: str, number: int) -> None:
        """Have the picture *number* of the set *key* in sight when the page opens."""
        self._sent_to = key, number
        self.select(key)
        if self.key == key:
            self._entries.setFilter("")
            self._entries.go_to(number)

    def _wanted(self) -> str:
        return super()._wanted() or self._sent_to[0]

    def _first(self) -> int | None:
        return self._sent_to[1] if self.key == self._sent_to[0] else None

    def _load(self, item: sc.PictureSet) -> pc.Pictures:
        return pc.open_set(item)

    def _look(
        self, item: sc.PictureSet, contents: pc.Pictures, entry: pc.Picture
    ) -> dict:
        return pc.preview(contents, entry, self._chosen_palette(item))

    def _look_key(self, item: sc.Choice, entry) -> tuple:
        return *super()._look_key(item, entry), self._chosen_palette(item)

    def _nouns(self) -> tuple[str, str]:
        noun = self._item.noun if isinstance(self._item, sc.PictureSet) else "picture"
        return noun, f"{noun}s"

    def _selection_note(self, chosen: list[pc.Picture]) -> str:
        frames = sum(picture.frames for picture in chosen)
        return "1 frame" if frames == 1 else f"{frames:,} frames"

    def _chosen_palette(self, item: sc.Choice | None) -> str:
        """The palette chosen, where *item* can be drawn with it; ``""`` = its own colours."""
        others = (
            {p.key for p in item.palettes} - {item.palette}
            if isinstance(item, sc.PictureSet)
            else ()
        )
        return self._palette if self._palette in others else ""

    def _put_on_show(self) -> None:
        """Give the set in its palette an address; the one before is gone."""
        pc.shelf.take_off([self._token])
        self._token = (
            pc.shelf.put(self._contents, self._chosen_palette(self._item))
            if isinstance(self._contents, pc.Pictures)
            else ""
        )
        self.setChanged.emit()

    def _show_preview(self, preview: dict) -> None:
        """The preview has an address of its own, for what is drawn by now: with another palette
        the window goes on showing the old picture rather than waiting for the new one."""
        before, self._preview_token = self._preview_token, ""
        if preview.get("frames"):
            self._preview_token = pc.shelf.put(
                self._contents, self._chosen_palette(self._item)
            )
            preview = {**preview, "images": address_of(self._preview_token)}
        super()._show_preview(preview)
        pc.shelf.take_off([before])

    def _item_args(self) -> dict[str, str]:
        args = super()._item_args()
        palette = self._chosen_palette(self._item)
        return {**args, "palette_name": palette} if palette else args

    def close(self) -> None:
        super().close()
        pc.shelf.take_off([self._token, self._preview_token])

    def _facts(self) -> list[str]:
        count = self._all_there()
        return [self._count(count)] if count else []

    # -- QML API ---------------------------------------------------------
    @Property(bool, constant=True)
    def ofFonts(self) -> bool:
        """Whether the sets are fonts, in which one can write (:class:`FontScreen`)."""
        return self.page == "fonts"

    @Property("QVariantMap", notify=setChanged)
    def pictureSet(self) -> dict:
        """The chosen set: its ``path``, ``facts``, whether it's being read (``reading``), why
        it can't be (``error``), what its pictures are called (``entryNoun``, ``entryNouns``), and
        ``images``, the address they are under (``<images>/<number>/<frame>``, or ``first`` for a
        thumbnail); {} = none."""
        item = self._item
        if not isinstance(item, sc.PictureSet):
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
            "images": address_of(self._token) if self._token else "",
        }

    @Property("QVariantList", notify=setChanged)
    def palettes(self) -> list:
        """What the set can be drawn with (``key``, ``title``), its own first; [] = its
        pictures have colours of their own."""
        item = self._item
        if not isinstance(item, sc.PictureSet):
            return []
        own = [
            {"key": "", "title": p.title}
            for p in item.palettes
            if p.key == item.palette
        ]
        others = [
            {"key": p.key, "title": p.title}
            for p in item.palettes
            if p.key != item.palette
        ]
        return (own or [OWN]) + others if others else own

    @Property(str, notify=setChanged)
    def palette(self) -> str:
        """The chosen palette's key in :attr:`palettes`."""
        return self._chosen_palette(self._item)

    @Slot(str)
    def setPalette(self, key: str) -> None:
        if key != self._chosen_palette(self._item):
            self._palette = key
            self._put_on_show()
            self._read_preview()
            self.exportChanged.emit()


class FontScreen(PictureScreen):
    """Fonts: also a text written in the open one."""

    sampleChanged = Signal()

    def __init__(self, *args) -> None:
        super().__init__(*args)
        self._text = ""  # what somebody wrote; "" = the font shows itself
        self._sample: dict = {}
        self._sample_token = ""
        self._writing = 0  # which text counts: the latest
        self.setChanged.connect(self._write)  # another font, or another palette

    def _write(self) -> None:
        self._writing += 1
        writing, item, contents, text = (
            self._writing,
            self._item,
            self._contents,
            self._text,
        )
        if not isinstance(contents, pc.Pictures):
            if (
                not self._reading_contents
            ):  # the last font's text stays until this one's is there
                self._show_sample(None)
            return
        palette = self._chosen_palette(item)

        def done(written: pc.Written) -> None:
            if writing == self._writing:
                self._show_sample(written)

        run_in_background(
            lambda: contents.write(text, palette),
            done,
            lambda error: done(
                pc.Written(text, pc.Drawn(error=error.split("\n\n")[0]))
            ),
        )

    def _show_sample(self, written: pc.Written | None) -> None:
        before, self._sample_token, self._sample = self._sample_token, "", {}
        if written is not None:
            self._sample = {
                "error": written.drawn.error,
                "missing": " ".join(written.missing),
                "image": "",
            }
            if written.drawn.frames:
                self._sample_token = pc.shelf.put(written)
                image = written.drawn.frames[0].image
                self._sample |= {
                    "image": f"{address_of(self._sample_token)}/0/0",
                    "width": image.width,
                    "height": image.height,
                }
        self.sampleChanged.emit()
        pc.shelf.take_off([before])

    def _first(self) -> int:
        return ord("A")  # what a font begins with are mostly blanks

    def _selection_note(self, chosen: list[pc.Picture]) -> str:
        return ""

    def _facts(self) -> list[str]:
        height = (
            self._contents.line_height if isinstance(self._contents, pc.Pictures) else 0
        )
        return [
            *super()._facts(),
            *([f"lines {height} pixels apart"] if height else []),
        ]

    def close(self) -> None:
        super().close()
        self._writing += 1
        pc.shelf.take_off([self._sample_token])

    # -- what a run that writes the text works on ----------------------------
    @property
    def text_args(self) -> dict[str, str] | None:
        """The values for titan's command to write the text; ``None`` = there is none."""
        args = self._item_args()
        return (
            {**args, "text": self._text.replace("\n", "\\n")}
            if args and self._text.strip()
            else None
        )

    @property
    def text_title(self) -> str:
        words = " ".join(self._text.split())
        return f"{self.title}, “{words if len(words) <= 40 else words[:39] + '…'}”"

    # -- QML API ---------------------------------------------------------
    @Property("QVariantMap", notify=sampleChanged)
    def sample(self) -> dict:
        """The text in the open font: the address of its ``image`` with its ``width`` and
        ``height``, the characters the font doesn't have (``missing``), and why it can't be
        drawn (``error``); {} = there is no font."""
        return self._sample

    @Property(str, notify=sampleChanged)
    def text(self) -> str:
        """What was written, for a page that is opened again."""
        return self._text

    @Slot(str)
    def setText(self, text: str) -> None:
        if text != self._text:
            self._text = text
            self._write()
