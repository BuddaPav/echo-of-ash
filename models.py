# -*- coding: utf-8 -*-
"""ЭХО ПЕПЛА v5 — модели: герой, отряд, враг, состояние игрока."""
import os, json, random, math, time
from data_content import (RACE_BY_ID, CLASS_BY_ID, BASE_STATS, BRANCH_STATS,
                          SKILL_TEMPLATES, KIND_BY_ID, ELITE_MODS, ZONES,
                          ZONE_BY_ID, MEGA_BOSSES, gen_hero_name, mini_boss_name,
                          MINI_BOSS_ADJ)


def data_dir():
    """Каталог записи данных: на Android — приватная папка приложения,
    иначе рядом с кодом. Путь к сейву вычисляется в момент вызова, не при импорте."""
    env = os.environ
    try:
        from kivy.utils import platform
        if platform == "android":
            from kivy.app import App
            app = App.get_running_app()
            if app is not None:
                env = dict(env, ANDROID_PRIVATE=app.user_data_dir)
    except ImportError:
        pass
    if "ANDROID_PRIVATE" in env:  # python-for-android: приватная директория приложения
        d = env["ANDROID_PRIVATE"]
    elif "ANDROID_ARGUMENT" in env:  # запасной маркер Android
        d = env.get("ANDROID_APP_PATH", os.getcwd())
    else:
        d = os.path.dirname(os.path.abspath(__file__))
    try:
        os.makedirs(d, exist_ok=True)
    except OSError:
        d = os.getcwd()
    return d


def _save_path(kind="save"):
    base = os.path.join(data_dir(), kind + ".json")
    return base


def save_path():
    return _save_path("save")


def backup_path():
    return _save_path("save") + ".bak"


def hero_stats(race, cls, level, forge_weapon=0, forge_armor=0, soul_bonus=None):
    """Итоговые статы героя: база × ветка × раса + уровень + ковка + дары."""
    b = dict(BASE_STATS)
    br = BRANCH_STATS[cls[2]]
    for k in b:
        if k == "crit":
            b[k] = b[k] * br["crit"]
        else:
            b[k] = b[k] * br[k]
    m = RACE_BY_ID[race[0]][2]
    b["hp"] *= m.get("hp", 1.0)
    b["atk"] *= m.get("atk", 1.0) * m.get("magic", 1.0)
    b["dfn"] *= m.get("dfn", 1.0)
    b["spd"] *= m.get("spd", 1.0)
    b["mana"] *= m.get("mana", 1.0)
    b["hp"] *= (1 + 0.08 * (level - 1))
    b["atk"] *= (1 + 0.09 * (level - 1))
    b["dfn"] *= (1 + 0.09 * (level - 1))
    b["spd"] *= (1 + 0.015 * (level - 1))
    b["atk"] *= (1 + 0.07 * forge_weapon)
    b["dfn"] *= (1 + 0.07 * forge_armor)
    if soul_bonus:
        for k, v in soul_bonus.items():
            b[k] = b[k] * (1 + v)
    return {k: round(v, 2) for k, v in b.items()}


class Skill:
    __slots__ = ("name", "tag", "power", "cost", "cd", "effect")

    def __init__(self, name, tag, power, cost, cd, effect):
        self.name, self.tag, self.power = name, tag, power
        self.cost, self.cd, self.effect = cost, cd, effect

    def to_dict(self):
        return [self.name, self.tag, self.power, self.cost, self.cd, self.effect]


def skills_for(cls_id):
    """Сигнатурный навык класса + 3 альтернативы."""
    cls = CLASS_BY_ID[cls_id]
    branch = cls[2]
    t = SKILL_TEMPLATES[branch]
    sig = Skill(f"{cls[1]}: {t[0][0]}", t[0][1], t[0][2], t[0][3], t[0][4], t[0][5])
    alts = [Skill(n, tg, p, c, cd, e) for n, tg, p, c, cd, e in t[1:]]
    return sig, alts



