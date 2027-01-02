"""The games titan-desktop can open, and the presentation the picker gives each.

Cards are presentation only: name, glyph, accent, blurb. A card is one titan
*family* (``GameMeta.family``): U7's two parts share one card, and which parts
exist, their CLI group, titan.toml section and ``--game`` value are titan facts,
read from ``titan._meta`` through the adapter. This module never says where a
game is installed -- titan knows that.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, replace

from titan_desktop.adapter.titan_meta import GameFacts, game_facts


@dataclass(frozen=True)
class Game:
    id: str  # card id; titan's family (GameMeta.family, else .game)
    title: str
    subtitle: str
    glyph: str  # large mark on the picker card
    year: int
    accent: str  # "#RRGGBB"
    cli_group: (
        str | None
    )  # titan sub-app, e.g. "u7"; None = titan has none (not supported)
    config_section: str | None  # titan.toml section; None = game needs no install
    game_option: str | None = None  # value for commands that take --game (u7 bg/si)
    platform: str | None = None  # platform of the version shown ("nes", "dos", ...)
    platforms: tuple[str, ...] = ()  # every platform titan supports for this game
    titan_id: str | None = (
        None  # titan's GameMeta.id for the version shown, e.g. "u3nes"
    )
    titan_ids: tuple[str, ...] = ()  # every titan game on this card (U7: u7bg, u7si)
    parts: tuple[tuple[str, str], ...] = ()  # titan id -> the part's subtitle
    groups: tuple[
        tuple[str, str], ...
    ] = ()  # titan id -> its CLI group (Lazarus has its own)
    free: tuple[
        tuple[str, str], ...
    ] = ()  # titan id of a game that needs no install -> what there is to do
    part: str = (
        ""  # the titan game a workspace is on (for_part); "" = any of the card's
    )
    shared_groups: tuple[str, ...] = ()  # extra titan groups shown in this workspace
    shared_root: tuple[
        str, ...
    ] = ()  # root-level titan commands relevant here (prefixes)
    blurb: str = ""

    def to_qml(self) -> dict:
        d = asdict(self)
        d["platforms"] = list(self.platforms)
        d["shared_groups"] = list(self.shared_groups)
        d["shared_root"] = list(self.shared_root)
        d["titan_ids"] = list(self.titan_ids)
        d["parts"] = {titan_id: subtitle for titan_id, subtitle in self.parts}
        d["groups"] = dict(self.groups)
        d["free"] = dict(self.free)
        return d

    def part_title(self, titan_id: str) -> str:
        """The subtitle of one part (``"Serpent Isle"``), else the card's."""
        return dict(self.parts).get(titan_id, self.subtitle)

    def for_part(self, titan_id: str) -> Game:
        """The card as a workspace on one of its games needs it: with that game's commands."""
        return replace(
            self,
            part=titan_id,
            cli_group=dict(self.groups).get(titan_id, self.cli_group),
            config_section=None if titan_id in dict(self.free) else self.config_section,
        )


@dataclass(frozen=True)
class _Card:
    id: str
    title: str
    subtitle: str
    glyph: str
    year: int
    accent: str
    shared_groups: tuple[str, ...] = ()
    shared_root: tuple[str, ...] = ()
    blurb: str = ""
    # titan id -> subtitle, for a family of games; also one game that isn't the card's own (Lazarus)
    parts: tuple[tuple[str, str], ...] = ()
    free: tuple[
        tuple[str, str], ...
    ] = ()  # titan id -> what there is to do without an install


_FLEX_AND_XMIDI = ("flex-", "music-")

_UNSUPPORTED = "titan doesn't read this game's files yet."

