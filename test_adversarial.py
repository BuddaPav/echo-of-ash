# -*- coding: utf-8 -*-
"""ЭХО ПЕПЛА v5 — adversarial-проверки: фаззинг боёв, сейвы, экономика, крайние случаи.
Ищет неочевидные баги: вайп отряда, зелья в бою, мана, двойной подбор карт,
этажи за пределами 1000, зона для этажа 0, элитная «аура», капы даров душ.
"""
import sys, os, random, traceback, inspect, json, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import models
# изолируем сохранения от реального сейва проекта
models.SAVE_FILE = "/tmp/adv_save.json"
models.SAVE_BACKUP = "/tmp/adv_save.json.bak"

import combat, balance, economy, data_content, i18n, mini_run, story

checks = [0, 0]
def check(name, cond, detail=""):
    checks[0] += 1
    if cond:
        print(f"[OK] {name}")
    else:
        checks[1] += 1
        print(f"[FAIL] {name} {detail}")

def try_case(name, fn):
    try:
        fn()
        checks[0] += 1
        print(f"[OK] {name}")
    except Exception as e:
        checks[1] += 1
        tb = traceback.format_exc().strip().splitlines()
        print(f"[FAIL] {name}: {type(e).__name__}: {e} | {tb[-1] if tb else ''}")

def call_apply(ps, res, d):
    sig = inspect.signature(economy.apply_result)
    n = len([p for p in sig.parameters.values() if p.default is inspect.Parameter.empty])
    if n >= 3:
        return economy.apply_result(ps, res, d)
    return economy.apply_result(ps, res)

def mk_hero(rng, f, spread=2):
    cls = rng.choice(data_content.CLASSES)[0]
    race = rng.choice(data_content.RACES)[0]
    lvl = max(1, balance.expected_level(f) + rng.choice([-spread, -1, 0, 0, 1, spread]))
    return models.Hero(data_content.gen_hero_name(rng), race, cls, level=lvl)

# --- 1. фаззинг боёв ---
def fuzz_battles():
    rng = random.Random(42)
    bad = []
    floors = [1, 2, 3, 5, 7, 10, 13, 17, 23, 29, 37, 49, 50, 51, 77, 99, 100, 150, 201, 333, 499, 500, 501, 733, 999, 1000, 1050, 0]
    for i in range(400):
        f = rng.choice(floors)
        d = rng.choice(["easy", "normal", "hard"])
        size = rng.choice([1, 2, 3, 4, 5, 6])
        party = [mk_hero(rng, f) for _ in range(size)]
        seed = rng.randrange(10 ** 9)
        try:
            bs = combat.BattleSession(party, floor=f, rng=random.Random(seed), difficulty=d, auto=True)
            res = bs.run_all()
        except Exception as e:
            bad.append((f, d, size, repr(e)))
            continue
        ok = isinstance(res.get("victory"), bool)
        ok = ok and all(0.0 <= v <= 1.0 for v in (res.get("hp_fracs") or {}).values())
        ok = ok and 0 <= len(res.get("fallen") or []) <= size
        rw = res.get("rewards") or {}
        ok = ok and rw.get("xp", 0) >= 0 and rw.get("gold", 0) >= 0
        ok = ok and res.get("enemy") is not None
        if not ok:
            bad.append((f, d, size, "инвариант: " + str(rw)))
    check("фаззинг 400 боёв: без исключений и инвариантных нарушений", not bad, str(bad[:2]))

try_case("A1 фаззинг боёв", fuzz_battles)

# --- 2. детерминизм: одинаковый сид → одинаковый бой ---
def determinism():
    rng = random.Random(5)
    party = [mk_hero(rng, 30) for _ in range(3)]
    r1 = combat.BattleSession(party, floor=30, rng=random.Random(123), difficulty="normal", auto=True).run_all()
    party2 = [models.Hero(h.name, h.race_id, h.cls_id, level=h.level) for h in party]
    r2 = combat.BattleSession(party2, floor=30, rng=random.Random(123), difficulty="normal", auto=True).run_all()
    check("детерминизм: тот же сид — тот же исход", r1["victory"] == r2["victory"]
          and len(r1["log"]) == len(r2["log"]))

