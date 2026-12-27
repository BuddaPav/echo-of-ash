# -*- coding: utf-8 -*-
"""ЭХО ПЕПЛА v5 — экономика: XP, золото, души, магазин, кузница, достижения, потери."""
import random
import i18n
from data_content import SHOP_STOCK
from models import Hero, PlayerState

FORGE_COST = lambda lvl: int(30 * (lvl + 1) ** 1.35)
SOUL_COST = lambda idx: int((30 + idx * 15) * (idx + 1) ** 0.8)
SOUL_UPGRADES = [
    ("Сила пепла",   "+5% атаки отряда"),
    ("Крепость",     "+5% защиты отряда"),
    ("Живучесть",    "+5% здоровья отряда"),
    ("Тень скорости","+4% скорости отряда"),
    ("Мана потоков", "+8% маны отряда"),
]
SOUL_BONUS_KEYS = ["atk", "dfn", "hp", "spd", "mana"]
ACHIEVEMENTS = [
    ("first_blood",  "Первая кровь",       "Победить первого врага"),
    ("first_boss",   "Первая кровь лорда", "Победить первого босса"),
    ("first_mega",   "Пепельный титан",    "Победить первого мегабосса"),
    ("hundred",      "Сотня душ",          "Собрать 100 душ"),
    ("thousand",     "Тысячный шаг",       "Пройти 100 боёв"),
    ("deep",         "В глубину",          "Достичь 100 этажа"),
    ("deeper",       "Сквозь тьму",        "Достигнуть 500 этажа"),
    ("heart",        "Сердце Пепла",       "Достигнуть 1000 этажа"),
    ("merchant",     "Щедрый купец",       "Потратить 1000 золота"),
    ("full_party",   "Собрание",           "Собрать отряд из 6 героев"),
    ("mini_hero",    "Забег века",         "Дойти до 10 волн минигейма"),
]


def xp_next(hero):
    return hero.xp_next()


def grant_xp(hero, xp):
    hero.xp += xp
    ups = 0
    while hero.xp >= hero.xp_next() and hero.level < 120:
        hero.xp -= hero.xp_next()
        hero.level += 1
        ups += 1
    return ups


def apply_result(state, result, rng=None):
    """Начисление наград, счётчиков, достижений. Возвращает список новых ачивок."""
    rng = rng or random
    unlocked = []
    if not result.get("victory"):
        state.stats_counters["deaths"] += 1
        if state.difficulty == "hard":
            ids = result.get("fallen_ids") or []
            dead = [h for h in state.party if h.hero_id in ids]
            if not dead:
                dead = [h for h in state.party if h.name in result.get("fallen", [])]
            if dead and len(dead) < len(state.party):
                for h in dead:
                    state.party.remove(h)
                    state.gold = int(state.gold * 0.9)
                state.stats_counters["permadeaths"] = state.stats_counters.get("permadeaths", 0) + len(dead)
            elif dead:
                # полное истребление: пепел не отпускает последнего — вернёт его с 5% HP
                keep = dead[0]
                for h in dead[1:]:
                    state.party.remove(h)
                    state.gold = int(state.gold * 0.9)
                keep.alive = True
                keep.hp_frac = 0.05
                state.stats_counters["permadeaths"] = state.stats_counters.get("permadeaths", 0) + len(dead) - 1
            if state.inventory and rng.random() < 0.5:
                state.inventory.pop(rng.randrange(len(state.inventory)))
        elif state.difficulty == "normal":
            state.gold = int(state.gold * 0.7)
            for h in state.party:
                h.alive = True; h.hp_frac = 0.5
        else:
            for h in state.party:
                h.alive = True; h.hp_frac = 1.0
        return unlocked
    rw = result.get("rewards", {})
    state.gold += rw.get("gold", 0)
    state.stats_counters["gold_earned"] += rw.get("gold", 0)
    state.stats_counters["kills"] += 1
    state.stats_counters["battles"] += 1
    if result.get("is_mega"): state.stats_counters["boss_kills"] += 1
    elif result.get("is_boss"): state.stats_counters["boss_kills"] += 1
    gain = rw.get("xp", 0)
    for h in state.party:
        if h.alive:
            ups = grant_xp(h, gain)
            if ups:
                state.stats_counters.setdefault("levelups", 0)
    state.souls += rw.get("souls", 0)
    if rw.get("souls"):
        state.stats_counters["souls_total"] = state.stats_counters.get("souls_total", 0) + rw["souls"]
    # этажи
    state.battles_in_floor += 1
    if result.get("is_mega") or (state.battles_in_floor >= 3 and state.floor % 10 != 0):
        if not result.get("is_boss"):
            pass
    if result.get("is_boss") or result.get("is_mega") or state.battles_in_floor >= 3:
        if state.floor % 10 != 0 and state.battles_in_floor >= 3:
            state.floor += 1
            state.battles_in_floor = 0
            state.stats_counters["floors_cleared"] += 1
        elif result.get("is_boss") or result.get("is_mega"):
            state.floor += 1
            state.battles_in_floor = 0
            state.stats_counters["floors_cleared"] += 1
    loot = rng.random()
    if loot < 0.22:
        state.inventory.append({"name": "Точильный камень", "type": "stone", "power": 2})
    elif loot < 0.30:
        state.inventory.append({"name": "Амулет пепла", "type": "trinket", "power": 5})
    # ачивки
    def unlock(aid):
        if aid not in state.achievements:
            state.achievements.append(aid)
            unlocked.append(aid)
    if state.stats_counters["kills"] >= 1: unlock("first_blood")
    if state.stats_counters["boss_kills"] >= 1: unlock("first_boss")
    if state.souls >= 100: unlock("hundred")
    if state.stats_counters["battles"] >= 100: unlock("thousand")
    if state.floor >= 100: unlock("deep")
    if state.floor >= 500: unlock("deeper")
    if state.floor >= 1000: unlock("heart")
    if len(state.party) >= 6: unlock("full_party")
    return unlocked


