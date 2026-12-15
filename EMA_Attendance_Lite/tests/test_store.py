import unittest, tempfile, sqlite3
from pathlib import Path
from datetime import datetime, timezone
from store import Store

class StoreTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.db=Store(str(Path(self.temp.name)/'test.db'))
        self.db.save_employee('A01','Example Employee','123456')
        self.when=datetime(2026,12,11,8,1,tzinfo=timezone.utc)
        self.jpeg=b'\xff\xd8test\xff\xd9'  # marker-only fixture, not a viewable photo
    def test_auth(self):
        self.assertTrue(self.db.authenticate('a01','123456')); self.assertIsNone(self.db.authenticate('A01','bad'))
        self.db.save_employee('A01','Example Employee','',False); self.assertIsNone(self.db.authenticate('A01','123456'))
    def test_admin(self):
        self.assertFalse(self.db.has_admin()); self.db.create_admin('a-long-password'); self.assertTrue(self.db.admin_ok('a-long-password')); self.assertFalse(self.db.admin_ok('wrong'))
    def test_duplicate_and_month(self):
        self.db.record('A01',self.jpeg,self.when)
        with self.assertRaises(sqlite3.IntegrityError): self.db.record('A01',self.jpeg,self.when)
        self.db.record('A01',self.jpeg,self.when.replace(day=12))
        self.assertEqual(len(self.db.report('2026-12')),2); self.assertEqual(len(self.db.report('2026-12-11')),1)
        self.assertEqual(self.db.photo('A01','2026-12-11'),self.jpeg); self.assertIn('Example Employee',self.db.csv_report('2026-12'))
    def test_invalid(self):
        with self.assertRaises(ValueError): self.db.record('A01',b'bad',self.when)
        with self.assertRaises(ValueError): self.db.report('2026-13')
        self.assertEqual(len(self.db.report('2026-12')),0)
    def test_csv_formula(self):
        self.db.save_employee('A02','=1+1','123456'); self.db.record('A02',self.jpeg,self.when)
        self.assertIn("'=1+1",self.db.csv_report('2026-12'))

    def test_delete_unused_employee(self):
        self.db.delete_employee('a01')
        self.assertEqual(len(self.db.employees()),0)
        self.assertIsNone(self.db.authenticate('A01','123456'))
        with self.assertRaisesRegex(ValueError,'no longer exists'):
            self.db.delete_employee('A01')

    def test_delete_protects_history(self):
        self.db.record('A01',self.jpeg,self.when)
        with self.assertRaisesRegex(ValueError,'attendance history'):
            self.db.delete_employee('A01')
        self.db.save_employee('A01','Example Employee','',False)
        with self.assertRaises(ValueError): self.db.delete_employee('A01')
        self.assertEqual(len(self.db.employees()),1)
        self.assertEqual(len(self.db.report('2026-12')),1)
        self.assertEqual(self.db.photo('A01','2026-12-11'),self.jpeg)

    def test_camera_setting(self):
        self.assertEqual(self.db.camera_fallback_rotation(),180)
        self.db.set_camera_fallback_rotation(0)
        self.assertEqual(Store(self.db.path).camera_fallback_rotation(),0)
        self.db.set_camera_fallback_rotation(180)
        self.assertEqual(self.db.camera_fallback_rotation(),180)
        with self.assertRaises(ValueError): self.db.set_camera_fallback_rotation(90)

    def test_roster_export_no_credentials(self):
        self.db.save_employee('A02','Doe, Jane','654321',False)
        export=self.db.export_employees()
        self.assertEqual(export.splitlines()[0],'employee_id,name,active')
        self.assertIn('A02,"Doe, Jane",0',export)
        self.assertNotIn('123456',export); self.assertNotIn('654321',export)
        with self.db.connect() as db:
            for row in db.execute('SELECT pin FROM employees'):
                self.assertNotIn(row['pin'],export)
        records=self.db.parse_employee_csv('\ufeff'+export)
        self.assertEqual(self.db.import_employees(records)['unchanged'],2)

    def test_roster_import_update_new_and_history(self):
        self.db.record('A01',self.jpeg,self.when)
        self.db.save_employee('A03','Omitted','111111')
        rows=self.db.parse_employee_csv('employee_id,name,active,pin\na01,Renamed,0,\nA02,New hire,1,001234\n')
        expected={'added':1,'updated':1,'unchanged':0,'pin_resets':0,'deactivated':1}
        self.assertEqual(self.db.preview_employees(rows),expected)
        self.assertEqual(len(self.db.employees()),2)  # preview makes no changes
        self.assertEqual(self.db.import_employees(rows),expected)
        self.assertTrue(self.db.authenticate('A02','001234'))
        self.assertTrue(self.db.authenticate('A03','111111'))
        self.assertIsNone(self.db.authenticate('A01','123456'))
        self.assertEqual(self.db.report('2026-12')[0]['employee_name'],'Example Employee')
        self.assertEqual(self.db.photo('A01','2026-12-11'),self.jpeg)
        self.db.import_employees(self.db.parse_employee_csv('employee_id,name,active\nA01,Renamed,1\n'))
        self.assertTrue(self.db.authenticate('A01','123456'))

    def test_roster_pin_reset(self):
        rows=self.db.parse_employee_csv('employee_id,name,active,pin\nA01,Example Employee,1,000789\n')
        self.assertEqual(self.db.import_employees(rows)['pin_resets'],1)
        self.assertIsNone(self.db.authenticate('A01','123456'))
        self.assertTrue(self.db.authenticate('A01','000789'))

    def test_roster_invalid_and_duplicate(self):
        for data in ['employee_id,name,active\nA01,Name,2\n',
                     'employee_id,name,active\nA01,Name,1\na01,Another,0\n',
                     'employee_id,name,active,pin\nA02,New,1,abc\n',
                     'employee_id,name,active\nA01,Name\n',
                     'employee_id,name,active\nA01,Name,1,extra\n',
                     'employee_id,name,active,active\nA01,Name,1,0\n',
                     'employee_id,name,active\n',
                     'employee_id,name,active\nA01,"unclosed,1\n']:
            with self.subTest(data=data):
                with self.assertRaises((ValueError,__import__('csv').Error)): self.db.parse_employee_csv(data)
        self.assertTrue(self.db.authenticate('A01','123456'))

    def test_roster_atomic_missing_pin(self):
        rows=self.db.parse_employee_csv('employee_id,name,active\nA01,Changed,0\nA02,New,1\n')
        with self.assertRaisesRegex(ValueError,'requires a PIN'): self.db.preview_employees(rows)
        with self.assertRaisesRegex(ValueError,'requires a PIN'): self.db.import_employees(rows)
        self.assertEqual(self.db.employees()[0]['name'],'Example Employee')
        self.assertTrue(self.db.authenticate('A01','123456'))

    def test_roster_formula_roundtrip(self):
        self.db.save_employee('-A02','=1+1','123456')
        self.db.save_employee('A03',"'=literal",'123456')
        exported=self.db.export_employees()
        self.assertIn("'-A02,'=1+1,1",exported)
        self.assertIn("A03,''=literal,1",exported)
        self.assertEqual(self.db.import_employees(self.db.parse_employee_csv(exported))['unchanged'],3)

    def test_roster_transaction_rollback(self):
        with self.db.connect() as db:
            db.execute("CREATE TRIGGER reject_a03 BEFORE INSERT ON employees WHEN NEW.id='A03' BEGIN SELECT RAISE(ABORT,'test failure'); END")
        rows=self.db.parse_employee_csv('employee_id,name,active,pin\nA02,New,1,123456\nA03,Other,1,123456\n')
        with self.assertRaises(sqlite3.IntegrityError): self.db.import_employees(rows)
        self.assertEqual(len(self.db.employees()),1)

if __name__=='__main__': unittest.main()