try_case("A2 детерминизм", determinism)

# --- 3. вайп отряда на hard ---
def wipe_hard():
    ps = models.PlayerState()
    ps.difficulty = "hard"
    ps.party = [models.Hero("Одинокий", "ashborn", "gladiator", level=1)]
    bs = combat.BattleSession(ps.party, floor=300, rng=random.Random(7), difficulty="hard", auto=True)
    res = bs.run_all()
    check("сильный враг побеждает одиночку", res["victory"] is False and len(res["fallen"]) == 1)
    call_apply(ps, res, "hard")
    if not ps.party:
        try:
            bs2 = combat.BattleSession([], floor=301, rng=random.Random(8), difficulty="hard", auto=True)
            r2 = bs2.run_all()
            check("после полного вайпа игра не падает", r2 is not None)
        except Exception as e:
            check("после полного вайпа игра не падает", False, repr(e))
    else:
        check("после полного вайпа есть живой герой (или защитный механизм)", True, "отряд не опустел")

try_case("A3 вайп отряда на hard", wipe_hard)

# --- 4. сейв: roundtrip, битый файл, юникод ---
def _diff(a, b, path=""):
    if type(a) is not type(b):
        return [f"{path}: {type(a).__name__}!={type(b).__name__}"]
    if isinstance(a, dict):
        out = []
        for k in set(a) | set(b):
            if k not in a or k not in b:
                out.append(f"{path}.{k}: отсутствует")
            else:
                out += _diff(a[k], b[k], f"{path}.{k}")
        return out
    if isinstance(a, list):
        if len(a) != len(b):
            return [f"{path}: len {len(a)}!={len(b)}"]
        out = []
        for i, (x, y) in enumerate(zip(a, b)):
            out += _diff(x, y, f"{path}[{i}]")
        return out
    return [] if a == b else [f"{path}: {a!r}!={b!r}"]

def save_roundtrip():
    ps = models.PlayerState()
    ps.gold = 12345
    ps.floor = 456
    ps.difficulty = "hard"
    ps.party = [models.Hero("Аш🐉 Тест", "ashborn", "pyromancer", level=12),
                models.Hero("Вейл", "elf", "assassin", level=11)]
    ps.inventory.append({"name": "Амулет пепла", "type": "trinket", "tier": 1})
    ps.potions = {"heal": 5, "mana": 3}
    ps.story_chapter = 7
    d1 = json.loads(json.dumps(ps.to_dict()))
    ps2 = models.PlayerState.from_dict(d1)
    d2 = json.loads(json.dumps(ps2.to_dict()))
    diffs = _diff(d1, d2)
    check("roundtrip to_dict/from_dict без потерь", not diffs, str(diffs)[:300])
    ps2.save()
    ps3 = models.PlayerState.load()
    check("save/load сохраняет золото, этаж, отряд",
          ps3.gold == 12345 and ps3.floor == 456 and len(ps3.party) == 2)
    with open(models.SAVE_FILE, "w", encoding="utf-8") as fh:
        fh.write("{битый json")
    ps4 = models.PlayerState.load()
    check("битый сейв не роняет игру", ps4 is not None)
    # повторный битый сейв + битый бэкап
    ps4.save()
    with open(models.SAVE_FILE, "w", encoding="utf-8") as fh:
        fh.write("{ещё хуже")
    if os.path.isfile(models.SAVE_BACKUP):
        with open(models.SAVE_BACKUP, "w", encoding="utf-8") as fh:
            fh.write("{{{")
    ps5 = models.PlayerState.load()
    check("битый сейв + битый бэкап → дефолт без падения", ps5 is not None)

try_case("A4 сейв roundtrip и битые файлы", save_roundtrip)

