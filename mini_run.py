# -*- coding: utf-8 -*-
"""ЭХО ПЕПЛА v5 — минигейм «Пепельный Забег».
Джойстик слева (UI-хост), автоатака, волны слабых мобов 3–5 минут,
выбор 1 из 3 карт усиления после каждой волны. Награды: осколки/предмет/шанс души.

Чистая логика без Kivy: движок выдаёт состояние (позиции, HP врагов),
UI-хост рендерит. Джойстик даёт вектор (dx, dy) от -1 до 1.
"""
import math
import random

RUN_DURATION = 210  # секунд логического времени (3.5 мин)
WAVE_INTERVAL = 30
PICKS_OFFER = 3

# карты усиления: (id, имя, описание, применение)
CARDS = [
    ("dmg", "Ярость пепла", "+20% урона до конца забега", "dmg"),
    ("spd", "Ветер на пятках", "+15% скорости", "spd"),
    ("hp", "Каменное сердце", "+25% макс HP и лечение", "hp"),
    ("area", "Град искр", "Атаки задевают соседей (+30%)", "area"),
    ("cd", "Печать молнии", "Кулдаун навыка короче на 25%", "cd"),
    ("thorn", "Шипы праха", "Отражение 20% урона", "thorn"),
    ("life", "Эхо жизни", "Каждая волна лечит 15% HP", "life"),
]


class RunHero:
    def __init__(self, hp, atk, spd, skill_cd, skill_power, skill_tag):
        self.max_hp = hp
        self.hp = hp
        self.atk = atk
        self.spd = spd
        self.x, self.y = 0.0, 0.0
        self.skill_cd = skill_cd
        self.skill_power = skill_power
        self.skill_tag = skill_tag
        self.cd_left = 0.0
        self.mods = {"dmg": 1.0, "spd": 1.0, "area": 0.0, "cd": 1.0, "thorn": 0.0}

    def apply_card(self, card_id):
        m = self.mods
        if card_id == "dmg":
            m["dmg"] *= 1.2
        elif card_id == "spd":
            m["spd"] *= 1.15
        elif card_id == "hp":
            self.max_hp = int(self.max_hp * 1.25)
            self.hp = self.max_hp
        elif card_id == "area":
            m["area"] += 0.3
        elif card_id == "cd":
            m["cd"] *= 0.75
        elif card_id == "thorn":
            m["thorn"] += 0.2
        elif card_id == "life":
            self.hp = min(self.max_hp, self.hp + int(self.max_hp * 0.15))

    def skill_interval(self):
        return max(0.4, self.skill_cd * self.mods["cd"])


class RunEnemy:
    __slots__ = ("x", "y", "hp", "max_hp", "atk", "spd", "alive", "cooldown")

    def __init__(self, x, y, hp, atk, spd):
        self.x, self.y = x, y
        self.hp = self.max_hp = hp
        self.atk, self.spd = atk, spd
        self.alive = True
        self.cooldown = 0.0


