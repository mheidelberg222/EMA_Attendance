import csv
import io
import tempfile
import unittest
from datetime import date, datetime, timezone
from pathlib import Path
from store import Store
from reports import build_report, month_shift, status

class ReportTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        self.store=Store(str(Path(temp.name)/'db.sqlite3'))
        # Bypass hashing only for report fixture creation; actual auth is covered
        # separately by existing Store tests.
        with self.store.connect() as db:
            db.executemany('INSERT INTO employees(id,name,pin,active) VALUES(?,?,?,?)',[
                ('A','Alpha','unused',1),('B','Beta','unused',0),('C','Charlie','unused',1),('D','=Formula','unused',1)])
            self.add(db,'A','Alpha',date(2026,1,2))
            self.add(db,'A','Alpha',date(2026,2,2))
            self.add(db,'A','Alpha',date(2026,2,7)) # Saturday presence
            self.add(db,'A','Alpha',date(2026,2,10)) # current day presence
            self.add(db,'A','Alpha',date(2026,2,11)) # future bad clock: exclude
            self.add(db,'B','Beta',date(2026,2,3))
        self.today=date(2026,2,10)
    def add(self,db,eid,name,day):
        db.execute('INSERT INTO attendance(employee_id,employee_name,local_date,captured_at,photo) VALUES(?,?,?,?,?)', (eid,name,day.isoformat(),datetime(day.year,day.month,day.day,8,tzinfo=timezone.utc).isoformat(),b'photo'))
    def report(self,mode,day):return build_report(self.store,mode,day,self.today)
    def row(self,report,eid):return next(r for r in report.rows if r[0]==eid)
    def test_daily_photo_and_missing(self):
        r=self.report('daily',date(2026,2,3)); self.assertEqual(self.row(r,'A')[2],'Missing sign-in'); self.assertEqual(self.row(r,'B')[2],'Present')
        self.assertEqual(r.photos[r.rows.index(self.row(r,'B'))]['employee_id'],'B')
        self.assertEqual(self.row(r,'C')[2],'Unknown eligibility')
    def test_month_grid_and_ytd(self):
        r=self.report('monthly',date(2026,2,1)); a=self.row(r,'A')
        self.assertEqual(len(r.headers),34); self.assertEqual(len(a),len(r.headers))
        self.assertEqual(a[2:12],('W','P','M','M','M','M','P','W','M','P'))
        self.assertEqual(a[12],'F'); self.assertEqual(a[-4:],('3','5','4','25'))
    def test_inactive_keeps_presence_no_absence(self):
        a=self.row(self.report('monthly',date(2026,2,1)),'B'); self.assertEqual(a[-4:],('1','N/A','1','N/A')); self.assertEqual(a[3],'?')
    def test_never_signed_in_unknown(self):
        a=self.row(self.report('yearly',date(2026,1,1)),'C'); self.assertEqual(a[-2:],('0','N/A')); self.assertEqual(a[2],'0/N/A')
    def test_year_month_counts_consistent(self):
        r=self.report('yearly',date(2026,1,1)); a=self.row(r,'A')
        self.assertEqual(a[2:4],('1/20','3/5')); self.assertEqual(a[-2:],('4','25'))
        self.assertEqual(a[4],'0/N/A')
    def test_open_today_and_future(self):
        self.assertEqual(status(self.today,{},True,date(2025,1,1),self.today),'T')
        self.assertEqual(status(date(2026,2,11),{},True,date(2025,1,1),self.today),'F')
    def test_prior_year_full_and_baseline(self):
        with self.store.connect() as db:self.add(db,'C','Charlie',date(2025,12,30))
        r=self.report('yearly',date(2025,1,1)); a=self.row(r,'C'); self.assertEqual(a[-2:],('1','1'))
        self.assertEqual(a[2],'0/N/A')
    def test_leap_year_and_month_navigation(self):
        r=self.report('monthly',date(2024,2,1));self.assertEqual(len(r.headers),35)
        self.assertEqual(month_shift(date(2024,1,31),1),date(2024,2,29))
        self.assertEqual(month_shift(date(2026,12,31),1),date(2027,1,31))
    def test_csv_and_pdf_snapshot(self):
        r=self.report('yearly',date(2026,1,1)); reader=list(csv.reader(io.StringIO(r.export_csv())))
        self.assertEqual(len(reader),len(r.rows)+1); self.assertTrue(all(len(row)==len(reader[0]) for row in reader))
        self.assertTrue(any(row[1]=="'=Formula" for row in reader)); self.assertIn('not confirmed absence',reader[1][-1]); self.assertNotIn('unused',r.export_csv())
        self.assertEqual(len(r.pdf_text().splitlines()),len(r.rows)+1)
    def test_empty_roster(self):
        with self.store.connect() as db:db.execute('DELETE FROM attendance');db.execute('DELETE FROM employees')
        r=self.report('monthly',date(2026,2,1)); self.assertEqual(r.rows,()); self.assertEqual(len(r.export_csv().splitlines()),1)

if __name__=='__main__':unittest.main()
