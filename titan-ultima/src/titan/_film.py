"""Pictures that each only change the one before: the cutscenes of the DOS games."""

from __future__ import annotations

__all__ = ["Film"]

from threading import Lock
from typing import Callable, Optional

import numpy as np
from PIL import Image


class Film:
    """*count* pictures of 256 colours, of which *change* makes one from the one before (from
    ``None``, the first). Each is worked out once, when it or a later one is asked for."""

    def __init__(
        self,
        count: int,
        change: Callable[[int, Optional[np.ndarray]], np.ndarray],
        palette: Callable[[int], bytes],
    ) -> None:
        """*palette* gives the 768 bytes of a picture's colours."""
        self._count = count
        self._change = change
        self._palette = palette
        self._pictures: list[np.ndarray] = []
        self._working = Lock()

    def __len__(self) -> int:
        return self._count

    def palette(self, number: int) -> bytes:
        """The 768 bytes of picture *number*'s colours."""
        return self._palette(number)

    def pixels(self, number: int) -> np.ndarray:
        """The colour numbers of picture *number*."""
        if not 0 <= number < self._count:
            raise IndexError(f"there is no picture {number}")
        with self._working:
            while len(self._pictures) <= number:
                before = self._pictures[-1] if self._pictures else None
                self._pictures.append(self._change(len(self._pictures), before))
            return self._pictures[number]

    def image(self, number: int) -> Image.Image:
        """Picture *number*, in its colours."""
        image = Image.fromarray(self.pixels(number))
        image.putpalette(self._palette(number))
        return image.convert("RGBA")