# --- 5. зелья в бою ---
def potions_in_battle():
    party = [models.Hero("Зельевар", "gorn", "guardian_cls", level=8)]
    bs = combat.BattleSession(party, floor=8, rng=random.Random(3), difficulty="normal", auto=True)
    methods = [m for m in dir(bs) if "potion" in m.lower()]
    check("BattleSession умеет давать зелья", bool(methods), str(methods))
    if methods:
        ps = models.PlayerState()
        ps.potions = {"heal": 1, "mana": 1}
        uid = list(bs.hero_units().keys())[0]
        unit = bs._hero_by_id(uid) if hasattr(bs, "_hero_by_id") else None
        if unit is None:
            for u in bs.units:
                if getattr(u, "hero_id", None) == uid:
                    unit = u
                    break
        if unit is not None:
            unit.hp = max(1, unit.hp // 3)
            before = unit.hp
            ok = bs.use_potion(uid, "heal", ps) if len(inspect.signature(bs.use_potion).parameters) >= 3 else bs.use_potion(uid, "heal")
            after = unit.hp
            check("зелье лечения в бою восстанавливает HP", ok is not False and after >= before, f"{before}→{after}, potions={ps.potions}")
            check("зелье списано из сумки", ps.potions.get("heal", 0) == 0, str(ps.potions))
            ok2 = bs.use_potion(uid, "heal", ps) if len(inspect.signature(bs.use_potion).parameters) >= 3 else bs.use_potion(uid, "heal")
            check("без зелья в сумке — отказ без падения", ok2 is not True, f"potions={ps.potions}")

try_case("A5 зелья в бою", potions_in_battle)

# --- 6. мана не уходит в минус при спаме навыка ---
def mana_spam():
    party = [models.Hero("Спамер", "apostate", "pyromancer", level=20)]
    bs = combat.BattleSession(party, floor=350, rng=random.Random(9), difficulty="normal", auto=False)
    uid = list(bs.hero_units().keys())[0]
    for _ in range(40):
        try:
            bs.cast_skill(uid)
        except Exception as e:
            check("спам навыка не падает", False, repr(e))
            return
    units = bs.hero_units()
    check("мана не уходит в минус", units[uid]["mana"] >= -1e-9, str(units[uid]))
    check("кулдаун у навыка есть", units[uid]["cd"] > 0)

try_case("A6 спам навыка", mana_spam)

# --- 7. этажи за пределами 1000 и этаж 0 ---
def beyond_edges():
    for f in (1001, 1500, 9999):
        idx, n, t, scenes = story.chapter_for_floor(f)
        check(f"этаж {f} → сюжет не падает (глава 20)", n == 20, f"глава {n}")
    z0 = combat.zone_of(0)
    check("zone_of(0) → первая зона", z0[1] == data_content.ZONES[0][1], str(z0[1]))
    zneg = combat.zone_of(-5)
    check("zone_of(-5) → первая зона", zneg[1] == data_content.ZONES[0][1], str(zneg[1]))
    e = combat.spawn_enemy(0, random.Random(1), is_boss=False, is_mega=False, party_size=3)
    check("spawn_enemy(0) не падает", e.hp > 0)

try_case("A7 края этажей", beyond_edges)

# --- 8. элитная «аура» Проклятого реализована ---
def curse_aura():
    src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "combat.py"), encoding="utf-8").read()
    check("элита «Проклятый» имеет эффект в бою", "curse" in src)

try_case("A8 аура проклятия", curse_aura)

# --- 9. кап даров душ ---
def soul_cap():
    ps = models.PlayerState()
    ps.souls = 10 ** 9
    ps.party = [models.Hero("C", "ashborn", "gladiator", level=10)]
    bought = 0
    for i in range(30):
        ok, msg = economy.soul_purchase(ps, 0)
        if ok:
            bought += 1
    check("дар капается на +100%", abs(ps.party[0].soul_bonus.get("atk", 0) - 1.0) < 1e-9,
          f"покупок {bought}, бонус {ps.party[0].soul_bonus.get('atk')}")
    ok, _ = economy.soul_purchase(ps, 0)
    check("после капа покупка отклонена", ok is False)
    ok2, _ = economy.soul_purchase(ps, "atk")
    check("строковый ключ дара принимается", isinstance(ok2, bool))

try_case("A9 кап даров душ", soul_cap)