def use_potion(state, kind):
    """Зелье в бою: лечит активного героя (40 HP) или мана (+30)."""
    if state.potions.get(kind, 0) > 0:
        state.potions[kind] -= 1
        state.stats_counters["potions_used"] += 1
        return 40 if kind == "heal" else 30
    return 0


def use_item(state, idx, hero=None):
    """Применение предмета из сумки. weapon/armor/trinket — экипировка.
    Предыдущий предмет того же слота возвращается в сумку (без потери).
    Бонусы не накапливаются: статы всегда пересчитываются из текущего equip."""
    try:
        idx = int(idx)
    except (TypeError, ValueError):
        return False, "Нет такого предмета."
    if idx < 0 or idx >= len(state.inventory):
        return False, i18n.tr("it_none")
    if hero is None:
        hero = next((h for h in state.party if h.alive), None) or (state.party[0] if state.party else None)
    if hero is None:
        return False, i18n.tr("it_no_hero")
    item = state.inventory[idx]
    typ = item.get("type", "")
    if typ == "potion":
        kind = "heal" if "лечения" in str(item.get("name", "")) else "mana"
        state.inventory.pop(idx)
        state.potions[kind] = state.potions.get(kind, 0) + 1
        return True, i18n.tr("it_to_potion", name=item.get("name", "?"))
    if typ not in ("weapon", "armor", "trinket"):
        return False, i18n.tr("it_cant")
    slot = "weapon" if typ == "weapon" else ("armor" if typ == "armor" else "trinket")
    prev = (hero.equip or {}).get(slot)
    hero.equip = dict(hero.equip or {})
    hero.equip[slot] = item
    state.inventory.pop(idx)
    if prev:
        state.inventory.append(prev)
    return True, i18n.tr("it_equipped", name=item.get("name", "?"))


def buy_item(state, idx, hero=None):
    if idx < 0 or idx >= len(SHOP_STOCK):
        return False, i18n.tr("it_none")
    name, typ, price, desc = SHOP_STOCK[idx]
    discount = hero.soul_bonus.get("shop_discount", 0) if hero else 0
    cost = int(price * (1 - discount))
    if state.gold < cost:
        return False, i18n.tr("need_gold", n=cost)
    state.gold -= cost
    if typ == "potion":
        kind = "heal" if "лечения" in name else "mana"
        state.potions[kind] = state.potions.get(kind, 0) + 1
    else:
        state.inventory.append({"name": name, "type": typ, "power": 5, "desc": desc})
    return True, i18n.tr("it_bought", name=name)


def forge_upgrade(state, what):
    lvl = state.weapon_lvl if False else 0  # кузница теперь на героя
    return False, "Кузница применяется к герою (см. forge_hero)."


def forge_hero(state, hero, what):
    if what == "weapon":
        lvl = hero.weapon_lvl
    elif what == "armor":
        lvl = hero.armor_lvl
    else:
        return False, i18n.tr("forge_what")
    cost = FORGE_COST(lvl)
    if state.gold < cost:
        return False, i18n.tr("need_gold", n=cost)
    state.gold -= cost
    if what == "weapon":
        hero.weapon_lvl += 1
    else:
        hero.armor_lvl += 1
    return True, i18n.tr("forge_up", name=hero.name, slot=i18n.tr("weapon" if what == "weapon" else "armor"), n=lvl + 1)


def soul_purchase(state, idx):
    if isinstance(idx, str):
        idx = SOUL_BONUS_KEYS.index(idx) if idx in SOUL_BONUS_KEYS else -1
    if idx < 0 or idx >= len(SOUL_UPGRADES):
        return False, i18n.tr("it_none")
    key = SOUL_BONUS_KEYS[idx]
    cost = SOUL_COST(idx)
    if state.souls < cost:
        return False, i18n.tr("need_souls", n=cost)
    # кап: один дар не сильнее +100% (20 покупок), иначе баланс ломается
    cur = state.party[0].soul_bonus.get(key, 0) if state.party else 0
    if cur >= 1.0:
        return False, "Предел дара достигнут."
    state.souls -= cost
    add = min(0.05, 1.0 - cur)
    for h in state.party:
        h.soul_bonus[key] = min(1.0, h.soul_bonus.get(key, 0) + add)
    return True, i18n.tr("soul_up", name=SOUL_UPGRADES[idx][0])


def achievements_status(state):
    return [(aid, name, desc, aid in state.achievements)
            for aid, name, desc in ACHIEVEMENTS]
