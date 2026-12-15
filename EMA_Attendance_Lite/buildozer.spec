[app]
title = EMA Attendance Lite
package.name = attendance
package.domain = com.ema.lite
source.dir = .
source.include_exts = py,kv,png,jpg,atlas
source.exclude_dirs = tests,android_src,.venv,bin,.buildozer
version = 0.1.5
requirements = python3,kivy,pyjnius,android
orientation = landscape
fullscreen = 0
android.permissions = CAMERA
android.api = 36
android.minapi = 26
android.ndk = 29
p4a.branch = develop
p4a.commit = 9205f9f4
android.archs = arm64-v8a, armeabi-v7a
android.add_src = android_src
android.allow_backup = False
android.accept_sdk_license = True
[buildozer]
log_level = 2
warn_on_root = 1