class Hero:
    """Герой: раса + класс + уровень + навык + экипировка."""
    __slots__ = ("hero_id", "name", "race_id", "cls_id", "level", "xp",
                 "skill", "weapon_lvl", "armor_lvl", "soul_bonus", "alive", "hp_frac", "equip")

    def __init__(self, name, race_id, cls_id, level=1, xp=0, skill=None,
                 weapon_lvl=0, armor_lvl=0, soul_bonus=None, alive=True, hp_frac=1.0, hero_id=None,
                 equip=None):
        self.hero_id = hero_id or f"h{random.randint(10**8, 10**9-1)}"
        self.name, self.race_id, self.cls_id = name, race_id, cls_id
        self.level, self.xp = level, xp
        self.skill = skill
        self.weapon_lvl, self.armor_lvl = weapon_lvl, armor_lvl
        self.soul_bonus = soul_bonus or {}
        self.alive, self.hp_frac = alive, hp_frac
        self.equip = dict(equip or {})

    def race(self):
        return RACE_BY_ID[self.race_id]

    def cls(self):
        return CLASS_BY_ID[self.cls_id]

    def stats(self):
        st = hero_stats(self.race(), self.cls(), self.level,
                        self.weapon_lvl, self.armor_lvl, self.soul_bonus)
        # экипировка: бонусы пересчитываются заново при каждом вызове stats()
        # — дублирование при переодевании невозможно по построению.
        eq = getattr(self, "equip", None) or {}
        if eq:
            atk_bonus = max(0, int((eq.get("weapon") or {}).get("power", 0) if isinstance(eq.get("weapon"), dict) else 0))
            dfn_bonus = max(0, int((eq.get("armor") or {}).get("power", 0) if isinstance(eq.get("armor"), dict) else 0))
            hp_bonus = max(0, int((eq.get("trinket") or {}).get("power", 0) if isinstance(eq.get("trinket"), dict) else 0))
            # кап: суммарная надбавка не выше +30% на любом этаже
            atk_bonus = min(atk_bonus, 30)
            dfn_bonus = min(dfn_bonus, 30)
            hp_bonus = min(hp_bonus, 30)
            st["atk"] = round(st["atk"] * (1 + atk_bonus / 100.0), 2)
            st["dfn"] = round(st["dfn"] * (1 + dfn_bonus / 100.0), 2)
            st["hp"] = round(st["hp"] * (1 + hp_bonus / 200.0), 2)
        return st

    def max_hp(self):
        return self.stats()["hp"]

    def xp_next(self):
        return int(25 * (self.level ** 1.35))

    def skill_pool(self):
        sig, alts = skills_for(self.cls_id)
        return [sig] + alts

    def equipped_skill(self):
        if self.skill:
            sig, alts = skills_for(self.cls_id)
            for s in [sig] + alts:
                if s.name == self.skill:
                    return s
        return self.skill_pool()[0]

    def to_dict(self):
        return {"id": self.hero_id, "name": self.name, "race": self.race_id,
                "cls": self.cls_id, "level": self.level, "xp": self.xp,
                "skill": self.skill, "w": self.weapon_lvl, "a": self.armor_lvl,
                "souls": self.soul_bonus, "alive": self.alive, "hp_frac": self.hp_frac,
                "equip": self.equip}

    @classmethod
    def from_dict(cls, d):
        if not isinstance(d, dict):
            return None
        try:
            hp_frac = float(d.get("hp_frac", 1.0) or 1.0)
            if not math.isfinite(hp_frac):
                return None
            lvl = max(1, min(999, int(d.get("level", 1) or 1)))
            h = cls(str(d.get("name", "Безымянный")), str(d.get("race", "ashborn")),
                    str(d.get("cls", "guardian_cls")), lvl,
                    max(0, int(d.get("xp", 0) or 0)), d.get("skill"),
                    max(0, int(d.get("w", 0) or 0)), max(0, int(d.get("a", 0) or 0)),
                    dict(d.get("souls") or {}), bool(d.get("alive", True)),
                    max(0.0, min(1.0, hp_frac)), d.get("id") or f"h{random.randint(10**8, 10**9-1)}",
                    dict(d.get("equip") or {}))
            return h
        except Exception:
            return None


