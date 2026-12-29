"""UU2 COMOBJ.DAT rendering metadata, and OBJECTS.DAT item, animation and creature records.

Both files have the same layout in the first Underworld.
"""

from __future__ import annotations

import struct
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterator

from titan.errors import InvalidDataError

COMMON_OBJECT_HEADER_SIZE = 2
COMMON_OBJECT_RECORD_SIZE = 11
MELEE_TABLE_OFFSET = 0x02
RANGED_TABLE_OFFSET = 0x82
ARMOUR_TABLE_OFFSET = 0xB2
CREATURE_TABLE_OFFSET = 0x132
CREATURE_RECORD_SIZE = 0x30
CREATURE_ITEM_FIRST = 0x40
RANGED_ITEM_FIRST = 0x10
ARMOUR_ITEM_FIRST = 0x20
CONTAINER_ITEM_FIRST = 0x80
LIGHT_ITEM_FIRST = 0x90
CREATURE_COUNT = 64
CONTAINER_TABLE_OFFSET = 0xD32
LIGHT_TABLE_OFFSET = 0xD62
FOOD_TABLE_OFFSET = 0xD82
FIRST_FOOD_ITEM = 0xB0
ANIMATION_TABLE_OFFSET = 0xDA2
ANIMATION_RECORD_SIZE = 4
ANIMATION_ITEM_FIRST = 0x1C0
ANIMATION_ITEM_LAST = 0x1CF

RENDER_TYPE_NAMES = {
    0: "sprite",
    1: "npc",
    2: "3d_model",
    3: "texture",
}


class UW2ObjectDataError(InvalidDataError):
    """Raised when UU2 object metadata is incomplete or invalid."""


@dataclass(frozen=True)
class UW2CommonObject:
    """One 11-byte COMOBJ.DAT item record with rendering fields decoded."""

    item_id: int
    height: int
    radius: int
    is_animated: bool
    mass_tenths: int
    can_place_item: bool
    is_usable: bool
    is_temporary: bool
    is_decal: bool
    can_put_in_inventory: bool
    can_link: bool
    is_container: bool
    monetary_value: int
    is_solid: bool
    activate_on_impact: bool
    quality_class: int
    can_pick_up: bool
    can_be_owned: bool
    render_type: int
    render_type_name: str
    culling_priority: int
    quality_type: int
    look_at_detail: bool

    def to_dict(self) -> dict[str, object]:
        """Return JSON-ready common object metadata."""
        return asdict(self)


@dataclass(frozen=True)
class UW2Animation:
    """One OBJECTS.DAT animation descriptor for item IDs 448..463."""

    item_id: int
    animation_type: int
    unknown: int
    start_frame: int
    frame_count: int

    @property
    def end_frame(self) -> int:
        """Return inclusive ANIMO.GR ending frame."""
        return self.start_frame + self.frame_count - 1

    def to_dict(self) -> dict[str, int]:
        """Return JSON-ready animation metadata."""
        result = asdict(self)
        result["end_frame"] = self.end_frame
        return result


@dataclass(frozen=True)
class UW2CreatureAttack:
    """One of the ways a creature attacks."""

    skill: int
    damage: int
    percent: int
    """How often it's the one the creature picks."""


@dataclass(frozen=True)
class UW2Creature:
    """What every creature of one kind has in common: a 48-byte OBJECTS.DAT record."""

    item_id: int
    armour: int
    """What is taken off the damage done to it; some kinds have other values for their
    limbs and head (:attr:`armour_parts`)."""
    armour_parts: tuple[int, ...]
    vitality: int
    """Its usual hit points."""
    strength: int
    dexterity: int
    intelligence: int
    race: int
    """The kind of creature it belongs to: string 370 + *race* of the game's block 1."""
    swims: bool
    flies: bool
    speed: int
    poison: int
    """The damage of its poison in the first minute; it does one less in each that follows."""
    attacks: tuple[UW2CreatureAttack, ...]
    carries: tuple[int, ...]
    """The items it always has."""
    may_carry: tuple[tuple[int, int], ...]
    """Items it may have, and in how many of 16 cases."""
    treasure_chance: int
    """In how many of 16 cases it has treasure, which gets better further on in the game."""
    experience: int


