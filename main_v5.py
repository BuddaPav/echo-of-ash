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

VERSION = "v5.1"


def _install_crash_handler():
    """Неожиданное исключение → подробный crash.log рядом с сейвом
    (на Android — приватная папка приложения) вместо молчаливого краха."""
    import traceback, time
    import models

    def _hook(etype, evalue, tb):
        try:
            p = os.path.join(models.data_dir(), "crash.log")
            with open(p, "a", encoding="utf-8") as f:
                f.write(f"\n=== {time.strftime('%Y-%m-%d %H:%M:%S')} {VERSION} ===\n")
                try:
                    import ui_kivy as _uk
                    app = _uk.EchoApp and _uk.EchoApp.get_running_app()
                    st = getattr(app, "state", None)
                    if st is not None:
                        f.write(f"player: floor={st.floor} party={len(st.party)} "
                                f"gold={st.gold} diff={st.difficulty}\n")
                except Exception:
                    f.write("player state: недоступен при краше\n")
                traceback.print_exception(etype, evalue, tb, file=f)
        except Exception:
            traceback.print_exception(etype, evalue, tb)
        traceback.print_exception(etype, evalue, tb)

    sys.excepthook = _hook


def run():
    _install_crash_handler()
    from ui_kivy import EchoApp
    EchoApp(title="ЭХО ПЕПЛА").run()


if __name__ == "__main__":
    run()
