# -*- coding: utf-8 -*-
"""events.py — E14: события этажей (главы 1–100).
Все эффекты мгновенные — никаких временных баффов, которые надо хранить в сейве.
Появление: после победы на этаже, шанс ~18%, не чаще 1 события на 2 этажа.
Событие никогда не блокирует продвижение (софтлок исключён).
"""
import i18n

# (id, title_key, desc_key, [(choice_key, fn(state, rng) -> str)])
EVENT_POOL = []


def _reg(eid, title, desc, choices):
    EVENT_POOL.append((eid, title, desc, choices))


def _clamp_hp(h, delta_frac):
    h.hp_frac = max(0.05, min(1.0, h.hp_frac + delta_frac))


def reg_events():
    if EVENT_POOL:
        return
    def altar_give(st, rng):
        cost = 30 + st.floor * 2
        if st.gold < cost:
            return i18n.tr("ev_need_gold", cost=cost)
        st.gold -= cost
        st.souls += 2
        return i18n.tr("ev_altar_a1")
    def altar_refuse(st, rng):
        return i18n.tr("ev_no_effect")
    def sell_item(st, rng):
        if not st.inventory:
            return i18n.tr("ev_no_effect")
        it = st.inventory.pop(0)
        gold = 40 * int(it.get("power", 5) or 5)
        st.gold += gold
        return i18n.tr("ev_sold", name=it.get("name", "?"), n=gold)
    def trader_potion(st, rng):
        st.potions["heal"] = st.potions.get("heal", 0) + 1
        return i18n.tr("ev_trader_potion")
    def seal_accept(st, rng):
        h = st.party[0]
        _clamp_hp(h, -0.25)
        st.gold += 150 + st.floor * 3
        return i18n.tr("ev_seal_a1")
    def seal_refuse(st, rng):
        return i18n.tr("ev_no_effect")
    def fountain_heal(st, rng):
        for h in st.party:
            h.alive = True
            h.hp_frac = 1.0
        return i18n.tr("ev_fountain_a1")
    def fountain_mana(st, rng):
        st.potions["mana"] = st.potions.get("mana", 0) + 2
        return i18n.tr("ev_fountain_a2")
    def stash_take(st, rng):
        st.gold += 60 + st.floor * 4
        return i18n.tr("ev_stash_a1")
    def stash_leave(st, rng):
        return i18n.tr("ev_no_effect")
    def mentor_xp(st, rng):
        h = max(st.party, key=lambda x: x.level)
        h.xp += int(h.xp_next() * 0.35)
        return i18n.tr("ev_mentor_a1", name=h.name)
    def mentor_gold(st, rng):
        st.gold += 80
        return i18n.tr("ev_mentor_a2")
    def chest_open(st, rng):
        if rng.random() < 0.3:
            _clamp_hp(st.party[0], -0.2)
            return i18n.tr("ev_chest_trap")
        name, typ, price, desc = ("Кольцо углей", "trinket", 90, "+5% к силе")
        st.inventory.append({"name": name, "type": typ, "power": 5})
        return i18n.tr("ev_chest_item")
    def chest_ignore(st, rng):
        return i18n.tr("ev_no_effect")
    def rain_push(st, rng):
        for h in st.party:
            _clamp_hp(h, -0.1)
        return i18n.tr("ev_rain_a1")
    def rain_shelter(st, rng):
        cost = 40
        if st.gold < cost:
            _clamp_hp(st.party[0], -0.1)
            return i18n.tr("ev_rain_nogold")
        st.gold -= cost
        return i18n.tr("ev_rain_a2")

    _reg("altar", "ev_altar_t", "ev_altar_d",
         [("ev_altar_c1", altar_give), ("ev_altar_c2", altar_refuse)])
    _reg("trader", "ev_trader_t", "ev_trader_d",
         [("ev_trader_c1", sell_item), ("ev_trader_c2", trader_potion)])
    _reg("seal", "ev_seal_t", "ev_seal_d",
         [("ev_seal_c1", seal_accept), ("ev_seal_c2", seal_refuse)])
    _reg("fountain", "ev_fountain_t", "ev_fountain_d",
         [("ev_fountain_c1", fountain_heal), ("ev_fountain_c2", fountain_mana)])
    _reg("stash", "ev_stash_t", "ev_stash_d",
         [("ev_stash_c1", stash_take), ("ev_stash_c2", stash_leave)])
    _reg("mentor", "ev_mentor_t", "ev_mentor_d",
         [("ev_mentor_c1", mentor_xp), ("ev_mentor_c2", mentor_gold)])
    _reg("chest", "ev_chest_t", "ev_chest_d",
         [("ev_chest_c1", chest_open), ("ev_chest_c2", chest_ignore)])
    _reg("rain", "ev_rain_t", "ev_rain_d",
         [("ev_rain_c1", rain_push), ("ev_rain_c2", rain_shelter)])


reg_events()


def roll(state, rng, floor_gap):
    """Событие после победы. Не чаще, чем раз в floor_gap этажей."""
    if state.floor - state.last_event_floor < floor_gap:
        return None
    if rng.random() >= 0.18:
        return None
    state.last_event_floor = state.floor
    return EVENT_POOL[rng.randrange(len(EVENT_POOL))]


def choose(state, event, idx, rng):
    """Выбор в событии. idx невалиден → нейтральный отказ без эффектов."""
    try:
        idx = int(idx)
    except (TypeError, ValueError):
        idx = -1
    choices = event[3]
    if idx < 0 or idx >= len(choices):
        return i18n.tr("ev_no_effect")
    import random as _r
    return choices[idx][1](state, rng or _r.Random(state.floor))
