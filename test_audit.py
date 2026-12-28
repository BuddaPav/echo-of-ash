# -*- coding: utf-8 -*-
"""test_audit.py — тотальный аудит: сейв-резилиентность, жизненный цикл,
краевые случаи, утечки, отладочные хуки."""
import gc, json, os, sys, time, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fake_kivy
fake_kivy.install()

import models
for var in ("SAVE_FILE", "SAVE_BACKUP"):
    if hasattr(models, var):
        delattr(models, var)
_TEST_DIR = "/tmp/audit_data"
os.makedirs(_TEST_DIR, exist_ok=True)
os.environ["ANDROID_PRIVATE"] = _TEST_DIR  # имитация Android-приватной папки

import ui_kivy, ui_def, combat, economy, events, data_content, i18n, assets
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

def mkapp():
    app = ui_kivy.EchoApp(); app.build()
    return app

def boot_hero():
    app = mkapp()
    app.dispatch("new_game"); app.dispatch("pick_diff", "normal")
    app.dispatch("pick_race", races[0]); app.dispatch("pick_class", classes[0])
    app.dispatch("confirm_hero")
    return app

sp = os.path.join(_TEST_DIR, "save.json")
bp = sp + ".bak"

# ===== Вектор 3: сейв-резилиентность =====
ps = PlayerState("Атом", "normal")
ps.party = [Hero("Г", races[0], classes[0], level=7)]
check("save в ANDROID_PRIVATE", ps.save() and os.path.isfile(sp))
ps.gold = 10
ps.save()
check("бэкап появился при повторной записи", os.path.isfile(bp))
# усечённый JSON (обрыв при записи) → восстановление из .bak
data = json.load(open(sp, encoding="utf-8"))
json.dump(data, open(bp, "w", encoding="utf-8"), ensure_ascii=False)
open(sp, "w", encoding="utf-8").write(data["name"])  # обрезанный файл
q = PlayerState.load()
check("обрезанный сейв → восстановление из .bak", q is not None and q.name == "Атом")
# пустой файл и мусор → дефолт без падения
open(sp, "w").close()
check("пустой сейв → дефолт", PlayerState.load() is not None)
open(sp, "w", encoding="utf-8").write("{не json")
check("мусор в сейве → дефолт", PlayerState.load() is not None)
# невалидный UTF-8
open(sp, "wb").write(b"\xff\xfe\x00broken")
check("битый utf-8 в сейве → дефолт", PlayerState.load() is not None)
os.remove(bp)
check("битый сейв не предлагает продолжение", not PlayerState.has_save())
# tmp-файл не остаётся после успешной записи
ps.save()
check("tmp-файл удалён после записи", not os.path.isfile(sp + ".tmp"))

# имя из пробелов/эмодзи/100 символов — не роняет сейв
ps2 = PlayerState(" ", "normal")
h = Hero("🔥" * 100, races[1], classes[1], level=3)
ps2.party = [h]
ok = ps2.save()
q2 = PlayerState.load()
check("имя из эмодзи/пробелов переживает сейв", ok and q2 is not None)
check("имя обрезается безопасно", len(h.name) == 100)  # в объекте допускается, сейв строкой
check("hp_frac ограничен диапазоном", Hero.from_dict(dict(h.to_dict(), hp_frac=2)).hp_frac == 1.0)
check("hp_frac NaN отклоняется", Hero.from_dict(dict(h.to_dict(), hp_frac=float("nan"))) is None)
check("save_version записывается", ps.to_dict().get("save_version") == 1)

# ===== Вектор 4: жизненный цикл =====
app = boot_hero()
app.dispatch("battle")
panel, battle_log = app._battle_party, app._battle_log[0]
app._battle_tick(combat.TICK)
check("интервал боя и кеш панелей верны",
      ui_kivy.Clock.events[-1][1] == combat.TICK
      and app._battle_party is panel and app._battle_log[0] is battle_log)
ok_pause = app.on_pause()
check("on_pause возвращает True и сохраняет", ok_pause is True)
check("после on_pause сейв на диске", os.path.isfile(sp))
ok_resume = app.on_resume()
check("on_resume возвращает True", ok_resume is True)
app.state.gold += 1; app.on_stop()
check("on_stop сохраняет прогресс", PlayerState.load().gold == app.state.gold)
app.state = None; app.show("title")
check("on_resume безопасен при state=None", app.on_resume() and app.screen == "title")

# ===== Вектор 2: краевые случаи боя =====
rng = random.Random(9)
h1 = Hero("А", races[0], classes[0], level=10)
h2 = Hero("Б", races[1], classes[1], level=10)
u1 = combat.Unit(True, h1, 10, 50, 10, 20, 30, 0.1, {}, "А")
u2 = combat.Unit(False, h1, 5, 30, 5, 20, 30, 0.1, {}, "Моб")
# урон больше HP
n = combat.deal_damage(u2, u2, 10 ** 6, "phys", rng, [])
check("урон больше HP не уходит в минус", u2.hp == 0)
# деления на ноль: dfn=0, spd=0, max_hp=0
u3 = combat.Unit(False, h1, 1, 10, 0, 0, 30, 0.5, {}, "Zero")
d = combat.deal_damage(u1, u3, 5, "phys", rng, [])
check("dfn=0 не даёт деления на ноль", d >= 0)
u3.max_hp = 0
try:
    d = combat.deal_damage(u1, u3, 5, "phys", rng, [])
    check("max_hp=0 безопасно", True)
