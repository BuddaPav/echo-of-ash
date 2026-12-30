# -*- coding: utf-8 -*-
"""ЭХО ПЕПЛА v5 — декларативные экраны UI.
Экран описывается как данные (дерево виджетов), Kivy-адаптер рендерит их.
Это позволяет проверять интерфейс без Kivy (selftest) и адаптировать под других хостов.

Элементы: {"t": тип, ...параметры}
  t: label, button, skill_button, hp_bar, bar, hero_row, enemy_row, choice_row,
     toggle, tabs, panel, bg, story_box, log_view
"""
import random
from data_content import RACES, CLASSES, SHOP_STOCK, RU_TAG, gen_hero_name, ZONES
from models import Hero, PlayerState, zone_of, MEGA_BOSSES
from balance import DIFF_NAME
from combat import is_mega_floor
import i18n
import assets


def L(key, **kw):
    return i18n.tr(key, **kw)


def _fmt(n):
    """Короткий формат больших чисел: до 10^15 целиком, дальше экспонента."""
    n = int(n)
    if n < 10 ** 15:
        return str(n)
    return f"{n:.2e}"


# ---------- титул ----------
def screen_title(state):
    # при сейве «Продолжить» первой и выделенной — возврат одним тапом
    # (Android убивает фоновый процесс, старт всегда с титула)
    els = [{"t": "bg", "file": "bg_title.png"},
           {"t": "emblem", "file": "enemy_p41_01.png", "h": 0.2},
           {"t": "label", "text": L("app_title"), "size": "xl", "align": "center"},
           {"t": "label", "text": L("subtitle"), "size": "s", "align": "center"}]
    if state is not None:
        els.append({"t": "button", "text": L("continue"), "action": "continue_game", "accent": True})
    els.extend([
        {"t": "button", "text": L("new_game"), "action": "new_game"},
        {"t": "button", "text": L("help"), "action": "help"},
        {"t": "button", "text": L("settings"), "action": "settings"}])
    return {"name": "title", "els": els}


# ---------- выбор расы/класса/имени ----------
def screen_choose_race(state):
    els = [{"t": "label", "text": L("choose_race"), "size": "l"},
           {"t": "panel"},
           [{"t": "choice_row", "id": r[0], "text": r[1],
             "desc": _race_desc(r[0]), "action": "pick_race"} for r in RACES],
           {"t": "button", "text": L("back"), "action": "back"}]
    return {"name": "choose_race", "els": els, "scroll": True}


def screen_choose_class(state):
    els = [{"t": "label", "text": L("choose_class"), "size": "l"},
           {"t": "panel"},
           [{"t": "choice_row", "id": c[0], "text": c[1],
             "desc": L({"war": "atk", "mage": "magic", "shadow": "spd", "holy": "dfn", "nature": "hp"}.get(c[2], "atk")) + " ×" + str(
                 {"war": 1.15, "mage": 1.35, "shadow": 1.2, "holy": 1.2, "nature": 1.05}[c[2]]),
             "action": "pick_class"} for c in CLASSES],
           {"t": "button", "text": L("back"), "action": "back"}]
    return {"name": "choose_class", "els": els, "scroll": True}


def screen_choose_name(state, seed=None):
    rng = state._name_rng if hasattr(state, "_name_rng") else random.Random(1)
    name = gen_hero_name(rng)
    els = [{"t": "label", "text": L("choose_name"), "size": "l"},
           {"t": "panel"},
           {"t": "label", "text": name, "size": "xl", "align": "center", "id": "hero_name"},
           {"t": "button", "text": L("reroll_name"), "action": "reroll_name"},
           {"t": "button", "text": L("confirm"), "action": "confirm_hero"}]
    state._suggested_name = name
    return {"name": "choose_name", "els": els}


def _race_desc(race_id):
    d = {"ashborn": "Восстание из пепла", "elf": "Скорость", "gorn": "Защита, невосприимчив к яду",
         "flame": "Поджог, иммун к огню", "iceborn": "Заморозка, иммун к льду", "shades": "Уклонение",
         "beast": "Живучесть", "apostate": "Магия", "gull": "Пол-физ вход", "dwarf": "Крит, кузница дешевле",
         "sand": "Яд не страшен, ночь сильнее", "river": "Мана, болота лечат", "winged": "Первый ход быстрее",
         "guardian": "Золото и опыт", "cursed": "Ярость при низком HP"}
    return d.get(race_id, "")