@dataclass(frozen=True)
class UW2MeleeWeapon:
    """What a weapon held in the hand does: items 0 to 15, the last of them the fist."""

    item_id: int
    slash: int
    bash: int
    stab: int
    """The damage of each way to strike."""
    skill: int
    """Which skill it takes: 3 sword, 4 axe, 5 mace, 6 unarmed."""
    durability: int
    """How much it stands before it wears; 255 never does."""


@dataclass(frozen=True)
class UW2RangedWeapon:
    """What is shot or thrown, and what it is shot with: items 16 to 31."""

    item_id: int
    damage: int
    """The damage of a missile; of a weapon that shoots one, a number of unknown use."""
    ammunition: int | None
    """The item a weapon shoots; ``None`` for the missiles themselves."""


@dataclass(frozen=True)
class UW2Armour:
    """What is worn: items 32 to 63."""

    item_id: int
    protection: int
    durability: int
    """How much it stands before it wears; 255 never does."""
    worn: int
    """Where: 0 shield, 1 body, 3 legs, 4 hands, 5 feet, 8 head, 9 finger."""


@dataclass(frozen=True)
class UW2Container:
    """What a container holds: items 128 to 143."""

    item_id: int
    capacity_tenths: int
    """The weight it takes, in tenths of a stone."""
    accepts: int
    """The only kind of thing it takes: 0 runes, 1 arrows, 2 scrolls, 3 food, 4 keys, 255
    anything."""


@dataclass(frozen=True)
class UW2Light:
    """What a light gives: items 144 to 159. One that isn't lit has a brightness of 0."""

    item_id: int
    duration: int
    brightness: int


class UW2ItemTables:
    """What is said in OBJECTS.DAT about the items that do more than lie there."""

    def __init__(
        self,
        melee: tuple[UW2MeleeWeapon, ...],
        ranged: tuple[UW2RangedWeapon, ...],
        armour: tuple[UW2Armour, ...],
        containers: tuple[UW2Container, ...],
        lights: tuple[UW2Light, ...],
        nutrition: tuple[int, ...],
    ) -> None:
        self.melee = {weapon.item_id: weapon for weapon in melee}
        self.ranged = {weapon.item_id: weapon for weapon in ranged}
        self.armour = {armour.item_id: armour for armour in armour}
        self.containers = {container.item_id: container for container in containers}
        self.lights = {light.item_id: light for light in lights}
        self.nutrition = dict(enumerate(nutrition, FIRST_FOOD_ITEM))
        """Food item -> how much it feeds; negative for what one drinks."""

    @classmethod
    def from_file(cls, path: str | Path) -> UW2ItemTables:
        """Read ``OBJECTS.DAT``."""
        return cls.from_data(Path(path).read_bytes())

    @classmethod
    def from_data(cls, data: bytes) -> UW2ItemTables:
        """Decode the tables around the creatures'."""
        required = FOOD_TABLE_OFFSET + 16
        if len(data) < required:
            raise UW2ObjectDataError(
                f"OBJECTS.DAT too small for the items: {len(data)} bytes, need {required}"
            )

        def rows(offset: int, size: int, count: int = 16) -> Iterator[bytes]:
            for at in range(offset, offset + size * count, size):
                yield data[at : at + size]

        return cls(
            tuple(
                UW2MeleeWeapon(item, *row[:3], skill=row[6], durability=row[7])
                for item, row in enumerate(rows(MELEE_TABLE_OFFSET, 8))
            ),
            tuple(
                UW2RangedWeapon(
                    item,
                    row[0],
                    RANGED_ITEM_FIRST + row[2] if row[2] < 16 else None,
                )
                for item, row in enumerate(
                    rows(RANGED_TABLE_OFFSET, 3), RANGED_ITEM_FIRST
                )
            ),
            tuple(
                UW2Armour(item, protection=row[0], durability=row[1], worn=row[3])
                for item, row in enumerate(
                    rows(ARMOUR_TABLE_OFFSET, 4, 32), ARMOUR_ITEM_FIRST
                )
            ),
            tuple(
                UW2Container(item, capacity_tenths=row[0], accepts=row[1])
                for item, row in enumerate(
                    rows(CONTAINER_TABLE_OFFSET, 3), CONTAINER_ITEM_FIRST
                )
            ),
            tuple(
                UW2Light(item, duration=row[0], brightness=row[1])
                for item, row in enumerate(
                    rows(LIGHT_TABLE_OFFSET, 2), LIGHT_ITEM_FIRST
                )
            ),
            struct.unpack_from("<16b", data, FOOD_TABLE_OFFSET),
        )


