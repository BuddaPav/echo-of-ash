# -*- coding: utf-8 -*-
"""ЭХО ПЕПЛА v5 — проверки минигейма и сюжета."""
import random, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mini_run
import story
import i18n
from models import Hero, PlayerState
import ui_def

checks = [0, 0]


def check(name, cond, detail=""):
    checks[0] += 1
    if cond:
        print(f"[OK] {name}")
    else:
        checks[1] += 1
        print(f"[FAIL] {name} {detail}")


# --- сюжет ---
check("глав: 20", len(story.CHAPTERS) == 20)
titles = [c[1] for c in story.CHAPTERS]
check("заголовки глав уникальны", len(set(titles)) == 20)
for i, (n, t, scenes) in enumerate(story.CHAPTERS):
    if not scenes or any(not s or len(s) != 2 for s in scenes):
        check(f"глава {i+1}: сцены валидны", False, str(scenes)[:60])
        break
else:
    check("все главы: 2+ сцены, пары (кто, текст)", True)
idx, n, title, scenes = story.chapter_for_floor(1)
check("chapter_for_floor(1) = глава 1", n == 1)
idx, n, title, scenes = story.chapter_for_floor(1000)
check("chapter_for_floor(1000) = глава 20", n == 20)
check("сцена перед мегабоссом существует", story.before_mega_scene(0) is not None)
check("сцена смерти валидна", len(story.death_scene(1)) == 2)
check("эпилог непустой", len(story.epilogue()) > 50)

# --- минигейм ---
hero = Hero("Тест", "guardian", "gladiator", level=10)
run = mini_run.AshenRun(hero, rng=random.Random(1))
run.step(1.0)  # первая волна на 0с? нет — _next_wave_at=0 → спавн на первом шаге
check("первая волна заспавнилась", run.wave == 1 and len(run.enemies) > 0)
# гоняем 100 секунд с движением
for _ in range(100):
    if run.pending_cards:
        run.pick_card(run.pending_cards[0])
    run.step(1.0, joy=(0.5, -0.2))
check("волны идут по времени", run.wave >= 4, str(run.wave))
check("герой жив или бой продолжается", not run.over or run.hero.hp > 0)
run2 = mini_run.AshenRun(hero, rng=random.Random(2))
for _ in range(230):
    if run2.pending_cards:
        run2.pick_card(run2.pending_cards[0])
    j = (0.4, -0.3) if _ % 20 < 10 else (-0.4, 0.3)
    run2.step(1.0, joy=j)
    if not run2.over:
        run2.cast_skill()
check("забег завершился по времени", run2.over)
res = run2.result()
check("результат: поля полные", all(k in res for k in ("time", "waves", "kills", "shards", "item", "soul", "won")))
check("победа по времени даёт награду", res["won"] and res["shards"] >= 10)
run3 = mini_run.AshenRun(hero, rng=random.Random(3))
run3.step(1.0)
cards = run3.offer_cards()
check("предложение карт: 3", len(cards) == 3)
ok = run3.pick_card(cards[0][0])
check("карта применяется", ok)
run3.step(1.0)
check("после выбора карты бой продолжается", not run3.pending_cards)
cards2 = run3.offer_cards()
check("карты не повторяются", cards2[0][0] != cards[0][0])
check("повторное предложение сохраняет тот же выбор", run3.offer_cards() == cards2)
check("снапшот: поля для рендера", set(run3.snapshot().keys()) == {"hero", "enemies", "wave", "time", "kills", "cards", "over"})
# навигация клавой/джойстиком меняет позицию
run4 = mini_run.AshenRun(hero, rng=random.Random(4))
x0 = run4.hero.x
for _ in range(10):
    run4.step(1.0, joy=(1.0, 0.0))
check("джойстик двигает героя", run4.hero.x > x0)
# навык с кулдауном
run5 = mini_run.AshenRun(hero, rng=random.Random(5))
run5.step(1.0)
first = run5.cast_skill()
check("навык применён", first is True)
check("кулаул после навыка", run5.hero.cd_left > 0)
again = run5.cast_skill()
check("второй навык сразу — нельзя", again is False)

# --- экраны минигейма в ui_def есть? ---
check("минигейм не ломает UI-рендер", callable(ui_def.render))

# --- лор для кодекса ---
from data_content import KIND_BY_ID, KIND_LORE, MEGA_BOSSES, MEGA_LORE
missing = [k[0] for k in KIND_BY_ID.values() if k[0] not in KIND_LORE]
check("лор всех 40 видов врагов", not missing, str(missing))
extra = [k for k in KIND_LORE if k not in KIND_BY_ID]
check("нет лишних ключей лора", not extra, str(extra))
miss_b = [b for b in MEGA_BOSSES if b not in MEGA_LORE]
check("лор всех 20 мегабоссов", not miss_b, str(miss_b))
check("лор мегабоссов — не пустой", all(len(MEGA_LORE[b]) > 40 for b in MEGA_BOSSES))