# ---------- хаб ----------
def screen_hub(state):
    z = zone_of(state.floor)
    is_boss = state.floor % 10 == 0 and not is_mega_floor(state.floor)
    is_mega = is_mega_floor(state.floor)
    head = L("mega_boss") if is_mega else (L("boss_here") if is_boss else z[1])
    els = [{"t": "bg", "file": z[2]},
           {"t": "label", "text": f"{L('floor')} {state.floor} — {head}", "size": "l"},
           {"t": "panel"},
           [{"t": "hero_row", "hero": h.to_dict(), "compact": True} for h in state.party],
           {"t": "panel"},
           {"t": "button", "text": L("next_floor") if not (is_boss or is_mega) else L("battle"),
            "action": "battle", "accent": is_boss or is_mega},
           {"t": "minimap", "floor": state.floor},
           {"t": "button", "text": L("mini_game"), "action": "start_mini"},
           {"t": "tabs", "items": [
               (L("inventory"), "inventory"), (L("shop"), "shop"), (L("forge"), "forge"),
               (L("soul_shrine"), "souls"), (L("achievements"), "achievements"),
               (L("codex"), "codex"), (L("stats"), "stats"), (L("settings"), "settings")]},
           {"t": "label", "text": f"{L('gold')}: {_fmt(state.gold)} | {L('souls_unit')}: {_fmt(state.souls)}", "size": "m"}]
    return {"name": "hub", "els": els}


# ---------- бой ----------
def screen_battle(state, bs=None):
    """bs — BattleSession (combat.py) или None до первого тика."""
    potions = getattr(state, "potions", {}) or {}
    heal_n = potions.get("heal", 0)
    mana_n = potions.get("mana", 0)
    z = zone_of(state.floor)
    els = [{"t": "bg", "file": z[2]},
           # ТЗ #14: верхний HUD (этаж и зона) на тёмной плашке — читаемость на витраже
           {"t": "hud", "text": f"{L('floor')} {state.floor} — {z[1]}"},
           # зона врагов: спрайты не менее dp(110) (мегабоссы dp(130)), центрированы
           [{"t": "enemy_row", "enemy": e, "mega": (bs.is_mega if bs else False)}
            for e in (bs.enemy_units() if bs else [])],
           # зона отряда: спрайты героев не менее dp(68), полосы HP и speed-bar
           [{"t": "hero_row", "hero": h.to_dict(), "hero_id": h.hero_id,
             "unit": (bs.hero_units().get(h.hero_id) if bs else None)}
            for h in state.party],
           # боевой лог на плашке (прокрутка внутри)
           {"t": "log_view", "lines": (bs.log[-6:] if bs else [])},
           # нижняя тап-зона: навык, автобой, зелья, отступить — плитки dp(54)
           [{"t": "skill_button"},
            {"t": "button", "text": L("auto_on") if (bs.auto if bs else True) else L("auto_off"),
             "action": "toggle_auto"},
            {"t": "button", "text": f"{L('potion_heal')} ×{heal_n}", "action": "use_potion_heal",
             "enabled": heal_n > 0},
            {"t": "button", "text": f"{L('potion_mana')} ×{mana_n}", "action": "use_potion_mana",
             "enabled": mana_n > 0},
            {"t": "button", "text": L("flee"), "action": "flee"}]]
    return {"name": "battle", "els": els, "tap_zones": "bottom"}


# ---------- итог боя ----------
def screen_result(state, result):
    els = [{"t": "bg", "file": zone_of(state.floor)[2]},
           {"t": "label", "text": L("victory") if result.get("victory") else L("defeat"),
            "size": "xl", "align": "center"},
           {"t": "panel"}]
    rw = result.get("rewards", {})
    if rw:
        els.append({"t": "label", "text": f"{L('rewards')}: +{_fmt(rw.get('gold', 0))} {L('gold')}, +{_fmt(rw.get('xp', 0))} {L('xp')}" +
                    (f", +{rw.get('souls', 0)} {L('souls_unit')}" if rw.get("souls") else "")})
    if result.get("fallen"):
        els.append({"t": "label", "text": L("fallen") + ": " + ", ".join(result["fallen"]), "color": "danger"})
    els.append({"t": "log_view", "lines": result.get("log", [])[-8:]})
    els.append({"t": "button", "text": L("continue_ok"), "action": "after_battle"})
    return {"name": "result", "els": els}


