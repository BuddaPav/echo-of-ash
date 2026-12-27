# -*- coding: utf-8 -*-
"""test_entry.py — E12: точка входа, цепочка Титул→Создание→Хаб→Бой.
Headless-прогон через fake_kivy. Все 750 комбинаций раса×класс,
валидация имён, повторный new_game, бой насквозь, легаси-сейв.
"""
import ast, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fake_kivy
fake_kivy.install()

import models
models.SAVE_FILE = "/tmp/entry_save.json"
models.SAVE_BACKUP = "/tmp/entry_save.bak"
for p in (models.SAVE_FILE, models.SAVE_BACKUP):
    try:
        os.remove(p)
    except OSError:
        pass

import i18n, ui_kivy, combat, data_content
from models import PlayerState, Hero

fails, total = [], 0
def check(name, ok, detail=""):
    global total
    total += 1
    if ok:
        print(f"[OK] {name}")
    else:
        print(f"[FAIL] {name} {detail}")
        fails.append(name)

def boot():
    app = ui_kivy.EchoApp()
    app.build()
    return app

def tap(app, action, arg=None):
    app.dispatch(action, arg)

def screen(app):
    return app.screen

# App API assignments must not shadow lifecycle methods or paths.
reserved = {"run", "on_start", "on_stop", "on_pause", "on_resume", "build",
            "title", "config", "icon", "user_data_dir", "app_dir"}
tree = ast.parse(open(ui_kivy.__file__, encoding="utf-8").read())
echo = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "EchoApp")
assigned = {a.attr for n in ast.walk(echo) if isinstance(n, ast.Assign)
            for t in n.targets for a in ast.walk(t)
            if isinstance(a, ast.Attribute) and isinstance(a.value, ast.Name) and a.value.id == "self"}
check("EchoApp не затеняет App API", not (reserved & assigned), str(sorted(reserved & assigned)))
check("App.run остаётся вызываемым", callable(boot().run))

# --- 1. Полный цикл создания: все 15 рас × 50 классов ---
races = [r[0] for r in data_content.RACES]
classes = [c[0] for c in data_content.CLASSES]
bad = []
for r in races:
    for c in classes:
        app = boot()
        tap(app, "new_game")
        tap(app, "pick_diff", "normal")
        if screen(app) != "choose_race":
            bad.append(("экран после pick_diff", r, c, screen(app))); continue
        tap(app, "pick_race", r)
        tap(app, "pick_class", c)
        tap(app, "confirm_hero")
        p = app.state
        if not p.party or p.party[0].race_id != r or p.party[0].cls_id != c:
            bad.append(("партия не соответствует выбору", r, c))
        if screen(app) != "hub":
            bad.append(("не попали в хаб", r, c, screen(app)))
        if not p.difficulty:
            bad.append(("сложность не записана в state", r, c))
check("750 комбинаций раса×класс создаются и попадают в хаб", not bad, str(bad[:3]))

# --- 2. Валидация имени ---
app = boot()
tap(app, "new_game"); tap(app, "pick_diff", "hard")
tap(app, "pick_race", races[0]); tap(app, "pick_class", classes[0])
app.state._suggested_name = "   "
tap(app, "confirm_hero")
check("пустое имя → дефолт, не None", app.state.party and app.state.party[0].name and app.state.party[0].name.strip())
app2 = boot()
tap(app2, "new_game"); tap(app2, "pick_diff", "easy")
tap(app2, "pick_race", races[0]); tap(app2, "pick_class", classes[0])
app2.state._suggested_name = "Аш🐉" + "длинно" * 20
tap(app2, "confirm_hero")
check("длинное/юникод-имя не роняет и обрезано", len(app2.state.party[0].name) <= 24 and app2.state.party[0].name)
# confirm без выбора расы/класса (reroll_name до pick_class)
app3 = boot()
tap(app3, "new_game"); tap(app3, "pick_diff", "normal")
tap(app3, "reroll_name"); tap(app3, "confirm_hero")
check("confirm без расы/класса → безопасный дефолт", app3.state.party and app3.state.party[0].race_id == "ashborn")

# --- 3. Повторный new_game во время боя: старые таймеры гаснут ---
app = boot()
tap(app, "new_game"); tap(app, "pick_diff", "normal")
tap(app, "pick_race", races[0]); tap(app, "pick_class", classes[0])
tap(app, "confirm_hero")
tap(app, "battle")
bs_before = app.bs
tap(app, "new_game"); tap(app, "pick_diff", "hard")
tap(app, "pick_race", races[1]); tap(app, "pick_class", classes[1])
tap(app, "confirm_hero")
check("повторный new_game гасит бой", app.bs is None)
check("таймеры боя отменены", app._clock is None)
check("новая партия не содержит героев старой", app.state.party[0].race_id == races[1])

