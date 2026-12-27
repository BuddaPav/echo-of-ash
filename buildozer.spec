[app]
title = Echo of Ash
package.name = echoofash
package.domain = org.echoofash.game
source.dir = .
source.include_exts = py,png,jpg,kv,atlas,json,wav,ttf
version = 1.0
requirements = python3,kivy==2.3.0,android
orientation = portrait
fullscreen = 1
android.api = 31
android.minapi = 24
android.archs = arm64-v8a,armeabi-v7a
android.allow_backup = True
android.permissions = VIBRATE
presplash.filename = %(source.dir)s/assets/presplash.png
icon.filename = %(source.dir)s/assets/icon.png
source.filename = main_v5.py
source.exclude_patterns = test_*.py,fake_kivy.py

[buildozer]
log_level = 2
warn_on_root = 1