class AshenRun:
    """Движок минигейма. step(dt) — логический шаг; состояние — словари для UI."""

    def __init__(self, hero, rng=None):
        self.hero = RunHero(int(hero.max_hp()), int(hero.stats()["atk"]), hero.stats()["spd"], 3.0, 1.8, "magic")
        self.hero_cls = getattr(hero, "cls_id", None)  # для подбора спрайта героя
        self.rng = rng or random.Random()
        self.time = 0.0
        self.wave = 0
        self.kills = 0
        self.enemies = []
        self.pending_cards = None
        self.over = False
        self.shard_drops = 0
        self._next_wave_at = 0.0
        self._attack_damage_remainder = 0.0

    # ---------- волны ----------
    def spawn_wave(self):
        self.wave += 1
        w = self.wave
        count = 4 + int(w * 1.2)
        for _ in range(count):
            ang = self.rng.random() * 6.283
            r = 0.75 + self.rng.random() * 0.35
            hp = int(4 + w * 2.5)
            atk = int(1 + w * 0.7)
            spd = 0.10 + w * 0.004 + self.rng.random() * 0.04
            self.enemies.append(RunEnemy(r * math.cos(ang), r * math.sin(ang), hp, atk, spd))

    # ---------- шаг ----------
    def step(self, dt, joy=(0.0, 0.0)):
        """dt в секундах логического времени (0.05–0.2). joy — вектор движения."""
        if self.over:
            return
        if self.pending_cards:
            return  # ждём выбора карты (UI)
        self.time += dt
        if self.time >= RUN_DURATION:
            self.over = True
            return
        if self.time >= self._next_wave_at:
            self._next_wave_at += WAVE_INTERVAL
            self.spawn_wave()
            h = self.hero
            if "life" in getattr(self, "taken", []):
                h.hp = min(h.max_hp, h.hp + int(h.max_hp * 0.15))
            if self.wave > 1:
                self.offer_cards()
                return
        h = self.hero
        jx, jy = joy
        mag = (jx * jx + jy * jy) ** 0.5
        if mag > 0.15:
            jx, jy = jx / max(1.0, mag), jy / max(1.0, mag)
            h.x = max(-1.0, min(1.0, h.x + jx * h.spd * h.mods["spd"] * dt))
            h.y = max(-1.0, min(1.0, h.y + jy * h.spd * h.mods["spd"] * dt))
        # автоатака: ближайший враг
        tgt = min((e for e in self.enemies if e.alive),
                  key=lambda e: (e.x - h.x) ** 2 + (e.y - h.y) ** 2, default=None)
        if tgt is not None:
            raw_dmg = h.atk * 0.5 * h.mods["dmg"] * dt + self._attack_damage_remainder
            dmg = int(raw_dmg)
            self._attack_damage_remainder = raw_dmg - dmg
            self._hit(tgt, dmg, splash=h.mods["area"])
        # враги идут к герою
        for e in self.enemies:
            if not e.alive:
                continue
            dx, dy = h.x - e.x, h.y - e.y
            d = (dx * dx + dy * dy) ** 0.5 or 1e-6
            if d > 0.06:
                e.x += dx / d * e.spd * dt
                e.y += dy / d * e.spd * dt
            else:
                e.cooldown -= dt
                if e.cooldown <= 0:
                    e.cooldown = 1.5
                    dmg = int(e.atk)
                    h.hp = max(0.0, h.hp - dmg)
                    if h.mods["thorn"] > 0:
                        self._hit(e, int(dmg * h.mods["thorn"]))
        # кулдаун навыка
        h.cd_left = max(0.0, h.cd_left - dt)
        # уборка мёртвых
        dead = [e for e in self.enemies if not e.alive]
        if dead:
            self.kills += len(dead)
            self.shard_drops += len(dead) // 3
            self.enemies = [e for e in self.enemies if e.alive]
        if h.hp <= 0:
            h.hp = 0.0
            self.over = True

    def _hit(self, e, dmg, splash=0.0):
        e.hp -= dmg
        if e.hp <= 0:
            e.alive = False
        if splash > 0:
            for o in self.enemies:
                if o is not e and o.alive:
                    if (o.x - e.x) ** 2 + (o.y - e.y) ** 2 < 0.08:
                        o.hp -= int(dmg * splash)
                        if o.hp <= 0:
                            o.alive = False

    def cast_skill(self):
        """Кнопка навыка: веерный урон вокруг героя. Кулдаун — только при попадании."""
        if self.over or self.hero.cd_left > 0:
            return False
        h = self.hero
        hit = 0
        for e in self.enemies:
            if e.alive and (e.x - h.x) ** 2 + (e.y - h.y) ** 2 < 0.64:
                self._hit(e, int(h.atk * h.skill_power * h.mods["dmg"]))
                hit += 1
        if hit:
            h.cd_left = h.skill_interval()
        return hit > 0

    def offer_cards(self):
        """Выбор 1 из 3 карт после каждой волны (или по завершении забега)."""
        if self.pending_cards:
            by_id = {c[0]: c for c in CARDS}
            return [(by_id[i][0], by_id[i][1], by_id[i][2]) for i in self.pending_cards]
        pool = [c for c in CARDS if c[0] not in getattr(self, "taken", [])]
        n = min(PICKS_OFFER, len(pool))
        cards = self.rng.sample(pool, n)
        self.pending_cards = [c[0] for c in cards]
        return [(c[0], c[1], c[2]) for c in cards]

    def pick_card(self, card_id):
        if not self.pending_cards or card_id not in self.pending_cards:
            return False
        taken = getattr(self, "taken", None)
        if taken is None:
            taken = self.taken = []
        taken.append(card_id)
        self.hero.apply_card(card_id)
        self.pending_cards = None
        return True

    # ---------- результат ----------
    def result(self):
        """(время, волна, убийства, осколки, предмет?, души?)."""
        won = self.time >= RUN_DURATION
        shards = self.shard_drops + (10 if won else 0)
        item = self.rng.random() < (0.45 if won else 0.15)
        soul = self.rng.random() < (0.25 if won else 0.05)
        return {"time": round(self.time, 1), "waves": self.wave, "kills": self.kills,
                "shards": shards, "item": item, "soul": soul, "won": won}

    def snapshot(self):
        """Состояние для UI-рендера."""
        return {"hero": {"x": round(self.hero.x, 3), "y": round(self.hero.y, 3),
                         "hp": int(self.hero.hp), "max": int(self.hero.max_hp),
                         "cd": round(self.hero.cd_left, 2), "cd_max": round(self.hero.skill_interval(), 2),
                         "cls": self.hero_cls},
                "enemies": [{"x": round(e.x, 3), "y": round(e.y, 3), "hp": e.hp, "max": e.max_hp}
                            for e in self.enemies if e.alive],
                "wave": self.wave, "time": round(self.time, 1), "kills": self.kills,
                "cards": self.pending_cards, "over": self.over}