# ---------- событие этажа ----------
def screen_event(state, event):
    els = [{"t": "bg", "file": zone_of(state.floor)[2]},
           {"t": "label", "text": L(event[1]), "size": "l"},
           {"t": "panel"},
           {"t": "label", "text": L(event[2])},
           {"t": "panel"},
           [{"t": "choice_row", "id": str(i), "text": L(c[0]), "action": "event_pick"}
            for i, c in enumerate(event[3])],
           {"t": "panel"},
           {"t": "button", "text": L("skip_event"), "action": "hub"}]
    return {"name": "event", "els": els}


# ---------- сумка / магазин / кузница / души ----------
def screen_inventory(state):
    # срез: до 30 предметов — тысячи записей не должны замораживать UI
    shown = state.inventory[:30]
    els = [{"t": "label", "text": L("inventory"), "size": "l"},
           {"t": "panel"},
           [{"t": "choice_row", "id": str(i), "text": item.get("name", "?"),
             "desc": f"{item.get('type')} ×{item.get('power', '')}", "action": "use_item",
             "sprite": assets.item_sprite(item.get("type"), item.get("name", ""))}
            for i, item in enumerate(shown)] or
          [{"t": "label", "text": L("codex_empty")}],
           {"t": "panel"},
           {"t": "label", "text": f"{L('potion_heal')}: {state.potions.get('heal', 0)} | {L('potion_mana')}: {state.potions.get('mana', 0)}"},
           {"t": "button", "text": L("back"), "action": "hub"}]
    return {"name": "inventory", "els": els, "scroll": True}


def screen_shop(state):
    els = [{"t": "label", "text": L("shop"), "size": "l"},
           {"t": "panel"},
           [{"t": "choice_row", "id": str(i), "text": name,
             "desc": f"{_fmt(price)} {L('gold')} — {desc}", "action": "buy_item",
             "sprite": assets.item_sprite(typ, name)}
            for i, (name, typ, price, desc) in enumerate(SHOP_STOCK)],
           {"t": "panel"},
           {"t": "label", "text": f"{L('gold')}: {_fmt(state.gold)}"},
           {"t": "button", "text": L("back"), "action": "hub"}]
    return {"name": "shop", "els": els, "scroll": True}


def screen_forge(state):
    els = [{"t": "label", "text": L("forge"), "size": "l"},
           {"t": "label", "text": L("forge_hero")},
           {"t": "panel"},
           [{"t": "choice_row", "id": h.hero_id, "text": h.name,
             "desc": f"{L('weapon')} +{h.weapon_lvl} / {L('armor')} +{h.armor_lvl}",
             "action": "forge_pick"} for h in state.party],
           {"t": "panel"},
           {"t": "label", "text": f"{L('gold')}: {_fmt(state.gold)}"},
           {"t": "button", "text": L("back"), "action": "hub"}]
    return {"name": "forge", "els": els, "scroll": True}


def screen_souls(state):
    from economy import SOUL_UPGRADES, SOUL_COST
    els = [{"t": "label", "text": L("soul_shrine"), "size": "l"},
           {"t": "panel"},
           [{"t": "choice_row", "id": str(i), "text": name,
             "desc": f"{desc} — {SOUL_COST(i)} {L('souls_unit')}", "action": "soul_buy"}
            for i, (name, desc) in enumerate(SOUL_UPGRADES)],
           {"t": "panel"},
           {"t": "label", "text": f"{L('souls_unit')}: {_fmt(state.souls)}"},
           {"t": "button", "text": L("back"), "action": "hub"}]
    return {"name": "souls", "els": els, "scroll": True}


# ---------- ачивки / кодекс / статистика ----------
def screen_achievements(state):
    from economy import achievements_status
    rows = achievements_status(state)
    els = [{"t": "label", "text": L("achievements"), "size": "l"},
           {"t": "panel"},
           [{"t": "choice_row", "id": aid, "text": (name if done else "[?] " + name), "desc": desc, "action": None}
            for aid, name, desc, done in rows],
           {"t": "panel"},
           {"t": "button", "text": L("back"), "action": "hub"}]
    return {"name": "achievements", "els": els, "scroll": True}


