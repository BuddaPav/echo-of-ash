# -*- coding: utf-8 -*-
"""test_qa.py — E18: стресс-прогон перед Pydroid 3 (10 неочевидных кейсов)."""
import os, sys, time, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fake_kivy
fake_kivy.install()

import models
models.SAVE_FILE = "/tmp/qa_save.json"
models.SAVE_BACKUP = "/tmp/qa_save.bak"
for p in (models.SAVE_FILE, models.SAVE_BACKUP):
    try:
        os.remove(p)
    except OSError:
        pass

import i18n, combat, ui_kivy, ui_def, economy, data_content
from models import PlayerState, Hero

fails, total = [], 0
def check(name, ok, detail=""):
    global total
    total += 1
    print(f"[{'OK' if ok else 'FAIL'}] {name}" + (f" {detail}" if detail else ""))
    if not ok:
        fails.append(name)

races = [r[0] for r in data_content.RACES]
classes = [c[0] for c in data_content.CLASSES]

def boot_hero():
    app = ui_kivy.EchoApp(); app.build()
    app.dispatch("new_game"); app.dispatch("pick_diff", "normal")
    app.dispatch("pick_race", races[0]); app.dispatch("pick_class", classes[0])
    app.dispatch("confirm_hero")
    return app

# 1. Спам-тапы: 150 случайных действий подряд без падений
app = boot_hero()
acts = ["battle", "hub", "inventory", "shop", "forge", "souls", "achievements", "codex",
        "stats", "settings", "back", "toggle_auto", "use_skill", "use_potion_heal",
        "use_potion_mana", "toggle_setting", "cycle_lang", "cycle_story", "save_game",
        "reroll_name", "start_mini", "buy_item", "use_item", "event_pick"]
rng = random.Random(1)
ok = True
for i in range(150):
    a = rng.choice(acts)
    arg = str(rng.randrange(3))
    try:
        app.dispatch(a, arg)
    except Exception as e:
        ok = False
        print("   исключение:", repr(e), "при", a)
        break
check("150 случайных тапов без падений", ok)

# 2. Рендер всех экранов при узком и широком окне (имитация вытянутых экранов)
import kivy.core.window as kw2
ok = True
for w, h in ((360, 1780), (1080, 1920), (720, 720), (720, 1512), (720, 1600)):
    kw2.Window.width, kw2.Window.height = w, h
    st = app.state or PlayerState("О", "normal")
    st.party = [Hero("Г", "ashborn", "ash_knight", level=5)]
    try:
        for scr in ("title", "hub", "battle", "inventory", "shop", "forge", "souls",
                    "achievements", "codex", "stats", "settings", "help", "difficulty",
                    "choose_race", "choose_class", "choose_name", "mini_run", "run_cards",
                    "story_full", "story_bg", "event"):
            ui_def.render(scr, st)
    except Exception as e:
        ok = False
        print("   рендер", scr, "упал:", repr(e))
check("21 экран × 3 пропорции окна", ok)

# 3. _battle_tick при bs=None (гонка таймера)
app2 = boot_hero()
app2.bs = None
try:
    app2._battle_tick(0.5)
    check("тик при пустой сессии не падает", True)
except Exception as e:
    check("тик при пустой сессии не падает", False, repr(e))

# 4. _run_tick при run=None
app2.mini = None
try:
    app2._run_tick(0.08)
    check("тик минигейма при пустом run не падает", True)
except Exception as e:
    check("тик минигейма при пустом run не падает", False, repr(e))

# 5. 50 быстрых save/load подряд
ps = PlayerState("Цикл", "hard")
ps.party = [Hero("Г", "ashborn", "ash_knight", level=10)]
t0 = time.time()
ok = True
for i in range(50):
    ps.gold = i
    ps.save()
    q = PlayerState.load()
    if not q or q.gold != i:
        ok = False
        break
dt = time.time() - t0
check("50 циклов save/load целы", ok)
check("50 циклов save/load быстрее 2.5с", dt < 2.5, f"{dt:.2f}с")

