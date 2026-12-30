# -*- coding: utf-8 -*-
"""test_l10n.py — E17: аудит локализации (AST-сканер живых строк)."""
import ast, io, os, re, sys, tokenize
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import i18n

fails, total = [], 0
def check(name, ok, detail=""):
    global total
    total += 1
    print(f"[{'OK' if ok else 'FAIL'}] {name}" + (f" {detail}" if detail else ""))
    if not ok:
        fails.append(name)

# 1. Полнота
missing = i18n.check_complete()
check("все ключи во всех языках", not missing, str(missing[:5]))

# 2. Форматирование каждого ключа с плейсхолдерами
DUMMY = {"name": "N", "who": "W", "src": "S", "dst": "D", "n": 5, "tag": "T",
         "cost": 40, "slot": "X", "lang": "ru", "k": 1, "x": 1, "gold": 5,
         "mins": 5, "xp": 9}
bad = []
for lang in ("ru", "en", "zh"):
    for key, s in i18n._TEXTS[lang].items():
        if "{" in s:
            try:
                s.format(**DUMMY)
            except Exception as e:
                bad.append((lang, key, repr(e)))
check("плейсхолдеры форматируются на всех языках", not bad, str(bad[:4]))

# 3. AST-сканер: строки с кириллицей внутри живых вызовов (log.append, toast)
#    должны быть через i18n.tr. Докстринги и контентные константы не затрагиваются.
CYR = re.compile(r"[\u0400-\u04ff]")

def scan_calls(fn):
    tree = ast.parse(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), fn), encoding="utf-8").read())
    leaks = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        f = node.func
        is_log = isinstance(f, ast.Attribute) and f.attr == "append" and isinstance(f.value, ast.Name) and f.value.id == "log"
        is_toast = isinstance(f, ast.Attribute) and f.attr in ("toast",)
        if not (is_log or is_toast):
            continue
        for a in ast.walk(node):
            if isinstance(a, ast.Constant) and isinstance(a.value, str) and CYR.search(a.value):
                if "i18n" in ast.dump(node):
                    continue
                leaks.append((node.lineno, a.value[:50]))
    return leaks

for fn in ("combat.py", "economy.py", "mini_run.py", "ui_def.py", "ui_kivy.py", "events.py"):
    leaks = scan_calls(fn)
    check(f"{fn}: живые вызовы через tr()", not leaks, str(leaks[:3]))

# 4. Логи боя локализуются на каждом языке
def battle_log(lang):
    i18n.set_lang(lang)
    import random, combat
    from models import PlayerState, Hero
    ps = PlayerState("Л", "normal")
    ps.party = [Hero("Аш", "ashborn", "ash_knight", level=10)]
    bs = combat.BattleSession(ps.party, 3, random.Random(1), "normal", auto=True)
    bs.run_all()
    txt = " ".join(bs.log)
    return txt

ru = battle_log("ru")
en = battle_log("en")
zh = battle_log("zh")
check("логи боя на ru содержат русский текст", "→" in ru or "уклоняется" in ru or "теряет" in ru)
check("логи боя на en не содержат ключей вместо текста", "log_" not in en and "tag_" not in en)
check("логи боя на zh содержат иероглифы", any('\u4e00' <= c <= '\u9fff' for c in zh))
i18n.set_lang("ru")

# 5. Экономика: сообщения локализованы
def econ_msg(lang):
    i18n.set_lang(lang)
    import economy
    from models import PlayerState, Hero
    ps = PlayerState("Э", "normal")
    ps.party = [Hero("Г", "ashborn", "ash_knight", level=1)]
    ps.gold = 0
    ok, msg = economy.buy_item(ps, 0)
    return msg
check("экономика: ru сообщение о нехватке", "золота" in econ_msg("ru"))
check("экономика: en сообщение о нехватке", "gold" in econ_msg("en"))
check("экономика: zh сообщение о нехватке", "金币" in econ_msg("zh"))
i18n.set_lang("ru")

print(f"ИТОГ: {total} проверок, провалов: {len(fails)} — {'OK' if not fails else 'FAIL'}")
