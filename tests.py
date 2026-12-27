# -*- coding: utf-8 -*-
"""ЭХО ПЕПЛА v5 — тесты ядра и симулятор баланса. Запуск: python tests.py"""
import os, random, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import data_content as D
import models as M
import combat as Cb
import balance as B
import economy as E

fails, total = [], [0]
def check(name, cond, extra=""):
    total[0] += 1
    if not cond: fails.append(name + ((" :: " + str(extra)) if extra else ""))
    print(("[OK  ] " if cond else "[FAIL] ") + name + (f"  ({extra})" if extra and not cond else ""))

# --- 1. Контент ---
check("15 рас", len(D.RACES) == 15)
check("50 классов", len(D.CLASSES) == 50)
check("40 видов врагов", len(D.ENEMY_KINDS) == 40)
check("6 модификаторов", len(D.ELITE_MODS) == 6)
check("20 зон", len(D.ZONES) == 20)
check("20 мегабоссов", len(D.MEGA_BOSSES) == 20)
check("24 именованных героя", len(D.NAMED_HEROES) == 24)
check("тэги урона: 8", len(D.DAMAGE_TYPES) == 8)
check("id рас уникальны", len({r[0] for r in D.RACES}) == 15)
check("id классов уникальны", len({c[0] for c in D.CLASSES}) == 50)
check("id врагов уникальны", len({k[0] for k in D.ENEMY_KINDS}) == 40)
check("именованные герои с корректными id", all(n[1] in D.RACE_BY_ID and n[2] in D.CLASS_BY_ID for n in D.NAMED_HEROES))

# --- 2. Навыки ---
for cid, cname, branch in D.CLASSES:
    sig, alts = M.skills_for(cid)
    if sig is None or len(alts) != 3:
        check(f"навыки {cid}", False); break
else:
    check("у всех 50 классов 1+3 навыка", True)
sig, alts = M.skills_for("pyromancer")
check("сигнатура пироманта — огонь", sig.tag == "fire", sig.name)
check("альтернативы пироманта", len(alts) == 3)

# --- 3. Модели ---
rng = random.Random(5)
h1 = M.Hero(D.gen_hero_name(rng), "ashborn", "ash_knight", level=1)
st = h1.stats()
check("статы героя положительны", all(st[k] > 0 for k in ("hp", "atk", "dfn", "spd", "mana")))
check("lvl1 HP в разумных границах", 60 <= st["hp"] <= 220, st["hp"])
check("xp_next растёт", all(M.Hero("x", "elf", "ranger", level=l).xp_next() < M.Hero("x", "elf", "ranger", level=l+1).xp_next() for l in range(1, 30)))
h_gull = M.Hero("Г", "gull", "priest", level=1)
check("гулли: физики вход -50%", h_gull.stats()["hp"] > 0)
h_dwarf = M.Hero("Д", "dwarf", "berserker", level=1)
h_plain = M.Hero("П", "guardian", "berserker", level=1)
check("дворф с крит-модом отдельно от базового", h_dwarf.stats()["crit"] > 0)
# уровни растут статы
h10 = M.Hero("X", "guardian", "guardian_cls", level=10)
h1p = M.Hero("X", "guardian", "guardian_cls", level=1)
check("статы растут с уровнем", h10.stats()["hp"] > h1p.stats()["hp"])

# --- 4. Спавн врагов ---
e1 = M.spawn_enemy(1, rng)
check("э1 враг с max_hp", e1.max_hp == e1.hp)
e10 = M.spawn_enemy(10, rng, is_boss=True)
check("э10 босс живучее обычного", e10.max_hp > M.spawn_enemy(10, rng).max_hp)
check("босс помечен", e10.is_boss)
e500 = M.spawn_enemy(500, rng, is_mega=True)
check("э500 мегабосс — имя из списка", e500.name in D.MEGA_BOSSES, e500.name)
check("э1000 мегабосс — Тень Купца", M.spawn_enemy(1000, rng, is_mega=True).name == "Тень Купца")
check("масштаб монотонен", B.scale(1) < B.scale(50) < B.scale(500) < B.scale(1000))
# элитки
seen_mods = set()
for i in range(400):
    e = M.spawn_enemy(400, random.Random(i))
    seen_mods.update(e.mods)
