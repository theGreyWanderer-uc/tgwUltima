"""What building either land of the NES version needs."""

from __future__ import annotations

__all__ = [
    "U3_SOURCE_SIZE",
    "U3_TO_U7_CHUNK_SCALE",
    "derived_terrain_definition",
    "weighted_choice",
]

import copy
import hashlib
import random
from typing import Any

from titan.u7.map import C_TILES_PER_CHUNK
from titan.u7.shape import FIRST_OBJ_SHAPE

U3_SOURCE_SIZE = 64
U3_TO_U7_CHUNK_SCALE = 3


def weighted_choice(rng: random.Random, weights: dict[int, int]) -> int:
    values = list(weights)
    return rng.choices(values, weights=[weights[value] for value in values], k=1)[0]


def derived_terrain_definition(
    definitions: list[dict[str, Any]],
    base_definition_id: int,
    replacements: tuple[tuple[int, int, int, int], ...],
) -> int:
    """Append a terrain definition derived by replacing selected cells."""
    cells = copy.deepcopy(definitions[base_definition_id]["cells"])
    occupied: set[int] = set()
    for x, y, shape, frame in replacements:
        index = y * C_TILES_PER_CHUNK + x
        if index in occupied:
            raise ValueError(f"duplicate generated terrain cell ({x}, {y})")
        occupied.add(index)
        cells[index].update(
            {
                "shape": shape,
                "frame": frame,
                "kind": "flat" if shape < FIRST_OBJ_SHAPE else "rle",
            }
        )

    digest = hashlib.sha256()
    for cell in cells:
        digest.update(cell["shape"].to_bytes(4, "little"))
        digest.update(cell["frame"].to_bytes(4, "little"))
    pairs = {(cell["shape"], cell["frame"]) for cell in cells}
    definition_id = len(definitions)
    definitions.append(
        {
            "id": definition_id,
            "content_sha256": digest.hexdigest(),
            "usage_count": 0,
            "world_chunks": [],
            "statistics": {
                "flat_references": sum(cell["kind"] == "flat" for cell in cells),
                "rle_references": sum(cell["kind"] == "rle" for cell in cells),
                "distinct_shapes": len({cell["shape"] for cell in cells}),
                "distinct_shape_frames": len(pairs),
            },
            "cells": cells,
        }
    )
    return definition_id
