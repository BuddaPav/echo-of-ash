# -*- coding: utf-8 -*-
"""ЭХО ПЕПЛА v5 — баланс: масштаб зон, награды, формулы."""
import random
from data_content import ZONES

DIFF_MULT = {"easy": 0.85, "normal": 1.0, "hard": 1.12}
DIFF_NAME = {"easy": "Лёгкая", "normal": "Средняя", "hard": "Сложная"}


# Калибровочные коэффициенты масштаба (подбираются симулятором)
BAL = {"e_base_hp": 4.8, "e_base_atk": 0.6, "dfn_pow": 0.02,
       "boss_hp": 5.2, "boss_atk": 2.0, "mega_hp": 4.5, "mega_atk": 2.5}


def expected_level(floor):
    """Уровень героя, ожидаемый на этаже: согласован с кривой XP.
    XP за этаж ~ 12+5.5*f^0.9; до уровня l ~ 10.6*l^2.35."""
    return max(1, int(0.59 * (max(1, floor) ** 0.81)) + 2)


def scale(floor, tier="normal", party_size=3):
    """Масштаб врагов согласован с кривой прокачки героя.
    Возвращает (hp_mult, atk_mult, dfn_mult).
    Защита врага растёт медленно — иначе урон героев падает до нуля."""
    l = expected_level(floor)
    pm = max(1.0, party_size ** 0.9)
    pm_atk = max(1.0, party_size ** 0.35)
    hp_mult = BAL["e_base_hp"] * (1 + 0.08 * (l - 1)) * pm
    atk_mult = BAL["e_base_atk"] * (1 + 0.09 * (l - 1)) * pm_atk
    dfn_mult = 1 + BAL["dfn_pow"] * (l - 1)
    if tier == "boss":
        hp_mult *= BAL["boss_hp"]; atk_mult *= BAL["boss_atk"]
    elif tier == "mega":
        hp_mult *= BAL["mega_hp"]; atk_mult *= BAL["mega_atk"]
    return hp_mult, atk_mult, dfn_mult


def rewards(floor, is_boss=False, is_mega=False):
    gold = int(10 + 4.2 * (floor ** 0.92))
    xp = int(12 + 5.5 * (floor ** 0.90))
    souls = 0
    if is_boss: gold = int(gold * 2.2); xp = int(xp * 1.8); souls = 2 + zone_idx_of(floor)
    if is_mega: gold = int(gold * 1.6); xp = int(xp * 1.5); souls = 8 + 2 * zone_idx_of(floor)
    return {"gold": gold, "xp": xp, "souls": souls}


def zone_idx_of(floor):
    from models import zone_of
    return ZONES.index(zone_of(floor))


def power(hp, atk, spd):
    """Сила юнита = HP × DPS (база сравнения)."""
    return hp * atk * (0.7 + 0.3 * spd / 10.0)


def party_power(heroes):
    s = 0.0
    for h in heroes:
        st = h.stats()
        s += power(st["hp"], st["atk"], st["spd"])
    return s


def floor_enemy_power(floor, rng, is_boss=False, is_mega=False, difficulty="normal"):
    from models import spawn_enemy
    e = spawn_enemy(floor, rng, is_boss, is_mega)
    mult = DIFF_MULT.get(difficulty, 1.0)
    return power(e.max_hp, e.atk, e.spd) * mult, e


def balance_check(party, floor, rng, difficulty="normal", trials=60):
    """Симулятор: партия против floor. Возвращает долю побед."""
    from combat import run_battle
    wins = 0
    for i in range(trials):
        heroes = [h for h in party if h.alive]
        if not heroes:
            return 0.0, None
        snap = [(h.hp_frac, h.alive) for h in party]
        r = run_battle(party, floor, rng=random.Random(1000 + i), difficulty=difficulty)
        if r["victory"]:
            wins += 1
        for h, (f, a) in zip(party, snap):
            h.hp_frac = f; h.alive = a
    return wins / max(1, trials), None
