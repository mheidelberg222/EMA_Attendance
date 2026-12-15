"""Local attendance data and CSV reports; no Android dependencies."""
import csv, hashlib, hmac, io, os, re, sqlite3
from contextlib import contextmanager
from datetime import date, datetime

ROUNDS = 240_000

def password_hash(secret):
    salt = os.urandom(16)
    return salt.hex() + ':' + hashlib.pbkdf2_hmac('sha256', secret.encode(), salt, ROUNDS).hex()

def verify(secret, saved):
    salt, digest = saved.split(':')
    actual = hashlib.pbkdf2_hmac('sha256', secret.encode(), bytes.fromhex(salt), ROUNDS)
    return hmac.compare_digest(actual.hex(), digest)

class Store:
    def __init__(self, path):
        self.path = path
        with self.connect() as db:
            db.executescript('''
            CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS employees(id TEXT PRIMARY KEY, name TEXT NOT NULL,
                pin TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0,1)));
            CREATE TABLE IF NOT EXISTS attendance(id INTEGER PRIMARY KEY, employee_id TEXT NOT NULL REFERENCES employees(id),
                employee_name TEXT NOT NULL, local_date TEXT NOT NULL, captured_at TEXT NOT NULL,
                photo BLOB, UNIQUE(employee_id, local_date));
            ''')
    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA foreign_keys=ON')
        try:
            with db:
                yield db
        finally:
            db.close()
    def has_admin(self):
        with self.connect() as db:
            return db.execute("SELECT 1 FROM settings WHERE key='admin'").fetchone() is not None
    def create_admin(self, secret):
        if len(secret) < 12: raise ValueError('Use at least 12 characters for the administrator password.')
        with self.connect() as db:
            db.execute("INSERT INTO settings VALUES('admin',?)", (password_hash(secret),))
    def admin_ok(self, secret):
        with self.connect() as db:
            row = db.execute("SELECT value FROM settings WHERE key='admin'").fetchone()
        return bool(row and verify(secret, row['value']))
    def employees(self):
        with self.connect() as db:
            return db.execute('SELECT id,name,active FROM employees ORDER BY name,id').fetchall()
    def save_employee(self, eid, name, pin, active=True):
        eid, name = eid.strip().upper(), name.strip()
        if not re.fullmatch(r'[A-Z0-9_-]{1,30}', eid) or not name or len(name)>100:
            raise ValueError('Enter a valid ID (letters, digits, _ or -) and name.')
        if pin and not re.fullmatch(r'[0-9]{6,12}', pin): raise ValueError('Use a 6–12 digit PIN.')
        with self.connect() as db:
            old = db.execute('SELECT pin FROM employees WHERE id=?',(eid,)).fetchone()
            if not old and not pin: raise ValueError('New employees require a PIN.')
            hashed = password_hash(pin) if pin else old['pin']
            db.execute('''INSERT INTO employees(id,name,pin,active) VALUES(?,?,?,?)
                ON CONFLICT(id) DO UPDATE SET name=excluded.name,pin=excluded.pin,active=excluded.active''',
                (eid,name,hashed,int(active)))
    @staticmethod
    def _roster_escape(value):
        # Reversible spreadsheet formula protection, including literal apostrophes.
        return "'" + value if value.startswith("'") or value.lstrip().startswith(('=', '+', '-', '@')) or value.startswith(('\t', '\r', '\n')) else value

    @staticmethod
    def _roster_unescape(value):
        if value.startswith("'") and Store._roster_escape(value[1:]) == value:
            return value[1:]
        return value

    def export_employees(self):
        buf=io.StringIO(newline=''); writer=csv.writer(buf)
        writer.writerow(['employee_id','name','active'])
        for row in self.employees():
            writer.writerow([self._roster_escape(row['id']),self._roster_escape(row['name']),row['active']])
        return buf.getvalue()

    def parse_employee_csv(self, text):
        """Validate the complete CSV without changing the database or storing PINs."""
        if len(text.encode('utf-8')) > 1_048_576:
            raise ValueError('CSV exceeds the 1 MiB limit.')
        reader=csv.DictReader(io.StringIO(text.removeprefix('\ufeff'), newline=''), strict=True)
        headers=reader.fieldnames or []
        if len(headers)!=len(set(headers)) or set(headers) not in ({'employee_id','name','active'}, {'employee_id','name','active','pin'}):
            raise ValueError('CSV header must contain employee_id,name,active and optionally pin.')
        records=[]; seen=set()
        for row in reader:
            line=reader.line_num
            if len(records)>=1000: raise ValueError('Maximum 1000 employees per import.')
            if None in row or any(v is None for v in row.values()):
                raise ValueError(f'CSV line {line}: incorrect number of fields.')
            eid=self._roster_unescape(row['employee_id']).strip().upper()
            name=self._roster_unescape(row['name']).strip()
            active=row['active'].strip(); pin=row.get('pin','').strip()
            if not re.fullmatch(r'[A-Z0-9_-]{1,30}',eid) or not name or len(name)>100 or any(ord(c)<32 or ord(c)==127 for c in name):
                raise ValueError(f'CSV line {line}: invalid employee ID or name.')
            if eid in seen: raise ValueError(f'CSV line {line}: duplicate employee ID.')
            if active not in ('0','1'): raise ValueError(f'CSV line {line}: active must be 0 or 1.')
            if pin and not re.fullmatch(r'[0-9]{6,12}',pin): raise ValueError(f'CSV line {line}: PIN must be 6–12 digits.')
            seen.add(eid); records.append((eid,name,pin,int(active)))
        if not records: raise ValueError('CSV has no employee records.')
        return records

    def _roster_plan(self, db, records):
        existing={r['id']:r for r in db.execute('SELECT id,name,pin,active FROM employees')}
        stats={'added':0,'updated':0,'unchanged':0,'pin_resets':0,'deactivated':0}
        for eid,name,pin,active in records:
            old=existing.get(eid)
            if old is None:
                if not pin: raise ValueError(f'New employee {eid} requires a PIN.')
                stats['added']+=1
            elif pin or old['name']!=name or old['active']!=active:
                stats['updated']+=1
                stats['pin_resets']+=bool(pin)
                stats['deactivated']+=bool(old['active'] and not active)
            else: stats['unchanged']+=1
        return existing,stats

    def preview_employees(self, records):
        with self.connect() as db:
            return self._roster_plan(db,records)[1]

    def import_employees(self, records):
        """Upsert atomically. Missing roster entries are never removed or changed."""
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            existing,stats=self._roster_plan(db,records)
            for eid,name,pin,active in records:
                old=existing.get(eid)
                if old and not pin and old['name']==name and old['active']==active: continue
                hashed=password_hash(pin) if pin else old['pin']
                db.execute('INSERT INTO employees(id,name,pin,active) VALUES(?,?,?,?) '
                           'ON CONFLICT(id) DO UPDATE SET name=excluded.name,pin=excluded.pin,active=excluded.active',
                           (eid,name,hashed,active))
        return stats

    def delete_employee(self, eid):
        """Delete only a roster entry with no historical attendance."""
        eid = eid.strip().upper()
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            if db.execute('SELECT 1 FROM attendance WHERE employee_id=? LIMIT 1', (eid,)).fetchone():
                raise ValueError('Employee has attendance history. Deactivate instead.')
            if db.execute('DELETE FROM employees WHERE id=?', (eid,)).rowcount != 1:
                raise ValueError('Employee record no longer exists.')

    def camera_fallback_rotation(self):
        """Fire HD 8 pilot: 180-degree correction for unrotated JPEG metadata."""
        with self.connect() as db:
            row = db.execute("SELECT value FROM settings WHERE key='camera_fallback_rotation'").fetchone()
        return 0 if row and row['value'] == '0' else 180

    def set_camera_fallback_rotation(self, degrees):
        if degrees not in (0, 180):
            raise ValueError('Camera correction must be 0 or 180 degrees.')
        with self.connect() as db:
            db.execute("INSERT INTO settings(key,value) VALUES('camera_fallback_rotation',?) "
                       "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (str(degrees),))

    def authenticate(self,eid,pin):
        with self.connect() as db:
            row=db.execute('SELECT * FROM employees WHERE id=? AND active=1',(eid.strip().upper(),)).fetchone()
        return dict(row) if row and verify(pin,row['pin']) else None
    def has_attendance(self,eid,day):
        with self.connect() as db:
            return db.execute('SELECT 1 FROM attendance WHERE employee_id=? AND local_date=?',(eid,day)).fetchone() is not None
    def record(self,eid,photo,when=None):
        if not (photo and len(photo) <= 10_000_000 and photo.startswith(b'\xff\xd8') and photo.endswith(b'\xff\xd9')):
            raise ValueError('A valid JPEG photograph is required.')
        when = when or datetime.now().astimezone()
        if when.utcoffset() is None: raise ValueError('Timestamp must include timezone.')
        with self.connect() as db:
            row=db.execute('SELECT name FROM employees WHERE id=? AND active=1',(eid,)).fetchone()
            if not row: raise ValueError('Employee is inactive or unavailable.')
            db.execute('INSERT INTO attendance(employee_id,employee_name,local_date,captured_at,photo) VALUES(?,?,?,?,?)',
                       (eid,row['name'],when.date().isoformat(),when.isoformat(timespec='seconds'),photo))
    def report(self,period):
        if re.fullmatch(r'\d{4}-\d{2}',period): date.fromisoformat(period+'-01')
        elif re.fullmatch(r'\d{4}-\d{2}-\d{2}',period): date.fromisoformat(period)
        else: raise ValueError('Use YYYY-MM-DD for daily or YYYY-MM for monthly.')
        with self.connect() as db:
            return db.execute('''SELECT employee_id,employee_name,local_date,captured_at,
                CASE WHEN photo IS NULL THEN 0 ELSE 1 END AS photo_available FROM attendance
                WHERE substr(local_date,1,?)=? ORDER BY local_date,captured_at,employee_id''',(len(period),period)).fetchall()
    def photo(self,eid,day):
        with self.connect() as db:
            row=db.execute('SELECT photo FROM attendance WHERE employee_id=? AND local_date=?',(eid,day)).fetchone()
            return row['photo'] if row else None
    def csv_report(self,period):
        def safe(v):
            s=str(v)
            return "'"+s if s.lstrip().startswith(('=','+','-','@')) or s.startswith(('\t','\r','\n')) else s
        buf=io.StringIO(newline=''); w=csv.writer(buf)
        w.writerow(['Employee ID','Employee Name','Date','Sign-in timestamp (local with UTC offset)','Photo recorded'])
        for row in self.report(period):
            w.writerow([safe(row[k]) for k in ('employee_id','employee_name','local_date','captured_at')]+['Yes' if row['photo_available'] else 'No'])
        return buf.getvalue()