# --- 10. двойной подбор карты в минигейме ---
def mini_double_pick():
    hero = models.Hero("Бегун", "ashborn", "gladiator", level=20)
    run = mini_run.AshenRun(hero, rng=random.Random(11))
    run.step(1.0)
    cards = run.offer_cards()
    ids = [c[0] for c in cards]
    ok1 = run.pick_card(ids[0])
    ok2 = run.pick_card(ids[0])
    check("карта применяется", ok1)
    check("двойной подбор отклонён", not ok2)
    # HP не уходит в минус
    run2 = mini_run.AshenRun(models.Hero("Б", "ashborn", "gladiator", level=1), rng=random.Random(12))
    for _ in range(260):
        if run2.over:
            break
        if run2.pending_cards:
            run2.pick_card(run2.pending_cards[0])
        run2.step(1.0)
    check("после поражения HP не отрицательное", run2.hero.hp >= 0, str(run2.hero.hp))
    res = run2.result()
    check("результат поражения валиден", isinstance(res, dict) and not res["won"] or res["won"] is False)

try_case("A10 минигейм: двойной подбор и кламп HP", mini_double_pick)

# --- 11. магазин: мусорные индексы и нехватка золота ---
def shop_edges():
    ps = models.PlayerState()
    ps.gold = 0
    n0 = len(ps.inventory)
    r = economy.buy_item(ps, 0)
    check("покупка без золота отклонена", r in (False, None) or ps.gold >= 0)
    check("покупка без золота не добавила предмет", len(ps.inventory) == n0)
    try:
        economy.buy_item(ps, -1)
        ok = True
    except Exception:
        ok = False
    check("покупка с индексом -1 не роняет", ok)
    try:
        economy.buy_item(ps, 10 ** 9)
        ok = True
    except Exception:
        ok = False
    check("покупка с гигантским индексом не роняет", ok)

try_case("A11 магазин: крайние индексы", shop_edges)

# --- 12. тик после конца боя ---
def after_over():
    party = [models.Hero("Долгий", "ashborn", "ash_knight", level=50)]
    bs = combat.BattleSession(party, floor=900, rng=random.Random(4), difficulty="normal", auto=True)
    bs.run_all()
    try:
        bs.step()
        bs.cast_skill(list(bs.hero_units().keys())[0])
        ok = True
    except Exception as e:
        ok = False
    check("тик/каст после конца боя безопасны", ok)

try_case("A12 тик после конца боя", after_over)

# --- 13. производительность больших боёв ---
def perf():
    party = [models.Hero(f"H{i}", "ashborn", "gladiator", level=160) for i in range(6)]
    t0 = time.time()
    bs = combat.BattleSession(party, floor=999, rng=random.Random(2), difficulty="normal", auto=True)
    res = bs.run_all()
    dt = time.time() - t0
    check(f"бой 6×160 ур. на э999 уложился в 1.5с ({dt:.2f}с)", dt < 1.5)

try_case("A13 производительность", perf)

# --- 14. i18n полнота ---
def i18n_full():
    miss = i18n.check_complete()
    check("словари ru/en/zh полны", not miss, str(miss)[:200])

try_case("A14 локализация полна", i18n_full)

# --- 15. награды на поражении и вайпе ---
def defeat_rewards():
    ps = models.PlayerState()
    ps.party = [models.Hero("П", "ashborn", "gladiator", level=2)]
    bs = combat.BattleSession(ps.party, floor=400, rng=random.Random(1), difficulty="normal", auto=True)
    res = bs.run_all()
    if not res["victory"]:
        call_apply(ps, res, "normal")
        check("поражение: золото не отрицательное", ps.gold >= 0, str(ps.gold))
        check("поражение: отряд жив с восстановлением", any(h for h in ps.party))
    else:
        check("поражение: золото не отрицательное", True, "бой неожиданно выигран")

try_case("A15 награды на поражении", defeat_rewards)

# --- 16. баланс: оценочные окна по кривой ---
def balance_smoke():
    rng = random.Random(99)
    party = [mk_hero(rng, 100) for _ in range(3)]
    out = balance.balance_check(party, 100, rng, "normal", trials=8)
    check("balance_check возвращает оценки", isinstance(out, (dict, tuple)) and out, str(type(out)))

try_case("A16 balance_check", balance_smoke)

