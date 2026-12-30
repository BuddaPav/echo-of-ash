# -*- coding: utf-8 -*-
"""Kivy-стаб для headless-тестов ui_kivy.py (без графической среды).
Устанавливается в sys.modules до импорта ui_kivy. Тапы имитируются
прямым вызовом EchoApp.dispatch(action, arg).
"""
import sys, types


class _Obj:
    """Универсальная заглушка: принимает любые kwargs, любые методы."""
    def __init__(self, *a, **kw):
        for k, v in kw.items():
            setattr(self, k, v)
        if not hasattr(self, "children"):
            self.children = []
        self._bindings = {}
        self.text = kw.get("text", "")
        self.size_hint = kw.get("size_hint", (1, 1))
        self.font_size = kw.get("font_size", 14)

    def add_widget(self, w, *a, **kw):
        self.children.append(w)

    def remove_widget(self, w):
        if w in self.children:
            self.children.remove(w)

    def clear_widgets(self, *a):
        self.children = []

    def bind(self, ev=None, cb=None, **kw):
        self._bindings.setdefault(ev or "__kw__", []).extend([cb] if cb else list(kw.values()))

    def collide_point(self, *a):
        return False

    def on_touch_down(self, *a):
        return True

    def on_touch_move(self, *a):
        return True

    def on_touch_up(self, *a):
        return True

    def __call__(self, *a, **kw):
        return self


def _mk_widget():
    return type("Widget", (_Obj,), {})


def install():
    """Зарегистрировать стабы kivy в sys.modules."""
    if "kivy" in sys.modules and getattr(sys.modules["kivy"], "__fake__", False):
        return
    kivy = types.ModuleType("kivy"); kivy.__fake__ = True

    kapp = types.ModuleType("kivy.app")
    class App:
        _running = None
        def __init__(self, **kw):
            for k, v in kw.items():
                setattr(self, k, v)
            self.root = None
        def run(self):
            App._running = self
            self.root = self.build()
        @classmethod
        def get_running_app(cls):
            return cls._running or None
        def stop(self):
            App._running = None
    kapp.App = App

    for name in ("kivy.uix", "kivy.core", "kivy.uix.widget", "kivy.uix.boxlayout",
                 "kivy.uix.floatlayout", "kivy.uix.gridlayout", "kivy.uix.button",
                 "kivy.uix.label", "kivy.uix.image", "kivy.uix.progressbar",
                 "kivy.uix.scrollview"):
        sys.modules.setdefault(name, types.ModuleType(name))

    W = _mk_widget()
    sys.modules["kivy.uix.widget"].Widget = W
    sys.modules["kivy.uix.boxlayout"].BoxLayout = type("BoxLayout", (W,), {})
    sys.modules["kivy.uix.floatlayout"].FloatLayout = type("FloatLayout", (W,), {})
    sys.modules["kivy.uix.gridlayout"].GridLayout = type("GridLayout", (W,), {})
    sys.modules["kivy.uix.button"].Button = type("Button", (W,), {})
    sys.modules["kivy.uix.label"].Label = type("Label", (W,), {})
    sys.modules["kivy.uix.image"].Image = type("Image", (W,), {})
    sys.modules["kivy.uix.progressbar"].ProgressBar = type("ProgressBar", (W,), {})
    sys.modules["kivy.uix.scrollview"].ScrollView = type("ScrollView", (W,), {})

    kaudio = types.ModuleType("kivy.core.audio")
    class Sound(_Obj):
        def play(self): pass
        def stop(self): pass
    class SoundLoader:
        @staticmethod
        def load(path):
            return Sound(path=path) if path else None
    kaudio.SoundLoader = SoundLoader
    sys.modules["kivy.core.audio"] = kaudio

    kwin = types.ModuleType("kivy.core.window")
    class _Win(_Obj):
        pass
    kwin.Window = _Win(clearcolor=(0, 0, 0, 1), width=1080, height=1920)
    sys.modules["kivy.core.window"] = kwin

    kclock = types.ModuleType("kivy.clock")
    class _Ev:
        def __init__(self): self.cancelled = False
        def cancel(self): self.cancelled = True
    class _Clock:
        def __init__(self):
            self.events = []
        def schedule_interval(self, fn, dt):
            ev = _Ev(); self.events.append((fn, dt, ev)); return ev
        def schedule_once(self, fn, dt):
            ev = _Ev(); self.events.append((fn, dt, ev)); return ev
        def pump(self, times=1):
            """Прокрутить зарегистрированные таймеры (как если бы время шло)."""
            for fn, dt, ev in list(self.events):
                if not ev.cancelled:
                    fn(dt)
    kclock.Clock = _Clock()
    sys.modules["kivy.clock"] = kclock

    kgraph = types.ModuleType("kivy.graphics")
    class Color(_Obj):
        def __init__(self, *a, **kw):
            super().__init__(**kw)
            self.rgba = a if len(a) == 4 else kw.get("rgba", (0, 0, 0, 1))
    class Rectangle(_Obj):
        def __init__(self, *a, **kw):
            super().__init__(**kw)
            if len(a) == 2:
                self.size, self.pos = a
    kgraph.Color = Color
    kgraph.Rectangle = Rectangle

    class RoundedRectangle(_Obj):
        def __init__(self, *a, **kw):
            super().__init__(**kw)
            if len(a) == 2:
                self.size, self.pos = a

    class Line(_Obj):
        def __init__(self, *a, **kw):
            super().__init__(**kw)
            if a and isinstance(a[0], (list, tuple)):
                self.points = list(a[0])

    kgraph.RoundedRectangle = RoundedRectangle
    kgraph.Line = Line
    sys.modules["kivy.graphics"] = kgraph

    kutils = types.ModuleType("kivy.utils")
    kutils.platform = "linux"
    sys.modules["kivy.utils"] = kutils

    sys.modules["kivy"] = kivy
    sys.modules["kivy.app"] = kapp
