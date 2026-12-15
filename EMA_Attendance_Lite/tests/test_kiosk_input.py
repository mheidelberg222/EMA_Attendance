import unittest
from kiosk_input import KioskEntry, DIGITS, LETTERS


class KioskInputTests(unittest.TestCase):
    def setUp(self):
        self.entry = KioskEntry()

    def enter(self, text):
        for char in text:
            self.entry.press(char)

    def test_numeric_id_and_pin_preserve_leading_zeroes(self):
        self.enter('0012')
        self.entry.select('pin')
        self.enter('000123')
        self.assertEqual(self.entry.employee_id, '0012')
        self.assertEqual(self.entry.pin, '000123')
        self.assertEqual(self.entry.masked_pin, '\u2022' * 6)
        self.assertTrue(self.entry.ready)

    def test_alphanumeric_id_and_symbols(self):
        self.entry.toggle_letters()
        self.assertEqual(self.entry.keys, LETTERS)
        self.enter('EMA_-')
        self.entry.toggle_letters()
        self.assertEqual(self.entry.keys, DIGITS)
        self.enter('001')
        self.assertEqual(self.entry.employee_id, 'EMA_-001')

    def test_pin_always_numeric_and_mode_resets(self):
        self.entry.toggle_letters()
        self.entry.select('pin')
        self.entry.toggle_letters()
        self.assertEqual(self.entry.keys, DIGITS)
        self.enter('A_-1234')
        self.assertEqual(self.entry.pin, '1234')
        self.assertFalse(self.entry.ready)

    def test_field_limits(self):
        self.enter('9' * 40)
        self.assertEqual(len(self.entry.employee_id), 30)
        self.entry.select('pin')
        self.enter('0' * 20)
        self.assertEqual(len(self.entry.pin), 12)
        self.assertTrue(self.entry.ready)

    def test_backspace_and_field_clear(self):
        self.enter('123')
        self.entry.press('DEL')
        self.assertEqual(self.entry.employee_id, '12')
        self.entry.select('pin')
        self.enter('123456')
        self.entry.press('DEL')
        self.assertEqual(self.entry.pin, '12345')
        self.entry.press('CLR')
        self.assertEqual(self.entry.pin, '')
        self.assertEqual(self.entry.employee_id, '12')
        self.entry.press('DEL')
        self.assertEqual(self.entry.pin, '')

    def test_full_reset_and_pin_reset(self):
        self.enter('1'); self.entry.select('pin'); self.enter('123456')
        self.entry.clear_pin()
        self.assertEqual(self.entry.employee_id, '1')
        self.assertEqual(self.entry.pin, '')
        self.assertFalse(self.entry.ready)
        self.entry.clear()
        self.assertEqual((self.entry.employee_id,self.entry.pin,self.entry.target,self.entry.letters), ('','','id',False))

    def test_empty_or_invalid_entries_not_ready(self):
        self.entry.select('pin'); self.enter('123456')
        self.assertFalse(self.entry.ready)
        self.entry.select('id'); self.entry.press('!'); self.entry.press('XX')
        self.assertEqual(self.entry.employee_id, '')
        self.assertFalse(self.entry.ready)
        self.enter('1'); self.assertTrue(self.entry.ready)


if __name__=='__main__':
    unittest.main()
