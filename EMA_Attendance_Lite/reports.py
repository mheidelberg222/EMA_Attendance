"""Calendar reporting on the existing attendance schema; no Android dependencies."""
from dataclasses import dataclass
from datetime import date
import calendar
import csv
import io

NOTE = ('P = recorded present; M = missing sign-in (not confirmed absence); '
        'W = weekend; T = today still open; F = future; ? = eligibility unknown. '
        'Missing counts use completed Monday–Friday days from each currently active employee’s first recorded sign-in. '
        'Holidays, leave, remote work and historical employment dates are not tracked. '
        'Inactive employees retain recorded presence; their missing counts are not inferred. '
        'Recorded presence includes weekend sign-ins. No payroll or hours calculations.')

@dataclass(frozen=True)
class Report:
    mode: str
    period: str
    as_of: date
    headers: tuple
    rows: tuple
    widths: tuple
    note: str
    photos: tuple = ()  # daily row index -> row dict or None

    @property
    def title(self):
        return f'EMA Attendance | {self.mode.title()} | {self.period}'

    def export_csv(self):
        """Single rectangular CSV, with explicit calculation policy and as-of date."""
        def safe(value):
            text = str(value)
            return "'" + text if text.lstrip().startswith(('=', '+', '-', '@')) or text.startswith(('\t','\r','\n')) else text
        out=io.StringIO(newline=''); writer=csv.writer(out)
        writer.writerow((*self.headers,'Report period','As of','Calculation policy'))
        for row in self.rows:
            writer.writerow([safe(v) for v in row]+[self.period,self.as_of.isoformat(),self.note])
        return out.getvalue()

    def pdf_text(self):
        """Tab-separated transfer to native PDF renderer; no CSV formula escapes."""
        def clean(value): return str(value).replace('\t',' ').replace('\r',' ').replace('\n',' ')
        return '\n'.join('\t'.join(clean(v) for v in row) for row in (self.headers,*self.rows))


def month_shift(day, delta):
    ordinal=day.year*12+day.month-1+delta
    year,month=divmod(ordinal,12)
    if not 1<=year<=9999: return day
    return date(year,month+1,min(day.day,calendar.monthrange(year,month+1)[1]))


def month_days(year, month):
    return [date(year,month,d) for d in range(1,calendar.monthrange(year,month)[1]+1)]


def status(day, recorded, active, first, today):
    if day>today: return 'F'
    if day in recorded: return 'P'
    if day.weekday()>=5: return 'W'
    if day==today: return 'T'
    if not active or first is None or day<first: return '?'
    return 'M'


def totals(cells):
    return cells.count('P'), cells.count('M')


def missing_label(cells, active, first, end, today):
    # Unknown employment eligibility is not a zero absence count.
    if not active or first is None or first>min(end,today) or all(c=='F' for c in cells): return 'N/A'
    return str(cells.count('M'))


def build_report(store, mode, selected, today=None):
    """Read a single SQLite snapshot; use no photo BLOBs in summary reports."""
    if mode not in ('daily','monthly','yearly'): raise ValueError('Unknown report type')
    today=today or date.today()
    year=selected.year
    start=date(year,1,1).isoformat(); end=date(year,12,31).isoformat()
    with store.connect() as db:
        db.execute('BEGIN')
        roster=db.execute('SELECT id,name,active FROM employees ORDER BY name,id').fetchall()
        firsts={r['employee_id']:date.fromisoformat(r['first_day']) for r in db.execute(
            'SELECT employee_id, MIN(local_date) AS first_day FROM attendance WHERE local_date<=? GROUP BY employee_id',(today.isoformat(),))}
        records=db.execute('SELECT employee_id,employee_name,local_date,captured_at, CASE WHEN photo IS NULL THEN 0 ELSE 1 END AS photo_available FROM attendance WHERE local_date BETWEEN ? AND ? AND local_date<=? ORDER BY local_date,captured_at,employee_id',(start,end,today.isoformat())).fetchall()
    by_emp={}
    for row in records:
        by_emp.setdefault(row['employee_id'],{})[date.fromisoformat(row['local_date'])]=dict(row)
    year_months=[month_days(year,m) for m in range(1,13)]
    result=[]; photos=[]
    for emp in roster:
        eid,name,active=emp['id'],emp['name'],bool(emp['active'])
        recorded=by_emp.get(eid,{})
        first=firsts.get(eid)
        # Include inactive employees who had recorded attendance in the selected
        # year; do not add unrelated historical inactive employees to a new year.
        if not active and not recorded: continue
        if mode=='daily':
            if not active and selected not in recorded: continue
            code=status(selected,recorded,active,first,today)
            entry=recorded.get(selected)
            labels={'P':'Present','M':'Missing sign-in','W':'Weekend','T':'Today open','F':'Future','?':'Unknown eligibility'}
            result.append((eid,entry['employee_name'] if entry else name,labels[code],entry['captured_at'] if entry else '', 'View photo' if entry and entry['photo_available'] else ''))
            photos.append(entry if entry and entry['photo_available'] else None)
            continue
        cells=[[status(day,recorded,active,first,today) for day in days] for days in year_months]
        flat=[v for month in cells for v in month]
        yp=flat.count('P'); ym=missing_label(flat,active,first,date(year,12,31),today)
        if mode=='monthly':
            month=cells[selected.month-1]
            mp=month.count('P'); mm=missing_label(month,active,first,year_months[selected.month-1][-1],today)
            result.append((eid,name,*month,str(mp),mm,str(yp),ym))
        else:
            summaries=[]
            for i,month in enumerate(cells):
                p=month.count('P'); m=missing_label(month,active,first,year_months[i][-1],today)
                summaries.append(f'{p}/{m}')
            result.append((eid,name,*summaries,str(yp),ym))
    if mode=='daily':
        headers=('Employee ID','Name','Status','Sign-in (local + offset)','Photo')
        widths=(112,190,130,200,100); period=selected.isoformat()
        note=NOTE
    elif mode=='monthly':
        headers=('Employee ID','Name',*(d.strftime('%d %a') for d in year_months[selected.month-1]),'Month P','Month M','Year P','Year M')
        widths=(112,170,*([44]*len(year_months[selected.month-1])),70,70,70,70); period=selected.strftime('%Y-%m')
        note=NOTE+' Year totals are through the report as-of date (full past years); N/A = no established eligibility.'
    else:
        headers=('Employee ID','Name',*(calendar.month_abbr[m]+' P/M' for m in range(1,13)),'Year P','Year M')
        widths=(112,170,*([78]*12),76,76); period=str(year)
        note=NOTE+' Monthly cells are present/missing. Year totals stop at the as-of date; N/A = no established eligibility.'
    return Report(mode,period,today,headers,tuple(result),widths,note,tuple(photos))