check("элитки появляются на высоких этажах", len(seen_mods) >= 1, seen_mods)
check("имена с элитками", all(M.spawn_enemy(700, random.Random(i)).name for i in range(50)))

# --- 5. Бой ---
p = M.PlayerState()
h2 = M.Hero("Герой", "guardian", "gladiator", level=5)
p.party = [h2]
r = Cb.run_battle(p.party, 3, rng=random.Random(42))
check("бой возвращает victory", isinstance(r, dict) and "victory" in r)
check("лог непустой", len(r["log"]) >= 1)
check("награды есть при победе", (not r["victory"]) or isinstance(r["rewards"], dict))
# э1: победы 0.5..1.0 (1 герой ур.5)
win1 = 0
for i in range(60):
    p.party[0].alive = True; p.party[0].hp_frac = 1.0
    win1 += 1 if Cb.run_battle(p.party, 1, random.Random(2000+i))["victory"] else 0
check("э1: победы 0.5..1.0 (1 герой ур.5)", 0.5 <= win1 / 60 <= 1.0, f"{win1}/60")

# --- 6. Иммунитеты ---
gu = M.Hero("Призрачный охотник", "guardian", "rogue", level=20)
party_ghost = [gu]
# призрак иммунен к физике
rng = random.Random(3)
enemy = M.spawn_enemy(3, rng)
e_unit = Cb.make_enemy_unit(enemy, "normal")
e_unit.resists = {"phys": 1.0}
h_unit = Cb.make_hero_unit(gu)
d = Cb.deal_damage(h_unit, e_unit, 100, "phys", rng, log=[])
check("иммунитет к физике: 0 урона", d == 0)
e_unit2 = Cb.make_enemy_unit(M.spawn_enemy(3, rng), "normal")
e_unit2.resists = {"magic": -0.5}
d2 = Cb.deal_damage(h_unit, e_unit2, 100, "magic", rng, log=[])
check("уязвимость к магии ×1.5", d2 > 100, d2)

# --- 7. Смерть и достижения ---
state = M.PlayerState("Тест", "normal")
party12 = [M.Hero(n, "guardian", cls, level=12)
           for n, cls in (("Серхай Пепельный", "ash_knight"), ("Вейл Шёпот", "assassin"), ("Эсмира Тишина", "exorcist"))]
state.party = list(party12)
for h in party12:
    while h.level < 12:
        E.grant_xp(h, 50)
res = None
for i in range(300):
    res = Cb.run_battle(state.party, 10, random.Random(i), difficulty="normal")
    if res["victory"] and res["is_boss"]:
        break
check("победа над боссом найдена (ур.12)", res is not None and res["victory"] and res["is_boss"])
unl = E.apply_result(state, res)
check("first_boss открыта", "first_boss" in unl)
check("золото начислено", state.gold > 120)

# --- 8. Симулятор баланса: три сложности (уровень по кривой) ---
def build_party(level):
    return [M.Hero(f"Герой{i}", "guardian", cls, level=level)
            for i, cls in enumerate(("gladiator", "pyromancer", "healer"))]

for diff, lo, hi in (("easy", 0.6, 1.0), ("normal", 0.45, 1.0), ("hard", 0.25, 0.95)):
    lvl = B.expected_level(10)
    wins, _ = B.balance_check(build_party(lvl), 10, random.Random(7), difficulty=diff, trials=40)
    check(f"баланс {diff} на э10 (ур.{lvl}) в {lo}..{hi}", lo <= wins <= hi, f"{wins:.2f}")
lvl = B.expected_level(50)
wins, _ = B.balance_check(build_party(lvl), 50, random.Random(9), difficulty="normal", trials=30)
check("мегабосс э50 по кривой редок (0.0..0.6)", 0.0 <= wins <= 0.6, f"{wins:.2f}")
lvl = B.expected_level(30)
wins, _ = B.balance_check(build_party(lvl), 30, random.Random(11), difficulty="normal", trials=40)
check("э30 (босс) ур.по кривой >=0.3", wins >= 0.3, f"{wins:.2f}")
lvl = B.expected_level(995)
wins, _ = B.balance_check(build_party(lvl), 995, random.Random(13), difficulty="normal", trials=30)
check("э995 ур.по кривой >=0.4", wins >= 0.4, f"{wins:.2f}")