class Enemy:
    """Враг: вид × элитные модификаторы × масштаб зоны."""
    __slots__ = ("kind_id", "name", "hp", "max_hp", "atk", "dfn", "spd",
                 "resists", "mods", "is_boss", "aura", "counter", "tags")

    def __init__(self, kind_id, name, hp, atk, dfn, spd, resists, mods, is_boss=False):
        self.kind_id = kind_id
        self.name, self.mods, self.is_boss = name, mods, is_boss
        self.hp = self.max_hp = hp
        self.atk, self.dfn, self.spd = atk, dfn, spd
        self.resists = dict(resists)
        self.aura = [m for m in mods if "aura" in ELITE_MODS[[x[0] for x in ELITE_MODS].index(m)][2]]
        self.counter = any(ELITE_MODS[[x[0] for x in ELITE_MODS].index(m)][2].get("counter") for m in mods)
        self.tags = tuple(m for m in mods if "aura" not in ELITE_MODS[[x[0] for x in ELITE_MODS].index(m)][2])

    def alive(self):
        return self.hp > 0

    def to_dict(self):
        return {"kind": self.kind_id, "name": self.name, "hp": self.hp,
                "max": self.max_hp, "atk": self.atk, "dfn": self.dfn,
                "spd": self.spd, "res": self.resists, "mods": self.mods, "boss": self.is_boss}


def elite_probability(floor):
    """Вероятность элитных модификаторов растёт с этажом (с потолком)."""
    return min(0.35, 0.10 + 0.003 * floor)


def zone_of(floor):
    if floor < ZONES[0][3][0]:
        return ZONES[0]  # этаж 0 и отрицательные — первая зона, а не последняя
    for z in ZONES:
        if z[3][0] <= floor <= z[3][1]:
            return z
    return ZONES[-1]


def spawn_enemy(floor, rng, is_boss=False, is_mega=False, party_size=3):
    """Сборка врага: вид × модификаторы × масштаб."""
    from balance import scale
    z = zone_of(floor)
    zone_idx = ZONES.index(z)
    pool_floor = min(len(KIND_BY_ID), 8 + zone_idx * 2)
    kinds = list(KIND_BY_ID.values())[:pool_floor]
    kind = kinds[rng.randrange(len(kinds))]
    mods = []
    if is_boss or is_mega:
        pass
    else:
        p = elite_probability(floor)
        roll = rng.random()
        if roll < p:
            mods.append(ELITE_MODS[rng.randrange(len(ELITE_MODS))][0])
        if floor > 500 and rng.random() < p * 0.3:
            mods.append(ELITE_MODS[rng.randrange(len(ELITE_MODS))][0])
        if floor > 800 and rng.random() < p * 0.15:
            mods.append(ELITE_MODS[rng.randrange(len(ELITE_MODS))][0])
    sc_h, sc_a, sc_d = scale(floor, "mega" if is_mega else ("boss" if is_boss else "normal"), party_size)
    m = {"hp": sc_h, "atk": sc_a, "dfn": sc_d, "spd": min(2.5, 1 + 0.004 * floor)}
    for mid in mods:
        em = ELITE_MODS[[x[0] for x in ELITE_MODS].index(mid)][2]
        for k in ("hp", "atk", "dfn", "spd"):
            m[k] = m.get(k, 1.0) * em.get(k, 1.0)
    name = kind[1]
    if mods:
        name = f"{ELITE_MODS[[x[0] for x in ELITE_MODS].index(mods[0])][1]} {name}"
    if is_boss:
        adj = MINI_BOSS_ADJ[(zone_idx * 3 + floor % 5) % 5]
        name = f"{adj} {name}"
    if is_mega:
        name = MEGA_BOSSES[zone_idx % len(MEGA_BOSSES)]
    hp = int(kind[2] * m["hp"]); atk = int(kind[3] * m["atk"]); dfn = int(kind[4] * m["dfn"])
    resists = dict(kind[6])
    if floor < 50:
        # ранняя страховка: полные иммунитеты на старте ослаблены до 60%
        resists = {t: (0.6 if v >= 0.95 else v) for t, v in resists.items()}
    return Enemy(kind[0], name, hp, max(1, atk), max(0, dfn),
                 round(kind[5] * m["spd"], 2), resists, mods, is_boss or is_mega)


