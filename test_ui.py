# -*- coding: utf-8 -*-
"""ЭХО ПЕПЛА v5 — самопроверка UI-описаний и локализации. Запуск: python test_ui.py"""
import random, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import i18n
import ui_def
import combat
from models import Hero, PlayerState
from data_content import RACES, CLASSES

checks = [0, 0]


def check(name, cond, detail=""):
    checks[0] += 1
    if cond:
        print(f"[OK] {name}")
    else:
        checks[1] += 1
        print(f"[FAIL] {name} {detail}")


# 1. Локализация полна во всех языках
missing = i18n.check_complete()
check("локализация: все ключи во всех языках", not missing, str(missing))

# 2. Каждый экран рендерится без исключений
p = PlayerState()
p.party = [Hero("Герой", "guardian", "gladiator", level=5),
           Hero("Героиня", "gull", "healer", level=5),
           Hero("Ещё один", "iceborn", "pyromancer", level=6)]
p.gold = 500
p.floor = 7

SCREENS = ["title", "choose_race", "choose_class", "choose_name", "hub", "battle",
           "result", "inventory", "shop", "forge", "souls", "achievements", "codex",
           "stats", "settings", "help", "difficulty"]
n_els = 0
for name in SCREENS:
    try:
        if name == "result":
            s = ui_def.render("result", p, result={"victory": True, "rewards": {"gold": 50, "xp": 30},
                                                    "fallen": [], "log": ["Враги пали."]})
        elif name == "battle":
            s = ui_def.render("battle", p, battle_state=None)
        else:
            s = ui_def.render(name, p)
        assert s.get("name") == name, name
        n_els += len(s.get("els", []))
        check(f"экран {name}", True)
    except Exception as e:
        check(f"экран {name}", False, repr(e))
check("описания экранов: 17 экранов рендерятся", checks[1] == 0)

# 3. Боевой экран с реальной сессией: поля юнитов заполнены
bs = combat.BattleSession(p.party, 7, random.Random(1), "normal", auto=True)
# доводим до конца сразу (имитация «перед результатом»)
while not bs.step():
    pass
s = ui_def.render("result", p, result=bs.result)
check("result по боевой сессии", isinstance(s.get("els"), list))

bs2 = combat.BattleSession(p.party, 12, random.Random(2), "normal", auto=True)
s2 = ui_def.render("battle", p, battle_state=bs2)
enemy_rows = sum(1 for e in s2["els"] if isinstance(e, list) for sub in e if sub.get("t") == "enemy_row")
hero_rows = sum(1 for e in s2["els"] if isinstance(e, list) for sub in e if sub.get("t") == "hero_row")
check("battle: враги отображаются", enemy_rows >= 1, str(enemy_rows))
check("battle: герои отображаются", hero_rows == len(p.party), str(hero_rows))

# 4. cast_skill работает и не роняет сессию
bs3 = combat.BattleSession(p.party, 5, random.Random(3), "normal", auto=False)
ok_cast = False
for _ in range(50):
    bs3.step()
    if bs3.cast_skill(p.party[0].hero_id):
        ok_cast = True
        break
check("cast_skill: ручной навык применяется", ok_cast)
check("сессия после cast_skill жива", not bs3.over or bs3.result is not None)

# 5. hero_units содержит mana/cd/skill
bs4 = combat.BattleSession(p.party, 3, random.Random(4))
bs4.run_all()
hu = bs4.hero_units()
check("hero_units: ключи полные", all("hp" in v and "mana" in v and "cd" in v for v in hu.values()))

# 6. run_battle-обёртка совместима со старым API
r = combat.run_battle(p.party, 1, random.Random(5))
check("run_battle: возвращает result", "victory" in r and "rewards" in r)

# 7. Экран настроек показывает все 3 режима и языки
s7 = ui_def.render("settings", p)
keys = [e.get("id") for e in s7["els"] if isinstance(e, dict) and e.get("t") == "toggle"]
check("settings: музыка/звук/вибрация", set(keys) >= {"music", "sfx", "vibration"}, str(keys))

# 8. Переключение языка не роняет экраны
i18n.set_lang("en")
n2 = 0
for name in SCREENS:
    try:
        if name == "result":
            ui_def.render("result", p, result={"victory": True, "rewards": {}, "fallen": [], "log": []})
        elif name == "battle":
            ui_def.render("battle", p, battle_state=None)
        else:
            ui_def.render(name, p)
        n2 += 1
    except Exception:
        pass
check("все экраны рендерятся на en", n2 == len(SCREENS))
i18n.set_lang("zh")
n3 = 0
for name in SCREENS:
    try:
        if name == "result":
            ui_def.render("result", p, result={"victory": True, "rewards": {}, "fallen": [], "log": []})
        elif name == "battle":
            ui_def.render("battle", p, battle_state=None)
        else:
            ui_def.render(name, p)
        n3 += 1
    except Exception:
        pass
check("все экраны рендерятся на zh", n3 == len(SCREENS))
i18n.set_lang("ru")