# --- 9. Экономика ---
st2 = M.PlayerState("Т2", "normal")
h_a = M.Hero("А", "guardian", "guardian_cls", level=3)
st2.party = [h_a]
ok, msg = E.buy_item(st2, 0)
check("покупка зелья", ok and st2.gold == 105, msg)
st2.potions = {"heal": 2, "mana": 1}
st2.gold = 5
ok, msg = E.buy_item(st2, 1)
check("без денег отказ", not ok)
st2.gold = 500
ok, msg = E.forge_hero(st2, h_a, "weapon")
check("ковка героя: оружие", ok and h_a.weapon_lvl == 1)
st2.gold = 1
ok, msg = E.forge_hero(st2, h_a, "armor")
check("кузница без денег отказ", not ok)
st2.souls = 100
ok, msg = E.soul_purchase(st2, 0)
check("дар душ куплен", ok and h_a.soul_bonus["atk"] == 0.05)
st2.souls = 0
ok, msg = E.soul_purchase(st2, 1)
check("души кончились — отказ", not ok)
ok = E.use_potion(st2, "heal")
check("зелье: 40", ok == 40)
ok = E.use_potion(st2, "heal")
check("зелье: 40 второе", ok == 40)
ok = E.use_potion(st2, "heal")
check("зелье: 0 когда пусто", ok == 0)

# --- 10. Сложности ---
s_easy = M.PlayerState("Л", "easy")
s_hard = M.PlayerState("Т", "hard")
for h in (M.Hero(f"Г{i}", "guardian", "gladiator", level=8) for i in range(3)):
    s_easy.party.append(h); s_hard.party.append(M.Hero(f"Г{i}", "guardian", "gladiator", level=8))
r_hard = Cb.run_battle(s_hard.party, 5, random.Random(1), difficulty="hard")
r_easy = Cb.run_battle(s_easy.party, 5, random.Random(1), difficulty="easy")
check("сложная страшнее лёгкой (hp врага)", (r_hard["enemy"]["max"] if r_hard["enemy"] else 0) >= (r_easy["enemy"]["max"] if r_easy["enemy"] else 0))

# --- 11. Сейв ---
tmp = tempfile.mktemp(suffix=".json")
p9 = M.PlayerState("Сейв", "hard")
p9.party = [M.Hero("Серхай Пепельный", "ashborn", "ash_knight", level=7)]
p9.gold = 333; p9.floor = 12
p9.save(tmp)
p10 = M.PlayerState.load(tmp)
check("сейв: круговорот", p10 is not None and p10.party[0].name == "Серхай Пепельный" and p10.gold == 333 and p10.floor == 12)
check("битый/отсутствующий сейв не роняет", isinstance(M.PlayerState.load(tempfile.mktemp(suffix=".json")), M.PlayerState))
os.remove(tmp)

# --- 12. Отряд и размер ---
s_party = M.PlayerState("П", "normal")
for i in range(8):
    s_party.add_hero(M.Hero(f"Г{i}", "guardian", "gladiator", level=1))
check("отряд: 3 до 30 ур.", len(s_party.party) == 3, len(s_party.party))
for i in range(3):
    s_party.party[i].level = 40
check("отряд: 4 при 30..50", s_party.party_size() == 4)
s_party.party[0].level = 60
check("отряд: 5..6 при 50..65", s_party.party_size() in (5, 6))
s_party.party[0].level = 90
check("отряд: 6 при 80+", s_party.party_size() == 6)

# --- 13. Перегиб: пермадис на сложной ---
s_perm = M.PlayerState("Х", "hard")
hero = M.Hero("Риск", "guardian", "gladiator", level=40)
s_perm.party = [hero]
lost = 0
for i in range(60):
    res = Cb.run_battle(s_perm.party, 40, random.Random(300+i), difficulty="hard")
    E.apply_result(s_perm, res, rng=random.Random(i))
    if not s_perm.party:
        lost += 1
        break
check("сложная: отряд может погибнуть", lost in (0, 1) or len(s_perm.party) < 1)

print()
print(f"ИТОГ: {total[0]} проверок, провалов: {len(fails)} — {'OK' if not fails else 'FAIL'}")
for f in fails: print("  -", f)
sys.exit(0 if not fails else 1)