def screen_codex(state):
    els = [{"t": "label", "text": L("codex"), "size": "l"},
           {"t": "panel"}]
    if not state.story_seen:
        els.append({"t": "label", "text": L("codex_empty")})
    for i, entry in enumerate(state.story_seen):
        els.append({"t": "choice_row", "id": str(i), "text": f"{L('story_chapter')} {i+1}: {entry.get('title', '?')}",
                    "desc": entry.get("summary", ""), "action": None})
    els.append({"t": "button", "text": L("back"), "action": "hub"})
    return {"name": "codex", "els": els, "scroll": True}


def screen_stats(state):
    s = state.stats_counters
    lines = [f"{L('floor')}: {state.floor}", f"{L('battles') if 'battles' in L('battles') else 'Боёв'}: {s.get('battles', 0)}"]
    els = [{"t": "label", "text": L("stats"), "size": "l"},
           {"t": "panel"},
           [{"t": "label", "text": line} for line in lines],
           {"t": "panel"},
           {"t": "button", "text": L("back"), "action": "hub"}]
    return {"name": "stats", "els": els, "scroll": True}


# ---------- настройки ----------
def screen_settings(state, settings_map=None):
    st = settings_map or (state.settings if state is not None else {})
    els = [{"t": "label", "text": L("settings"), "size": "l"},
           {"t": "panel"},
           {"t": "toggle", "id": "music", "text": L("music"), "value": st.get("music", True), "action": "toggle_setting"},
           {"t": "toggle", "id": "sfx", "text": L("sfx"), "value": st.get("sfx", True), "action": "toggle_setting"},
           {"t": "toggle", "id": "vibration", "text": L("vibration"), "value": st.get("vibration", True), "action": "toggle_setting"},
           {"t": "choice_row", "id": "lang", "text": L("lang"),
            "desc": "ru / en / zh — " + ("-> " + i18n.lang()), "action": "cycle_lang"},
           {"t": "choice_row", "id": "story_mode", "text": L("story_mode"),
            "desc": L("story_bg") if st.get("story_mode") == "background" else L("story_full"), "action": "cycle_story"},
           {"t": "panel"},
           {"t": "button", "text": L("save_done"), "action": "save_game"},
           {"t": "button", "text": L("exit"), "action": "quit"},
           {"t": "button", "text": L("back"), "action": "back"}]
    return {"name": "settings", "els": els, "scroll": True}


# ---------- помощь ----------
def screen_help(state):
    tips = [
        "Отряд вступает в бой целиком — остальное сделает автобой. Смотреть и поправлять — твоя забота.",
        "Когда у героя накопится мана, тапай по кнопке навыка: он бьёт сильнее обычной атаки.",
        "Зелья — в нижнем ряду боя: лечение и мана. Пополняй их в Лавке.",
        "Если бой пошёл не туда — кнопка Назад в бою: отступишь и потеряешь только время.",
        "Золото не пропадает: Кузница кует оружие и броню для каждого героя.",
        "Пепельный Забег — короткая передышка: волны слабых врагов и карты усиления.",
    ]
    els = [{"t": "label", "text": L("help"), "size": "l"},
           {"t": "panel"},
           [{"t": "label", "text": "• " + t} for t in tips],
           {"t": "panel"},
           {"t": "button", "text": L("back"), "action": "hub"}]
    return {"name": "help", "els": els, "scroll": True}


# ---------- сложность (старт) ----------
def screen_difficulty():
    els = [{"t": "label", "text": L("difficulty"), "size": "l"},
           {"t": "panel"},
           {"t": "choice_row", "id": "easy", "text": L("diff_easy"), "desc": L("diff_easy_desc"), "action": "pick_diff"},
           {"t": "choice_row", "id": "normal", "text": L("diff_normal"), "desc": L("diff_normal_desc"), "action": "pick_diff"},
           {"t": "choice_row", "id": "hard", "text": L("diff_hard"), "desc": L("diff_hard_desc"), "action": "pick_diff"}]
    return {"name": "difficulty", "els": els}


