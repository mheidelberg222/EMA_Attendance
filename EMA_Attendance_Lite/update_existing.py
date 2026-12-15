"""Apply the 0.1.3 source update without resetting a working Android toolchain."""
import argparse
from datetime import datetime
from pathlib import Path
import re
import shutil

FILES = ('main.py', 'store.py', 'android_src/com/ema/attendance/NativeBridge.java',
         'tests/test_store.py', 'tests/__init__.py', 'README.md', 'employee_import_template.csv')

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('project', type=Path)
    args = parser.parse_args()
    source = Path(__file__).resolve().parent
    target = args.project.expanduser().resolve()
    if source == target:
        parser.error('Extract the update into a separate staging directory first.')
    spec = target / 'buildozer.spec'
    for name in ('buildozer.spec', 'main.py', 'store.py', FILES[2], 'assets/ema_logo.png'):
        if not (target / name).is_file(): parser.error(f'Missing target file: {name}')
    old = spec.read_text(encoding='utf-8')
    if not re.search(r'^\s*package\.name\s*=\s*attendance\s*$', old, re.M) or not re.search(r'^\s*package\.domain\s*=\s*com\.ema\.lite\s*$', old, re.M):
        parser.error('Unexpected package identity. Do not overwrite a different project.')
    pattern = r'(?m)^(\s*version\s*=\s*)0\.1\.[12]([ \t]*)$'
    new, count = re.subn(pattern, r'\g<1>0.1.3\2', old)
    if count != 1: parser.error('Expected exactly one version = 0.1.1 or 0.1.2 setting; inspect your spec manually.')
    for name in FILES:
        if not (source/name).is_file(): parser.error(f'Missing update file: {name}')
    backup = target.parent / (target.name + '_source_backup_' + datetime.now().strftime('%Y%m%d_%H%M%S_%f'))
    backup.mkdir()
    for name in (*FILES, 'buildozer.spec'):
        src = target/name
        if src.exists():
            dst = backup/name; dst.parent.mkdir(parents=True, exist_ok=True); shutil.copy2(src,dst)
    for name in FILES:
        dst = target/name; dst.parent.mkdir(parents=True,exist_ok=True); shutil.copy2(source/name,dst)
    spec.write_text(new, encoding='utf-8')
    print(f'Updated {target} to 0.1.3. Original source/config backup: {backup}')
    print('Existing build toolchain and app identity preserved. Run unit tests and rebuild.')

if __name__ == '__main__': main()