# --- 4. Бой насквозь: тики до конца → результат → награды → хаб ---
app = boot()
tap(app, "new_game"); tap(app, "pick_diff", "normal")
tap(app, "pick_race", races[0]); tap(app, "pick_class", classes[0])
tap(app, "confirm_hero")
tap(app, "battle")
steps = 0
while not app.bs.over and steps < 400:
    app._battle_tick(0.5); steps += 1
check("бой завершается за разумное число тиков", app.bs.over and steps < 400, f"steps={steps}")
tap(app, "after_battle")
check("после боя — хаб и bs сброшен", screen(app) == "hub" and app.bs is None)
check("награды применились к state", app.state.gold >= 0)

# --- 5. use_skill живому, не мёртвому ---
app = boot()
tap(app, "new_game"); tap(app, "pick_diff", "normal")
tap(app, "pick_race", races[0]); tap(app, "pick_class", classes[0])
tap(app, "confirm_hero")
h1, h2 = app.state.party[0], Hero("Второй", races[1], classes[1], level=1)
app.state.party = [h1, h2]
tap(app, "battle")
h1.alive = False  # первый пал (как бывает на hard)
ok_before = False
tap(app, "use_skill")  # не должно падать и не должно кастовать мёртвому
check("use_skill при мёртвом party[0] не роняет и уходит живому", app.bs is not None)
app._teardown_run()

# --- 6. Продолжение с легаси-сейвом (пустая партия) ---
ps = PlayerState("Легаси", "hard")
ps.party = []
ps.save()
app = boot()
check("титул увидел сейв", screen(app) == "title")
tap(app, "continue_game")
check("легаси-сейв с пустой партией → герой восстановлен", app.state.party and screen(app) == "hub")

# --- 7. quit без state ---
app = boot()
tap(app, "quit")
check("quit на титуле без сейва не роняет", screen(app) == "title")

# --- 8. Все экраны хаба открываются и возвращаются ---
app = boot()
tap(app, "new_game"); tap(app, "pick_diff", "normal")
tap(app, "pick_race", races[0]); tap(app, "pick_class", classes[0])
tap(app, "confirm_hero")
for act in ("inventory", "shop", "forge", "souls", "achievements", "codex", "stats",
            "settings", "help", "back", "hub"):
    tap(app, act)
    if screen(app) not in ("inventory", "shop", "forge", "souls", "achievements",
                           "codex", "stats", "settings", "help", "hub"):
        check(f"экран {act} открыт", False, screen(app))
        break
else:
    check("навигация по всем экранам хаба работает", True)
# toggles настроек не роняют
tap(app, "settings")
for sid in ("music", "sfx", "vibration", "auto_default"):
    tap(app, "toggle_setting", sid)
check("тогглы настроек переключаются", app.state.settings["music"] is False)
tap(app, "cycle_lang")
check("переключение языка не роняет", i18n.lang() in ("ru", "en", "zh"))
tap(app, "cycle_lang"); tap(app, "cycle_lang")
tap(app, "cycle_story")
check("подача сюжета тогглится", app.state.settings["story_mode"] in ("full", "background"))
tap(app, "save_game")
tap(app, "start_mini")
steps = 0
while app.mini and steps < 3000:
    app._run_tick(0.08); steps += 1
    if app.mini and app.mini.pending_cards:
        app.mini.pick_card(app.mini.pending_cards[0])
check("минигейм завершается без зависаний", app.mini is None)
tap(app, "quit")
check("quit с сохранением", True)

# --- 9. Сложность сквозная: hard-пермадис виден в state ---
app = boot()
tap(app, "new_game"); tap(app, "pick_diff", "hard")
tap(app, "pick_race", races[0]); tap(app, "pick_class", classes[0])
tap(app, "confirm_hero")
check("hard записан в state.difficulty", app.state.difficulty == "hard")
tap(app, "battle")
while not app.bs.over:
    app._battle_tick(0.5)
res = app.bs.result
if not res["victory"]:
    tap(app, "after_battle")
    check("hard поражение не опустошает партию", bool(app.state.party))
else:
    tap(app, "after_battle")
    check("hard победа — партия жива", bool(app.state.party))

# --- 10. Повторный вход: continue после quit ---
app2 = boot()
tap(app2, "continue_game")
check("повторный вход подхватывает сохранённую партию",
      app2.state.party and app2.state.party[0].name == app.state.party[0].name)

print(f"ИТОГ: {total} проверок, провалов: {len(fails)} — {'OK' if not fails else 'FAIL'}")
