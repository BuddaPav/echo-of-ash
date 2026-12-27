# -*- coding: utf-8 -*-
"""ЭХО ПЕПЛА v5 — проверки звука: генерация треков и SFX."""
import os, sys, wave
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sound

checks = [0, 0]


def check(name, cond, detail=""):
    checks[0] += 1
    if cond:
        print(f"[OK] {name}")
    else:
        checks[1] += 1
        print(f"[FAIL] {name} {detail}")


CACHE = "/tmp/echo_sound_cache"
TR = ["title", "hub", "battle", "mega", "mini", "victory_theme", "defeat_theme"]
for name in TR:
    p = sound.track_path(name, CACHE)
    ok = p and os.path.isfile(p)
    check(f"трек {name} сгенерирован", ok, str(p))
    if ok:
        with wave.open(p) as w:
            fr, n, ch, sw = w.getframerate(), w.getnframes(), w.getnchannels(), w.getsampwidth()
            data = w.readframes(n)
            import array as ar
            samples = ar.array("h", data)
            check(f"{name}: 44100 Гц, моно, 16-бит", fr == 44100 and ch == 1 and sw == 2)
            dur = n / fr
            check(f"{name}: длительность 4+ сек", dur >= 4.0, f"{dur:.1f}с")
            # нет полной тишины в конце (паузы-стыки недопустимы)
            tail = samples[-4410:]
            rms = (sum(x * x for x in tail) / max(1, len(tail))) ** 0.5
            check(f"{name}: нет тихой паузы в конце", rms > 500, f"rms={rms:.0f}")
            # громкость в норме (клиппинг не зашкаливает)
            peak = max(abs(x) for x in samples)
            check(f"{name}: без клиппинга", peak <= 32767, f"peak={peak}")

# SFX
for kind in ("hit", "crit", "skill", "coin", "potion", "boss_roar"):
    p = sound.sfx_path(kind, CACHE)
    ok = p and os.path.isfile(p)
    check(f"sfx {kind}", ok)
    if ok:
        with wave.open(p) as w:
            dur = w.getnframes() / w.getframerate()
            check(f"sfx {kind}: короткий (<1с)", 0.02 <= dur <= 1.0, f"{dur:.2f}с")

# повторный вызов — кэш работает (файл не пересоздаётся)
p1 = sound.track_path("hub", CACHE)
mtime = os.path.getmtime(p1)
p2 = sound.track_path("hub", CACHE)
check("кэш трека работает", p1 == p2 and os.path.getmtime(p1) == mtime)

# неизвестный трек — None
check("неизвестный трек → None", sound.track_path("nope", CACHE) is None)

print()
print(f"ИТОГ: {checks[0]} проверок, провалов: {checks[1]} — " + ("OK" if checks[1] == 0 else "FAIL"))
sys.exit(1 if checks[1] else 0)
