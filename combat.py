# -*- coding: utf-8 -*-
"""ЭХО ПЕПЛА v5 — боевой движок (RT-ready, пошаговая сетка тиков)."""
import random
import i18n
from data_content import RU_TAG
from models import spawn_enemy, zone_of, Skill
from data_content import ENEMY_SKILLS

ENEMY_SKILL_CHANCE = 0.35  # патч 4: врагам приём не каждый ход
from balance import DIFF_MULT, rewards

TICK = 0.3  # сек на тик UI
_ACTION_SEQ = 0  # E16: монотонный счётчик действий для state-machine анимаций


def _tag(tag):
    """Локализованное название типа урона; при отсутствии ключа — RU_TAG."""
    key = "tag_" + str(tag)
    s = i18n.tr(key)
    return s if s != key else RU_TAG.get(tag, tag)


class Unit:
    """Юнит боя (обёртка над героем или врагом)."""
    def __init__(self, is_hero, ref, hp, atk, dfn, spd, mana, crit, resists, name):
        self.is_hero, self.ref = is_hero, ref
        self.hp, self.max_hp = hp, hp
        self.atk, self.dfn, self.spd = atk, dfn, spd
        self.mana, self.max_mana = mana, mana
        self.crit = crit
        self.resists = dict(resists)
        self.name = name
        self.charge = 0.0
        self.cd_left = 0
        self.shield = 0
        self.dodge_bonus = 0.0
        self.atk_buff = 1.0
        self.dfn_buff = 1.0
        self.spd_buff = 1.0
        self.dot = []          # [(tag, dmg, turns)]
        self.frozen = 0
        self.stunned = 0
        self.rebirth_used = False
        self.reflect = 0.0
        self.regen = 0.0
        self.last_action = None   # E16: "attack"|"hit"|"death" для state-machine анимации
        self.action_ts = 0        # номер тика действия
        self.burn_on_hit = False

    def alive(self):
        return self.hp > 0


def make_hero_unit(h, party_size_bonus=1.0):
    st = h.stats()
    race = h.race()
    m = race[2]
    res = dict(m.get("resists", {}))
    u = Unit(True, h, st["hp"] * h.hp_frac * party_size_bonus, st["atk"],
             st["dfn"], st["spd"], st["mana"], st["crit"] + m.get("dodge", 0) * 0,
             res, h.name)
    u.dodge_bonus = m.get("dodge", 0.0)
    u.crit = st["crit"]
    if "burn_on_hit" in m.get("flags", ()):
        u.burn_on_hit = True
    return u


def make_enemy_unit(e, difficulty="normal", floor=1):
    u = Unit(False, e, e.max_hp * DIFF_MULT.get(difficulty, 1.0),
             e.atk * DIFF_MULT.get(difficulty, 1.0), e.dfn, e.spd, 0, 0.05,
             e.resists, e.name)
    u.crit = 0.05
    pool = ENEMY_SKILLS.get(e.kind_id)
    if pool:
        # патч 4: фирменный приём врага. Сила и шанс растут с этажом —
        # на ранних этажах приём лишь «привкус», глубже — заметная тактика.
        pw_mult = min(1.0, 0.30 + 0.014 * max(1, floor))
        u.enemy_skills = [Skill(pool[0], pool[1], pool[2] * pw_mult, 0, pool[3], pool[4])]
        u.mana = 999
        u.skill_chance = ENEMY_SKILL_CHANCE * pw_mult
        u.skill_casts = 0
    return u


def apply_tag(resists, tag):
    return resists.get(tag, 0.0)


