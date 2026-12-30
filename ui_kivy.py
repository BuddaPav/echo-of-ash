# -*- coding: utf-8 -*-
"""ЭХО ПЕПЛА v5 — Kivy-адаптер UI.
Рендерит описания из ui_def.py. Работает на Android (Pydroid 3 → APK).
Если Kivy недоступен (тесты), файл просто не импортируется.

Пайплайн: ui_def.render() → build_screen() → дерево виджетов.
Тап-зоны снизу: кнопки навыков/зелий/авто.
"""
import os, sys, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from kivy.app import App
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.image import Image
from kivy.uix.progressbar import ProgressBar
from kivy.uix.widget import Widget
from kivy.uix.scrollview import ScrollView
from kivy.core.audio import SoundLoader
from kivy.core.window import Window
from kivy.clock import Clock
from kivy.utils import platform

try:
    from kivy.metrics import dp, sp
except ImportError:
    def dp(x):  # headless-режим: dp == px
        return x

    def sp(x):
        return x
from kivy.graphics import Color, Rectangle, Line, RoundedRectangle

import i18n
import ui_def
import combat
import sound as snd
import assets
import events as ev_mod
from models import PlayerState, Hero
from economy import apply_result, use_potion, buy_item, forge_hero, soul_purchase
from data_content import ZONES

# Осмысленные фоны: отсутствующие файлы зон подменяются ближайшим по духу
# из 7 реальных фонов PDF + 3 сгенерированных (сборка #12 рисовала один fallback).
_BG_FALLBACK = {
    "bg_cathedral.png": "bg_ruins.png", "bg_cave.png": "bg_catacombs.png",
    "bg_city.png": "bg_ruins.png", "bg_gardens.png": "bg_forest.png",
    "bg_ice.png": "bg_cliffs.png", "bg_rain.png": "bg_forest.png",
    "bg_ship.png": "bg_cliffs.png", "bg_sky.png": "bg_battle.png",
    "bg_swamp.png": "bg_forest.png", "bg_thorns.png": "bg_darkforest.png",
    "bg_heart.png": "bg_ruins.png",
}

PAL = {"bg_dark": (0.06, 0.05, 0.07, 1), "panel": (0.13, 0.11, 0.13, 1),
       "accent": (0.45, 0.30, 0.16, 1), "danger": (0.75, 0.2, 0.15, 1),
       "text": (0.92, 0.88, 0.80, 1), "dim": (0.6, 0.55, 0.5, 1)}
SIZES = {"s": 14, "m": 18, "l": 26, "xl": 38}
# ТЗ #14: единый визуальный язык — фон, рамка, плашки, размеры спрайтов
PANEL_BG = (0.13, 0.13, 0.16, 1)
BORDER = (0.48, 0.42, 0.36, 1)
PLATE_BG = (0.04, 0.04, 0.06, 0.86)
ENEMY_SPRITE_DP = 110
MEGA_SPRITE_DP = 130
HERO_SPRITE_DP = 68
MINI_SPRITE_DP = 38
BTN_H_DP = 54


# быстрый доступ к локализации
def L(key):
    return i18n.tr(key)


def _asset(path):
    base = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")
    full = os.path.join(base, path)
    return full if os.path.isfile(full) else None


class Joystick(Widget):
    """Виртуальный джойстик: вектор движения от точки касания до края зоны."""
    def __init__(self, **kw):
        super().__init__(**kw)
        self.vector = (0.0, 0.0)
        self._touch = None

    def on_touch_down(self, touch):
        if self._touch is None and self.collide_point(*touch.pos):
            self._touch = touch
            touch.grab(self)
            self._update(touch)
            return True
        return super().on_touch_down(touch)

    def on_touch_move(self, touch):
        if touch is self._touch and self.collide_point(*touch.pos):
            self._update(touch)
            return True
        return super().on_touch_move(touch)

    def on_touch_up(self, touch):
        if touch is self._touch:
            self.reset()
            return True
        return super().on_touch_up(touch)

    def reset(self):
        if self._touch is not None:
            self._touch.ungrab(self)
        self._touch = None
        self.vector = (0.0, 0.0)

    def _update(self, touch):
        cx, cy = self.center
        dx, dy = touch.pos[0] - cx, touch.pos[1] - cy
        r = max(20.0, self.width / 2)
        m = (dx * dx + dy * dy) ** 0.5
        if m > r:
            dx, dy = dx / m * r, dy / m * r
        self.vector = (dx / r, dy / r)


