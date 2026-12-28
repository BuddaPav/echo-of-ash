# -*- coding: utf-8 -*-
"""assets.py — загрузка спрайтов (E13).
Правила:
1. Путь всегда абсолютный, собранный через os.path.join (Windows/Android-безопасно),
   имя ограничено [a-z0-9_./] — защита от traversal.
2. manifest.json ищется в assets/ (рядом с распакованным zip echo_sprites_v1.zip).
3. Нет файла — нет спрайта: вызывающий код обязан иметь процедурный fallback.
4. Для Kivy-рендера применяется фильтр nearest (pixel art не размывается).
5. Индекс кэшируется один раз.
"""
import os, json, re

_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")
_SAFE = re.compile(r"^[A-Za-z0-9_/.-]+$")
_INDEX = None


def _load_index():
    """{group: [file, ...]} из assets/manifest.json; пусто, если файлов нет."""
    global _INDEX
    if _INDEX is not None:
        return _INDEX
    groups = {}
    mp = os.path.join(_DIR, "manifest.json")
    if os.path.isfile(mp):
        try:
            with open(mp, encoding="utf-8") as f:
                data = json.load(f)
            for e in data:
                if isinstance(e, dict) and "file" in e and _is_single(e):
                    groups.setdefault(e.get("group", "misc"), []).append(e["file"])
        except Exception:
            groups = {}
    _INDEX = groups
    return groups


def _is_single(e):
    """Одиночный спрайт (не лист нарезки и не мелкий фрагмент/наклейка).
    Приоритет — поле single из манифеста; без него — эвристика по размерам."""
    if e.get("single") is True:
        return True
    if e.get("single") is False:
        return False
    w = e.get("w") or 0
    h = e.get("h") or 0
    if not w or not h:
        return True
    return min(w, h) >= 60 and w <= h * 2.2


def path_of(name):
    """Полный путь PNG или None. Имя валидируется, выход из assets/ запрещён."""
    if not name or not isinstance(name, str) or not _SAFE.match(name):
        return None
    if ".." in name:
        return None
    full = os.path.join(_DIR, name)
    return full if os.path.isfile(full) else None


def has_assets():
    return bool(_load_index())


def pick_for(kind_id, pools=("enemies_green_skeletons_ghosts", "enemies_candles_ghosts",
                             "enemies_pink_mages", "enemies_purple_mages",
                             "armored_enemies_1", "armored_enemies_2",
                             "wurdalak", "bat", "golem", "necromancers")):
    """Детерминированный спрайт для вида врага (стабильный хеш по id).
    Точный арт-маппинг делается потом правкой групп в вызове pick_for."""
    idx = _load_index()
    if not idx:
        return None
    names = []
    for g in pools:
        names.extend(idx.get(g, []))
    if not names:
        return None
    h = 0
    for ch in str(kind_id):
        h = (h * 131 + ord(ch)) % (10 ** 9)
    return path_of(names[h % len(names)])


_ITEM_POOLS = {
    "potion": ("items_potions",),
    "weapon": ("items_weapons",),
    "armor": ("items_armor",),
    "trinket": ("items_accessories",),
    "accessory": ("items_accessories",),
    "stone": ("items_misc",),
}


def item_sprite(itype, name_or_id=""):
    """\u0414\u0435\u0442\u0435\u0440\u043c\u0438\u043d\u0438\u0440\u043e\u0432\u0430\u043d\u043d\u0430\u044f \u0438\u043a\u043e\u043d\u043a\u0430 \u043f\u0440\u0435\u0434\u043c\u0435\u0442\u0430: \u043f\u0443\u043b \u043f\u043e \u0442\u0438\u043f\u0443, \u0445\u0435\u0448 \u043f\u043e \u0438\u043c\u0435\u043d\u0438."""
    idx = _load_index()
    if not idx:
        return None
    pools = _ITEM_POOLS.get(str(itype or "").lower(), ("items_misc",))
    names = []
    for g in pools:
        names.extend(idx.get(g, []))
    if not names:
        return None
    h = 0
    for ch in str(name_or_id or itype):
        h = (h * 131 + ord(ch)) % (10 ** 9)
    return path_of(names[h % len(names)])


def hero_sprite(cls_id):
    idx = _load_index()
    names = []
    for g in ("heroes_sheet_1", "heroes_sheet_2", "heroes_sheet_3",
              "heroes_sheet_4", "heroes_sheet_5", "sprites_mages"):
        names.extend(idx.get(g, []))
    if not names:
        return None
    h = 7
    for ch in str(cls_id):
        h = (h * 137 + ord(ch)) % (10 ** 9)
    return path_of(names[h % len(names)])


def zone_bg(zone_id):
    """Фон зоны. Пейзажных фонов в паке нет — фон рисует UI-слой (ui_kivy._render_bg)."""
    return None


def nearest(img):
    """Пиксель-арт без размытия: mag/min = nearest. Безопасно вне Kivy."""
    try:
        from kivy.core.image import Image as KImage  # noqa: F401
        img.texture.mag_filter = "nearest"
        img.texture.min_filter = "nearest"
    except Exception:
        pass
    return img