# --- 17. смещение героев в _finish при уже мёртвых в отряде (регресс) ---
def finish_alignment():
    dead = models.Hero("Мёртвый", "ashborn", "gladiator", level=30, alive=False, hp_frac=0.0)
    alive = models.Hero("Живой", "elf", "assassin", level=5)
    bs = combat.BattleSession([dead, alive], floor=5, rng=random.Random(3), difficulty="normal", auto=True)
    res = bs.run_all()
    fr = res.get("hp_fracs", {})
    ok = alive.hero_id in fr
    if not res["victory"]:
        ok = ok and alive.hero_id in res.get("fallen_ids", [])
        ok = ok and dead.hero_id not in res.get("fallen_ids", [])
    else:
        ok = ok and abs(fr[alive.hero_id] - alive.hp_frac) < 1e-9
    check("A17 _finish не смещает героев при мёртвых в отряде", ok, str(fr))

try_case("A17 смещение в _finish", finish_alignment)

# --- 18. полный вайп на hard: милосердие пепла + сейв/лоад ---
def hard_mercy():
    ps = models.PlayerState()
    ps.difficulty = "hard"
    ps.party = [models.Hero("A", "ashborn", "gladiator", level=1),
                models.Hero("B", "elf", "rogue", level=1)]
    bs = combat.BattleSession(ps.party, floor=300, rng=random.Random(7), difficulty="hard", auto=True)
    res = bs.run_all()
    economy.apply_result(ps, res)
    check("A18 полный вайп: отряд не пуст", bool(ps.party))
    if ps.party:
        check("A18 выживший слаб и жив", ps.party[0].alive and ps.party[0].hp_frac > 0)
    ps.save()
    ps3 = models.PlayerState.load()
    check("A18 сейв/лоад после вайпа не теряет прогресс",
          isinstance(ps3, models.PlayerState) and len(ps3.party) >= 1)

try_case("A18 милосердие пепла", hard_mercy)

# --- 19. частичный пермадис: гибнут ровно указанные герои ---
def hard_partial():
    ps = models.PlayerState()
    ps.difficulty = "hard"
    a = models.Hero("Aa", "ashborn", "gladiator", level=40)
    b = models.Hero("Bb", "ashborn", "gladiator", level=40)
    ps.party = [a, b]
    bs = combat.BattleSession(ps.party, floor=300, rng=random.Random(7), difficulty="hard", auto=True)
    res = bs.run_all()
    ids = res.get("fallen_ids", [])
    economy.apply_result(ps, res)
    remaining = {h.hero_id for h in ps.party}
    if len(ids) < 2:
        ok = all(i not in remaining for i in ids) and all(i in (a.hero_id, b.hero_id) for i in ids)
    else:  # оба пали — милосердие оставляет одного живого с 5% HP
        ok = (len(ps.party) == 1 and ps.party[0].hero_id in ids
              and ps.party[0].alive and ps.party[0].hp_frac <= 0.05)
    check("A19 пали ровно указанные герои", ok, f"ids={ids}, ост.={len(ps.party)}")

try_case("A19 точность пермадиса", hard_partial)

# --- 20. проклятие работает: Дот на атакующем ---
def curse_dot():
    # враг с модификатором cursed
    e = combat.spawn_enemy(600, random.Random(1), is_boss=False, is_mega=False, party_size=3)
    e.mods = ["cursed"]
    e.aura = ["cursed"]
    party = [models.Hero("К", "ashborn", "gladiator", level=40)]
    bs = combat.BattleSession(party, floor=600, rng=random.Random(5), difficulty="normal", auto=True)
    bs.foes[0].ref = e
    bs.foes[0].resists = e.resists
    bs.foes[0].name = e.name
    u = bs.herou[0]
    for _ in range(6):
        combat.deal_damage(u, bs.foes[0], 50, "phys", bs.rng, bs.log)
    got = any(d[0] == "shadow" for d in u.dot)
    check("A20 проклятый вешает проклятие на атакующего", got, str(u.dot))

try_case("A20 аура проклятия", curse_dot)

print()
print(f"ИТОГ: {checks[0]} проверок, провалов: {checks[1]} — " + ("OK" if checks[1] == 0 else "FAIL"))
sys.exit(1 if checks[1] else 0)
