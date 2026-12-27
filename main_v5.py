# -*- coding: utf-8 -*-
"""ЭХО ПЕПЛА v5 — точка входа.
Запуск: python main_v5.py
Полная цепочка: Титул → Сложность → Раса → Класс → Имя → Хаб → Бой.
Ядро: game_v5 (models/combat/economy/ui_kivy/mini_run/story/sound).
На Android (Pydroid 3): положить всю папку game_v5 целиком и открыть main_v5.py.
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Мультитач: красные точки-отладчик Kivy не нужны в релизе; ввод по требованию.
try:
    from kivy.config import Config
    Config.set("input", "mouse", "mouse,multitouch_on_demand")
    Config.set("kivy", "exit_on_escape", "0")  # Escape/Back не убивает игру вслепую
except Exception:
    pass  # headless-запуск (тесты) без Kivy — безопасно

VERSION = "v5.2"


def _android_context():
    """Контекст Android-приложения (или None вне Android)."""
    try:
        from jnius import autoclass
        return autoclass("org.kivy.android.PythonActivity").mActivity
    except Exception:
        return None


def _install_crash_handler():
    """Неожиданное исключение → подробный crash.log рядом с сейвом
    (на Android — приватная папка приложения). Дополнительно на Android:
    Toast с первой строкой ошибки прямо на экране (пресплэш ещё виден,
    если падение случилось при импорте) и копия лога во внешнюю папку
    приложения /sdcard/Android/data/<pkg>/files/ (видна через USB/ПК)."""
    import traceback, time
    import models

    def _hook(etype, evalue, tb):
        try:
            text = "".join(traceback.format_exception(etype, evalue, tb))
            msg = f"\n=== {time.strftime('%Y-%m-%d %H:%M:%S')} {VERSION} ===\n{text}"
            try:
                p = os.path.join(models.data_dir(), "crash.log")
                with open(p, "a", encoding="utf-8") as f:
                    f.write(msg)
                    try:
                        import ui_kivy as _uk
                        app = _uk.EchoApp and _uk.EchoApp.get_running_app()
                        st = getattr(app, "state", None)
                        if st is not None:
                            f.write(f"player: floor={st.floor} party={len(st.party)} "
                                    f"gold={st.gold} diff={st.difficulty}\n")
                    except Exception:
                        f.write("player state: недоступен при краше\n")
            except Exception:
                pass
            ctx = _android_context()
            if ctx is not None:
                try:
                    ext = ctx.getExternalFilesDir(None)
                    if ext is not None:
                        with open(os.path.join(ext.getAbsolutePath(), "crash.log"),
                                  "a", encoding="utf-8") as f:
                            f.write(msg)
                except Exception:
                    pass
                try:
                    from jnius import autoclass as _ac
                    Toast = _ac("android.widget.Toast")
                    brief = f"{etype.__name__}: {evalue}"
                    Toast.makeText(ctx, f"ЭХО ПЕПЛА {VERSION}: {brief}"[:500], 1).show()
                except Exception:
                    pass
            traceback.print_exception(etype, evalue, tb)
        except Exception:
            traceback.print_exception(etype, evalue, tb)

    sys.excepthook = _hook


def run():
    _install_crash_handler()
    from ui_kivy import EchoApp
    EchoApp(title="ЭХО ПЕПЛА").run()


if __name__ == "__main__":
    run()