class PlayerState:
    """Прогресс игрока: отряд, ресурсы, сложность, этаж."""
    def __init__(self, name="Безымянный", difficulty="normal"):
        self.name = name
        self.difficulty = difficulty
        self.party = []
        self.gold = 120
        self.souls = 0
        self.floor = 1
        self.battles_in_floor = 0
        self.floor_cleared = 0
        self.story_chapter = 1
        self.story_seen = []
        self.inventory = []
        self.potions = {"heal": 2, "mana": 1}
        self.achievements = []
        self.last_event_floor = 0
        self.stats_counters = self._default_stats()
        self.settings = self._default_settings()
        self.last_seen = time.time()  # патч 4: отметка для офлайн-прогресса

    def party_size(self):
        lv = max((h.level for h in self.party), default=1)
        if lv >= 80: return 6
        if lv >= 50: return 6 if lv >= 65 else 5
        if lv >= 30: return 4
        return 3

    def add_hero(self, hero):
        if len(self.party) < self.party_size():
            self.party.append(hero); return True
        return False

    def alive_party(self):
        return [h for h in self.party if h.alive]

    def to_dict(self):
        return {"name": self.name, "diff": self.difficulty,
                "save_version": 1,
                "party": [h.to_dict() for h in self.party],
                "gold": self.gold, "souls": self.souls, "floor": self.floor,
                "battles_in_floor": self.battles_in_floor,
                "floor_cleared": self.floor_cleared,
                "chapter": self.story_chapter, "seen": self.story_seen,
                "inv": self.inventory, "potions": self.potions,
                "ach": self.achievements, "stats": self.stats_counters,
                "settings": self.settings, "last_event_floor": self.last_event_floor,
                "last_seen": self.last_seen}

    @classmethod
    def from_dict(cls, d):
        try:
            p = cls(d.get("name", "Безымянный"), d.get("diff", "normal"))
            p.party = [h for h in (Hero.from_dict(x) for x in d.get("party", [])) if h]
            if not p.party:
                return None
            p.gold = max(0, int(d.get("gold", 120) or 0))
            p.souls = max(0, int(d.get("souls", 0) or 0))
            p.floor = max(1, int(d.get("floor", 1) or 1))
            p.battles_in_floor = max(0, int(d.get("battles_in_floor", 0) or 0))
            p.floor_cleared = max(0, int(d.get("floor_cleared", 0) or 0))
            p.story_chapter = max(1, int(d.get("chapter", 1) or 1))
            p.story_seen = list(d.get("seen", []))
            p.inventory = [x for x in d.get("inv", []) if isinstance(x, dict)]
            # слияние с дефолтами: старые сейвы без новых ключей не роняют игру
            p.potions = {"heal": 2, "mana": 1}
            for k, v in (d.get("potions") or {}).items():
                if k in ("heal", "mana"):
                    p.potions[k] = max(0, int(v or 0))
            p.achievements = list(d.get("ach", []))
            p.last_event_floor = max(0, int(d.get("last_event_floor", 0) or 0))
            p.stats_counters = dict(cls._default_stats())
            p.stats_counters.update(d.get("stats") or {})
            p.settings = dict(cls._default_settings())
            p.settings.update(d.get("settings") or {})
            # патч 4: отметка времени сейва; старые сейвы берут «сейчас» (без начисления)
            try:
                p.last_seen = float(d.get("last_seen") or 0) or time.time()
            except (TypeError, ValueError):
                p.last_seen = time.time()
            return p
        except Exception:
            return None

    OFFLINE_CAP_MIN = 720   # патч 4: кап накопления — 12 часов
    OFFLINE_MIN_MIN = 5     # короче 5 минут офлайна не считаем

    def collect_offline(self):
        """Награда за время в офлайне (патч 4, паттерн жанра: Melvor/Nonstop).
        Доход = минуты × базовая награда текущего этажа × 0.08 × множитель сложности,
        с капом 12 ч. Души не начисляются — премиум-валюта остаётся за боссами.
        Начисление мгновенное и сохраняется вызывающим кодом."""
        from balance import rewards, DIFF_MULT
        now = time.time()
        last = float(getattr(self, "last_seen", 0.0) or 0.0) or now
        self.last_seen = now
        mins = int((now - last) // 60)
        mins = max(0, min(mins, self.OFFLINE_CAP_MIN))
        if mins < self.OFFLINE_MIN_MIN:
            return {}
        mult = DIFF_MULT.get(self.difficulty, 1.0)
        rw = rewards(max(1, self.floor))
        gold = int(rw.get("gold", 0) * mult * 0.08 * mins)
        xp = int(rw.get("xp", 0) * mult * 0.08 * mins)
        if gold <= 0 and xp <= 0:
            return {}
        self.gold += gold
        for h in self.party:
            if h.alive:
                from economy import grant_xp
                grant_xp(h, xp)
        return {"mins": mins, "gold": gold, "xp": xp}

    @staticmethod
    def _default_stats():
        return {"kills": 0, "boss_kills": 0, "deaths": 0,
                "floors_cleared": 0, "battles": 0, "potions_used": 0,
                "gold_earned": 0, "arena_wins": 0, "mini_waves": 0,
                "souls_total": 0, "levelups": 0, "permadeaths": 0}

    @staticmethod
    def _default_settings():
        return {"music": True, "sfx": True, "vibration": True,
                "story_mode": "background", "auto_default": False, "lang": "ru"}

    @classmethod
    def has_save(cls):
        path = globals().get("SAVE_FILE") or save_path()
        for candidate in (path, globals().get("SAVE_BACKUP") or path + ".bak"):
            if not os.path.isfile(candidate):
                continue
            try:
                with open(candidate, encoding="utf-8") as f:
                    if cls.from_dict(json.load(f)) is not None:
                        return True
            except (OSError, ValueError, TypeError):
                continue
        return False

    def save(self, path=None):
        path = path or (globals().get("SAVE_FILE") or save_path())
        bak = globals().get("SAVE_BACKUP") or (path + ".bak")
        try:
            data = json.dumps(self.to_dict(), ensure_ascii=False)
            # 1) атомарная резервная копия текущего сейва (tmp → fsync → replace)
            if os.path.exists(path):
                try:
                    with open(path, "r", encoding="utf-8", errors="replace") as old:
                        old_data = old.read()
                    tmp_b = bak + ".tmp"
                    with open(tmp_b, "w", encoding="utf-8") as f:
                        f.write(old_data)
                        f.flush()
                        os.fsync(f.fileno())
                    os.replace(tmp_b, bak)
                except OSError:
                    pass
            # 2) атомарная запись нового: tmp → flush → fsync → os.replace
            tmp = path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                f.write(data)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, path)
            return True
        except OSError:
            return False

    @classmethod
    def load(cls, path=None):
        path = path or (globals().get("SAVE_FILE") or save_path())
        bak = globals().get("SAVE_BACKUP") or (path + ".bak")
        for p in (path, bak):
            if not os.path.isfile(p):
                continue
            try:
                with open(p, encoding="utf-8") as f:
                    r = cls.from_dict(json.load(f))
                    if r is not None:
                        return r
            except Exception:
                continue
        return cls()  # дефолт вместо None: «Продолжить» никогда не падает
