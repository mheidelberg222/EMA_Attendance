"""Keyboard-free employee entry state; no UI or Android dependencies."""

DIGITS = tuple('123456789') + ('CLR', '0', 'DEL')
LETTERS = tuple('ABCDEFGHIJKLMNOPQRSTUVWXYZ-_')


class KioskEntry:
    """Keep raw credentials in memory only; the PIN display is always masked."""
    def __init__(self):
        self.clear()

    def clear(self):
        self.employee_id = ''
        self.pin = ''
        self.target = 'id'
        self.letters = False

    def select(self, target):
        if target not in ('id', 'pin'):
            raise ValueError('Unknown entry field')
        self.target = target
        if target == 'pin':
            self.letters = False

    def toggle_letters(self):
        if self.target == 'id':
            self.letters = not self.letters

    @property
    def keys(self):
        return LETTERS if self.letters else DIGITS

    @property
    def masked_pin(self):
        return '\u2022' * len(self.pin)

    @property
    def ready(self):
        return bool(self.employee_id) and 6 <= len(self.pin) <= 12

    def press(self, key):
        attr = 'employee_id' if self.target == 'id' else 'pin'
        value = getattr(self, attr)
        if key == 'CLR':
            value = ''
        elif key == 'DEL':
            value = value[:-1]
        elif isinstance(key, str) and len(key) == 1:
            allowed = '0123456789' if self.target == 'pin' else 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_'
            limit = 12 if self.target == 'pin' else 30
            if key in allowed and len(value) < limit:
                value += key
        setattr(self, attr, value)

    def clear_pin(self):
        self.pin = ''
