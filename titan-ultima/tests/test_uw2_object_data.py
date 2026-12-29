"""Tests for UU2 COMOBJ.DAT and OBJECTS.DAT rendering metadata."""

from __future__ import annotations

import unittest

from titan.uw2.object_data import (
    ANIMATION_TABLE_OFFSET,
    CREATURE_COUNT,
    CREATURE_RECORD_SIZE,
    CREATURE_TABLE_OFFSET,
    UW2AnimationTable,
    UW2CommonObjectTable,
    UW2CreatureTable,
    UW2ItemTables,
    UW2ObjectDataError,
)


def _common_object_data(record_count: int = 512) -> bytearray:
    return bytearray(2 + record_count * 11)


class UW2CommonObjectTableTests(unittest.TestCase):
    def test_decodes_fountain_render_metadata(self) -> None:
        data = _common_object_data()
        offset = 2 + 302 * 11
        data[offset : offset + 11] = bytes.fromhex("1402002000000D80003C1F")

        fountain = UW2CommonObjectTable.from_data(bytes(data)).get(302)

        self.assertEqual(fountain.height, 40)
        self.assertEqual(fountain.radius, 2)
        self.assertEqual(fountain.render_type_name, "sprite")
        self.assertEqual(fountain.culling_priority, 15)
        self.assertTrue(fountain.can_put_in_inventory)

    def test_rejects_misaligned_table(self) -> None:
        with self.assertRaisesRegex(UW2ObjectDataError, "misaligned"):
            UW2CommonObjectTable.from_data(bytes(14))


class UW2CreatureTableTests(unittest.TestCase):
    def test_decodes_what_a_kind_of_creature_is_like(self) -> None:
        end = CREATURE_TABLE_OFFSET + CREATURE_COUNT * CREATURE_RECORD_SIZE
        data = bytearray(end)
        at = CREATURE_TABLE_OFFSET + 3 * CREATURE_RECORD_SIZE
        data[at : at + 16] = bytes(
            (5, 5, 2, 255, 40, 9, 8, 7, 0, 11, 0x40, 0, 6, 0, 0, 12)
        )
        data[at + 0x13 : at + 0x1C] = bytes((5, 4, 70, 0xFE, 9, 30, 1, 1, 0))
        data[at + 0x20 : at + 0x22] = bytes(
            (7 << 1 | 1, 9 << 1)
        )  # only the first is set

        table = UW2CreatureTable.from_data(bytes(data))

        creature = table.records[3]
        self.assertEqual((creature.item_id, creature.vitality), (0x43, 40))
        self.assertEqual((creature.armour, creature.armour_parts), (5, (2,)))
        self.assertEqual((creature.race, creature.poison), (11, 12))
        self.assertTrue(creature.swims and not creature.flies)
        attacks = [(a.skill, a.damage, a.percent) for a in creature.attacks]
        self.assertEqual(attacks, [(5, 4, 70), (-2, 9, 30)])
        self.assertEqual((creature.carries, creature.may_carry), ((7,), ()))
        self.assertEqual(table.records[0].vitality, 0)
        with self.assertRaises(UW2ObjectDataError):
            UW2CreatureTable.from_data(bytes(data[: end - 1]))


class UW2ItemTableTests(unittest.TestCase):
    def test_decodes_what_items_are_good_for(self) -> None:
        data = bytearray(0xD92)
        data[0x02 + 4 * 8 : 0x02 + 5 * 8] = bytes((9, 4, 6, 1, 2, 3, 3, 30))
        data[0x82:0x88] = bytes((7, 0, 128, 0, 0, 2))
        data[0xB2 + 3 * 4 : 0xB2 + 4 * 4] = bytes((3, 255, 0, 1))
        data[0xD32 + 2 * 3 : 0xD32 + 3 * 3] = bytes((80, 255, 0))
        data[0xD62 + 4 * 2 : 0xD62 + 5 * 2] = bytes((20, 9))
        data[0xD82:0xD84] = bytes((12, 0xFE))

        tables = UW2ItemTables.from_data(bytes(data))

        sword = tables.melee[4]
        self.assertEqual((sword.slash, sword.bash, sword.stab), (9, 4, 6))
        self.assertEqual((sword.skill, sword.durability), (3, 30))
        missile, bow = tables.ranged[16], tables.ranged[17]
        self.assertEqual((missile.damage, missile.ammunition), (7, None))
        self.assertEqual(bow.ammunition, 18)
        shirt = tables.armour[35]
        self.assertEqual((shirt.protection, shirt.durability, shirt.worn), (3, 255, 1))
        sack = tables.containers[130]
        self.assertEqual((sack.capacity_tenths, sack.accepts), (80, 255))
        torch = tables.lights[148]
        self.assertEqual((torch.duration, torch.brightness), (20, 9))
        self.assertEqual((tables.nutrition[176], tables.nutrition[177]), (12, -2))
        counts = [tables.melee, tables.ranged, tables.armour, tables.containers]
        self.assertEqual([len(table) for table in counts], [16, 16, 32, 16])
        with self.assertRaises(UW2ObjectDataError):
            UW2ItemTables.from_data(bytes(data[:-1]))


class UW2AnimationTableTests(unittest.TestCase):
    def test_decodes_fountain_animation_frames(self) -> None:
        data = bytearray(ANIMATION_TABLE_OFFSET + 16 * 4)
        offset = ANIMATION_TABLE_OFFSET + (457 & 0x0F) * 4
        data[offset : offset + 4] = bytes((33, 0, 5, 4))

        fountain_water = UW2AnimationTable.from_data(bytes(data)).get(457)

        self.assertEqual(fountain_water.start_frame, 5)
        self.assertEqual(fountain_water.frame_count, 4)
        self.assertEqual(fountain_water.end_frame, 8)


if __name__ == "__main__":
    unittest.main()
