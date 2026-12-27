# -*- coding: utf-8 -*-
"""test_content.py — E14: события, экипировка, автопрогон 1–100."""
import os, sys, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import models
models.SAVE_FILE = "/tmp/content_save.json"
models.SAVE_BACKUP = "/tmp/content_save.bak"

import combat, economy, events, data_content
from models import PlayerState, Hero

fails, total = [], 0
def check(name, ok, detail=""):
    global total
    total += 1
    print(f"[{'OK' if ok else 'FAIL'}] {name}" + (f" {detail}" if detail else ""))
    if not ok:
        fails.append(name)

# --- 1. Экипировка: бонусы применяются и не дублируются ---
ps = PlayerState("Т", "normal")
h = Hero("Мечник", "ashborn", "ash_knight", level=5)
ps.party = [h]
base = h.stats()
item = {"name": "Клинок зари", "type": "weapon", "power": 5}
h.equip = {"weapon": item}
st1 = h.stats()
check("экипировка повышает атаку", st1["atk"] > base["atk"])
for _ in range(5):
    h.stats()
st2 = h.stats()
check("пересчёт не дублирует бонусы", abs(st1["atk"] - st2["atk"]) < 1e-9)
h.equip = {"weapon": {"name": "Клинок зари", "type": "weapon", "power": 900}}
check("кап экипировки +30%", (h.stats()["atk"] - base["atk"]) / base["atk"] <= 0.301, str(h.stats()["atk"]))

# --- 2. use_item: экипировка со возвратом старого предмета ---
ps.inventory = [{"name": "Кольцо углей", "type": "trinket", "power": 5},
                {"name": "Плащ теней", "type": "armor", "power": 5}]
ok, msg = economy.use_item(ps, 0)
check("тринкет экипируется", ok and h.equip.get("trinket", {}).get("name") == "Кольцо углей")
ok, msg = economy.use_item(ps, 0)  # Плащ теней — armor
check("замена другого слота работает",
      ok and h.equip["armor"]["name"] == "Плащ теней" and h.equip.get("trinket", {}).get("name") == "Кольцо углей")
ok, msg = economy.use_item(ps, -1)
check("невалидный индекс отклонён", not ok)
ok, msg = economy.use_item(ps, 10 ** 9)
check("огромный индекс отклонён", not ok)
ps.inventory.append({"name": "Зелье лечения", "type": "potion", "power": 1})
before_p = ps.potions["heal"]
ok, _ = economy.use_item(ps, len(ps.inventory) - 1)
check("зелье из сумки уходит в зелья", ok and ps.potions["heal"] == before_p + 1)

# --- 3. События: все выборы на всех событиях не падают и меняют состояние ---
rng = random.Random(1)
for ev in events.EVENT_POOL:
    for ci in range(len(ev[3])):
        ps2 = PlayerState("С", "normal")
        ps2.party = [Hero("Г", "ashborn", "ash_knight", level=10)]
        ps2.inventory = [{"name": "Клинок зари", "type": "weapon", "power": 5}]
        ps2.gold = 500
        try:
            res = events.choose(ps2, ev, ci, rng)
        except Exception as e:
            check(f"событие {ev[0]} выбор {ci} не падает", False, repr(e))
            continue
        check(f"событие {ev[0]} выбор {ci} возвращает текст", bool(res))
        if ci == 0:  # активный выбор: эффект должен проявиться или честный отказ
            check(f"событие {ev[0]} выбор {ci} корректен", ps2.gold >= 0 and len(ps2.party) >= 1)
ok, _ = None, None
ev = events.EVENT_POOL[0]
ps3 = PlayerState("С", "normal")
ps3.party = [Hero("Г", "ashborn", "ash_knight", level=1)]
try:
    events.choose(ps3, ev, "мусор", rng)
    check("событие с мусорным индексом не падает", True)
except Exception as e:
    check("событие с мусорным индексом не падает", False, repr(e))

