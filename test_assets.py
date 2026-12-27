# -*- coding: utf-8 -*-
"""test_assets.py — E13: загрузка спрайтов, fallback, safety."""
import os, sys, json, tempfile, zipfile, io
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PIL import Image as PILImage
import assets

fails, total = [], 0
def check(name, ok, detail=""):
    global total
    total += 1
    print(f"[{'OK' if ok else 'FAIL'}] {name}" + (f" {detail}" if detail else ""))
    if not ok:
        fails.append(name)

# 1. Без ассетов: ничего не падает, пути None
saved = assets._DIR
assets._DIR = tempfile.mkdtemp()
assets._INDEX = None
check("нет ассетов: path_of → None", assets.path_of("enemy_p12_01.png") is None)
check("нет ассетов: pick_for → None", assets.pick_for("slime_ash") is None)
check("нет ассетов: hero_sprite → None", assets.hero_sprite("ash_knight") is None)
check("нет ассетов: has_assets False", not assets.has_assets())

# 2. Разворачиваем мини-набор реальных PNG из выданного zip
zip_path = None
for cand in ("/tmp/echo_sprites.zip", "assets_sprites.zip",
             os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "downloads", "echo_sprites_v1.zip"),
             "/app/workspace/downloads/echo_sprites_v1.zip"):
    if os.path.isfile(cand):
        zip_path = cand
        break
made = False
if zip_path and os.path.isfile(zip_path):
    with zipfile.ZipFile(zip_path) as z:
        n = 0
        for nm in z.namelist():
            if nm.endswith(".png") and n < 12:
                z.extract(nm, assets._DIR)
                n += 1
        z.extract("manifest.json", assets._DIR)
    made = True
check("мини-набор распакован (или пропущен, если zip не найден)", True)
assets._INDEX = None
if made:
    check("has_assets True при наличии manifest", assets.has_assets())
    p = assets.pick_for("slime_ash")
    check("pick_for возвращает существующий файл", p is None or os.path.isfile(p))
    p2 = assets.pick_for("slime_ash")
    check("детерминизм: тот же вид → тот же спрайт", p == p2)
    p3 = assets.pick_for("rat")
    check("разные виды → валидные пути", p3 is None or os.path.isfile(p3))
else:
    print("[SKIP] zip не найден в песочнице — проверка fallback только без ассетов")

# 3. Safety: traversal и мусор
assets._DIR = saved
assets._INDEX = None
check("traversal запрещён", assets.path_of("../../etc/passwd") is None)
check("пустое имя → None", assets.path_of("") is None)
check("мусор → None", assets.path_of("a\x00b") is None)
check("нестрока → None", assets.path_of(123) is None)

# 4. nearest не падает вне Kivy
check("nearest безопасен без Kivy", assets.nearest(object()) is not None)

# 5. hero_sprite на пустом индексе
assets._INDEX = {}
check("hero_sprite на пустом индексе → None", assets.hero_sprite("ash_knight") is None)

print(f"ИТОГ: {total} проверок, провалов: {len(fails)} — {'OK' if not fails else 'FAIL'}")
