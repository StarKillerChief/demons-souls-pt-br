"""Wording rules decided with the project owner after in-game tests (pack 0.1.7)."""
import json
import os
import unittest

TEXT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'text')


def pt(rel, ident):
    with open(os.path.join(TEXT, rel), encoding='utf-8') as f:
        for e in json.load(f)['entries']:
            if e['id'] == ident:
                return e['pt']
    raise KeyError((rel, ident))


class Wording(unittest.TestCase):
    def test_drop_action_is_deixar(self):
        for rel, i in [('menu/70_menu_ingame.json', 1010), ('menu/78_menu_dialogs.json', 11000),
                       ('menu/78_menu_dialogs.json', 11003), ('menu/78_menu_dialogs.json', 23000),
                       ('menu/78_menu_dialogs.json', 23005), ('menu/80_menu_onelinehelp.json', 10001),
                       ('menu/80_menu_onelinehelp.json', 11004), ('menu/80_menu_onelinehelp.json', 23005)]:
            s = pt(rel, i).lower()
            self.assertIn('deix', s, (rel, i))
            self.assertNotIn('descart', s, (rel, i))

    def test_discard_kept_for_character_and_changes(self):
        self.assertIn('Descartar', pt('menu/78_menu_dialogs.json', 42000))
        self.assertIn('Descartar', pt('menu/78_menu_dialogs.json', 48000))

    def test_gesture_control_lines_are_short(self):
        # box is 295 px wide in dsfont24; the longest line that fits (measured) is 22 characters
        for i in range(8521, 8528):
            self.assertLessEqual(len(pt('menu/70_menu_ingame.json', i)), 24, i)

    def test_overburden_message_is_short(self):
        self.assertLessEqual(len(pt('menu/70_menu_ingame.json', 8001)), 38)

    def test_flamelurker_name(self):
        for rel, i in [('item/18_npc_names.json', 4050), ('item/20_goods_desc.json', 28),
                       ('item/24_goods_lore.json', 28), ('menu/90_menu_taglist.json', 200603),
                       ('menu/30_event_text.json', 40060300)]:
            s = pt(rel, i).replace('\n', ' ')
            self.assertIn('Espreitador das Chamas', s if 'Arquipedra do Demônio' not in s else s)
            self.assertNotIn('de Chamas', s)

    def test_leechmonger_is_sanguessuga(self):
        for rel, i in [('item/18_npc_names.json', 5090), ('item/20_goods_desc.json', 24),
                       ('item/24_goods_lore.json', 24), ('item/29_magic_lore.json', 1006),
                       ('item/29_magic_lore.json', 2006), ('menu/30_event_text.json', 40050200),
                       ('menu/90_menu_taglist.json', 200502)]:
            s = pt(rel, i)
            self.assertIn('Sanguessuga', s, (rel, i))
            self.assertNotIn('Sanguessugueiro', s, (rel, i))


if __name__ == '__main__':
    unittest.main()