# ---------- минигейм: Пепельный Забег ----------
def screen_mini_run(state, run=None):
    """run — mini_run.AshenRun. HUD: время, волна, убийства; поле; кнопка навыка."""
    snap = run.snapshot() if run else {"hero": {"hp": 1, "max": 1}, "enemies": [], "wave": 0, "time": 0.0, "kills": 0, "cards": None, "over": False}
    h = snap["hero"]
    els = [{"t": "panel"},
           {"t": "label", "text": L("mini_game") + " — " + L("wave_n").format(n=snap["wave"]) + " | " + str(snap["time"]) + "s | " + str(snap["kills"]), "size": "s"},
           {"t": "bar", "value": h.get("hp", 1), "max": h.get("max", 1), "kind": "hp"},
           {"t": "field", "hero": h, "enemies": snap["enemies"], "run": run},
           {"t": "panel"},
           {"t": "skill_button", "text": f"{L('use_skill')} ({L('skill_cd')}: {h.get('cd', 0)}s)",
            "enabled": h.get("cd", 1) <= 0, "action": "run_skill"},
           {"t": "button", "text": L("exit"), "action": "run_quit"}]
    return {"name": "mini_run", "els": els, "tap_zones": "joystick_left+skill"}


def screen_run_cards(run, offers):
    """Выбор 1 из 3 карт усиления."""
    els = [{"t": "label", "text": L("mini_game") + " — " + L("choose_upgrade"), "size": "l"},
           {"t": "panel"}]
    for cid, name, desc in offers:
        els.append({"t": "choice_row", "id": cid, "text": name, "desc": desc, "action": "run_pick_card"})
    return {"name": "run_cards", "els": els}


# ---------- сюжетные сцены ----------
def screen_story(state, chapter_idx=0, scene_idx=0, mode="background"):
    """mode: background (фоновое окно) | full (на весь экран с пролистыванием)."""
    from story import scene_text, CHAPTERS
    scene = scene_text(chapter_idx, scene_idx)
    ch_title = CHAPTERS[min(chapter_idx, len(CHAPTERS) - 1)][1]
    n_scenes = len(CHAPTERS[min(chapter_idx, len(CHAPTERS) - 1)][2])
    who, text = scene if scene else ("", "")
    if mode == "background":
        return {"name": "story_bg", "overlay": True, "els": [
            {"t": "panel"},
            {"t": "label", "text": f"{ch_title} — {who}", "size": "s"},
            {"t": "label", "text": text, "size": "m"},
            {"t": "button", "text": L("skip_story"), "action": "story_skip", "compact": True}]}
    els = [{"t": "bg", "file": zone_of(state.floor)[2] if state else None},
           {"t": "panel"},
           {"t": "label", "text": f"{L('story_chapter')}: {ch_title} ({scene_idx + 1}/{n_scenes})", "size": "s"},
           {"t": "panel"},
           {"t": "story_box", "who": who, "text": text},
           {"t": "panel"},
           {"t": "button", "text": L("read_story") if scene_idx + 1 < n_scenes else L("continue_ok"), "action": "story_next"},
           {"t": "button", "text": L("skip_story"), "action": "story_skip"}]
    return {"name": "story_full", "els": els}


SCREENS = {
    "title": screen_title,
    "choose_race": screen_choose_race,
    "choose_class": screen_choose_class,
    "choose_name": screen_choose_name,
    "hub": screen_hub,
    "battle": screen_battle,
    "result": screen_result,
    "inventory": screen_inventory,
    "shop": screen_shop,
    "forge": screen_forge,
    "souls": screen_souls,
    "achievements": screen_achievements,
    "codex": screen_codex,
    "stats": screen_stats,
    "settings": screen_settings,
    "help": screen_help,
    "difficulty": screen_difficulty,
}


def render(screen_name, state=None, **kw):
    """Возвращает описание экрана (данные)."""
    if screen_name == "result":
        return screen_result(state, kw["result"])
    if screen_name == "choose_name":
        return screen_choose_name(state, kw.get("seed"))
    if screen_name == "battle":
        return screen_battle(state, kw.get("battle_state"))
    if screen_name == "mini_run":
        return screen_mini_run(state, kw.get("run"))
    if screen_name == "run_cards":
        return screen_run_cards(kw.get("run"), kw.get("offers", []))
    if screen_name == "story_bg" or screen_name == "story_full":
        return screen_story(state, kw.get("chapter_idx", 0), kw.get("scene_idx", 0),
                            kw.get("mode", "background"))
    fn = SCREENS.get(screen_name)
    if fn is None:
        return {"name": "unknown", "els": [{"t": "label", "text": "?"}]}
    if screen_name == "difficulty":
        return fn()
    return fn(state)