class UW2CreatureTable:
    """The 64 kinds of creatures in OBJECTS.DAT, items 64 to 127. Some records are unused:
    their :attr:`UW2Creature.vitality` is 0."""

    def __init__(self, records: tuple[UW2Creature, ...]) -> None:
        self.records = records

    @classmethod
    def from_file(cls, path: str | Path) -> UW2CreatureTable:
        """Read ``OBJECTS.DAT``."""
        return cls.from_data(Path(path).read_bytes())

    @classmethod
    def from_data(cls, data: bytes) -> UW2CreatureTable:
        """Decode the creature records at offset 0x132."""
        required = CREATURE_TABLE_OFFSET + CREATURE_COUNT * CREATURE_RECORD_SIZE
        if len(data) < required:
            raise UW2ObjectDataError(
                f"OBJECTS.DAT too small for the creatures: {len(data)} bytes, need {required}"
            )
        return cls(
            tuple(
                _decode_creature(
                    CREATURE_ITEM_FIRST + number,
                    data[CREATURE_TABLE_OFFSET + number * CREATURE_RECORD_SIZE :][
                        :CREATURE_RECORD_SIZE
                    ],
                )
                for number in range(CREATURE_COUNT)
            )
        )


class UW2CommonObjectTable:
    """All fixed-size item records from UU2 COMOBJ.DAT."""

    def __init__(self, records: tuple[UW2CommonObject, ...]) -> None:
        self.records = records

    @classmethod
    def from_file(cls, path: str | Path) -> UW2CommonObjectTable:
        """Read ``COMOBJ.DAT``."""
        return cls.from_data(Path(path).read_bytes())

    @classmethod
    def from_data(cls, data: bytes) -> UW2CommonObjectTable:
        """Decode all complete COMOBJ.DAT records after 2-byte header."""
        if len(data) < COMMON_OBJECT_HEADER_SIZE + COMMON_OBJECT_RECORD_SIZE:
            raise UW2ObjectDataError(f"COMOBJ.DAT too small: {len(data)} bytes")
        payload_size = len(data) - COMMON_OBJECT_HEADER_SIZE
        if payload_size % COMMON_OBJECT_RECORD_SIZE:
            raise UW2ObjectDataError(
                f"COMOBJ.DAT size misaligned: {len(data)} bytes, "
                f"{payload_size % COMMON_OBJECT_RECORD_SIZE} trailing bytes"
            )
        records = tuple(
            _decode_common_object(
                item_id, data[offset : offset + COMMON_OBJECT_RECORD_SIZE]
            )
            for item_id, offset in enumerate(
                range(COMMON_OBJECT_HEADER_SIZE, len(data), COMMON_OBJECT_RECORD_SIZE)
            )
        )
        return cls(records)

    def get(self, item_id: int) -> UW2CommonObject:
        """Return metadata by UU2 item ID."""
        if item_id < 0 or item_id >= len(self.records):
            raise UW2ObjectDataError(
                f"UW2 item ID {item_id} outside COMOBJ.DAT range 0..{len(self.records) - 1}"
            )
        return self.records[item_id]


