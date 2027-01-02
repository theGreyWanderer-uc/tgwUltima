"""The maps an Akalabeth flavor has (``titan._meta.list_maps`` provider)."""

from __future__ import annotations

__all__ = ["MAP_COMMAND", "MAP_OPTIONS", "list_maps"]

from titan._early_maps import EARLY_MAP_OPTIONS, list_early_maps

MAP_COMMAND = ("akalabeth", "map-render")
MAP_OPTIONS = (*EARLY_MAP_OPTIONS, "lucky_number", "save")
list_maps = list_early_maps