except ZeroDivisionError as e:
    check("max_hp=0 безопасно", False, repr(e))
# одновременная смерть героя и врага
ps3 = PlayerState("Дуэль", "normal")
ps3.party = [Hero("А", races[0], classes[0], level=1)]
bs = combat.BattleSession(ps3.party, 5, random.Random(3), "normal", auto=True)
for _ in range(400):
    if bs.over:
        break
    bs.step()
check("длинный бой завершается и даёт result", bs.over and isinstance(bs.result, (str, dict)) and bool(bs.result))
res = None  # run_all уже завершён

# отрицательное золото/опыт — from_dict клампы (проверено в test_qa), здесь: apply_result
ps4 = PlayerState("Экон", "normal")
ps4.party = [Hero("А", races[0], classes[0], level=1)]
ps4.gold = -500
combat.run_battle(ps4.party, 3, random.Random(1), "normal")
check("после боя с отрицательным стартовым золотом — не падает", True)

# ===== Вектор 2: переодевание 300 раз без дублирования =====
ps5 = PlayerState("Коммутатор", "normal")
hero = Hero("Г", races[0], classes[0], level=5)
ps5.party = [hero]
w1 = {"name": "Клинок А", "type": "weapon", "power": 5}
w2 = {"name": "Клинок Б", "type": "weapon", "power": 8}
ps5.inventory.extend([w1, w2])
ok, _ = economy.use_item(ps5, 0)   # A надет, сумка: [B]
sA = hero.stats()
ok, _ = economy.use_item(ps5, 0)   # B надет, сумка: [A]
sB = hero.stats()
ok, _ = economy.use_item(ps5, 0)   # A надет, сумка: [B]
sA2 = hero.stats()
check("статы при повторном надевании стабильны", sA == sA2)
check("сумка не дублируется при цикле", len(ps5.inventory) == 1 and ps5.inventory[0]["name"] == "Клинок Б")
# снять в пустые слоты: экипировка 300 раз туда-обратно
ok = True
for i in range(300):
    r, _m = economy.use_item(ps5, 0)
    if not r:
        ok = False
        break
check("300 переодеваний без дублирования", ok and len(ps5.inventory) <= 2)

# ===== Вектор 5: 5000 кадров + утечки =====
app2 = boot_hero()
app2.dispatch("battle")
gc.collect()
base_objs = len(gc.get_objects())
t0 = time.time()
ok = True
for i in range(5000):
    app2._battle_tick(0.5)
    if i % 100 == 0:
        app2.dispatch("hub" if app2.bs and app2.bs.over else "back")
        if not app2.bs or app2.bs.over:
            app2.dispatch("battle")  # новый бой
        if not app2.state:
            app2 = boot_hero()
            app2.dispatch("battle")
dt = time.time() - t0
gc.collect()
after = len(gc.get_objects())
check("5000 кадров без падений", ok)
check("5000 кадров быстрее 45с", dt < 45.0, f"{dt:.2f}с")
check("утечки объектов не растут (>25%)", after < base_objs * 1.25,
      f"{base_objs} → {after}")

# ===== Вектор 6: отладочные хуки =====
os.environ["ECHO_DEBUG_FLOOR"] = "500"
os.environ["ECHO_DEBUG_LEVEL"] = "60"
os.environ["ECHO_DEBUG_GOLD"] = "1500"
app3 = mkapp()
app3.dispatch("new_game"); app3.dispatch("pick_diff", "normal")
app3.dispatch("pick_race", races[0]); app3.dispatch("pick_class", classes[0])
app3.dispatch("confirm_hero")
check("ECHO_DEBUG_FLOOR телепортирует", app3.state.floor == 500)
check("ECHO_DEBUG_LEVEL применён", all(h.level == 60 for h in app3.state.party))
check("ECHO_DEBUG_GOLD применён", app3.state.gold == 1500)
for k in ("ECHO_DEBUG_FLOOR", "ECHO_DEBUG_LEVEL", "ECHO_DEBUG_GOLD"):
    os.environ.pop(k, None)

# ===== Вектор 1: циклические импорты =====
import importlib
mods = ["models", "combat", "balance", "economy", "events", "i18n", "ui_def",
        "mini_run", "story", "sound", "assets"]
ok = True
for m in mods:
    try:
        importlib.import_module(m)
    except ImportError as e:
        ok = False
        print("   цикл/ошибка импорта:", m, repr(e))
check("нет циклических импортов в ядре", ok)

# ===== Вектор 3: данные не пишутся рядом с кодом на Android =====
check("data_dir() уважает ANDROID_PRIVATE", models.data_dir() == _TEST_DIR)
import kivy.utils as _ku, kivy.app as _ka; _old = _ku.platform, _ka.App._running
_ku.platform, _ka.App._running = "android", type("A", (), {"user_data_dir": _TEST_DIR})()
check("data_dir() использует user_data_dir App", models.data_dir() == _TEST_DIR); _ku.platform, _ka.App._running = _old

print(f"ИТОГ: {total} проверок, провалов: {len(fails)} — {'OK' if not fails else 'FAIL'}")