def deal_damage(src, dst, raw, tag, rng, log=None, crit_mult=1.0):
    """Урон с учётом защиты, тегов, критов, уклонения, щитов."""
    dodge = min(0.35, dst.dodge_bonus)
    if rng.random() < dodge:
        if log is not None:
            log.append(i18n.tr("log_dodge", name=dst.name))
        return 0
    if dst.frozen > 0:
        crit_mult = max(crit_mult, 1.5)  # замороженные получают усиленный урон
    dmg = raw * crit_mult
    dmg = dmg * 100.0 / (100.0 + dst.dfn * dst.dfn_buff)
    res = apply_tag(dst.resists, tag)
    dmg *= (1.0 - max(-1.0, min(1.0, res)))
    if res >= 0.999:
        if log is not None:
            log.append(i18n.tr("log_resist", name=dst.name, tag=_tag(tag)))
        return 0
    eff_crit = src.crit
    if src.is_hero:
        # пассивка «элитный крит» — действует на удар, но не накапливается навсегда
        eff_crit += src.ref.soul_bonus.get("elite_crit", 0) if getattr(dst.ref, "mods", None) else 0
    crit = eff_crit > 0 and rng.random() < eff_crit
    if crit:
        dmg *= 1.6 * src.ref.soul_bonus.get("crit_dmg", 1.0) if src.is_hero else 1.6
    if src.is_hero and "rage_low_hp" in src.ref.race()[2].get("flags", ()):
        frac = src.hp / max(1, src.max_hp)
        if frac < 0.3:
            dmg *= 1.4
    if src.is_hero and src.ref.name:
        pass  # пассивка элитного крита применена выше без накопления
    if dst.shield > 0:
        absorbed = min(dst.shield, dmg)
        dst.shield -= absorbed
        dmg -= absorbed
    dmg = max(0, int(dmg))
    dst.hp = max(0, dst.hp - dmg)
    # E16: state-machine анимации (события фиксируются глобальным счётчиком)
    global _ACTION_SEQ
    _ACTION_SEQ += 1
    dst.last_action = "death" if not dst.alive() else "hit"
    dst.action_ts = _ACTION_SEQ
    if src.is_hero:
        src.last_action = "attack"
        src.action_ts = _ACTION_SEQ
    # аура «Проклятый»: атакующий получает тлеющее проклятие
    if (not dst.is_hero) and dst.alive() and "cursed" in (getattr(dst.ref, "aura", None) or ()):
        if src.is_hero:
            src.dot.append(("shadow", max(2, int(src.max_hp * 0.01)), 3))
            if log is not None:
                log.append(i18n.tr("log_curse", dst=dst.name, src=src.name))
    if src.is_hero and src.burn_on_hit and dst.alive():
        dst.dot.append(("fire", max(2, src.atk // 3), 2))
    if log is not None:
        if dmg:
            log.append(i18n.tr("log_hit", src=src.name, dst=dst.name, n=dmg, tag=_tag(tag))
                        + (i18n.tr("log_crit") if crit else ""))
        else:
            log.append(i18n.tr("log_none", src=src.name, dst=dst.name))
    return dmg


def use_skill(u, skill, allies, foes, rng, log):
    """Применение навыка с эффектом."""
    cost = skill.cost
    if u.is_hero and skill.effect == "heal":
        cost = int(cost * u.ref.soul_bonus.get("heal_cost", 1.0))  # Тваэ: −20% маны на исцеление
    if u.mana < cost or u.cd_left > 0:
        return False
    u.mana -= cost
    u.cd_left = skill.cd
    eff = skill.effect
    if eff.startswith("damage"):
        tgt = pick_target(foes, rng)
        if tgt is None:
            return True
        raw = u.atk * skill.power
        if eff == "damage_double" and rng.random() < 0.5:
            raw *= 2
        d = deal_damage(u, tgt, raw, skill.tag, rng, log)
        if eff == "damage_freeze" and tgt.alive() and rng.random() < 0.4:
            tgt.frozen = 1
            log.append(i18n.tr("log_frozen", name=tgt.name))
    elif eff == "drain":
        tgt = pick_target(foes, rng)
        if tgt is None: return True
        d = deal_damage(u, tgt, u.atk * skill.power, skill.tag, rng, log)
        if d:
            u.hp = min(u.max_hp, u.hp + d // 3)
    elif eff == "heal":
        tgt = min(allies, key=lambda x: x.hp / max(1, x.max_hp))
        heal = int(u.atk * skill.power)
        tgt.hp = min(tgt.max_hp, tgt.hp + heal)
        log.append(i18n.tr("log_heal", who=u.name, name=tgt.name, n=heal))
    elif eff == "shield":
        tgt = u
        tgt.shield += int(u.dfn * 2.2)
        log.append(i18n.tr("log_shield", who=u.name, n=tgt.shield))
    elif eff == "buff_atk":
        for a in allies: a.atk_buff = max(a.atk_buff, 1.25)
        log.append(i18n.tr("log_morale", who=u.name))
    elif eff == "buff_dfn":
        for a in allies: a.dfn_buff = max(a.dfn_buff, 1.3)
        log.append(i18n.tr("log_guard", who=u.name))
    elif eff == "buff_dodge":
        u.dodge_bonus = min(0.35, u.dodge_bonus + 0.15)
        log.append(i18n.tr("log_smoke", who=u.name))
    elif eff == "buff_spd":
        u.spd_buff = max(u.spd_buff, 1.4)
        log.append(i18n.tr("log_haste", who=u.name))
    elif eff == "dot":
        tgt = pick_target(foes, rng)
        if tgt is None: return True
        tgt.dot.append((skill.tag, max(2, int(u.atk * skill.power)), 3))
        log.append(i18n.tr("log_poison", name=tgt.name))
    elif eff == "reflect":
        u.reflect = 0.35
        log.append(i18n.tr("log_thorns", who=u.name))
    elif eff == "regen":
        u.regen = 0.12
        u.regen_ttl = 4  # реген конечен: иначе бой не кончается
        log.append(i18n.tr("log_mend", who=u.name))
    elif eff == "aoe_cure":
        for a in allies:
            a.dot = []
        log.append(i18n.tr("log_cleanse", who=u.name))
    return True


def pick_target(foes, rng):
    alive = [f for f in foes if f.alive()]
    return rng.choice(alive) if alive else None


def choose_auto_skill(u, allies, foes, rng):
    """Умный выбор навыка для автобоя: лечение раненых > атака > баффы."""
    pool = u.ref.skill_pool()
    wounded = [a for a in allies if a.alive() and a.hp / max(1, a.max_hp) < 0.75]
    hurt_self = u.hp / max(1, u.max_hp) < 0.75
    if wounded or hurt_self:
        for s in pool:
            if s.effect in ("heal", "regen", "aoe_cure") and u.cd_left == 0 and u.mana >= s.cost:
                return s
    tgt = pick_target(foes, rng)
    sig = pool[0]
    # физика заблокирована — ищем альтернативный урон по тегу
    if tgt is not None and sig.effect.startswith("damage") and tgt.resists.get(sig.tag, 0.0) >= 0.6:
        for s in pool:
            if (s.effect.startswith("damage") or s.effect == "drain") and tgt.resists.get(s.tag, 0.0) < 0.6:
                return s
    if u.cd_left == 0 and u.mana >= sig.cost and rng.random() < 0.55:
        return sig
    for s in pool[1:]:
        if s.effect.startswith("damage") and u.cd_left == 0 and u.mana >= s.cost and rng.random() < 0.3:
            if tgt is None or tgt.resists.get(s.tag, 0.0) < 0.6:
                return s
    return None


def auto_act(u, allies, foes, rng, log):
    """Базовое действие юнита."""
    tgt = pick_target(foes, rng)
    if tgt is None:
        return
    tag = "phys"
    raw = u.atk * u.atk_buff
    if u.is_hero and tgt.resists.get("phys", 0.0) >= 0.6:
        # Пепельный резонанс: физика не проходит — герой бьёт магией
        tag = "magic"
        raw *= 0.7
    deal_damage(u, tgt, raw, tag, rng, log)


def tick_state(u, log):
    """Тик состояний: дот, заморозка, регенерация."""
    if not u.alive():
        return
    for d in list(u.dot):
        tag, dmg, turns = d
        u.hp = max(0, u.hp - dmg)
        log.append(i18n.tr("log_dot", name=u.name, n=dmg, tag=_tag(tag)))
        if turns <= 1:
            u.dot.remove(d)
        else:
            u.dot[ u.dot.index(d) ] = (tag, dmg, turns - 1)
    if u.frozen > 0:
        u.frozen -= 1
    if u.stunned > 0:
        u.stunned -= 1
    if u.regen > 0 and u.alive():
        u.hp = min(u.max_hp, u.hp + int(u.max_hp * u.regen))
        u.regen_ttl = getattr(u, "regen_ttl", 0) - 1
        if u.regen_ttl <= 0:
            u.regen = 0
    if u.cd_left > 0:
        u.cd_left -= 1
    u.mana = min(u.max_mana, u.mana + 2)


def _spawn_foes(party, floor, rng, difficulty="normal"):
    """Спавн врагов с учётом размера отряда и типа этажа."""
    heroes = [h for h in party if h.alive]
    is_mega = is_mega_floor(floor)
    is_boss = (floor % 10 == 0) and not is_mega
    n_enemies = 1 if (is_boss or is_mega) else min(2, 1 + (floor // 250))
    ps = max(1, len(heroes))
    foes = [make_enemy_unit(spawn_enemy(floor, rng, is_boss, is_mega, party_size=ps),
                            difficulty, floor) for _ in range(n_enemies)]
    return heroes, foes, is_boss, is_mega


class BattleSession:
    """RT-сессия боя: step() — один тик для покадрового рендера, run_all() — мгновенный бой."""
    def __init__(self, party, floor, rng, difficulty="normal", auto=True):
        self.party, self.floor, self.rng = party, floor, rng
        self.difficulty, self.auto = difficulty, auto
        self.actions = []
        self.heroes, self.foes, self.is_boss, self.is_mega = _spawn_foes(party, floor, rng, difficulty)
        self.log = []
        if self.is_mega:
            self.log.append(i18n.tr("log_mega", name=self.foes[0].name))
        elif self.is_boss:
            self.log.append(i18n.tr("log_boss", name=self.foes[0].name))
        self.units = [make_hero_unit(h) for h in self.heroes] + self.foes
        self.herou = self.units[:len(self.heroes)]
        self.fallen = []
        self.t = 0
        self.over = False
        self.result = None

    def hero_units(self):
        """Текущее состояние героев для UI."""
        out = {}
        for u in self.herou:
            sk = u.ref.equipped_skill()
            out[u.ref.hero_id] = {"hp": u.hp, "max": u.max_hp, "mana": u.mana,
                                  "max_mana": u.max_mana, "cd": u.cd_left,
                                  "charge": max(0.0, min(1.0, u.charge)),
                                  "shield": u.shield,
                                  "skill": sk.to_dict() if sk else None,
                                  "name": u.name}
        return out

    def enemy_units(self):
        return [{"name": u.name, "hp": u.hp, "max": u.max_hp,
                 "id": getattr(u.ref, "kind_id", ""),
                 "mods": getattr(u.ref, "mods", []),
                 "anim": {"state": u.last_action, "ts": u.action_ts,
                          "dead": not u.alive()},
                 "boss": getattr(u.ref, "is_boss", False)} for u in self.foes]

    def cast_skill(self, hero_id):
        """Игрок вручную запускает навык героя (для UI без auto)."""
        if self.over:
            return False
        for u in self.herou:
            if u.ref.hero_id == hero_id and u.alive():
                allies, others = self.herou, self.foes
                sk = u.ref.equipped_skill()
                return use_skill(u, sk, allies, others, self.rng, self.log)
        return False

    def use_potion(self, hero_id, kind, ps=None):
        """Зелье в бою: +40 HP или +30 маны. kind: heal|mana. Списывает из сумки ps."""
        if self.over or kind not in ("heal", "mana"):
            return False
        unit = None
        for u in self.herou:
            if u.ref.hero_id == hero_id and u.alive():
                unit = u
                break
        if unit is None:
            return False
        if ps is not None:
            if ps.potions.get(kind, 0) <= 0:
                return False
            ps.potions[kind] -= 1
            ps.stats_counters["potions_used"] = ps.stats_counters.get("potions_used", 0) + 1
        if kind == "heal":
            unit.hp = min(unit.max_hp, unit.hp + 40)
            self.log.append(i18n.tr("log_potion_hp", name=unit.name))
        else:
            unit.mana = min(unit.max_mana, unit.mana + 30)
            self.log.append(i18n.tr("log_potion_mana", name=unit.name))
        return True

    def step(self):
        """Один тик. Возвращает True, если бой завершён."""
        if self.over:
            return True
        self.t += 1
        if self.t > 400:
            self.log.append("Бой затянулся — отряд отступает.")
            self._finish(False)
            return True
        for u in self.units:
            if u.alive():
                u.charge += u.spd * u.spd_buff * TICK / 10.0
                tick_state(u, self.log)
        for u in self.units:
            if not u.alive() or u.stunned > 0 or u.frozen > 0:
                continue
            if u.charge < 1.0:
                continue
            u.charge -= 1.0
            allies = self.herou if u.is_hero else self.foes
            others = self.foes if u.is_hero else self.herou
            did = False
            if u.is_hero and not self.auto:
                plan = None
                for a in self.actions:
                    if a.get("hero") == u.ref.hero_id:
                        plan = a
                        self.actions.remove(a)
                        break
                if plan:
                    sk = u.ref.equipped_skill()
                    did = use_skill(u, sk, allies, others, self.rng, self.log)
            if not did:
                if u.is_hero and not self.auto:
                    continue
                sk = choose_auto_skill(u, allies, others, self.rng) if u.is_hero else None
                if sk is not None:
                    use_skill(u, sk, allies, others, self.rng, self.log)
                else:
                    # патч 4: враги применяют фирменный приём с ограниченным шансом
                    pool = getattr(u, "enemy_skills", None)
                    if (pool and u.cd_left == 0 and u.skill_casts < 3
                            and self.rng.random() < getattr(u, "skill_chance", 0.0)):
                        u.skill_casts += 1
                        use_skill(u, self.rng.choice(pool), allies, others,
                                  self.rng, self.log)
                    else:
                        auto_act(u, allies, others, self.rng, self.log)
        for f in self.foes:
            if f.ref.counter and not f.alive() and self.rng.random() < 0.3 and not f.rebirth_used:
                f.rebirth_used = True
                f.hp = int(f.max_hp * 0.25)
                self.log.append(i18n.tr("log_rage", name=f.name))
        for h in self.herou:
            if not h.alive() and not h.rebirth_used and "rebirth" in h.ref.race()[2].get("flags", ()):
                h.rebirth_used = True
                h.hp = int(h.max_hp * 0.3)
                self.log.append(i18n.tr("log_rise", name=h.name))
        if all(not f.alive() for f in self.foes):
            self.log.append("Враги пали.")
            self._finish(True)
            return True
        if all(not h.alive() for h in self.herou):
            self.log.append("Отряд пал…")
            self._finish(False)
            return True
        return False

    def run_all(self):
        while not self.step():
            pass
        return self.result

    def _finish(self, victory):
        self.over = True
        self.result = _finish(self.units, self.herou, self.foes, self.party, victory,
                              self.log, self.floor, self.fallen, self.is_boss, self.is_mega)


def run_battle(party, floor, rng, difficulty="normal", actions=None, auto=True):
    """Полный бой (мгновенный). Возвращает результат: victory, log, rewards…"""
    if not [h for h in party if h.alive]:
        return {"victory": False, "log": ["Отряд мёртв."], "rewards": {}, "fallen": [], "hp_fracs": {}}
    s = BattleSession(party, floor, rng, difficulty, auto)
    s.actions = list(actions or [])
    s.run_all()
    return s.result


def _finish(units, herou, foes, party, victory, log, floor, fallen, is_boss, is_mega):
    # ВАЖНО: в party могут быть уже мёртвые герои (hard). herou содержит только живых —
    # пары формируем строго по живым, иначе hp_frac/fallen уходят не тем героям.
    alive_heroes = [h for h in party if h.alive]
    hp_fracs = {}
    for h, u in zip(alive_heroes, herou):
        if not u.alive():
            fallen.append(h.hero_id)
            h.alive = False
            h.hp_frac = 0.0
        else:
            h.hp_frac = max(0.0, min(1.0, u.hp / max(1, u.max_hp)))
        hp_fracs[h.hero_id] = h.hp_frac
    for h in party:
        if h.hero_id not in hp_fracs:
            hp_fracs[h.hero_id] = h.hp_frac
    r = {"victory": victory, "log": log, "rewards": {},
         "fallen": [h.name for h in party if not h.alive],
         "fallen_ids": list(fallen), "hp_fracs": hp_fracs,
         "is_boss": is_boss, "is_mega": is_mega,
         "enemy": (foes[0].ref.to_dict() if foes and hasattr(foes[0].ref, "to_dict") else (foes[0].__dict__ if foes else {}))}
    if victory:
        rw = rewards(floor, is_boss, is_mega)
        r["rewards"] = rw
    return r


def is_mega_floor(floor):
    from data_content import ZONES
    for z in ZONES:
        if z[3][0] <= floor <= z[3][1] and z[3][1] == floor:
            return True
    return False