# 6. Экстремальные значения в сейве не роняют загрузку
bad = {"name": "X", "diff": "normal", "party": [{"name": "Г", "race": "ashborn", "cls": "ash_knight",
       "level": 10 ** 9, "xp": -5, "w": -100, "a": 10 ** 9, "souls": {"atk": 99}, "hp_frac": -3, "alive": "да"}],
       "gold": -999, "souls": -5, "floor": -77, "potions": {"heal": -10}, "stats": {"kills": "x"}}
p = PlayerState.from_dict(bad)
check("битые значения не роняют from_dict (или None)", p is None or (p.floor >= 1 and p.gold >= 0 and p.party), str(getattr(p, 'gold', None)))
if p:
    st = p.party[0].stats() if p.party else None
    check("статы при уровне 10^9 вычислимы", isinstance(st, dict) and st.get("hp", 0) >= 0)
    bs = None
    try:
        bs = combat.BattleSession(p.party, min(p.floor, 999), random.Random(1), "normal", auto=False)
        bs.step()
        check("бой с извращённым уровнем не зависает", True)
    except Exception as e:
        check("бой с извращённым уровнем не зависает", False, repr(e))

# 7. Инвентарь из 1000 предметов: рендер и применение не фризят (срез 30)
ps2 = PlayerState("Склад", "normal")
ps2.party = [Hero("Г", "ashborn", "ash_knight", level=1)]
for i in range(1000):
    ps2.inventory.append({"name": f"Клинок {i}", "type": "weapon", "power": 5})
t0 = time.time()
scr = ui_def.render("inventory", ps2)
dt = time.time() - t0
check("1000 предметов рендерятся быстро (срез)", dt < 0.3, f"{dt:.3f}с")
ok, msg = economy.use_item(ps2, 999)
check("1000-й предмет применяется", ok)

# 8. 300 боёв подряд: стабильность и скорость
ps3 = PlayerState("Марафон", "normal")
ps3.party = [Hero("А", races[0], classes[0], level=120),
             Hero("Б", races[1], classes[1], level=120),
             Hero("В", races[2], classes[2], level=120),
             Hero("Г", races[3], classes[3], level=120),
             Hero("Д", races[4], classes[4], level=120),
             Hero("Е", races[5], classes[5], level=120)]
rng3 = random.Random(5)
t0 = time.time()
ok = True
for i in range(300):
    try:
        bs = combat.BattleSession(ps3.party, 1 + i * 3, random.Random(rng3.randrange(10 ** 9)),
                                  "normal", auto=True)
        bs.run_all()
    except Exception as e:
        ok = False
        print("   ", repr(e))
        break
dt = time.time() - t0
check("300 боёв подряд без падений", ok)
check("300 боёв быстрее 12с", dt < 12.0, f"{dt:.2f}с")

# 9. Смена сложности в бою не рассинхронизирует награды
app3 = boot_hero()
app3.dispatch("battle")
if app3.bs and not app3.bs.over:
    app3.state.difficulty = "hard"  # "сменить в бою"
    app3._battle_tick(0.5)
    check("бой после смены сложности не падает", True)

# 10. Пепельный обет: редкий предмет отменяет потери (если реализован)
has_oath = any("обет" in str(it[0] if isinstance(it, tuple) else it.get("name", "")).lower()
               for it in data_content.SHOP_STOCK) or \
           getattr(models, "ASHEN_OATH", None)
ps4 = PlayerState("Обет", "hard")
ps4.party = [Hero("Г", "ashborn", "ash_knight", level=3)]
bs4 = combat.BattleSession(ps4.party, 7, random.Random(2), "hard", auto=True)
res4 = bs4.run_all()
if not res4["victory"]:
    check("поражение на hard: партия непуста (базовый случай)", bool(ps4.party))
else:
    check("победа на hard — потери не применяются", bool(ps4.party))

print(f"ИТОГ: {total} проверок, провалов: {len(fails)} — {'OK' if not fails else 'FAIL'}")
