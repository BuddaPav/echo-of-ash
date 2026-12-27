# Запуск ЭХО ПЕПЛА v5

## Вариант A — Pydroid 3 (быстрый старт, без сборки)
1. Установи Pydroid 3 из Google Play (включи Pip-инсталлятор и Pydroid repository plugin).
2. В Pydroid: Pip → Install → `kivy`.
3. Скопируй все файлы из этой папки в одну директорию на телефоне, например `/storage/emulated/0/echo_v5/`.
4. Распакуй `echo_sprites_v1.zip` в поддиректорию `assets/` той же папки (должно получиться `assets/manifest.json` и PNG).
5. Открой в Pydroid `main_v5.py` → ▶.

Пути: сейв `save.json` создаётся рядом с `main_v5.py`; музыка кэшируется в `cache/`.

## Вариант B — сборка APK (Linux/WSL2)
```
pip install buildozer cython==0.29.33
cd <папка с проектом>          # здесь лежат main_v5.py и buildozer.spec
buildozer android debug        # первый запуск качает NDK/JDK (~8 ГБ, нужно время)
```
Готовый APK появится в `bin/`. Устанавливай через «Установить из файла».
Для release: `buildozer android release` + свой ключ подписи.

## Что обязательного рядом с main_v5.py
- data_content.py, models.py, combat.py, balance.py, economy.py, events.py,
  i18n.py, ui_def.py, ui_kivy.py, mini_run.py, story.py, sound.py, assets.py
- assets/ (распакованный echo_sprites_v1.zip) — без него игра работает, но без спрайтов
- buildozer.spec — только для сборки APK

## Запуск тестов (по желанию)
`python tests.py && python test_ui.py && python test_extra.py && python test_adversarial.py && python test_sound.py && python test_entry.py && python test_assets.py && python test_content.py && python test_settings.py && python test_l10n.py && python test_qa.py`