class UW2AnimationTable:
    """Sixteen animation descriptors stored near end of UU2 OBJECTS.DAT."""

    def __init__(self, records: tuple[UW2Animation, ...]) -> None:
        self.records = records

    @classmethod
    def from_file(cls, path: str | Path) -> UW2AnimationTable:
        """Read animation descriptors from ``OBJECTS.DAT``."""
        return cls.from_data(Path(path).read_bytes())

    @classmethod
    def from_data(cls, data: bytes) -> UW2AnimationTable:
        """Decode item 448..463 animation records at offset 0xDA2."""
        required = ANIMATION_TABLE_OFFSET + 16 * ANIMATION_RECORD_SIZE
        if len(data) < required:
            raise UW2ObjectDataError(
                f"OBJECTS.DAT too small for animation table: {len(data)} bytes, need {required}"
            )
        records = []
        for subclass_index in range(16):
            offset = ANIMATION_TABLE_OFFSET + subclass_index * ANIMATION_RECORD_SIZE
            animation_type, unknown, start_frame, frame_count = data[
                offset : offset + 4
            ]
            records.append(
                UW2Animation(
                    item_id=ANIMATION_ITEM_FIRST + subclass_index,
                    animation_type=animation_type,
                    unknown=unknown,
                    start_frame=start_frame,
                    frame_count=frame_count,
                )
            )
        return cls(tuple(records))

    def get(self, item_id: int) -> UW2Animation:
        """Return animation descriptor for item ID 448..463."""
        if item_id < ANIMATION_ITEM_FIRST or item_id > ANIMATION_ITEM_LAST:
            raise UW2ObjectDataError(
                f"UW2 animation item ID must be 448..463: {item_id}"
            )
        return self.records[item_id - ANIMATION_ITEM_FIRST]


def _decode_creature(item_id: int, record: bytes) -> UW2Creature:
    attacks = (
        UW2CreatureAttack(*struct.unpack_from("<bBB", record, 0x13 + 3 * number))
        for number in range(3)
    )
    others = [
        (word >> 4, word & 0x0F) for word in struct.unpack_from("<2H", record, 0x22)
    ]
    others.append((FIRST_FOOD_ITEM + (record[0x27] >> 4), record[0x27] & 0x0F))
    unset = 0xFF
    return UW2Creature(
        item_id=item_id,
        armour=record[0],
        armour_parts=tuple(v for v in record[1:4] if v not in (unset, record[0])),
        vitality=record[4],
        strength=record[5],
        dexterity=record[6],
        intelligence=record[7],
        race=record[9],
        swims=bool(record[0x0A] & 0x40),
        flies=bool(record[0x0A] & 0x80),
        speed=record[0x0C],
        poison=record[0x0F],
        attacks=tuple(attack for attack in attacks if attack.percent),
        carries=tuple(value >> 1 for value in record[0x20:0x22] if value & 1),
        may_carry=tuple((item, chance) for item, chance in others if chance),
        treasure_chance=record[0x26] >> 4,
        experience=struct.unpack_from("<h", record, 0x28)[0],
    )


def _decode_common_object(item_id: int, record: bytes) -> UW2CommonObject:
    mass_word = int.from_bytes(record[1:3], "little")
    flags = record[3]
    property_flags = record[6]
    ownership_flags = record[7]
    render_flags = record[9]
    detail_flags = record[10]
    render_type = render_flags & 0x03
    return UW2CommonObject(
        item_id=item_id,
        height=record[0] * 2,
        radius=mass_word & 0x07,
        is_animated=bool(mass_word & 0x08),
        mass_tenths=mass_word >> 4,
        can_place_item=bool(flags & 0x02),
        is_usable=bool(flags & 0x04),
        is_temporary=bool(flags & 0x08),
        is_decal=bool(flags & 0x10),
        can_put_in_inventory=bool(flags & 0x20),
        can_link=bool(flags & 0x40),
        is_container=bool(flags & 0x80),
        monetary_value=int.from_bytes(record[4:6], "little"),
        is_solid=bool(property_flags & 0x01),
        activate_on_impact=bool(property_flags & 0x02),
        quality_class=(property_flags >> 2) & 0x03,
        can_pick_up=bool(ownership_flags & 0x20),
        can_be_owned=bool(ownership_flags & 0x80),
        render_type=render_type,
        render_type_name=RENDER_TYPE_NAMES[render_type],
        culling_priority=render_flags >> 2,
        quality_type=detail_flags & 0x0F,
        look_at_detail=bool(detail_flags & 0x10),
    )