# --- 4. roll: не чаще раза в 2 этажа ---
ps4 = PlayerState("Р", "normal")
ps4.party = [Hero("Г", "ashborn", "ash_knight", level=1)]
rng4 = random.Random(7)
count = 0
for fl in range(1, 40):
    ps4.floor = fl
    e = events.roll(ps4, rng4, 2)
    if e:
        count += 1
check("события не спамят (≤ 20 на 39 этажей)", count <= 20, f"{count}")

# --- 5. АВТОПРОГОН этажей 1–100 (normal): ядро+события+экипировка ---
ps5 = PlayerState("Прогон", "normal")
ps5.party = [Hero("Вождь", "ashborn", "ash_knight", level=1),
             Hero("Лекарь", "elf", "priest", level=1)]
rng5 = random.Random(42)
floor, battles, deaths = 1, 0, 0
crashed = None
try:
    while floor <= 100:
        lvl = max(h.level for h in ps5.party)
        bs = combat.BattleSession(ps5.party, floor, random.Random(rng5.randrange(10 ** 9)),
                                  "normal", auto=True)
        res = bs.run_all()
        battles += 1
        economy.apply_result(ps5, res)
        if not res["victory"]:
            deaths += 1
            if not ps5.party:
                raise RuntimeError("отряд опустошён на normal")
        else:
            ps5.battles_in_floor += 1
            ev5 = events.roll(ps5, rng5, 2)
            if ev5:
                events.choose(ps5, ev5, rng5.randrange(2), rng5)
            # экипировка: раз в 3 этажа покупаем и надеваем
            if ps5.battles_in_floor % 3 == 0 and ps5.gold > 200:
                ok, msg = economy.buy_item(ps5, 0)
                if ok:
                    economy.use_item(ps5, len(ps5.inventory) - 1)
            if ps5.battles_in_floor >= 3:
                ps5.battles_in_floor = 0
                floor = ps5.floor = ps5.floor + 1
                for h in ps5.party:
                    while h.xp >= h.xp_next() and h.level < 120:
                        h.level += 1
        if deaths > 12:
            raise RuntimeError("слишком много поражений на normal")
except Exception as e:
    crashed = f"{type(e).__name__}: {e}"
check("автопрогон 1–100 не падает", crashed is None, str(crashed))
check("прогон дошёл до 100 этажа", ps5.floor >= 100, f"floor={ps5.floor}, битв={battles}, смертей={deaths}")
check("золото не ушло в минус", ps5.gold >= 0)
check("отряд жив после 100 этажей", all(h.alive for h in ps5.party) if ps5.party else False)
check("уровни растут разумно", all(1 <= h.level <= 60 for h in ps5.party), str([h.level for h in ps5.party]))
ev_stats = ps5.stats_counters
check("счётчики согласованы", ev_stats["battles"] >= battles and ev_stats["gold_earned"] >= 0)

# --- 6. Автопрогон hard до вайпа: милосердие пепла ---
ps6 = PlayerState("Стойкий", "hard")
ps6.party = [Hero("В", "ashborn", "ash_knight", level=1)]
rng6 = random.Random(3)
for fl in range(1, 60):
    ps6.floor = fl
    bs = combat.BattleSession(ps6.party, fl, random.Random(rng6.randrange(10 ** 9)), "hard", auto=True)
    res = bs.run_all()
    economy.apply_result(ps6, res)
    if not ps6.party:
        break
check("hard: вайп не опустошает отряд (милосердие)", bool(ps6.party))
ps6.save()
ps7 = models.PlayerState.load()
check("hard: сейв/лоад после вайпа цел", isinstance(ps7, PlayerState) and bool(ps7.party))

# --- 7. События не ломают сейв ---
ps5.save()
ps8 = models.PlayerState.load()
check("сейв с событиями загружается", isinstance(ps8, PlayerState) and ps8.party)

print(f"ИТОГ: {total} проверок, провалов: {len(fails)} — {'OK' if not fails else 'FAIL'}")
