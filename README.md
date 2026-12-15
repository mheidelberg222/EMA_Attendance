# EMA_Attendance
EMA Salaried Attendance Application
# EMA Attendance Lite — 0.1.5 reporting and numbered kiosk steps

Target: Amazon Fire HD 8 12th generation, Fire OS 8 (Android 11/API 30). Built from the v0.1.4 source archive. Python/Kivy, SQLite and the native Java bridge. No Google services, network connection, new Python requirements or new Android permissions. No payroll or hours calculations.

## Changes in 0.1.5

- Employee sign-in retains its keyboard-free keypad and displays **1. Employee ID**, **2. Employee PIN**, **3. Continue to Photograph**. The camera button is labeled **3. Capture & Sign In**; existing green (#15803D), white text, pressed and gray disabled states are unchanged. The PIN is still masked. The photo capture, orientation correction, duplicate checking and authentication logic are unchanged.
- Administrator > **Reports** is a separate page. Daily, Monthly and Yearly tabs share the selected period. Previous/next buttons move by month (daily/monthly) or year (yearly). Tap the period heading for a month/year picker; Today returns to the current date. Daily has a selectable Monday-first month calendar and attendance list with time, status and photograph review. Swipe sideways to see the photo button. Monthly has employee rows, one column per calendar day, and month and year totals. Yearly summarizes January–December per employee as present/missing pairs, with year totals. Swipe horizontally and vertically to see all columns; Previous/Next rows page through 12 employees at a time. Exports include all rows for the selected period, not just the visible page.
- Export CSV and Export PDF operate on the same report snapshot as the displayed table. Files are named `EMA_Attendance_daily_YYYY-MM-DD`, `EMA_Attendance_monthly_YYYY-MM`, or `EMA_Attendance_yearly_YYYY` with the selected extension. CSV uses UTF-8 BOM and spreadsheet formula escaping. Every nonempty CSV row includes report period, as-of date and counting policy. PDF uses the Android framework's PdfDocument and paginated landscape A4 (daily) or A3 (monthly/yearly) tables, wrapped text and repeating headers; no ReportLab. The Android document picker must be functional. PDF export requires the Android device and has not been run here. No photographs, credentials or hashes are exported. The roster export/import features remain separate and unchanged.

## Counting policy — important

- P = actual recorded sign-in on a calendar date, including weekends. One registration per employee/day. Date/time is local to the tablet. No hours are calculated.
- M = no sign-in on a **completed Monday–Friday** date, on or after the currently active employee's earliest recorded attendance. It is a provisional missing-sign-in count, not proof of absence. Holidays, vacation, leave, remote work, employment start/end dates and historical status changes are not known to v0.1.5. Do not use M alone for discipline, payroll or official absence determinations.
- W = weekend without a sign-in; T = today without a sign-in (not yet missing); F = future (not counted); ? = unknown eligibility (e.g., before the employee's first recorded attendance or inactive employee). N/A = missing count is not established or period is wholly future. Employees who never registered do not get fabricated absences. Current roster status is applied conservatively: inactive employees' past sign-ins remain visible; missing counts are not inferred. Active employees with past gaps may still have been on leave or inactive then. Future-dated attendance due to clock errors is excluded until the date arrives.
- Monthly totals cover the selected calendar month; year totals in the monthly and yearly views cover the entire selected year up to the device's as-of date (full past years). Yearly month cells show present/missing. Report names use the current roster except daily signed-in rows, which show the name captured at registration. Historical records are not rewritten.
- The Counting rules button shows this policy. If verified absence, holiday or employee eligibility reporting is required later, add a company work calendar and leave/employment history rather than reinterpreting missing sign-ins.

## Apply v0.1.5 to the working v0.1.4 source (recommended)

Download the ZIP to your Linux home directory, then:

```bash
cd ~
mkdir -p EMA_Update_015
unzip EMA_Attendance_Lite_v0.1.5.zip -d EMA_Update_015
python3 ~/EMA_Update_015/EMA_Attendance_Lite/update_existing.py ~/EMA_Attendance_Lite
cd ~/EMA_Attendance_Lite
source .venv/bin/activate
python -m unittest discover -s tests -v
export ANDROID_HOME="$HOME/.buildozer/android/platform/android-sdk"
export ANDROID_SDK_ROOT="$ANDROID_HOME"
export PATH="$ANDROID_HOME/build-tools/36.0.0:$ANDROID_HOME/platform-tools:$PATH"
set -o pipefail
buildozer -v android debug 2>&1 | tee ~/EMA_015_build.log
```

The updater checks the package identity and source version, saves timestamped backups outside the project and modifies only the UI/Java bridge, reporting module/tests, README and the version in the existing spec. It does not replace store.py, kiosk_input.py, the logo, .venv, .buildozer, SDK, NDK, signing key or pinned p4a settings. If buildozer.spec is missing, find the actual working project or restore the verified working spec; do not run buildozer init. The supplied standalone spec is for fresh builds only.

Back up tablet data securely before installation. Install the generated APK with `adb install -r` using the existing package identity and signing key. Never uninstall or clear app data to force an upgrade. Retain the known-working v0.1.4 APK and source backup. The SQLite schema is unchanged; the report module reads existing data without writing it.

## Tablet acceptance tests for this release

1. Confirm 1/2/3 step labels, numeric/ABC keypad, masked PIN, gray/green camera states, right-side-up photo, duplicate rejection and admin login.
2. Open Reports, select a date using the calendar, navigate across month/year boundaries, review photos and export both formats. Confirm system picker works, PDFs open and every row appears across page breaks. Verify file contents are private and correct.
3. Select a month with known registrations, including a weekend sign-in. Check P, M, W, T, F and unknown eligibility, leap day, counts and horizontally scrolling totals. Select a prior year and current year; verify annual totals equal monthly subtotals for the same as-of date. Check inactive and never-signed-in employees. Test multi-page exports (all rows, not just the 12 visible employee rows).
4. Verify report timeout, report export cancellation, photo popup closing, and existing roster CSV import/export and deletion safeguards. Use authorized fictional test accounts only.

## Previous release notes

## Changes in 0.1.4 — Dedicated landscape employee keypad

The employee attendance screen now uses a dark two-column touchscreen layout with the original EMA logo in the header, a date/time display, selectable ID and masked PIN fields, an integrated keypad, a green Continue to Photograph action, Clear entry, a status area and Administrator access. There are no Kivy TextInput widgets on this screen, so the Fire OS keyboard is not requested for employee ID or PIN entry. Administrator text fields continue using the standard keyboard.

1. The ID field is initially selected (light blue). Tap digits on the built-in keypad for numeric IDs, including leading zeroes. For IDs such as EMA001, tap ABC / - _ to select the letter/symbol keypad, enter EMA, tap 123 / Numbers, then enter 001. All supported ID characters A–Z, 0–9, hyphen and underscore are available. The ID limit remains 30 characters.
2. Tap the PIN field. The keypad automatically switches to numbers and the letter-mode button is disabled. Enter a 6–12 digit PIN. The displayed PIN is masked. Clear and Del affect the selected field; Clear entry resets both fields and selects ID again. The green Continue to Photograph button becomes available once ID and PIN length requirements are satisfied.
3. Continue to Photograph verifies credentials, clears the raw PIN from the entry state, and preserves the existing duplicate check and permission handling. The native camera dialog retains the original image correction and capture logic. Its Capture & Sign In button is dark green #15803D with white lettering, darker green #166534 when pressed, and gray #757575 when disabled during initialization and capture. Cancel still records nothing. After the camera flow both fields are reset for the next employee. Pending camera requests block entry controls.
4. The administrator dashboard and the existing employee management, guarded deletion, photo orientation settings, roster CSV import/export, attendance reports and database code remain unchanged. This is a kiosk-style layout, not OS-level lock-task mode. No new dependencies or permissions are required.

## Changes in 0.1.3 — Employee roster import and export

Administrator > Manage employees has Import employees (CSV) and Export employees (CSV). Export opens the Android document picker, with suggested filename `EMA_Employees.csv`. Choose Downloads or another approved local destination. It contains `employee_id,name,active` only (including inactive employees), encoded UTF-8 with BOM for Excel. No PINs, PIN hashes, photographs or attendance records are included. On Fire OS, the system picker must be installed and functional. No additional storage permissions or Python dependencies are required.

Edit the file in Notepad++ or Excel. For new employees or existing PIN resets add a `pin` column. Use UTF-8 CSV, comma separators, proper CSV quoting, unique employee IDs, 1 for active and 0 for inactive. Employee IDs and PINs must be treated as text in Excel to preserve leading zeroes. IDs are normalized to uppercase; 6–12 digit PINs are required for new employees. Blank PIN retains the existing PIN; providing a PIN resets it. Omitted employee IDs are left untouched. The import cannot delete employees or attendance records. A leading apostrophe protects spreadsheet formula-like IDs/names on export; import reverses this escaping. Literal leading apostrophes are doubled by export and restored on import; retain these escapes when editing the raw CSV.

Example (fictional credentials, do not use these PINs in production):

```csv
employee_id,name,active,pin
EMA001,Example Employee,1,
EMA002,New Employee,1,004827
```

EMA001 must already exist if its PIN is blank. A header-only template is provided as `employee_import_template.csv`. Add real authorized records locally; never send actual PIN files through chat/email. The CSV may contain plaintext PINs if you add the optional column. Limit access, distribute PINs privately and remove temporary copies when no longer required under company policy. The app briefly copies the selected file into its private storage, deletes the temporary file after reading (or at next launch after interruption), and hashes supplied PINs when committing. Deletion is not forensic erasure. Export is not a database backup or a means of transferring existing PINs to a blank database.

To import: open Manage employees > Import employees (CSV) > Choose CSV file, select a file, review the counts (new, updated, unchanged, PIN resets, deactivated), then Apply employee changes. Cancel leaves the database untouched. Invalid rows, duplicate IDs, missing PINs for new employees, unexpected columns and files larger than 1 MiB or 1000 employee rows are rejected. All changes commit in one SQLite transaction; any failure rolls back. Existing attendance names, timestamps and photos are preserved. A file picker left open beyond the administrator session timeout requires re-authentication. No network connection is required.

The v0.1.3 release supported upgrades from 0.1.1 or 0.1.2. The v0.1.5 updater targets a working v0.1.4 source project; see the instructions above. The original photo correction and guarded deletion remain present. Test with fictional records on the tablet before deploying.

## Changes in 0.1.2

- Camera JPEGs are decoded, transformed according to EXIF orientation, then re-encoded with corrected pixels. If EXIF has no transform (normal, undefined or missing), the Fire HD 8 fallback applies a 180-degree rotation by default. Administrator > Camera orientation settings can disable the fallback if test photos show it is unnecessary. No new Python dependencies; uses Android framework APIs. Preview orientation logic is unchanged. Previously stored photos are not modified. Physical orientation must be verified on the tablet in both supported landscape directions.
- Administrator > Manage employees > select employee > Delete employee. A confirmation is required. Permanent roster deletion is permitted only if there are no attendance records. If history exists, deactivate the employee instead. No attendance or photograph deletion is performed. The check and deletion are atomic and foreign keys remain enforced.
- Existing database schema and application package ID are unchanged. The camera setting uses the existing settings table.

## Branding update (0.1.1)

The original supplied EMA logo is bundled as `assets/ema_logo.png` (184 × 47 px, converted from WebP without resizing). A shared Kivy header places it on the upper left of every main application screen. The attendance photograph review popup and native front-camera capture dialog also include the logo. System-controlled Android permission and file-picker screens cannot be branded by this application. No attendance data, authentication rules or report schema changed. To update an existing Lite installation, compile with the same package identifier and signing key, then install with `adb install -r`. Do not uninstall or clear app data to resolve signing conflicts; this could destroy stored attendance records. The PNG is included by the existing `source.include_exts` setting.

## Build on Ubuntu 22.04/24.04 (or WSL2 in a Linux home directory)

Follow the current Buildozer installation instructions for your Ubuntu release: https://buildozer.readthedocs.io/en/stable/installation.html . Use Python 3.11 or 3.12 and JDK 17 for this build. Example prerequisites (Ubuntu 24.04):

```bash
sudo apt update
sudo apt install -y git zip unzip openjdk-17-jdk python3-pip python3-venv \
  autoconf libtool pkg-config zlib1g-dev libncurses-dev cmake libffi-dev libssl-dev adb
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip setuptools wheel
python -m pip install buildozer 'Cython==0.29.34'
python -m unittest discover -s tests -v
buildozer -v android debug
```

Run these commands from the extracted project directory, not `/mnt/c` on WSL. The specification builds arm64-v8a and armeabi-v7a; SDK target 36, minimum API 26, NDK r29 and p4a develop in the supplied standalone spec. For an existing working build, use update_existing.py to preserve your actual toolchain settings. Target SDK can be higher than device OS; minimum SDK governs installability. The build toolchain has not been executed here, and upstream dependencies are not locked. If your installed toolchain uses a different supported NDK or Java version, follow its documented recommendations. APK appears in `bin/` after successful compilation.

## Install on Fire tablet

1. Enable Developer Options on the tablet by tapping the serial number repeatedly in Settings > Device Options > About Fire Tablet (wording varies). Enable USB debugging and connect with a data-capable USB cable. Approve the computer's debugging prompt. Use Windows platform-tools if WSL cannot see USB devices.
2. Run `adb devices` and confirm the tablet is listed as `device`, not `unauthorized`. Run `adb shell getprop ro.product.cpu.abilist` to check device ABIs.
3. Run `adb install -r bin/<actual-apk-filename>.apk` (substitute the actual filename). On Windows, copy the APK to a Windows-accessible folder and run the Windows adb executable. Alternatively install from a trusted local APK using Fire OS's per-app install permission. Disable USB debugging and any temporary sideload permissions after installation.
4. Launch EMA Attendance Lite. Set a new administrator password (at least 12 characters). In Administrator > Manage employees, add each employee ID, name and unique 6–12 digit PIN. Select an existing employee and choose Delete employee to remove a roster entry with no sign-ins. Confirm the permanent deletion. Employees with attendance history cannot be deleted; deactivate them instead.
5. Return to sign-in. Set correct tablet time zone and automatic clock before deployment. Enter employee ID and PIN using the integrated keypad, continue, allow camera permission, frame the photograph and tap Capture & sign in. A second registration for the same employee/local date is rejected. The recorded timestamp is the captured JPEG file's completion time (typically immediately after capture), with local UTC offset.
6. Under Administrator > Reports, select Daily, Monthly or Yearly, navigate using the calendar and month/year buttons, and export the selected report. In the daily table, swipe sideways to View photo and tap it. CSV and PDF exports open the system document picker; choose an authorized local destination. If Fire OS does not supply a compatible picker, the app reports an error. Daily CSV/PDF contain timestamps and photo availability, not the photos themselves. Monthly and yearly reports contain counts, not timestamps or photos.

## Acceptance checklist — use test accounts only before rollout

- Confirm logo is visible and legible on setup, sign-in, admin authentication, dashboard, employee management, reports, photo review and native camera capture. Check landscape layout and verify that system dialogs are unaffected.
- Cold launch, relaunch, reboot; no startup crash. Test landscape layout, the integrated keypad without a system keyboard, administrator keyboard and scrolling.
- Verify camera permission denied and later granted, front rather than rear camera, image orientation and legibility, cancellation without attendance entry, repeat captures by different users.
- Verify incorrect PIN, inactive employee, duplicate same day, sign-in on different date, airplane mode, and persistence across restarts.
- Verify daily and monthly report counts, historical dates, view photograph, CSV export and Excel opening; no image files in shared storage.
- Verify administrator password protection and timeout (3 minutes from last administrator navigation/action; screen lock on pause except pending file picker), correct time zone and no unauthorized access to reports.
- Test interrupted camera capture, tablet sleep, low storage and export cancellation; confirm no successful registration without photograph. For crash diagnostics run `adb logcat -c`, launch app, reproduce, then `adb logcat -d > attendance-logcat.txt`. Inspect AndroidRuntime and Python tracebacks. Do not share real employee information in logs.

## Storage, limitations and production hardening

Database `attendance.sqlite3` resides in Kivy's app-private user data directory. Photos are JPEG BLOBs in the same database; attendance and photo are committed together. PINs/passwords are salted PBKDF2 hashes. The app requests CAMERA only, disables Android backup in the build configuration and uses secure window flags. These measures are not a substitute for encrypted database storage or device management. No app-level database encryption, automated photo retention, NAS synchronization, database restore workflow, managed kiosk/lock task mode, audit trail, password recovery, or release signing is included. CSV exports are plaintext and omit photos. The temporary files are removed after capture/export or on next startup; deleting them is not a guarantee of forensic erasure. No protection against deliberate device clock changes; use managed device settings and review timestamps. PIN throttling is in-memory only and resets on restart. The legacy native Camera API is selected for a small dependency footprint; actual Fire hardware behavior is unverified.

Before collecting employee photos, obtain company authorization, provide clear notice, set a documented retention/deletion policy and a restricted backup/restore process, and use a managed, encrypted, physically secured tablet. Do not interpret missing sign-ins as absences without work schedules, leave and remote work records. Reports list recorded attendance, not hours worked. The pilot has no true kiosk enforcement. Uninstalling or clearing app data can permanently remove attendance records and photos. Do not use as the sole official attendance record until retention, backups and access controls are approved and tested. Build a signed release for production; do not use debug APK for real employee records.

## Verification performed here

For v0.1.5, Python source syntax checks and 32 local unit tests (15 existing database tests, 7 keypad-state tests and 10 calendar-report tests) for authentication, administrator password, uniqueness, report periods, photo storage, CSV formula escaping, guarded deletion, camera settings persistence, CSV roster validation, credential exclusion, PIN preservation/reset, formula escaping, and atomic import rollback passed. The JPEG unit fixture tests marker validation only, not image decoding. Android build, Java compilation, camera preview, permissions, Fire OS UI and document-picker import/export and UI layout are not tested here.