# 9. У всех choice_row есть действие или None (неактивные)
for name in SCREENS:
    try:
        s = ui_def.render(name, p) if name not in ("result", "battle") else None
        if s is None:
            continue
        for el in s["els"]:
            if isinstance(el, list):
                for sub in el:
                    if isinstance(sub, dict) and sub.get("t") == "choice_row":
                        assert "action" in sub, (name, sub)
    except AssertionError as e:
        check(f"choice_row в {name} имеет action", False, str(e))
check("все choice_row с action", checks[1] == 0)

# 10. Экраны минигейма и сюжета
import mini_run as mr
run = mr.AshenRun(p.party[0], rng=random.Random(7))
run.step(1.0)
s8 = ui_def.render("mini_run", p, run=run)
check("mini_run рендерится", s8["name"] == "mini_run")
fields = [e for e in s8["els"] if isinstance(e, dict) and e.get("t") == "field"]
check("mini_run: поле боя в описании", len(fields) == 1)
offers = run.offer_cards()
s9 = ui_def.render("run_cards", p, run=run, offers=offers)
rows = [e for e in s9["els"] if isinstance(e, dict) and e.get("t") == "choice_row"]
check("run_cards: 3 карты на выбор", len(rows) == 3)
s10 = ui_def.render("story_full", p, chapter_idx=0, scene_idx=0, mode="full")
boxes = [e for e in s10["els"] if isinstance(e, dict) and e.get("t") == "story_box"]
check("story_full: сцена с текстом", len(boxes) == 1 and boxes[0]["text"])
s11 = ui_def.render("story_bg", p, chapter_idx=0, scene_idx=1, mode="background")
check("story_bg: оверлей", s11.get("overlay") is True)
# все три языка для новых экранов
for lang_name in ("ru", "en", "zh"):
    i18n.set_lang(lang_name)
    try:
        ui_def.render("mini_run", p, run=run)
        ui_def.render("run_cards", run=run, offers=offers)
        ui_def.render("story_full", p, chapter_idx=0, scene_idx=0, mode="full")
        ui_def.render("story_bg", p, chapter_idx=0, scene_idx=0, mode="background")
        ok = True
    except Exception as e:
        ok = False
    check(f"новые экраны на {lang_name}", ok)
i18n.set_lang("ru")

# 11. Зелья в бою: кнопки на экране, списание через BattleSession.use_potion
from data_content import CLASSES
h2 = Hero("Зельевар", "gorn", CLASSES[0][0], level=10)
bs2 = combat.BattleSession([h2], floor=10, rng=random.Random(3), difficulty="normal", auto=False)
state2 = PlayerState("З", "normal")
state2.potions = {"heal": 2, "mana": 0}
s12 = ui_def.render("battle", state2, battle_state=bs2)
def _all_els(els):
    for e in els:
        if isinstance(e, dict):
            yield e
        elif isinstance(e, list):
            yield from _all_els(e)
btns = [e for e in _all_els(s12["els"]) if e.get("t") == "button"]
heal_btn = [b for b in btns if "use_potion_heal" in b.get("action", "")]
check("боевой экран: кнопка зелья лечения", len(heal_btn) == 1 and heal_btn[0].get("enabled") is True)
uid = next(iter(bs2.hero_units().keys()))
unit = None
for u in bs2.herou:
    if u.ref.hero_id == uid:
        unit = u
        break
unit.hp = max(1, unit.hp // 2)
before_hp = unit.hp
ok = bs2.use_potion(uid, "heal", state2)
check("use_potion через BattleSession работает", ok and unit.hp > before_hp)
check("зелье списано", state2.potions.get("heal", 0) == 1)
state2.potions = {"heal": 0, "mana": 0}
s13 = ui_def.render("battle", state2, battle_state=bs2)
btns = [e for e in _all_els(s13["els"]) if e.get("t") == "button"]
heal_btn = [b for b in btns if "use_potion_heal" in b.get("action", "")]
check("без зелий кнопка неактивна", heal_btn and heal_btn[0].get("enabled") is False)
# 12. Миникарта в хабе
s14 = ui_def.render("hub", state2)
mm = [e for e in s14["els"] if isinstance(e, dict) and e.get("t") == "minimap"]
check("хаб: миникарта есть", len(mm) == 1 and mm[0].get("floor") == state2.floor)

# --- регрессия: вкладки хаба рендерятся кнопками (раньше терялись) ---
import fake_kivy
fake_kivy.install()
import ui_kivy as _uk
_app2 = _uk.EchoApp()
_app2.build()
_tabs_el = {"t": "tabs", "items": [(f"tab{i}", f"act{i}") for i in range(8)]}
_w2 = _app2.render_el(_tabs_el, {})
check("вкладки рендерятся виджетом", _w2 is not None)
check("вкладки: 4 ряда", _w2 is not None and hasattr(_w2, "children") and len(_w2.children) == 4,
      f"детей {len(getattr(_w2, 'children', []))}")

print()
print(f"ИТОГ: {checks[0]} проверок, провалов: {checks[1]} — " + ("OK" if checks[1] == 0 else "FAIL"))
sys.exit(1 if checks[1] else 0)