class EchoApp(App):
    def __init__(self, **kw):
        super().__init__(**kw)
        self.state = None
        self.bs = None
        self.mini = None
        self._story_ch = 0
        self._story_scene_idx = 0
        self.pending_event = None
        self.screen = None
        self.root_box = None
        self._clock = None
        self._run_clock = None
        self._anim_seen = {}
        self._last_vib = 0.0
        self.difficulty = "normal"
        self.name_seed = random.Random(1)
        self._cur_music = None
        self._sound_paths = {}
        # патч 3: настройки живут в App — работают даже до загрузки сейва (с титула)
        self.settings = {"music": True, "sfx": True, "vibration": True,
                         "story_mode": "background", "lang": i18n.lang()}
        # патч 3/ТЗ #14: dyn-пары — тик боя обновляет свойства, не пересоздавая дерево
        self._dyn_enemy = []
        self._dyn_hero = []
        self._dyn_counts = (0, 0)
        self._mus_cache = {}
        self._last_sfx = 0.0

    def on_pause(self):
        """Android-жизненный цикл: сворачивание/звонок → сейв + пауза тиков."""
        try:
            if self.state:
                self.state.save()  # прогресс зафиксирован даже при принудительном закрытии
        except Exception:
            pass
        return True  # Kivy сам замирает Clock — dt-скачка после возврата не будет

    def on_resume(self):
        # Clock продолжает с нормальным dt; звук не запускаем повторно — нет дублирования аудио.
        # Перерисовка активного экрана: после потери GL-контекста текстуры грузятся заново.
        if self.screen:
            kw = getattr(self, "_show_kw", {}) or {}
            if self.screen == "battle":
                kw = {"battle_state": self.bs}
            elif self.screen in ("mini_run", "run_cards"):
                kw = {"run": self.mini}
                if self.screen == "run_cards" and self.mini is not None:
                    kw["offers"] = self.mini.offer_cards()
            self.show(self.screen, **kw)
        return True

    def on_stop(self):
        if self.state:
            self.state.save()

    def build(self):
        Window.clearcolor = PAL["bg_dark"]
        root = FloatLayout()
        self.root = root  # до title_screen(): подслой фона и on_resume обращаются к root
        self.root_box = BoxLayout(orientation="vertical", padding=dp(8), spacing=dp(8))
        # scrim: полупрозрачная подложка под интерфейсом — читаемость на фонах
        try:
            self._scrim = Color(0, 0, 0, 0.38)
            self._scrim_rect = Rectangle(size=Window.size)
            root.canvas.before.add(self._scrim)
            root.canvas.before.add(self._scrim_rect)
            root.bind(size=lambda inst, sz: setattr(self._scrim_rect, "size", sz))
        except Exception:
            self._scrim = None
        root.add_widget(self.root_box)
        self.title_screen()
        return root

    # ---------- навигация ----------
    def show(self, name, **kw):
        self.screen = name
        self._show_kw = dict(kw)
        self._music_for(name)
        if name != "mini_run":
            # поле минигейма живёт только пока виден экран мини-игры
            joy = getattr(self, "_joy", None)
            if joy:
                joy.reset()
            self._field_w = None
            self._field_run = None
            self._field_enemy_w = []
            self._field_hero = None
            self._field_enemies = []
            self._joy = None
        if name != "battle":
            self._battle_party = self._battle_log = None
            self._dyn_enemy = []
            self._dyn_hero = []
        desc = ui_def.render(name, self.state, **kw)
        self.root_box.clear_widgets()
        els = list(desc.get("els", []))
        # первый el "bg" выносим на весь экран под контент (canvas="before")
        bg_el = None
        rest = []
        for el in els:
            if isinstance(el, dict) and el.get("t") == "bg" and bg_el is None:
                bg_el = el
            else:
                rest.append(el)
        self._render_bg(bg_el, name)
        if desc.get("scroll"):
            # длинные экраны: контент в прокрутке, чтобы ничего не уходило за низ
            sc = ScrollView(size_hint=(1, 1), bar_width=4)
            inner = BoxLayout(orientation="vertical", size_hint_y=None, spacing=6, padding=8)
            inner.bind(minimum_height=lambda inst, h: setattr(inst, "height", h))
            for el in rest:
                w = self.render_el(el, kw)
                if w is not None:
                    inner.add_widget(w)
            sc.add_widget(inner)
            self.root_box.add_widget(sc)
            return
        for el in rest:
            w = self.render_el(el, kw)
            if w is not None:
                self.root_box.add_widget(w)
        if name == "battle" and self.bs:
            # ТЗ #14: фиксируем число живых — тик делает полный show только при
            # смене живого состава
            self._dyn_counts = self._battle_dyn_counts(self.bs)

    def _nearest(self, img):
        """Pixel-art без размытия: nearest сразу и после загрузки текстуры."""
        def _set(*a):
            try:
                if img.texture:
                    img.texture.min_filter = "nearest"
                    img.texture.mag_filter = "nearest"
            except Exception:
                pass
        _set()
        try:
            img.bind(on_load=_set)
        except Exception:
            pass
        return img

    def _render_bg(self, el, name):
        """Фон экрана: отдельный под-слой на весь экран под контентом.
        Файл зоны может отсутствовать → осмысленный fallback (бой/этаж)."""
        old = getattr(self, "_bg_w", None)
        if old is not None:
            try:
                self.root.remove_widget(old)
            except Exception:
                pass
        self._bg_w = None
        src = None
        if el and el.get("file"):
            src = assets.path_of(el.get("file"))
        if not src and el and el.get("file"):
            alt = _BG_FALLBACK.get(el["file"])
            if alt:
                src = assets.path_of(alt)
        if not src:
            src = _asset("bg_battle.png") if name == "battle" else _asset("bg_floor.png")
        if not src:
            return
        try:
            bg = Image(source=src, size_hint=(1, 1), fit_mode="cover")
        except TypeError:
            bg = Image(source=src, size_hint=(1, 1))
        self._nearest(bg)
        try:
            self.root.add_widget(bg, canvas="before")
        except Exception:
            self.root.add_widget(bg)
        self._bg_w = bg

    def title_screen(self):
        self.state = PlayerState.load() if PlayerState.has_save() else None
        self.show("title")

    def _teardown_run(self):
        """Полный сброс активных боёв/минигеймов и таймеров (при выходе/новой игре)."""
        for attr in ("_clock", "_run_clock"):
            c = getattr(self, attr, None)
            if c:
                try:
                    c.cancel()
                except Exception:
                    pass
            setattr(self, attr, None)
        self.bs = None
        self.mini = None
        self._joy = None
        self._anim_seen = {}
        self._last_vib = 0.0
        self.pending_event = None
        self._story_ch = 0
        self._story_scene_idx = 0

    # ---------- звук ----------
    def _settings_view(self):
        """Патч 3: настройки до загрузки сейва живут в App — с титула тоже работают."""
        if self.state:
            return getattr(self.state, "settings", {}) or {}
        return self.settings

    def _music_for(self, name):
        st = self._settings_view()
        if not st.get("music", True):
            return
        track = {"title": "title", "hub": "hub", "battle": "battle", "mini_run": "mini",
                 "result": "victory_theme"}.get(name)
        if not track or not SoundLoader:
            return
        try:
            p = self._sound_paths.get(track)
            if not p:
                p = snd.track_path(track)
                if p:
                    self._sound_paths[track] = p
            if not p:
                return
            s = self._mus_cache.get(track)
            if s is None:
                s = SoundLoader.load(p)
                if s:
                    self._mus_cache[track] = s  # патч 3: Sound кешируется — без рестартов трека
            if s:
                s.loop = True
                s.volume = 0.4  # патч 3: музыка тише, чтобы не резала уши
                if getattr(self, "_cur_music", None) is not s:
                    if self._cur_music:
                        self._cur_music.stop()
                    s.play()
                    self._cur_music = s
        except Exception:
            pass

    def sfx(self, kind):
        st = self._settings_view()
        if not st.get("sfx", True):
            return
        try:
            key = "sfx_" + str(kind)
            s = self._mus_cache.get(key)
            if s is None:
                p = snd.sfx_path(kind)
                if not p:
                    return
                s = SoundLoader.load(p)
                if s:
                    self._mus_cache[key] = s
            if s:
                import time
                now = time.time()
                if now - getattr(self, "_last_sfx", 0.0) < 0.05:  # патч 3: дебаунс 50 мс
                    return
                self._last_sfx = now
                s.volume = 0.5
                s.play()
        except Exception:
            pass

    def _vibrate(self, ms=40, force=False):
        """E16: сглаженная вибрация — не чаще раза в 1.2 с, guard при отсутствии мотора."""
        import time
        st = self._settings_view()
        if not st.get("vibration", True):
            return
        now = time.time()
        if not force and now - getattr(self, "_last_vib", 0.0) < 1.2:
            return
        self._last_vib = now
        try:
            # патч 3: реальная вибрация через jnius (только Android; иначе тихо)
            from jnius import autoclass
            act = autoclass("org.renpy.android.PythonActivity")
            vib = act.mActivity.getSystemService(act.VIBRATOR_SERVICE)
            vib.vibrate(int(max(10, min(120, ms))))
        except Exception:
            return  # нет вибромотора/не Android — тихо


    # ---------- рендер элементов ----------
    def render_el(self, el, kw):
        if isinstance(el, list):
            # ТЗ #14: в бою карточки героев/врагов строятся при полном show;
            # тики боя обновляют только свойства (см. _apply_battle_dyn)
            if self.screen == "battle" and el and el[0].get("t") == "hero_row":
                if len(el) <= 4:
                    panel = BoxLayout(orientation="horizontal", size_hint=(1, None),
                                      height=dp(140), spacing=dp(8))
                else:
                    panel = GridLayout(cols=3, size_hint=(1, None),
                                       height=dp(288), spacing=dp(8))
                self._battle_party = panel
                for item in el:
                    panel.add_widget(self._battle_hero_card(item))
                return self._plate_wrap(panel)
            if self.screen == "battle" and el and el[0].get("t") == "enemy_row":
                col = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(8))
                col.bind(minimum_height=lambda inst, h: setattr(inst, "height", h))
                for item in el:
                    col.add_widget(self._battle_enemy_card(item))
                return self._plate_wrap(col)
            # data lists (races, classes, enemies, inventory) — vertical column,
            # not one horizontal 56px row (build #12 defect)
            if el and all(isinstance(i, dict) and i.get("t") in ("choice_row", "hero_row", "enemy_row") for i in el):
                col = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(4))
                col.bind(minimum_height=lambda inst, h: setattr(inst, "height", h))
                for item in el:
                    w = self._row(item)
                    if w is not None:
                        col.add_widget(w)
                return col
            # row of buttons (potions etc.) — ТЗ #14: плитки dp(54), зазоры dp(8)
            box = BoxLayout(orientation="horizontal", size_hint=(1, None),
                            height=dp(BTN_H_DP), spacing=dp(8))
            for sub in el:
                box.add_widget(self.render_el(sub, kw))
            return box
        t = el.get("t")
        if t == "label":
            return self._label(el)
        if t == "button":
            return self._button(el)
        if t == "bg":
            return None  # фон рисуется под-слоем в show()/_render_bg
        if t == "hud":
            # ТЗ #14: верхний HUD на тёмной полупрозрачной плашке
            box = BoxLayout(orientation="vertical", size_hint=(1, None), height=dp(44),
                            padding=dp(8))
            self._paint(box, PLATE_BG, border_w=1)
            box.add_widget(Label(text=str(el.get("text", "")), font_size=sp(20),
                                 color=PAL["text"], size_hint=(1, 1)))
            return box
        if t == "emblem":
            spath = _asset(el.get("file", ""))
            if not spath:
                return None
            im = Image(source=spath, size_hint=(0.5, float(el.get("h", 0.2))),
                       pos_hint={"center_x": 0.5}, fit_mode="contain")
            self._nearest(im)
            return im
        if t == "panel":
            return Widget(size_hint=(1, 0.02))
        if t == "toggle":
            return self._toggle(el)
        if t in ("choice_row", "hero_row", "enemy_row"):
            return self._row(el)
        if t == "log_view":
            lines = el.get("lines", [])
            # ТЗ #14: лог на тёмной плашке, прокрутка внутри, высота гибкая
            plate = BoxLayout(orientation="vertical", size_hint=(1, 0.2), padding=dp(8))
            self._paint(plate, PLATE_BG, border_w=1)
            sc = ScrollView(size_hint=(1, 1), bar_width=4)
            box = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(2))
            box.bind(minimum_height=lambda inst, h: setattr(inst, "height", h))
            labels = []
            for line in lines:
                lb = Label(text=line, font_size=sp(15), color=(0.82, 0.76, 0.68, 1),
                           size_hint=(1, None), height=dp(26), halign="left")
                try:
                    lb.bind(width=lambda inst, w: setattr(inst, "text_size", (w, None)))
                except Exception:
                    pass
                labels.append(lb)
                box.add_widget(lb)
            sc.add_widget(box)
            plate.add_widget(sc)
            if self.screen == "battle":
                self._battle_log = (plate, labels)  # совместимость с test_audit: identity
            return plate
        if t == "skill_button":
            return self._skill_button(el)
        if t == "field":
            return self._field(el)
        if t == "story_box":
            return self._story_box(el)
        if t == "bar":
            return self._bar(el)
        if t == "minimap":
            return self._minimap(el)
        if t == "tabs":
            # вкладки хаба: сетка 2×N компактных кнопок (раньше не рендерились вовсе)
            items = el.get("items", [])
            box = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(8))
            box.bind(minimum_height=lambda inst, h: setattr(inst, "height", h))
            for i in range(0, len(items), 2):
                row = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(48), spacing=dp(8))
                for label, action in items[i:i+2]:
                    b = Button(text=str(label), font_size=sp(16))
                    self._paint(b)
                    b.bind(on_press=lambda inst, act=action: self.dispatch(act))
                    row.add_widget(b)
                box.add_widget(row)
            return box
        return Widget(size_hint=(1, 0.05))

    # ---------- ТЗ #14: стиль, плашки, карточки боя, dyn-пары ----------
    def _paint(self, w, bg=None, border=BORDER, border_w=1.5):
        """Фон и рамка на canvas.before вместо сплошных чёрных прямоугольников."""
        try:
            w.background_normal = ""
            w.background_color = (1, 1, 1, 0)
            col = Color(*(bg if bg is not None else PANEL_BG))
            rect = RoundedRectangle(pos=w.pos, size=w.size, radius=[dp(6)])
            line = Line(points=[w.x, w.y, w.right, w.y, w.right, w.top, w.x, w.top, w.x, w.y],
                        width=border_w)
            w.canvas.before.add(col)
            w.canvas.before.add(rect)
            w.canvas.before.add(line)

            def _upd(*a):
                try:
                    x, y, wd, ht = w.x, w.y, w.width, w.height
                    rect.pos = (x, y)
                    rect.size = (wd, ht)
                    rect.radius = [dp(6)]
                    line.points = [x, y, x + wd, y, x + wd, y + ht, x, y + ht, x, y]
                except Exception:
                    pass
            w.bind(pos=_upd, size=_upd)
        except Exception:
            pass
        return w

    def _plate_wrap(self, w):
        """Полупрозрачная тёмная плашка rgba(0.04,0.04,0.06,0.86) с padding dp(8)."""
        try:
            box = BoxLayout(orientation="vertical", padding=dp(8))
            box.bind(minimum_height=lambda inst, h: setattr(inst, "height", h))
            self._paint(box, PLATE_BG, border_w=1)
            box.add_widget(w)
            return box
        except Exception:
            return w

    def _battle_enemy_card(self, el):
        """ТЗ #14: карточка врага — спрайт dp(110)/dp(130) по центру + HP."""
        en = el.get("enemy") or {}
        mega = bool(el.get("mega") or en.get("boss"))
        size = MEGA_SPRITE_DP if mega else ENEMY_SPRITE_DP
        box = BoxLayout(orientation="vertical", size_hint=(1, None),
                        height=dp(size + 36), spacing=dp(2))
        top = BoxLayout(orientation="horizontal", size_hint=(1, None), height=dp(size))
        top.add_widget(Widget())  # спейсер слева — центрирование спрайта
        spath = assets.pick_for(en.get("id", ""))
        if spath:
            im = Image(source=spath, size_hint=(0.6, 1), allow_stretch=True,
                       keep_ratio=True, fit_mode="contain")
            self._nearest(im)
            top.add_widget(im)
        else:
            top.add_widget(Button(text="?", size_hint=(0.6, 1), background_color=PAL["danger"],
                                  font_size=sp(24)))
        top.add_widget(Widget())  # спейсер справа
        box.add_widget(top)
        lb = Label(text=f"{en.get('name', '?')}  HP {int(en.get('hp', 0))}/{int(en.get('max', 0))}",
                   font_size=sp(16), color=PAL["text"], size_hint=(1, None), height=dp(16))
        hp = ProgressBar(max=max(1, int(en.get("max", 1))), value=int(en.get("hp", 0)),
                         size_hint=(1, None), height=dp(12))
        box.add_widget(lb)
        box.add_widget(hp)
        self._dyn_enemy.append({"label": lb, "bar": hp})
        return box

    def _battle_hero_card(self, el):
        """ТЗ #14: карточка героя — спрайт dp(68), имя, HP, speed-bar, навык/мана."""
        h = el.get("hero", {})
        u = el.get("unit") or {}
        cell = BoxLayout(orientation="vertical", size_hint=(1, 1), spacing=dp(2))
        top = BoxLayout(orientation="horizontal", size_hint=(1, None), height=dp(HERO_SPRITE_DP))
        top.add_widget(Widget())
        spath = assets.hero_sprite(h.get("cls_id", h.get("cls", "")))
        if spath:
            im = Image(source=spath, size_hint=(0.72, 1), allow_stretch=True,
                       keep_ratio=True, fit_mode="contain")
            self._nearest(im)
            top.add_widget(im)
        else:
            top.add_widget(Button(text="@", size_hint=(0.72, 1), background_color=PAL["accent"]))
        top.add_widget(Widget())
        cell.add_widget(top)
        nm = Label(text=f"{h.get('name', '?')} ур.{h.get('level', 1)}", font_size=sp(16),
                   color=PAL["text"], size_hint=(1, None), height=dp(18))
        stt = Label(text="", font_size=sp(14), color=PAL["dim"], size_hint=(1, None), height=dp(16))
        mx0 = max(1, int(u.get("max", 1)) or 1)
        hp = ProgressBar(max=mx0, value=int(u.get("hp", mx0)),
                         size_hint=(1, None), height=dp(12))
        spd = ProgressBar(max=1, value=0.0, size_hint=(1, None), height=dp(10))
        for w in (nm, stt, hp, spd):
            cell.add_widget(w)
        self._dyn_hero.append({"label": stt, "hp": hp, "spd": spd, "hero_id": el.get("hero_id")})
        return cell

    def _battle_dyn_counts(self, bs):
        """Число живых врагов и героев — триггер полного show."""
        try:
            e_alive = sum(1 for e in bs.enemy_units() if not e.get("anim", {}).get("dead"))
            hu = bs.hero_units()
            h_alive = sum(1 for h in self.state.party
                          if (hu.get(h.hero_id) or {}).get("hp", 0) > 0)
            return (e_alive, h_alive)
        except Exception:
            return (0, 0)

    def _apply_battle_dyn(self):
        """ТЗ #14: тик обновляет ТОЛЬКО свойства виджетов (text/value/color)."""
        bs = self.bs
        if not bs:
            return
        if self._battle_dyn_counts(bs) != self._dyn_counts:
            self.show("battle", battle_state=bs)  # состав изменился — полная пересборка
            return
        eus = bs.enemy_units()
        hu = bs.hero_units()
        for i, ref in enumerate(self._dyn_enemy):
            if i >= len(eus):
                break
            e = eus[i]
            try:
                ref["label"].text = f"{e.get('name', '?')}  HP {int(e.get('hp', 0))}/{int(e.get('max', 0))}"
                ref["bar"].max = max(1, int(e.get("max", 1)))
                ref["bar"].value = int(e.get("hp", 0))
            except Exception:
                pass
        for ref in self._dyn_hero:
            u = hu.get(ref.get("hero_id"))
            if not u:
                continue
            try:
                sk = u.get("skill")
                nm = ""
                if isinstance(sk, dict):
                    nm = str(sk.get("name", ""))
                elif isinstance(sk, list) and sk:
                    nm = str(sk[0]) if not isinstance(sk[0], dict) else str(sk[0].get("name", ""))
                cd = int(u.get("cd", 0))
                hp = int(u.get("hp", 0))
                mx = int(u.get("max", 1)) or 1
                ref["label"].text = (f"HP {hp}/{mx}  [{nm} {int(u.get('mana', 0))}⚡ "
                                     f"{'✓' if cd == 0 else cd}]")
                ref["hp"].max = mx
                ref["hp"].value = hp
                ref["spd"].value = max(0.0, min(1.0, float(u.get("charge", 0.0))))
            except Exception:
                pass

    def _back_target(self):
        """Патч 3: цепочка «Назад» — title→difficulty→race→class, вкладки → hub."""
        if self.screen == "difficulty":
            return "title"
        if self.screen in ("choose_race", "choose_class"):
            return {"choose_race": "difficulty", "choose_class": "choose_race"}[self.screen]
        if self.screen in ("title",):
            return None
        if not self.state:
            return "title"
        return "hub"

    def _minimap(self, el):
        """Миникарта текущей зоны: 50 этажей, боссы/мегабоссы подсвечены."""
        from data_content import ZONES
        from combat import zone_of, is_mega_floor
        fl = int(el.get("floor", 1) or 1)
        z = zone_of(fl)
        start, end = z[3]
        grid = GridLayout(cols=10, spacing=2, size_hint=(1, None), height=110)
        for f in range(start, end + 1):
            if f == fl:
                col = PAL["accent"]
                txt = str(f % 100 if f % 100 else 100)
            elif is_mega_floor(f):
                col = (0.85, 0.15, 0.15, 1)
                txt = "M"
            elif f % 10 == 0:
                col = (0.75, 0.55, 0.15, 1)
                txt = "B"
            else:
                col = PAL["panel"]
                txt = ""
            btn = Button(text=txt, font_size=10,
                         background_normal="", background_color=col,
                         size_hint=(1, None), height=22)
            grid.add_widget(btn)
        return grid

    def _field(self, el):
        """Поле минигейма. Кешируется по identity забега: джойстик и объекты не
        пересоздаются каждый тик (иначе палец слетает и вектор рвётся)."""
        run = el.get("run")
        if getattr(self, "_field_w", None) is not None and self._field_run is run:
            if len(el.get("enemies", [])) != len(self._field_enemies):
                self._field_w = None  # пересборка ниже
            else:
                self._field_update(el)
                return self._field_w
        box = FloatLayout()
        hw = self._field_hero_widget(el.get("hero", {}))
        if hw is not None:
            box.add_widget(hw)
        self._field_hero = hw
        self._field_enemy_w = []
        for e in el.get("enemies", [])[:40]:
            w = self._field_enemy_widget(e)
            self._field_enemy_w.append(w)
            box.add_widget(w)
        js = Joystick(size_hint=(0.28, 0.55), pos_hint={"x": 0.02, "y": 0.02})
        box.add_widget(js)
        self._joy = js
        self._field_w = box
        self._field_run = run
        self._field_enemies = list(el.get("enemies", []))
        return box

    def _field_update(self, el):
        """Обновление позиций без пересоздания виджетов (кеш активен)."""
        hero = el.get("hero", {})
        hw = getattr(self, "_field_hero", None)
        if hw is not None:
            px = (hero.get("x", 0.0) + 1) / 2
            py = (hero.get("y", 0.0) + 1) / 2
            hw.pos_hint = {"center_x": px, "center_y": py}
        for w, e in zip(getattr(self, "_field_enemy_w", []), el.get("enemies", [])):
            ex = (e.get("x", 0.0) + 1) / 2
            ey = (e.get("y", 0.0) + 1) / 2
            w.pos_hint = {"center_x": ex, "center_y": ey}

    def _field_hero_widget(self, hero):
        px = (hero.get("x", 0.0) + 1) / 2
        py = (hero.get("y", 0.0) + 1) / 2
        spath = _asset("hero_dot.png")
        if not spath and hero.get("cls"):
            spath = assets.hero_sprite(hero["cls"])
        if spath:
            im = Image(source=spath, size_hint=(None, None),
                       size=(dp(MINI_SPRITE_DP), dp(MINI_SPRITE_DP)),
                       pos_hint={"center_x": px, "center_y": py}, fit_mode="contain")
            self._nearest(im)
            return im
        return Button(text="@", size_hint=(None, None),
                      size=(dp(MINI_SPRITE_DP), dp(MINI_SPRITE_DP)),
                      background_color=PAL["accent"],
                      pos_hint={"center_x": px, "center_y": py})

    def _field_enemy_widget(self, e):
        ex = (e.get("x", 0.0) + 1) / 2
        ey = (e.get("y", 0.0) + 1) / 2
        return Button(text="x", font_size=sp(14), size_hint=(None, None),
                      size=(dp(MINI_SPRITE_DP), dp(MINI_SPRITE_DP)),
                      background_color=PAL["danger"],
                      pos_hint={"center_x": ex, "center_y": ey})

    def _story_box(self, el):
        box = BoxLayout(orientation="vertical", size_hint=(1, 0.5))
        box.add_widget(Label(text=el.get("who", ""), font_size=20, color=PAL["accent"],
                             size_hint=(1, None), height=30))
        box.add_widget(Label(text=el.get("text", ""), font_size=17, color=PAL["text"],
                             halign="center", valign="middle", size_hint=(1, 1)))
        return box

    def _bar(self, el):
        pb = ProgressBar(max=el.get("max", 1) or 1, value=el.get("value", 0),
                         size_hint=(1, None), height=18)
        return pb

    def _label(self, el):
        sz = SIZES.get(el.get("size", "m"), 18)
        col = PAL["danger"] if el.get("color") == "danger" else PAL["text"]
        lb = Label(text=str(el.get("text", "")), font_size=sp(sz), color=col,
                   halign=el.get("align", "left"), size_hint=(1, None))
        # перенос длинных строк: ширина по контейнеру, высота по фактической вёрстке
        try:
            lb.bind(width=lambda inst, w: setattr(inst, "text_size", (w, None)))
            lb.bind(texture_size=lambda inst, ts: setattr(
                inst, "height", max(sz + 10, ts[1] + 8)))
        except Exception:
            lb.height = sz + 10
        return lb

    def _button(self, el):
        b = Button(text=str(el.get("text", "?")), font_size=sp(20),
                   size_hint=(1, None), height=dp(60))
        self._paint(b, PAL["accent"] if el.get("accent") else PANEL_BG)
        act = el.get("action")
        if act:
            b.bind(on_press=lambda *a: self.dispatch(act))
        return b

    def _toggle(self, el):
        mark = "ON " if el.get("value") else "OFF"
        b = Button(text=f"{mark} {el.get('text', '')}", font_size=sp(18),
                   size_hint=(1, None), height=dp(54))
        self._paint(b)
        b.bind(on_press=lambda *a: self.dispatch(el.get("action"), el.get("id")))
        return b

    def _row(self, el, reuse=None):
        t = el.get("t")
        text = str(el.get("text", "?"))
        sprite = None
        if t == "choice_row":
            sprite = el.get("sprite") or None
        if t == "hero_row":
            h = el.get("hero", {})
            u = el.get("unit")
            if u:
                hp = f"{int(u['hp'])}/{int(u['max'])}"
            elif not h.get("alive", True):
                hp = "HP —"
            else:
                hp = f"HP {int((h.get('hp_frac', 1.0) or 0.0) * 100)}%"
            text = f"{h.get('name', '?')} ур.{h.get('level', 1)}  HP {hp}"
            if u and u.get("skill"):
                cd = u.get("cd", 0)
                sk = u["skill"]
                if isinstance(sk, list) and sk:
                    sk = sk[0].get("name", "") if isinstance(sk[0], dict) else str(sk[0])
                elif isinstance(sk, dict):
                    sk = sk.get("name", "")
                else:
                    sk = str(sk)
                text += f"  [{sk} {u.get('mana', 0)}⚡ {'✓' if cd == 0 else cd}]"
            sprite = assets.hero_sprite(h.get("cls_id", h.get("cls", "")))
        elif t == "enemy_row":
            en = el.get("enemy") or {}
            text = f"{en.get('name', '?')}  HP {int(en.get('hp', 0))}/{int(en.get('max', 0))}"
            sprite = assets.pick_for(en.get("id", ""))
            # E16: анимации врагов по state-machine (idle/hit/death) без спама перезапусков
            anim = en.get("anim") or {}
            uid = en.get("name", "")
            seen = self._anim_seen.get(uid, (0, 99))
            ts = int(anim.get("ts", 0) or 0)
            if ts > seen[0]:
                self._anim_seen[uid] = (ts, 0)
                seen = (ts, 0)
            else:
                self._anim_seen[uid] = (ts, seen[1] + 1)
                seen = (ts, seen[1] + 1)
            anim_state = "idle"
            if anim.get("dead"):
                anim_state = "death"
            elif seen[1] <= 2:
                anim_state = anim.get("state") or "idle"
            el["anim_state"] = anim_state
        if reuse is not None:
            for child in reuse.children:
                if isinstance(child, Button):
                    child.text = text
            return reuse
        has_desc = bool(el.get("desc")) and t == "choice_row"
        row_h = dp(72) if has_desc else dp(56)
        if sprite:
            box = BoxLayout(orientation="horizontal", size_hint=(1, None), height=row_h, spacing=dp(8))
            # ТЗ #14: слот иконки — тёмный фон + рамка 1dp + padding dp(4),
            # маскирует срезанные края спрайтов ассетов
            slot = BoxLayout(size_hint=(None, None), size=(dp(52), dp(52)), padding=dp(4))
            self._paint(slot, PANEL_BG, border_w=1)
            im = Image(source=sprite, allow_stretch=True, keep_ratio=True, fit_mode="contain")
            self._nearest(im)
            slot.add_widget(im)
            box.add_widget(slot)
            b = Button(text=text, font_size=sp(16), halign="left")
            self._paint(b)
            act = el.get("action")
            if act:
                ident = el.get("id")
                b.bind(on_press=lambda *a: self.dispatch(act, ident))
            else:
                b.disabled = True
            box.add_widget(b)
            return box
        desc = str(el.get("desc", ""))
        b = Button(text=text + (f"\n{desc}" if desc else ""), font_size=sp(16), halign="left",
                   size_hint_y=None, height=dp(72) if desc else dp(56))
        self._paint(b)
        act = el.get("action")
        if act:
            ident = el.get("id")
            b.bind(on_press=lambda *a: self.dispatch(act, ident))
        else:
            b.disabled = True
        return b

    def _skill_button(self, el):
        b = Button(text=str(el.get("text") or i18n.tr("use_skill")),
                   font_size=sp(22), size_hint=(1, None), height=dp(BTN_H_DP))
        self._paint(b, PAL["accent"])
        b.bind(on_press=lambda *a: self.dispatch("use_skill"))
        return b

    # ---------- действия ----------
    def dispatch(self, action, arg=None):
        s = self.state
        self.sfx("skill") if action == "use_skill" else None
        self.sfx("coin") if action in ("buy_item", "soul_buy", "forge_pick") else None
        try:
            if action == "new_game":
                # повторный запуск новой игры: старые бои/минигеймы гасим,
                # иначе тик мёртвой сессии продолжит менять новый state
                self._teardown_run()
                self.show("difficulty")
            elif action == "continue_game":
                st = PlayerState.load()
                if not getattr(st, "party", None):
                    # легаси-сейв с пустым отрядом (старый баг пермадиса):
                    # восстанавливаем стартового героя, а не роняем хаб
                    st.party = [Hero(i18n.tr("default_hero"), "ashborn", "guardian", level=1)]
                self.state = st
                self.difficulty = st.difficulty
                try:
                    i18n.set_lang(st.settings.get("lang", "ru"))
                except Exception:
                    pass
                self.settings.update(st.settings)
                # патч 4: офлайн-прогресс (8%/мин, кап 720 мин, старт от 5 минут)
                report = None
                try:
                    report = st.collect_offline()
                except Exception:
                    report = None
                if report:
                    st.save()  # патч 4: начисление фиксируется сразу
                    self.show("hub")
                    self.toast(i18n.tr("offline_report", **report))
                    return
                self.show("hub")
            elif action == "pick_diff":
                self.difficulty = arg or "normal"
                self._teardown_run()
                self.state = PlayerState("Пепел", self.difficulty)
                self.state.settings["difficulty"] = self.difficulty
                self.show("choose_race")
            elif action == "pick_race":
                self._race = arg
                self.show("choose_class")
            elif action == "pick_class":
                self._cls = arg
                self.show("choose_name")
            elif action == "reroll_name":
                self.name_seed = random.Random(random.randrange(10 ** 9))
                self.show("choose_name")
            elif action == "confirm_hero":
                # валидация имени: пустое/длинное/без расы-класса не должно ронять экран
                raw = (getattr(self.state, "_suggested_name", "") or "").strip()[:24]
                if not raw:
                    raw = i18n.tr("default_hero")
                race = getattr(self, "_race", None) or "ashborn"
                cls = getattr(self, "_cls", None) or "guardian"
                h = Hero(raw, race, cls, level=1)
                h.hero_id = f"h{random.randrange(10 ** 8, 10 ** 9)}"
                self.state.party = [h]
                self.state.difficulty = self.difficulty
                self.state.settings["difficulty"] = self.difficulty
                # QA-хук: ECHO_DEBUG_FLOOR/ECHO_DEBUG_LEVEL/ECHO_DEBUG_GOLD — телепорт для отладки,
                # в релизе переменных нет → чит-кнопок нет.
                try:
                    if os.environ.get("ECHO_DEBUG_FLOOR"):
                        self.state.floor = max(1, min(9999, int(os.environ["ECHO_DEBUG_FLOOR"])))
                    if os.environ.get("ECHO_DEBUG_LEVEL"):
                        for hh in self.state.party:
                            hh.level = max(1, min(999, int(os.environ["ECHO_DEBUG_LEVEL"])))
                    if os.environ.get("ECHO_DEBUG_GOLD"):
                        self.state.gold = max(0, int(os.environ["ECHO_DEBUG_GOLD"]))
                except (ValueError, OSError):
                    pass
                self.state.save()
                self._add_story(1)
                self.show("hub")
            elif action == "battle":
                self.start_battle()
            elif action == "toggle_auto" and self.bs:
                self.bs.auto = not self.bs.auto
                self.show("battle", battle_state=self.bs)
            elif action == "use_skill" and self.bs and s.party:
                # навык уходит первому ЖИВОМУ герою, а не party[0]
                alive = next((h for h in s.party if h.alive), None)
                if alive:
                    self.bs.cast_skill(alive.hero_id)
            elif action in ("use_potion_heal", "use_potion_mana"):
                kind = "heal" if action == "use_potion_heal" else "mana"
                if self.bs and self.bs.hero_units():
                    uid = next(iter(self.bs.hero_units().keys()))
                    ok = self.bs.use_potion(uid, kind, self.state)
                    if not ok:
                        self.toast(L("not_enough"))
                if self.bs and not self.bs.over:
                    self.show("battle", battle_state=self.bs)
            elif action == "flee" and self.bs:
                # патч 3/ТЗ #14: отступление из боя — герои сохраняются, наград нет
                bs = self.bs
                if not bs.over:
                    hp_fr = {}
                    try:
                        for h, u in zip([x for x in bs.party if x.alive], bs.herou):
                            h.hp_frac = max(0.0, min(1.0, u.hp / max(1, u.max_hp)))
                            hp_fr[h.hero_id] = h.hp_frac
                    except Exception:
                        pass
                    bs.over = True
                    bs.result = {"victory": False, "log": list(bs.log) + [i18n.tr("fled")],
                                 "rewards": {}, "fallen": [], "fallen_ids": [],
                                 "hp_fracs": hp_fr, "is_boss": bs.is_boss,
                                 "is_mega": bs.is_mega, "fled": True}
                self.bs = None
                self._clock.cancel() if self._clock else None
                self._clock = None
                if self.state:
                    self.state.save()  # guardrail #14: автосейв после боя
                self.show("hub")
            elif action == "after_battle":
                self.finish_battle()
            elif action == "run_skill" and self.mini:
                self.mini.cast_skill()
            elif action == "run_quit":
                self.mini = None
                self.show("hub")
            elif action == "start_mini" and self.state:
                self.start_mini_run()
            elif action == "run_pick_card" and self.mini:
                self.mini.pick_card(arg)
            elif action == "story_next":
                self._story_scene_idx += 1
                self.show("story_full", chapter_idx=self._story_ch, scene_idx=self._story_scene_idx, mode="full")
            elif action == "story_skip":
                self.show("hub")
            elif action == "back":
                tgt = self._back_target()
                if tgt:
                    self.show(tgt)
            elif action == "hub":
                self.show("hub")
            elif action == "inventory":
                self.show("inventory")
            elif action == "shop":
                self.show("shop")
            elif action == "buy_item":
                ok, msg = buy_item(s, int(arg))
                if not ok:
                    self.toast(msg)
                else:
                    s.save()  # guardrail #14: автосейв после покупки
                self.show("shop")
            elif action == "use_item":
                from economy import use_item
                ok, msg = use_item(s, arg)
                self.toast(msg)
                if ok:
                    s.save()  # guardrail #14: автосейв после смены экипировки/применения
                self.show("inventory")
            elif action == "event_pick" and getattr(self, "pending_event", None):
                res = ev_mod.choose(s, self.pending_event, arg, random.Random(random.randrange(10 ** 9)))
                self.pending_event = None
                self.toast(res)
                self.show("hub")
            elif action == "forge":
                self.show("forge")
            elif action == "forge_pick":
                ok, msg = forge_hero(s, arg)
                if not ok:
                    self.toast(msg)
                else:
                    s.save()  # guardrail #14: автосейв после ковки
                self.show("forge")
            elif action == "souls":
                self.show("souls")
            elif action == "soul_buy":
                ok, msg = soul_purchase(s, int(arg))
                if not ok:
                    self.toast(msg)
                else:
                    s.save()  # guardrail #14: автосейв после покупки душ
                self.show("souls")
            elif action == "achievements":
                self.show("achievements")
            elif action == "codex":
                self.show("codex")
            elif action == "stats":
                self.show("stats")
            elif action == "settings":
                # патч 3: с титула настройки живут в App и передаются в экран
                self.show("settings", **({} if s else {"settings_map": self.settings}))
            elif action == "toggle_setting":
                tgt = s.settings if s else self.settings
                tgt[arg] = not tgt.get(arg, True)
                if arg == "music" and not tgt["music"] and self._cur_music:
                    try:
                        self._cur_music.stop()
                        self._cur_music = None
                    except Exception:
                        pass
                elif arg == "music" and tgt["music"]:
                    self._music_for(self.screen)
                if s:
                    s.save()  # настройки живут между запусками без ручного сохранения
                self.show("settings", **({} if s else {"settings_map": self.settings}))
            elif action == "cycle_lang":
                order = ["ru", "en", "zh"]
                nxt = order[(order.index(i18n.lang()) + 1) % 3]
                i18n.set_lang(nxt)
                if s:
                    s.settings["lang"] = nxt
                    s.save()  # язык тоже немедленно сохраняется
                else:
                    self.settings["lang"] = nxt
                self.show("settings", **({} if s else {"settings_map": self.settings}))
            elif action == "cycle_story":
                base = s.settings if s else self.settings
                cur = base.get("story_mode", "background")
                base["story_mode"] = "full" if cur == "background" else "background"
                if s:
                    s.save()
                self.show("settings", **({} if s else {"settings_map": self.settings}))
            elif action == "save_game":
                s.save()
                self.toast(i18n.tr("save_done"))
            elif action == "help":
                self.show("help")
            elif action == "quit":
                if s:
                    s.save()
                self._teardown_run()
                App.get_running_app().stop()
        except Exception as e:
            self.toast(f"{type(e).__name__}: {e}")

    # ---------- бой ----------
    def start_battle(self):
        if not self.state.party:
            self.toast(i18n.tr("no_party"))
            self.show("hub")
            return
        if self.bs and not self.bs.over:
            # бой уже идёт — не пересоздаём сессию (иначе теряется прогресс тиков)
            self.show("battle", battle_state=self.bs)
            return
        self.state.actions = []
        self.bs = combat.BattleSession(self.state.party, self.state.floor, random.Random(random.randrange(10 ** 9)),
                                       self.state.difficulty if hasattr(self.state, "difficulty") else self.difficulty,
                                       auto=True)
        self.show("battle", battle_state=self.bs)
        if self._clock:
            self._clock.cancel()
        self._clock = Clock.schedule_interval(self._battle_tick, combat.TICK)

    def _battle_tick(self, dt):
        if not self.bs:
            self._clock.cancel() if self._clock else None
            self._clock = None
            return
        if self.bs.over:
            self._clock.cancel() if self._clock else None
            self._clock = None
            self.show("result", result=self.bs.result)
            return
        self.bs.step()
        log = getattr(self.bs, "log", None)
        if log and len(log) > 12:
            del log[:-12]  # иначе длинный бой рвёт вёрстку лога
        # ТЗ #14: тик обновляет только свойства виджетов; полный show — лишь при
        # смене живого состава (иначе лаги и прыжки кнопок под пальцем)
        try:
            self._apply_battle_dyn()
        except Exception:
            self.show("battle", battle_state=self.bs)

    def finish_battle(self):
        result = self.bs.result if self.bs else None
        self.bs = None
        if result:
            apply_result(self.state, result)
            self.state.save()
        # событие этажа: после победы, не чаще раза в 2 этажа
        self.pending_event = None
        if result and result.get("victory"):
            self.pending_event = ev_mod.roll(self.state, random.Random(random.randrange(10 ** 9)), 2)
        if self.pending_event:
            self.show("event", event=self.pending_event)
        else:
            self.show("hub")

    # ---------- минигейм ----------
    def start_mini_run(self):
        import mini_run
        if not self.state.party:
            return
        self.mini = mini_run.AshenRun(self.state.party[0], rng=random.Random(random.randrange(10 ** 9)))
        self.show("mini_run", run=self.mini)
        if self._run_clock:
            self._run_clock.cancel()
        self._run_clock = Clock.schedule_interval(self._run_tick, 0.08)

    def _run_tick(self, dt):
        if not self.mini:
            if self._run_clock:
                self._run_clock.cancel()
                self._run_clock = None
            return
        dt = min(float(dt), 0.12)  # clamp: пробуждение после паузы не «телепортирует» физику
        joy = getattr(self, "_joy", None)
        self.mini.step(dt, joy=joy.vector if joy else (0.0, 0.0))
        if self.mini.pending_cards:
            if self.screen != "run_cards":
                self.show("run_cards", run=self.mini, offers=self.mini.offer_cards())
            return
        if self.mini.over:
            if self._run_clock:
                self._run_clock.cancel()
                self._run_clock = None
            self.mini = None
            self.show("hub")
            return
        self.show("mini_run", run=self.mini)

    # ---------- вспомогательное ----------
    def _add_story(self, floor):
        z = ZONES[(floor - 1) // 50]
        title = f"{z[1]} — {i18n.tr('story_chapter')} {(floor - 1) // 50 + 1}"
        summary = z[4] if len(z) > 4 else ""
        if any(e.get("title") == title for e in self.state.story_seen):
            return
        self.state.story_seen.append({"title": title, "summary": summary})
        mode = self.state.settings.get("story_mode", "background")
        if mode == "full":
            self._story_ch = (floor - 1) // 50
            self._story_scene_idx = 0
            self.show("story_full", chapter_idx=self._story_ch, scene_idx=0, mode="full")
        else:
            self.toast(title)

    def toast(self, msg):
        # ТЗ #14: тост НЕ пересоздаёт экран — добавляется и убирается без show()
        try:
            lb = Label(text=str(msg), font_size=sp(14), color=PAL["danger"],
                       size_hint=(1, None), height=dp(24))
            self.root_box.add_widget(lb)

            def _rm(dt):
                try:
                    self.root_box.remove_widget(lb)
                except Exception:
                    pass
            Clock.schedule_once(_rm, 1.6)
        except Exception:
            pass


def L_get(key):
    return i18n.tr(key)


if __name__ == "__main__":
    EchoApp().run()