# Chronological; the picker shows them in this order. Each card is a game, not a
# release: titan's platform versions of one game share its card.
_CARDS: tuple[_Card, ...] = (
    _Card(
        "akalabeth",
        "Akalabeth",
        "World of Doom",
        "AK",
        1980,
        "#8A7F6A",
        blurb="The world and dungeon of your lucky number, monsters, goods, spells, texts and "
        "music.",
    ),
    _Card(
        "u1",
        "Ultima I",
        "The First Age of Darkness",
        "I",
        1981,
        "#C4703A",
        blurb="Maps of the four lands and the towns, tiles, monsters, space ships and palettes.",
    ),
    _Card(
        "u2",
        "Ultima II",
        "Revenge of the Enchantress",
        "II",
        1982,
        "#A08A3C",
        blurb="Maps of every time and planet with their dungeons, tiles, monsters and pictures.",
    ),
    _Card(
        "u3",
        "Ultima III",
        "Exodus",
        "III",
        1983,
        "#3FA7D6",
        parts=(("u3nes", "NES version"),),
        free=(
            (
                "u3nes",
                "Make Ultima VII maps of its Sosaria and Ambrosia, from the terrain of your Serpent Isle",
            ),
        ),
        blurb="Maps, dungeons, tiles, monsters and the font. The NES version's lands as Ultima VII maps.",
    ),
    _Card(
        "u4",
        "Ultima IV",
        "Quest of the Avatar",
        "IV",
        1985,
        "#BFC7D5",
        blurb="Maps, dungeons and their rooms, tiles, monsters, pictures of the story and fonts.",
    ),
    _Card(
        "u5",
        "Ultima V",
        "Warriors of Destiny",
        "V",
        1988,
        "#5A6E8C",
        parts=(("u5laz", "Lazarus"),),
        blurb="Maps with people at any hour, dungeons, tiles, pictures and fonts. "
        "Lazarus, the Dungeon Siege remake: maps, 3D scenes and fonts.",
    ),
    _Card(
        "u6",
        "Ultima VI",
        "The False Prophet",
        "VI",
        1990,
        "#2FA36B",
        blurb="Tiles, maps, libraries, conversations, books and saves.",
    ),
    _Card(
        "se",
        "Savage Empire",
        "Worlds of Ultima",
        "SE",
        1990,
        "#6FA83A",
        blurb="Maps of the valley and its caves, people, creatures, conversations, pictures and music.",
    ),
    _Card(
        "md",
        "Martian Dreams",
        "Worlds of Ultima",
        "MD",
        1991,
        "#D9622B",
        blurb="Maps, actors, saved state, dialogue and books.",
    ),
    _Card(
        "uw1",
        "Ultima Underworld",
        "The Stygian Abyss",
        "UW",
        1992,
        "#9B6BD6",
        blurb="Floor, ceiling and wall texture archives.",
    ),
    _Card(
        "u7",
        "Ultima VII",
        "The Black Gate · Serpent Isle",
        "VII",
        1992,
        "#C9A227",
        shared_root=_FLEX_AND_XMIDI,
        parts=(("u7bg", "The Black Gate"), ("u7si", "Serpent Isle")),
        blurb="Shapes, palettes, maps, IREG world data, saves, usecode and Exult runtime data.",
    ),
    _Card(
        "uw2",
        "Ultima Underworld II",
        "Labyrinth of Worlds",
        "UW²",
        1993,
        "#5B6CE0",
        blurb="Maps, 3D models, palettes, GR shapes and object metadata.",
    ),
    _Card(
        "u8",
        "Ultima VIII",
        "Pagan",
        "VIII",
        1994,
        "#C2372D",
        shared_groups=("dialogue",),
        shared_root=_FLEX_AND_XMIDI,
        blurb="Shapes, maps, music, Sonarc audio, saves and the dialogue web viewer.",
    ),
    _Card(
        "uo",
        "Ultima Online",
        "Classic Client",
        "UO",
        1997,
        "#C0508A",
        blurb="Art, gumps, hues, maps, multis, animations and client data tables.",
    ),
    _Card(
        "u9",
        "Ultima IX",
        "Ascension",
        "IX",
        1999,
        "#3D9BE9",
        blurb="FLX archives, textures, models, animation, terrain, text, sound and saves.",
    ),
)

# Card ids that changed; older settings (lastGame) and --game flags may use them.
_RENAMED = {"u3nes": "u3", "u7bg": "u7", "u7si": "u7"}


def build_games(facts: tuple[GameFacts, ...]) -> tuple[Game, ...]:
    """Join the cards with titan's facts (one card per titan family); a card titan
    doesn't list is unsupported."""
    by_card: dict[str, list[GameFacts]] = {}
    for f in facts:
        by_card.setdefault(f.family or f.game, []).append(f)

    games = []
    for card in _CARDS:
        versions = by_card.get(card.id)
        if not versions:
            games.append(
                Game(
                    card.id,
                    card.title,
                    card.subtitle,
                    card.glyph,
                    card.year,
                    card.accent,
                    None,
                    None,
                    blurb=_UNSUPPORTED,
                )
            )
            continue
        # The first game is the one a workspace opens without a flavor; a family's
        # flavors say which part each is (and its --game).
        shown = versions[0]
        single = len({v.id for v in versions}) == 1
        games.append(
            Game(
                card.id,
                card.title,
                card.subtitle,
                card.glyph,
                card.year,
                card.accent,
                shown.cli_group,
                shown.config_section,
                game_option=shown.game_option if single else None,
                platform=shown.platform,
                titan_id=shown.id,
                titan_ids=tuple(dict.fromkeys(v.id for v in versions)),
                parts=card.parts,
                groups=tuple(dict.fromkeys((v.id, v.cli_group) for v in versions)),
                free=tuple(
                    (v.id, dict(card.free).get(v.id, ""))
                    for v in versions
                    if v.config_section is None
                ),
                platforms=tuple(dict.fromkeys(v.platform for v in versions)),
                shared_groups=card.shared_groups,
                shared_root=card.shared_root,
                blurb=card.blurb,
            )
        )
    return tuple(games)


GAMES: tuple[Game, ...] = build_games(game_facts())

_BY_ID = {g.id: g for g in GAMES}


def canonical_id(game_id: str) -> str:
    """Map a renamed card id (e.g. a saved ``u3nes``) to its current id."""
    return _RENAMED.get(game_id, game_id)


def card_of(titan_id: str) -> Game | None:
    """The card a titan game (``GameMeta.id``, e.g. ``"u5laz"``) is on."""
    return next(
        (game for game in GAMES if titan_id in (game.titan_id, *game.titan_ids)), None
    )


def get(game_id: str) -> Game:
    return _BY_ID[canonical_id(game_id)]
