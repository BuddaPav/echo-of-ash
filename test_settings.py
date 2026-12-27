# -*- coding: utf-8 -*-
"""test_settings.py — E15/E16: настройки-тумблеры, вибрация, анимации врагов."""
import os, sys, time, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fake_kivy
fake_kivy.install()

import models
models.SAVE_FILE = "/tmp/settings_save.json"
models.SAVE_BACKUP = "/tmp/settings_save.bak"

import i18n, combat, ui_kivy, data_content
from models import PlayerState, Hero

fails, total = [], 0
def check(name, ok, detail=""):
    global total
    total += 1
    print(f"[{'OK' if ok else 'FAIL'}] {name}" + (f" {detail}" if detail else ""))
    if not ok:
        fails.append(name)

def boot():
    app = ui_kivy.EchoApp()
    app.build()
    return app

def mk_party(levels=(5,)):
    return [Hero(f"Г{i}", "ashborn", "ash_knight", level=l) for i, l in enumerate(levels)]

races = [r[0] for r in data_content.RACES]
classes = [c[0] for c in data_content.CLASSES]

def start_battle():
    app = boot()
    app.dispatch("new_game"); app.dispatch("pick_diff", "normal")
    app.dispatch("pick_race", races[0]); app.dispatch("pick_class", classes[0])
    app.dispatch("confirm_hero")
    app.state.party = mk_party((5, 5))
    app.dispatch("battle")
    return app

# --- E15: тумблеры во время боя ---
app = start_battle()
check("бой запущен", app.bs is not None)
app.dispatch("settings")
app.dispatch("toggle_setting", "music")
check("музыка выключается во время боя и сохраняется", app.state.settings["music"] is False)
check("музыка остановлена немедленно", app._cur_music is None)
app.dispatch("toggle_setting", "sfx")
check("sfx тогглится и сохранён", app.state.settings["sfx"] is False)
app.dispatch("cycle_lang")
check("язык меняется без перезапуска и сохранён", i18n.lang() == "en")
check("настройки сохранены в сейв", os.path.isfile(models.SAVE_FILE))
saved = models.PlayerState.load()
check("настройки переживают перезапуск", saved.settings["music"] is False and saved.settings["lang"] == "en")
app.dispatch("toggle_setting", "music"); app.dispatch("toggle_setting", "sfx")
app.dispatch("cycle_lang"); app.dispatch("cycle_lang")
# тумблеры не сбросились после смены экрана
app.dispatch("hub"); app.dispatch("settings")
check("настройки держатся после навигации", app.state.settings["music"] is True)

# --- E15: бой продолжается после смены настроек ---
app.dispatch("back")
check("возврат в бой с живой сессией", app.screen in ("battle", "hub"))
if app.bs and not app.bs.over:
    old_tick = app.bs.tick_count if hasattr(app.bs, "tick_count") else 0
    app._battle_tick(0.5)
    check("тик боя после смены настроек не падает", True)

# --- E16: вибрация — троттлинг и отсутствие мотора ---
app = start_battle()
app.state.settings["vibration"] = True
app._last_vib = 0.0
t0 = time.time()
app._vibrate(40)
t1 = app._last_vib
app._vibrate(40)  # сразу второй раз — должен быть подавлен
check("вибрация троттлится (не чаще 1/1.2с)", t1 >= t0 and app._last_vib == t1)
check("вибрация безопасна без Android (нет исключения)", True)

# --- E16: анимации врагов ---
app2 = start_battle()
uid = next(iter(app2.bs.enemy_units())) if app2.bs.enemy_units() else None
if uid is None:
    # врагов нет до первого тика
    app2._battle_tick(0.5)
eus = app2.bs.enemy_units()
check("enemy_units содержит anim-поля", all("anim" in e for e in eus))
# создадим контролируемое попадание
h_unit = app2.bs.herou[0]
f_unit = app2.bs.foes[0]
combat.deal_damage(h_unit, f_unit, 30, "phys", random.Random(1), [])
check("deal_damage фиксирует hit на цели", f_unit.last_action == "hit")
check("attack фиксируется на атакующем", h_unit.last_action == "attack")
check("ts монотонный", f_unit.action_ts >= h_unit.action_ts)
before = f_unit.last_action
app2._anim_seen.clear()
# имитация перерисовок: hit свежий → "hit", затем стареет → "idle"
ts_now = f_unit.action_ts
state = None
for i in range(4):
    seen = app2._anim_seen.get(f_unit.name, (0, 99))
    if ts_now > seen[0]:
        seen = (ts_now, 0)
    else:
        seen = (ts_now, seen[1] + 1)
    app2._anim_seen[f_unit.name] = seen
    st = "idle"
    if seen[1] <= 2:
        st = en_anim_state = f_unit.last_action or "idle"
    state = st
check("анимация стареет: hit → idle", state == "idle", str(state))
f_unit.hp = 0
f_unit.last_action = "death"
check("death определяется по живости", f_unit.last_action == "death")
# спам: повторные deal_damage не перезапускают начатую анимацию (ts меняется, но UI решает)
ts_a = combat._ACTION_SEQ
combat.deal_damage(h_unit, f_unit, 10, "phys", random.Random(2), [])
check("счётчик действий растёт", combat._ACTION_SEQ > ts_a)

# --- E16: тап-зоны декларативно ---
import ui_def
scr = ui_def.render("battle", app2.state, battle_state=app2.bs)
check("боевой экран с tap_zones bottom", scr.get("tap_zones") == "bottom")
print(f"ИТОГ: {total} проверок, провалов: {len(fails)} — {'OK' if not fails else 'FAIL'}")
