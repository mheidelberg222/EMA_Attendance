from datetime import date, datetime
import calendar
from pathlib import Path
from io import BytesIO
from time import monotonic
import sqlite3
from kivy.app import App
from kivy.clock import Clock
from kivy.graphics import Color, Rectangle
from kivy.uix.gridlayout import GridLayout
from kivy.core.image import Image as CoreImage
from kivy.metrics import dp
from kivy.utils import platform
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.checkbox import CheckBox
from kivy.uix.image import Image
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput
from store import Store
from kiosk_input import KioskEntry
from reports import build_report, month_shift

# Kiosk-only palette. Administrator screens retain their existing styling.
KIOSK_BG = (20/255, 24/255, 32/255, 1)
KEY_BG = (48/255, 55/255, 69/255, 1)
FIELD_BG = (1, 1, 1, 1)
ACTIVE_BG = (191/255, 219/255, 254/255, 1)
INK = (23/255, 23/255, 23/255, 1)
GREEN = (21/255, 128/255, 61/255, 1)
GRAY = (117/255, 117/255, 117/255, 1)

LOGO_PATH = str(Path(__file__).resolve().parent / "assets" / "ema_logo.png")

class AttendanceApp(App):
    def build(self):
        self.title='EMA Attendance Lite'
        self.base=Path(self.user_data_dir); self.base.mkdir(parents=True,exist_ok=True)
        self.db=Store(str(self.base/'attendance.sqlite3'))
        self.capture_path=self.base/'capture.tmp.jpg'; self.capture_path.unlink(missing_ok=True)
        self.export_path=self.base/'export.tmp.csv'; self.export_path.unlink(missing_ok=True)
        (self.base/'report.tmp.pdf').unlink(missing_ok=True)
        self.import_path=self.base/'import.tmp.csv'; self.import_path.unlink(missing_ok=True)
        self.pending=None; self.export_pending=False; self.file_request=None; self.admin=False; self.delete_popup=None
        self.failures=0; self.blocked_until=0; self.admin_activity=monotonic()
        self.root_box=BoxLayout(orientation='vertical',padding=dp(16),spacing=dp(8))
        self.kiosk_visible=False
        if platform=='android':
            from jnius import autoclass
            from android import activity
            self.native=autoclass('com.ema.attendance.NativeBridge')
            self.android_activity=autoclass('org.kivy.android.PythonActivity').mActivity
            activity.bind(on_activity_result=self.activity_result)
            # Protect the app screen and prevent sleeping during foreground use.
            from android.runnable import run_on_ui_thread
            @run_on_ui_thread
            def secure():
                self.android_activity.getWindow().addFlags(8192 | 128)
            secure()
        Clock.schedule_interval(self.tick,1)
        self.home() if self.db.has_admin() else self.setup()
        return self.root_box
    def branded_header(self,title=''):
        header=BoxLayout(orientation='horizontal',size_hint_y=None,height=dp(48),spacing=dp(12))
        logo=Image(source=LOGO_PATH,size_hint=(None,1),width=dp(184),fit_mode='contain')
        header.add_widget(logo)
        caption=Label(text=title,font_size='23sp',halign='center',valign='middle',shorten=True)
        caption.bind(size=lambda w,v:setattr(w,'text_size',v))
        header.add_widget(caption)
        return header
    def screen(self,title):
        self.kiosk_visible=False
        # Release any administrator text keyboard before leaving that screen.
        for widget in self.root_box.walk():
            if isinstance(widget,TextInput): widget.focus=False
        self.root_box.clear_widgets()
        self.root_box.add_widget(self.branded_header(title))
    def field(self,hint,password=False,numeric=False):
        w=TextInput(hint_text=hint,password=password,multiline=False,font_size='20sp',size_hint_y=None,height=dp(48),input_filter='int' if numeric else None)
        self.root_box.add_widget(w); return w
    def button(self,text,fn,parent=None):
        b=Button(text=text,font_size='17sp',size_hint_y=None,height=dp(45)); b.bind(on_release=lambda *_:fn()); (parent or self.root_box).add_widget(b); return b
    def status(self,text=''):
        self.msg=Label(text=text,size_hint_y=None,height=dp(48),font_size='16sp',halign='center',valign='middle'); self.msg.bind(size=lambda w,v:setattr(w,'text_size',v)); self.root_box.add_widget(self.msg)
    def show(self,text): self.msg.text=str(text)
    def setup(self):
        self.screen('First-time administrator setup'); a=self.field('New administrator password (12+ characters)',True); b=self.field('Repeat password',True)
        self.status('Complete setup before making the tablet available to employees.')
        def save():
            try:
                if a.text!=b.text: raise ValueError('Passwords do not match.')
                self.db.create_admin(a.text); self.home()
            except Exception as e: self.show(e)
        self.button('Create administrator',save)
    def kiosk_button(self, text, fn, color=KEY_BG, font='19sp', **kwargs):
        # Blank default textures make the requested colors exact, not tinted gray.
        b=Button(text=text, font_size=font, background_normal='',
                 background_down='', background_disabled_normal='',
                 background_disabled_down='', background_color=color,
                 color=(1,1,1,1), **kwargs)
        b.bind(on_release=lambda *_:fn())
        b.bind(size=lambda w,v:setattr(w,'text_size',(max(0,v[0]-dp(10)),v[1])))
        b.halign='center'; b.valign='middle'
        return b

    def home(self,message=''):
        self.admin=False
        if getattr(self,'report_popup',None) is not None: self.report_popup.dismiss(); self.report_popup=None
        if getattr(self,'photo_popup',None) is not None: self.photo_popup.dismiss(); self.photo_popup=None
        if self.delete_popup is not None: self.delete_popup.dismiss(); self.delete_popup=None
        self.screen('Employee Attendance')
        self.kiosk_visible=True
        self.kiosk_entry=KioskEntry()
        # Main employee screen contains no TextInput widgets. No system IME is
        # requested for either ID or PIN. Admin screens still use normal input.
        panel=BoxLayout(orientation='vertical',spacing=dp(6),padding=(dp(6),0,dp(6),0))
        with panel.canvas.before:
            Color(*KIOSK_BG)
            bg=Rectangle(pos=panel.pos,size=panel.size)
        panel.bind(pos=lambda w,v:setattr(bg,'pos',v),size=lambda w,v:setattr(bg,'size',v))
        self.root_box.add_widget(panel)
        self.clock_label=Label(font_size='20sp',size_hint_y=None,height=dp(34))
        panel.add_widget(self.clock_label)
        body=BoxLayout(orientation='horizontal',spacing=dp(14))
        panel.add_widget(body)
        left=BoxLayout(orientation='vertical',spacing=dp(5),size_hint_x=.48)
        body.add_widget(left)
        self.id_display=self.kiosk_button('',lambda:self.select_kiosk('id'),FIELD_BG,'20sp',size_hint_y=1.15)
        self.pin_display=self.kiosk_button('',lambda:self.select_kiosk('pin'),FIELD_BG,'20sp',size_hint_y=1.15)
        self.id_display.color=INK; self.pin_display.color=INK
        left.add_widget(self.id_display); left.add_widget(self.pin_display)
        self.sign_button=self.kiosk_button('3. Continue to Photograph',self.sign_in,GREEN,'19sp',size_hint_y=1)
        left.add_widget(self.sign_button)
        left.add_widget(self.kiosk_button('Clear entry',self.clear_kiosk,KEY_BG,'17sp',size_hint_y=.75))
        right=BoxLayout(orientation='vertical',spacing=dp(5),size_hint_x=.52)
        body.add_widget(right)
        modes=BoxLayout(spacing=dp(6),size_hint_y=None,height=dp(38))
        right.add_widget(modes)
        self.keypad_hint=Label(text='',font_size='15sp',size_hint_x=.52,shorten=True,halign='left',valign='middle')
        self.keypad_hint.bind(size=lambda w,v:setattr(w,'text_size',v))
        modes.add_widget(self.keypad_hint)
        self.mode_button=self.kiosk_button('ABC / - _',self.toggle_kiosk,KEY_BG,'16sp',size_hint_x=.48)
        modes.add_widget(self.mode_button)
        self.keypad=GridLayout(cols=3,spacing=dp(5))
        right.add_widget(self.keypad)
        # Letter mode has all 28 allowed non-digit ID characters plus editing
        # keys in a 6x5 grid; PIN always uses the larger 3x4 numeric grid.
        footer=BoxLayout(size_hint_y=None,height=dp(50),spacing=dp(8))
        panel.add_widget(footer)
        self.msg=Label(text=message or 'One registration per day. A front-camera photo is required.',
                       font_size='15sp',halign='left',valign='middle',size_hint_x=.76)
        self.msg.bind(size=lambda w,v:setattr(w,'text_size',v)); footer.add_widget(self.msg)
        footer.add_widget(self.kiosk_button('Administrator',self.admin_login,KEY_BG,'16sp',size_hint_x=.24))
        self.rebuild_keypad(); self.refresh_kiosk(); self.tick(0)

    def select_kiosk(self,target):
        if self.pending: return
        old=self.kiosk_entry.letters
        self.kiosk_entry.select(target)
        if old!=self.kiosk_entry.letters: self.rebuild_keypad()
        self.refresh_kiosk()

    def toggle_kiosk(self):
        if self.pending: return
        self.kiosk_entry.toggle_letters(); self.rebuild_keypad(); self.refresh_kiosk()

    def rebuild_keypad(self):
        self.keypad.clear_widgets()
        letters=self.kiosk_entry.letters
        self.keypad.cols=6 if letters else 3
        keys=self.kiosk_entry.keys + (('CLR','DEL') if letters else ())
        for key in keys:
            label=('CLR' if letters else 'Clear') if key=='CLR' else 'Del' if key=='DEL' else key
            self.keypad.add_widget(self.kiosk_button(label,lambda k=key:self.keypress(k),KEY_BG,
                                                   '18sp' if letters else '25sp'))

    def keypress(self,key):
        if self.pending: return
        self.kiosk_entry.press(key); self.refresh_kiosk()

    def clear_kiosk(self):
        if self.pending: return
        self.kiosk_entry.clear(); self.rebuild_keypad(); self.refresh_kiosk()
        self.show('One registration per day. A front-camera photo is required.')

    def refresh_kiosk(self):
        entry=self.kiosk_entry
        self.id_display.text='1. EMPLOYEE ID\n'+(entry.employee_id or 'Tap to enter ID')
        self.pin_display.text='2. EMPLOYEE PIN\n'+(entry.masked_pin or 'Tap to enter PIN')
        self.id_display.background_color=ACTIVE_BG if entry.target=='id' else FIELD_BG
        self.pin_display.background_color=ACTIVE_BG if entry.target=='pin' else FIELD_BG
        self.keypad_hint.text='Entering ID' if entry.target=='id' else 'Entering PIN'
        self.mode_button.text='123 / Numbers' if entry.letters else 'ABC / - _'
        self.mode_button.disabled=entry.target=='pin'
        self.mode_button.background_color=GRAY if self.mode_button.disabled else KEY_BG
        self.sign_button.disabled=bool(self.pending) or not entry.ready
        self.sign_button.background_color=GRAY if self.sign_button.disabled else GREEN

    def tick(self,_):
        if hasattr(self,'clock_label'): self.clock_label.text=datetime.now().strftime('%A, %B %d, %Y   %I:%M:%S %p')
        if self.admin and monotonic()-self.admin_activity>180 and not self.export_pending: self.home('Administrator session expired.')
    def throttled(self):
        if monotonic()<self.blocked_until: self.show('Too many attempts. Try again in 30 seconds.'); return True
        return False
    def bad_attempt(self):
        self.failures+=1
        if self.failures>=5: self.blocked_until=monotonic()+30; self.failures=0
        self.show('Invalid credentials or inactive account.')
    def sign_in(self):
        if self.pending or self.throttled(): return
        if not self.kiosk_entry.ready: return
        row=self.db.authenticate(self.kiosk_entry.employee_id,self.kiosk_entry.pin)
        self.kiosk_entry.clear_pin(); self.refresh_kiosk()
        if not row: self.bad_attempt(); return
        self.failures=0
        if self.db.has_attendance(row['id'],date.today().isoformat()): self.show('Attendance already registered today.'); return
        if platform!='android': self.show('Photo capture requires the Android tablet.'); return
        from android.permissions import Permission, check_permission, request_permissions
        self.pending=row['id']; self.refresh_kiosk()
        if check_permission(Permission.CAMERA): self.start_camera()
        else: request_permissions([Permission.CAMERA],lambda p,g:Clock.schedule_once(lambda dt:self.permission_result(all(g)),0))
    def permission_result(self,granted):
        if granted: self.start_camera()
        else: self.finish_camera('Camera permission was denied. No attendance recorded.')
    def start_camera(self):
        try:
            self.capture_path.unlink(missing_ok=True)
            self.native.launch(self.android_activity,str(self.capture_path),LOGO_PATH,self.db.camera_fallback_rotation()); self.camera_started=monotonic()
            Clock.schedule_interval(self.poll_camera,.25)
        except Exception as e: self.finish_camera('Camera unavailable: '+str(e))
    def poll_camera(self,_):
        state=str(self.native.getState())
        if state=='pending': return True
        if state=='success':
            try:
                # The JPEG write completes before native status changes to success.
                when=datetime.fromtimestamp(self.capture_path.stat().st_mtime).astimezone()
                self.db.record(self.pending,self.capture_path.read_bytes(),when)
                msg='Attendance recorded successfully.'
            except sqlite3.IntegrityError: msg='Attendance already registered today.'
            except Exception as e: msg='Attendance not saved: '+str(e)
        else: msg='Photo cancelled or unavailable. No attendance recorded.' + (' '+str(self.native.getDetail()) if state=='error' else '')
        self.finish_camera(msg); return False
    def finish_camera(self,msg):
        self.capture_path.unlink(missing_ok=True); self.pending=None; self.home(msg)
    def admin_login(self):
        if self.pending:return
        if self.kiosk_visible: self.kiosk_entry.clear(); self.refresh_kiosk()
        self.screen('Administrator authentication'); pw=self.field('Administrator password',True); self.status()
        def login():
            if self.throttled():return
            if self.db.admin_ok(pw.text): self.failures=0; self.admin=True; self.dashboard()
            else: pw.text=''; self.bad_attempt()
        self.button('Unlock',login); self.button('Back',self.home)
    def touch_admin(self): self.admin_activity=monotonic()
    def dashboard(self):
        if not self.admin:return
        self.touch_admin(); self.screen('Administrator | Attendance')
        self.button('Reports',self.reports_page)
        self.button('Manage employees',self.employee_screen)
        self.button('Camera orientation settings',self.camera_settings)
        self.button('Lock administrator',self.home)
    def camera_settings(self):
        if not self.admin:return
        self.touch_admin(); self.screen('Camera orientation')
        current=self.db.camera_fallback_rotation()
        self.status(f'Current fallback: {current} degrees. JPEG orientation metadata is always applied first.')
        def change(degrees):
            if not self.admin or monotonic()-self.admin_activity>180:
                self.home('Administrator session expired.'); return
            self.db.set_camera_fallback_rotation(degrees); self.camera_settings()
        self.button('Fire HD 8: 180-degree fallback',lambda:change(180))
        self.button('Automatic only: no fallback rotation',lambda:change(0))
        self.button('Back',self.dashboard)
    def scroller(self):
        s=ScrollView(); body=BoxLayout(orientation='vertical',size_hint_y=None,spacing=dp(4)); body.bind(minimum_height=body.setter('height')); s.add_widget(body); self.root_box.add_widget(s); return body
    def employee_screen(self,record=None):
        if not self.admin:return
        self.touch_admin(); self.screen('Employee management')
        eid=self.field('Employee ID'); name=self.field('Employee name'); pin=self.field('6–12 digit PIN (blank retains existing PIN)',True,True)
        line=BoxLayout(size_hint_y=None,height=dp(33)); active=CheckBox(active=True,size_hint_x=None,width=dp(45)); line.add_widget(active); line.add_widget(Label(text='Active employee')); self.root_box.add_widget(line)
        if record: eid.text=record['id']; eid.readonly=True; name.text=record['name']; active.active=bool(record['active'])
        self.status()
        def save():
            try: self.db.save_employee(eid.text,name.text,pin.text,active.active); self.employee_screen(); self.show('Employee saved.')
            except Exception as e:self.show(e)
        row=BoxLayout(size_hint_y=None,height=dp(45)); self.root_box.add_widget(row)
        self.button('Save employee',save,row); self.button('New',self.employee_screen,row); self.button('Back',self.dashboard,row)
        delete=self.button('Delete employee',lambda:self.confirm_delete(record),row)
        delete.disabled=record is None
        files=BoxLayout(size_hint_y=None,height=dp(45),spacing=dp(6)); self.root_box.add_widget(files)
        self.button('Import employees (CSV)',self.import_screen,files)
        self.button('Export employees (CSV)',self.export_roster,files)
        body=self.scroller()
        for emp in self.db.employees(): self.button(f"{emp['id']} | {emp['name']} | {'Active' if emp['active'] else 'Inactive'}",lambda e=emp:self.employee_screen(e),body)
    def confirm_delete(self, record):
        if not self.admin or not record:return
        if monotonic()-self.admin_activity>180:
            self.home('Administrator session expired.'); return
        self.touch_admin()
        content=BoxLayout(orientation='vertical',spacing=dp(8),padding=dp(8))
        content.add_widget(self.branded_header('Confirm employee deletion'))
        warning=Label(text=f"Permanently delete {record['id']} — {record['name']}?\nEmployees with attendance history cannot be deleted. Deactivate them instead.",halign='center',valign='middle')
        warning.bind(size=lambda w,v:setattr(w,'text_size',v)); content.add_widget(warning)
        pop=Popup(title='Delete employee',content=content,size_hint=(.9,.85),auto_dismiss=False)
        self.delete_popup=pop
        def dismissed(*_):
            if self.delete_popup is pop:self.delete_popup=None
        pop.bind(on_dismiss=dismissed)
        controls=BoxLayout(size_hint_y=None,height=dp(45),spacing=dp(8)); content.add_widget(controls)
        self.button('Cancel',pop.dismiss,controls)
        def confirm():
            pop.dismiss()
            if not self.admin or monotonic()-self.admin_activity>180:
                self.home('Administrator session expired.');return
            self.touch_admin()
            try:
                self.db.delete_employee(record['id']); self.employee_screen(); self.show('Employee deleted.')
            except Exception as e:self.show(str(e))
        self.button('Permanently delete',confirm,controls)
        pop.open()
    def report_screen(self,period):
        # Compatibility for callers of the former daily/monthly report screen.
        mode='daily' if len(period)==10 else 'monthly' if len(period)==7 else 'yearly'
        selected=date.fromisoformat(period if mode=='daily' else period+'-01' if mode=='monthly' else period+'-01-01')
        self.reports_page(mode,selected)

    def reports_page(self,mode='daily',selected=None,offset=0):
        if not self.admin_file_ok(): self.home('Administrator session expired.'); return
        if self.export_pending:return
        self.touch_admin(); selected=selected or date.today(); self.screen('Reports | '+mode.title())
        try: report=build_report(self.db,mode,selected)
        except Exception as e:
            self.status('Report unavailable: '+str(e)); self.button('Back',self.dashboard); return
        # Tabs and period navigation use buttons, not the Fire OS keyboard.
        tabs=BoxLayout(size_hint_y=None,height=dp(38),spacing=dp(4)); self.root_box.add_widget(tabs)
        for tab in ('daily','monthly','yearly'):
            button=self.kiosk_button(tab.title(),lambda t=tab:self.reports_page(t,selected),GREEN if tab==mode else KEY_BG,'16sp')
            tabs.add_widget(button)
        tabs.add_widget(self.kiosk_button('Back',self.dashboard,KEY_BG,'16sp'))
        nav=BoxLayout(size_hint_y=None,height=dp(38),spacing=dp(4)); self.root_box.add_widget(nav)
        delta=12 if mode=='yearly' else 1
        nav.add_widget(self.kiosk_button('<',lambda:self.reports_page(mode,month_shift(selected,-delta)),KEY_BG,'20sp',size_hint_x=.12))
        title=selected.strftime('%B %Y') if mode!='yearly' else str(selected.year)
        nav.add_widget(self.kiosk_button(title,lambda:self.period_picker(mode,selected),KEY_BG,'17sp',size_hint_x=.56))
        nav.add_widget(self.kiosk_button('>',lambda:self.reports_page(mode,month_shift(selected,delta)),KEY_BG,'20sp',size_hint_x=.12))
        nav.add_widget(self.kiosk_button('Today',lambda:self.reports_page(mode,date.today()),KEY_BG,'16sp',size_hint_x=.2))
        # Daily calendar remains visible alongside the selected day's rows.
        area=BoxLayout(orientation='horizontal',spacing=dp(8)); self.root_box.add_widget(area)
        if mode=='daily':
            calendar_panel=BoxLayout(orientation='vertical',size_hint_x=.36,spacing=dp(3)); area.add_widget(calendar_panel)
            chosen=Label(text=selected.strftime('%a, %d %b %Y'),size_hint_y=None,height=dp(25),font_size='15sp'); calendar_panel.add_widget(chosen)
            self.add_day_grid(calendar_panel,selected,lambda d:self.reports_page('daily',d))
        table_side=BoxLayout(orientation='vertical',spacing=dp(4)); area.add_widget(table_side)
        # Page rows for bounded memory on a low-power tablet. Horizontal scroll
        # exposes every date and summary; exports always include all rows.
        page_size=12; count=len(report.rows); offset=max(0,min(offset, max(0,((count-1)//page_size)*page_size)))
        if mode!='daily':
            table_side.add_widget(Label(text='Swipe sideways for all dates and totals. P = present; M = missing.',size_hint_y=None,height=dp(23),font_size='12sp'))
        self.report_table(table_side,report,offset,page_size)
        pager=BoxLayout(size_hint_y=None,height=dp(32),spacing=dp(4)); table_side.add_widget(pager)
        prev=self.kiosk_button('Previous rows',lambda:self.reports_page(mode,selected,offset-page_size),KEY_BG,'13sp'); prev.disabled=offset==0; pager.add_widget(prev)
        pager.add_widget(Label(text=f'{min(offset+1,count)}–{min(offset+page_size,count)} / {count}',font_size='13sp'))
        nxt=self.kiosk_button('Next rows',lambda:self.reports_page(mode,selected,offset+page_size),KEY_BG,'13sp'); nxt.disabled=offset+page_size>=count; pager.add_widget(nxt)
        actions=BoxLayout(size_hint_y=None,height=dp(40),spacing=dp(4)); self.root_box.add_widget(actions)
        actions.add_widget(self.kiosk_button('Export CSV',lambda:self.export_snapshot(report,False),GREEN,'16sp'))
        actions.add_widget(self.kiosk_button('Export PDF',lambda:self.export_snapshot(report,True),GREEN,'16sp'))
        actions.add_widget(self.kiosk_button('Counting rules',lambda:self.report_rules(report),KEY_BG,'15sp'))
        summary=(f"{sum(r[2]=='Present' for r in report.rows)} present | {sum(r[2]=='Missing sign-in' for r in report.rows)} missing | " if mode=='daily' else '')
        self.status(summary+'Missing sign-ins are not confirmed absences. As of '+report.as_of.isoformat()+'.')
        self.msg.height=dp(28); self.msg.font_size='12sp'

    def add_day_grid(self,parent,selected,choose):
        grid=GridLayout(cols=7,spacing=dp(2)); parent.add_widget(grid)
        for title in ('M','T','W','T','F','S','S'):
            grid.add_widget(Label(text=title,font_size='12sp',size_hint_y=.65))
        weeks=calendar.Calendar(firstweekday=0).monthdayscalendar(selected.year,selected.month)
        # Always six rows: stable button sizes and a predictable calendar.
        weeks += [[0]*7]*(6-len(weeks))
        for week in weeks:
            for day in week:
                if not day: grid.add_widget(Label(text='')); continue
                value=selected.replace(day=day)
                color=GREEN if value==selected else KEY_BG if value.weekday()<5 else (0.21,0.23,0.27,1)
                grid.add_widget(self.kiosk_button(str(day),lambda d=value:choose(d),color,'14sp'))

    def period_picker(self,mode,selected):
        if not self.admin_file_ok():self.home('Administrator session expired.');return
        self.touch_admin()
        content=BoxLayout(orientation='vertical',padding=dp(8),spacing=dp(6))
        content.add_widget(self.branded_header('Select '+('year' if mode=='yearly' else 'month / year')))
        state={'year':selected.year}; nav=BoxLayout(size_hint_y=None,height=dp(38),spacing=dp(4)); content.add_widget(nav)
        yearlabel=Label(text=str(state['year']),font_size='20sp')
        pop=Popup(title='Report period',content=content,size_hint=(.85,.87),auto_dismiss=False)
        self.report_popup=pop
        def change(delta):
            if not self.admin_file_ok(): pop.dismiss(); self.home('Administrator session expired.');return
            self.touch_admin(); state['year']=max(1,min(9999,state['year']+delta)); yearlabel.text=str(state['year'])
        nav.add_widget(self.kiosk_button('< Year',lambda:change(-1),KEY_BG,'16sp')); nav.add_widget(yearlabel); nav.add_widget(self.kiosk_button('Year >',lambda:change(1),KEY_BG,'16sp'))
        def pick(month):
            pop.dismiss()
            if not self.admin_file_ok():self.home('Administrator session expired.');return
            self.reports_page(mode,date(state['year'],month,1))
        if mode=='yearly':content.add_widget(self.kiosk_button('View selected year',lambda:pick(1),GREEN,'19sp'))
        else:
            months=GridLayout(cols=4,spacing=dp(5)); content.add_widget(months)
            for m in range(1,13): months.add_widget(self.kiosk_button(calendar.month_abbr[m],lambda n=m:pick(n),KEY_BG,'18sp'))
        content.add_widget(self.kiosk_button('Cancel',pop.dismiss,KEY_BG,'16sp',size_hint_y=None,height=dp(40)))
        pop.bind(on_dismiss=lambda *_:setattr(self,'report_popup',None)); pop.open()

    def report_table(self,parent,report,offset,page_size):
        scroll=ScrollView(do_scroll_x=True,do_scroll_y=True,bar_width=dp(8),scroll_type=['bars','content'])
        grid=GridLayout(cols=len(report.headers),size_hint=(None,None),spacing=dp(2),row_default_height=dp(39),row_force_default=True,col_force_default=True)
        grid.cols_minimum={i:dp(w) for i,w in enumerate(report.widths)}
        grid.width=sum(dp(w) for w in report.widths)+dp(2)*(len(report.widths)-1)
        grid.bind(minimum_height=grid.setter('height')); scroll.add_widget(grid); parent.add_widget(scroll)
        def cell(text,color,fn=None):
            if fn: return self.kiosk_button(str(text),fn,color,'13sp')
            # Non-interactive cells should not consume swipe gestures.
            label=Label(text=str(text),font_size='13sp',halign='center',valign='middle',shorten=True,shorten_from='right')
            label.bind(size=lambda w,v:setattr(w,'text_size',(max(0,v[0]-dp(5)),v[1])))
            with label.canvas.before:
                Color(*color); rect=Rectangle(pos=label.pos,size=label.size)
            label.bind(pos=lambda w,v:setattr(rect,'pos',v),size=lambda w,v:setattr(rect,'size',v)); return label
        for header in report.headers: grid.add_widget(cell(header,(.24,.27,.33,1)))
        for index,row in enumerate(report.rows[offset:offset+page_size],offset):
            for col,value in enumerate(row):
                color=KEY_BG if index%2==0 else (.17,.20,.25,1)
                if report.mode=='monthly' and 2<=col<len(row)-4:
                    if value=='P':color=GREEN
                    elif value=='M':color=(.55,.30,.12,1)
                    elif value in ('W','F','?','T'):color=(.22,.24,.28,1)
                fn=None
                if report.mode=='daily' and col==4 and report.photos[index]:
                    fn=lambda r=report.photos[index]:self.view_photo(r);color=GREEN
                grid.add_widget(cell(value,color,fn))
        if not report.rows:
            parent.add_widget(Label(text='No employee records for this selection.',size_hint_y=None,height=dp(25)))

    def report_rules(self,report):
        if not self.admin_file_ok(): self.home('Administrator session expired.');return
        self.touch_admin()
        content=BoxLayout(orientation='vertical',padding=dp(8),spacing=dp(6))
        content.add_widget(self.branded_header('Counting rules'))
        text=Label(text=report.note,halign='left',valign='middle',font_size='15sp');text.bind(size=lambda w,v:setattr(w,'text_size',v));content.add_widget(text)
        pop=Popup(title='Attendance counting policy',content=content,size_hint=(.9,.9))
        self.report_popup=pop;pop.bind(on_dismiss=lambda *_:setattr(self,'report_popup',None));self.button('Close',pop.dismiss,content);pop.open()

    def export_snapshot(self,report,pdf):
        if not self.admin_file_ok():self.home('Administrator session expired.');return
        if self.export_pending:return
        self.touch_admin()
        filename=f'EMA_Attendance_{report.mode}_{report.period}.'+('pdf' if pdf else 'csv')
        try:
            if not pdf:self.export_csv(report.export_csv(),filename);return
            if platform!='android':self.show('PDF export uses the Android native renderer.');return
            self.export_path=self.base/'report.tmp.pdf';self.export_path.unlink(missing_ok=True)
            self.native.createReportPdf(str(self.export_path),report.title,'As of '+report.as_of.isoformat()+'. '+report.note,report.pdf_text())
            self.export_pending=True;self.file_request=4812
            self.native.openExport(self.android_activity,filename,4812);Clock.schedule_interval(self.poll_export,.5)
        except Exception as e:self.clear_file_operation();self.show('Export failed: '+str(e))

    def view_photo(self,row):
        if not self.admin_file_ok():self.home('Administrator session expired.');return
        self.touch_admin(); data=self.db.photo(row['employee_id'],row['local_date'])
        if not data: self.show('No photo available.');return
        try:
            pic=Image(texture=CoreImage(BytesIO(data),ext='jpg').texture)
            content=BoxLayout(orientation='vertical',spacing=dp(6)); content.add_widget(self.branded_header('Attendance photograph')); content.add_widget(pic)
            pop=Popup(title=f"{row['employee_name']} | {row['captured_at']}",content=content,size_hint=(.85,.9))
            self.photo_popup=pop
            def dismissed(*_):
                if self.photo_popup is pop:self.photo_popup=None
            pop.bind(on_dismiss=dismissed)
            self.button('Close photo',pop.dismiss,content); pop.open()
            Clock.schedule_once(lambda dt:pop.dismiss(),60)
        except Exception as e:self.show(e)
    def admin_file_ok(self):
        return self.admin and monotonic()-self.admin_activity<=180

    def import_screen(self):
        if not self.admin_file_ok(): self.home('Administrator session expired.'); return
        self.touch_admin(); self.screen('Import employee roster')
        instructions=Label(text='CSV header: employee_id,name,active (optional pin column).\nActive: 1 or 0. New employees need a 6–12 digit PIN.\nBlank PIN keeps an existing PIN. Missing employees are not deleted.\nYou will review changes before applying. Maximum 1000 rows / 1 MiB.',halign='center',valign='middle')
        instructions.bind(size=lambda w,v:setattr(w,'text_size',v)); self.root_box.add_widget(instructions)
        self.status('PIN-containing files are sensitive. Use an authorized local file.')
        self.button('Choose CSV file',self.choose_import)
        self.button('Back',self.employee_screen)

    def choose_import(self):
        if not self.admin_file_ok(): self.home('Administrator session expired.'); return
        if self.export_pending:return
        self.touch_admin()
        if platform!='android':
            self.show('The document picker requires Android.'); return
        try:
            self.import_path.unlink(missing_ok=True)
            self.file_request=4813; self.export_pending=True
            self.native.openImport(self.android_activity,4813)
            Clock.schedule_interval(self.poll_export,.5)
        except Exception as e:
            self.clear_file_operation(); self.show('Import picker unavailable: '+str(e))

    def review_import(self,data):
        if not self.admin_file_ok(): self.home('Administrator session expired.'); return
        try:
            rows=self.db.parse_employee_csv(data)
            stats=self.db.preview_employees(rows)
        except Exception as e:
            self.show('Import rejected: '+str(e)); return
        self.touch_admin(); self.screen('Review employee import')
        def summary(t):
            return (f"New: {t['added']}  |  Updated: {t['updated']}  |  Unchanged: {t['unchanged']}\n"
                    f"Existing PIN resets: {t['pin_resets']}  |  Deactivated: {t['deactivated']}\n"
                    'No employees or attendance records will be deleted.')
        label=Label(text=summary(stats),halign='center',valign='middle')
        label.bind(size=lambda w,v:setattr(w,'text_size',v)); self.root_box.add_widget(label)
        self.status('Apply all changes, or cancel without saving.')
        def apply():
            if not self.admin_file_ok(): self.home('Administrator session expired.'); return
            confirm.disabled=True
            try:
                result=self.db.import_employees(rows)
                self.employee_screen(); self.show(f"Import complete: {result['added']} added, {result['updated']} updated, {result['unchanged']} unchanged.")
            except Exception as e:
                confirm.disabled=False; self.show('Import failed; no changes saved: '+str(e))
        confirm=self.button('Apply employee changes',apply)
        self.button('Cancel',self.employee_screen)

    def export_roster(self):
        if not self.admin_file_ok(): self.home('Administrator session expired.'); return
        try: self.export_csv(self.db.export_employees(),'EMA_Employees.csv')
        except Exception as e: self.show(str(e))

    def export(self,period):
        if not self.admin_file_ok(): self.home('Administrator session expired.'); return
        try: self.export_csv(self.db.csv_report(period),f'EMA_Attendance_{period}.csv')
        except Exception as e: self.show(str(e))

    def export_csv(self,data,filename):
        if self.export_pending:return
        self.touch_admin()
        try:
            if platform=='android':
                self.export_path=self.base/'export.tmp.csv'
                self.export_path.write_text(data,encoding='utf-8-sig'); self.export_pending=True; self.file_request=4812
                self.native.openExport(self.android_activity,filename,4812)
                Clock.schedule_interval(self.poll_export,.5)
            else:
                target=self.base/filename; target.write_text(data,encoding='utf-8-sig'); self.show('Saved: '+str(target))
        except Exception as e:self.clear_file_operation(); self.show(str(e))

    def clear_file_operation(self):
        self.export_path.unlink(missing_ok=True); self.import_path.unlink(missing_ok=True)
        self.export_pending=False; self.file_request=None

    def poll_export(self,_):
        if not self.export_pending: return False
        error=str(self.native.getExportError())
        if error:
            self.clear_file_operation()
            if not self.admin_file_ok(): self.home('Administrator session expired.')
            else: self.show('File picker unavailable: '+error)
            return False
        return True

    def activity_result(self,request,result,intent):
        if request not in (4812,4813) or request!=self.file_request:return
        # Read/copy using Android content URI while the result grant is available;
        # all Kivy widgets and database updates are handled on the Kivy thread.
        data=None; message='File selection cancelled.'
        try:
            if not self.admin_file_ok(): message='Administrator session expired.'
            elif result==-1 and intent is not None and intent.getData() is not None:
                if request==4812:
                    self.native.copyExport(self.android_activity,str(self.export_path),intent.getData()); message='Report or roster exported successfully.'
                else:
                    self.native.copyImport(self.android_activity,intent.getData(),str(self.import_path))
                    data=self.import_path.read_text(encoding='utf-8-sig'); message=''
        except Exception as e:message='File operation failed: '+str(e)
        finally:
            self.clear_file_operation()
        def finish(_):
            if not self.admin_file_ok(): self.home('Administrator session expired.'); return
            self.touch_admin()
            if data is not None: self.review_import(data)
            else: self.show(message)
        Clock.schedule_once(finish,0)
    def on_pause(self):
        if self.kiosk_visible and not self.pending: self.clear_kiosk()
        if self.admin and not self.export_pending: self.home('Administrator locked.')
        return True
    def on_resume(self):
        if self.admin and not self.export_pending and monotonic()-self.admin_activity>180:self.home('Administrator session expired.')

if __name__=='__main__': AttendanceApp().run()
