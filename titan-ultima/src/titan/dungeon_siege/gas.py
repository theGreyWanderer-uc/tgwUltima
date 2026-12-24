"""Parse GAS, Dungeon Siege's text format for templates, maps and settings.

::

    [t:snode,n:0x002ef248]          // a section, here with a type and a name
    {
        x mesh_guid = 0x014007C8;   // an attribute; the one-letter type is optional
        [door*] { i id = 2; }       // nested sections; a name may repeat
    }
"""

from __future__ import annotations

__all__ = ["GasSection", "parse_gas"]

import re
from dataclasses import dataclass, field
from typing import Iterator, Optional


@dataclass
class GasSection:
    """One ``[header] { ... }``; the document itself is a section with no header."""

    header: str = ""
    attributes: list[tuple[str, str]] = field(default_factory=list)
    """``(name, value)`` in file order, without type letters or quotes. Names repeat."""
    children: list[GasSection] = field(default_factory=list)

    @property
    def type(self) -> str:
        """``"snode"`` for ``[t:snode,n:0x1]``, else ``""``."""
        return self._part("t")

    @property
    def name(self) -> str:
        """``"0x1"`` for ``[t:snode,n:0x1]``; the whole header when it has no ``n:``."""
        return self._part("n") or ("" if self.type else self.header)

    def _part(self, key: str) -> str:
        for part in self.header.split(","):
            found, colon, value = part.strip().partition(":")
            if colon and found.lower() == key:
                return value.strip()
        return ""

    def get(self, name: str, default: str = "") -> str:
        """The first attribute called *name* (in any letter case)."""
        name = name.lower()
        return next((v for k, v in self.attributes if k.lower() == name), default)

    def sections(self, name: str = "", type: str = "") -> Iterator[GasSection]:
        """Child sections with this name and/or type."""
        for child in self.children:
            if (not name or child.name.lower() == name.lower()) and (
                not type or child.type.lower() == type.lower()
            ):
                yield child

    def section(self, name: str = "", type: str = "") -> Optional[GasSection]:
        """The first of :meth:`sections`."""
        return next(self.sections(name, type), None)

    def flatten(self, prefix: str = "") -> dict[str, str]:
        """Every value below here by path. ``[aspect] { model = x; }`` and the short
        form ``aspect:model = x;`` both give ``"aspect:model"``."""
        found = {
            prefix + ":".join(part.strip() for part in key.lower().split(":")): value
            for key, value in self.attributes
        }
        for child in self.children:
            found.update(child.flatten(f"{prefix}{child.header.lower()}:"))
        return found


_TOKEN = re.compile(
    r"""
      //[^\n]* | /\*.*?\*/ | \s+                 # skipped
    | \[(?P<header>[^\[\]]*)\]
    | (?P<open>\{) | (?P<close>\})
    | (?P<key>[^\s=;\[\]{}][^=;\[\]{}]*?)\s*=\s*
      (?P<value>\[\[.*?\]\] | (?:"[^"]*" | [^;"}])*) ;?
    | (?P<stray>[^\[\]{};]+;? | .)
    """,
    re.VERBOSE | re.DOTALL,
)
_TYPED = re.compile(r"[a-zA-Z0-9]\s+(\S.*)", re.DOTALL)


def parse_gas(data: bytes | str) -> GasSection:
    """Parse a whole ``.gas`` file.

    Never fails: shipped files have stray text and unbalanced braces that the game
    accepts, so an extra ``}`` is ignored and an unclosed section ends with the file.
    """
    text = data if isinstance(data, str) else data.decode("cp1252", "replace")
    root = GasSection()
    stack = [root]
    pending: Optional[GasSection] = None
    for match in _TOKEN.finditer(text):
        kind = match.lastgroup
        if kind == "header":
            pending = GasSection(match["header"].strip())
            stack[-1].children.append(pending)
        elif kind == "open":
            stack.append(pending or GasSection())
            pending = None
        elif kind == "close":
            if len(stack) > 1:
                stack.pop()
        elif kind == "value":
            key = match["key"]
            typed = _TYPED.fullmatch(key)
            value = match["value"].strip()
            if value[:1] == value[-1:] == '"' and value.count('"') == 2:
                value = value[1:-1]
            stack[-1].attributes.append((typed[1] if typed else key, value))
    return root