# --- кеш поля мини-игры: джойстик не пересоздаётся каждый тик ---
import fake_kivy
fake_kivy.install()
import ui_kivy as _uk
from data_content import CLASSES
_app3 = _uk.EchoApp()
_app3.build()
_app3.mini = mini_run.AshenRun(Hero("Т", "ashborn", CLASSES[0][0], level=1))
_app3.show("mini_run", run=_app3.mini)
_app3._run_tick(0.08)  # первый тик: спавн первой волны
_w1 = _app3._field_w
_joy1 = _app3._joy
_app3._run_tick(0.08)
check("мини: поле кешируется между тиками", _app3._field_w is _w1)
check("мини: джойстик сохраняется между тиками", _app3._joy is _joy1)
class _Touch:
    def __init__(self, pos): self.pos, self.grabbed = pos, None
    def grab(self, widget): self.grabbed = widget
    def ungrab(self, widget): self.grabbed = None
_joy1.collide_point = lambda x, y: -50 <= x <= 50 and -50 <= y <= 50
_joy1.center, _joy1.width = (0, 0), 100
_touch1, _touch2 = _Touch((25, 0)), _Touch((0, 25))
_joy1.on_touch_down(_touch1); _joy1.on_touch_down(_touch2)
check("мини: второй палец не меняет активный вектор",
      _touch1.grabbed is _joy1 and _touch2.grabbed is None and _joy1.vector == (0.5, 0.0))
_touch1.pos = (100, 0); _joy1.on_touch_up(_touch1)
check("мини: поднятие вне поля отпускает касание", _touch1.grabbed is None and _joy1.vector == (0.0, 0.0))
check("мини: поле привязано к забегу", _app3._field_run is _app3.mini)
_app3.mini2 = mini_run.AshenRun(Hero("Т", "ashborn", CLASSES[1][0], level=1))
_app3.show("mini_run", run=_app3.mini2)
check("мини: новый забег получает свежее поле", _app3._field_run is _app3.mini2 and _app3._field_w is not _w1)
_app3.state = PlayerState("Т", "normal")
_joy2 = _app3._joy
_joy2.collide_point = lambda x, y: True
_joy2.center, _joy2.width = (0, 0), 100
_touch3 = _Touch((10, 0)); _joy2.on_touch_down(_touch3)
_app3.show("hub")
check("мини: кеш поля сброшен вне мини-игры",
      _app3._field_w is None and not _app3._field_enemy_w
      and _app3._field_hero is None and not _app3._field_enemies and _app3._joy is None
      and _touch3.grabbed is None)
import sound as _snd
_track_path, _track_calls = _snd.track_path, []
_snd.track_path = lambda name: _track_calls.append(name) or f"/tmp/{name}.wav"
try:
    _app3.show("battle"); _app3.show("battle")
finally:
    _snd.track_path = _track_path
check("звук: путь трека проверяется один раз", _track_calls == ["battle"])
auto_cards = mini_run.AshenRun(Hero("Тест", "guardian", "gladiator"), rng=random.Random(6))
auto_cards.step(0.1); auto_cards.time = 29.9; auto_cards.step(0.1)
check("мини: карта предлагается на границе волны",
      auto_cards.wave == 2 and auto_cards.pending_cards and len(auto_cards.offer_cards()) == 3)
fractional = mini_run.AshenRun(Hero("Тест", "guardian", "gladiator"), rng=random.Random(7))
fractional.hero.atk = 1; fractional._next_wave_at = 99
target = mini_run.RunEnemy(0.01, 0.01, 5, 0, 0); fractional.enemies = [target]
for _ in range(4): fractional.step(0.5)
check("мини: дробный автоурон накапливается", target.hp == 4)
_app3.mini = _app3.mini2
_app3.show("mini_run", run=_app3.mini2)
_app3.mini2.step(0.08); _app3.mini2.time = 29.92; _app3._run_tick(0.08)
_offers = _app3._show_kw.get("offers")
_app3._run_tick(0.08)
check("UI: карты волн открываются один раз", _app3.screen == "run_cards" and _app3._show_kw.get("offers") == _offers)

print()
print(f"ИТОГ: {checks[0]} проверок, провалов: {checks[1]} — " + ("OK" if checks[1] == 0 else "FAIL"))
sys.exit(1 if checks[1] else 0)
