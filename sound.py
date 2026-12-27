# -*- coding: utf-8 -*-
"""ЭХО ПЕПЛА v5 — процедурная музыка и звук, без внешних файлов.
Музыка синтезируется на устройстве при первом запуске и кэшируется в WAV.
Формат: 44100 Гц, моно, 16-бит. Петля без тихих пауз (стыки согласованы).

Треки: title, hub, battle, mega, mini, victory_theme, defeat_theme.
SFX: hit, crit, skill, coin, potion, boss_roar (короткие однотонные).
"""
import os, math, random, wave, array

SR = 44100


def _cache_dir():
    """Каталог кэша WAV: на Android — приватная папка приложения (папка кода read-only)."""
    try:
        base = os.environ.get("ANDROID_PRIVATE") or os.environ.get("ANDROID_APP_PATH")
        if base:
            p2 = os.path.join(base, "files", "sound_cache")
        else:
            p2 = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cache")
        os.makedirs(p2, exist_ok=True)
        return p2
    except OSError:
        return None


CACHE_DIR = _cache_dir() or os.path.join(os.path.dirname(os.path.abspath(__file__)), "cache")

# ---- базовая техника ----

def _tone(freq, dur, amp=0.5, wave_type="sine", decay=True):
    n = int(SR * dur)
    out = array.array("h", bytes(2 * n))
    for i in range(n):
        t = i / SR
        ph = 2 * math.pi * freq * t
        if wave_type == "sine":
            v = math.sin(ph)
        elif wave_type == "square":
            v = 1.0 if math.sin(ph) >= 0 else -1.0
        elif wave_type == "saw":
            v = 2.0 * (freq * t % 1.0) - 1.0
        elif wave_type == "tri":
            v = 2.0 * abs(2.0 * (freq * t % 1.0) - 1.0) - 1.0
        else:
            v = math.sin(ph)
        env = (1.0 - i / n) ** 0.6 if decay else 1.0
        out[i] = int(max(-1.0, min(1.0, v * amp * env)) * 32000)
    return out

def _noise(dur, amp=0.3):
    rng = random.Random(7)
    n = int(SR * dur)
    out = array.array("h", bytes(2 * n))
    for i in range(n):
        env = (1.0 - i / n) ** 2
        out[i] = int((rng.random() * 2 - 1) * amp * env * 32000)
    return out

def _mix(*layers):
    """Сумма массивов одной длины (или цикличное растяжение до максимальной)."""
    n = max(len(l) for l in layers)
    out = array.array("h", bytes(2 * n))
    for l in layers:
        for i in range(n):
            out[i] = max(-32767, min(32767, out[i] + l[i % len(l)]))
    return out

def _concat(*parts):
    out = array.array("h")
    for p in parts:
        out.extend(p)
    return out

# ---- музыкальный словарь ----
# Минорная гамма (лё-мажор/до-минор по умолчанию): частоты через полутона от базы
def _f(note):
    """нота: (полутон от A4=440, октава) → частота."""
    semis, oct_ = note
    return 440.0 * (2 ** (semis / 12.0)) * (2 ** (oct_ - 4))

SC = [0, 2, 3, 5, 7, 8, 10]  # минорная гамма (полутоны от тоники)

def _note(tonic, deg, oct_):
    return _f((SC[deg % 7] + tonic + 12 * (deg // 7), oct_))

# ---- паттерны ----
def _arp_layer(notes, dur, amp, wave_type="tri"):
    parts = [_tone(f, dur, amp, wave_type) for f in notes]
    return _concat(*parts)

def _bass_layer(root, beat, bars, amp=0.45):
    n = int(SR * beat)
    out = array.array("h")
    for b in range(bars):
        f = root if b % 2 == 0 else root * 2 ** (3 / 12.0)
        seg = _tone(f, beat, amp, "saw")
        out.extend(seg)
    return out

def _perc_layer(beat, bars, amp=0.25):
    n = int(SR * beat)
    out = array.array("h", bytes(2 * n * bars))
    for b in range(bars):
        if b % 2 == 1:
            seg = _noise(0.08, amp)
            for i, v in enumerate(seg):
                out[b * n + i] = max(-32767, min(32767, out[b * n + i] + v))
    return out

def build_track(name, bars=8, bpm=100, seed=1):
    """Собирает трек-петлю: бас + арпеджио + перкуссия. Возвращает массив сэмплов."""
    rng = random.Random(seed)
    beat = 60.0 / bpm
    bar = 4 * beat
    tonic = 0  # ля-минор (база)
    if name == "title":
        bpm, bars, tonic = 76, 8, -3
    elif name == "hub":
        bpm, bars, tonic = 88, 8, 0
    elif name == "battle":
        bpm, bars, tonic = 132, 8, 0
    elif name == "mega":
        bpm, bars, tonic = 120, 8, -2
    elif name == "mini":
        bpm, bars, tonic = 150, 8, 2
    elif name == "victory_theme":
        bpm, bars, tonic = 108, 4, 3
    elif name == "defeat_theme":
        bpm, bars, tonic = 66, 4, -5
    beat = 60.0 / bpm
    bar = 4 * beat
    total = int(SR * bar * bars)
    # прогрессия аккордов: тоника → VI → VII → V (классика тёмной фэнтези)
    prog = [0, 5, 6, 4] * (bars // 4 + 1)
    prog = prog[:bars]
    bass = array.array("h", bytes(2 * total))
    arps = []
    for b in range(bars):
        root_deg = prog[b]
        root_f = _note(tonic, root_deg, 2)
        bass_seg = _tone(root_f, bar, 0.4, "saw")
        # арпеджио по аккорду (1-3-5-8)
        arp_notes = [_note(tonic, root_deg + d, 4) for d in (0, 2, 4, 7)]
        arp_seq = [arp_notes[i % 4] for i in range(16)]
        arp_seg = _arp_layer(arp_seq, bar / 16.0, 0.16, "tri")
        # верхний голос на 8-й доле — простая мелодия по гамме
        mel_seq = [_note(tonic, root_deg + rng.choice((0, 2, 4, 6)), 5) for _ in range(8)]
        mel_seg = _arp_layer(mel_seq, bar / 8.0, 0.10, "sine")
        mix_b = _mix(bass_seg, arp_seg, mel_seg, _perc_layer(beat, 4))
        for i in range(min(total - b * int(SR * bar), len(mix_b))):
            bass[b * int(SR * bar) + i] = mix_b[i]
    # сглаживание стыка петли: перекрёстное затухание последних 200 сэмплов с началом
    fade = 200
    for i in range(fade):
        k = i / fade
        bass[i] = int(bass[i] * k + bass[total - fade + i] * (1 - k) * 0.5)
    return bass

def track_path(name, cache_dir=CACHE_DIR):
    """Путь к WAV-файлу трека; генерирует при отсутствии."""
    os.makedirs(cache_dir, exist_ok=True)
    p = os.path.join(cache_dir, f"{name}.wav")
    if os.path.isfile(p):
        return p
    cfg = {"title": (76, 8, 1), "hub": (88, 8, 2), "battle": (132, 8, 3),
           "mega": (120, 8, 4), "mini": (150, 8, 5),
           "victory_theme": (108, 4, 6), "defeat_theme": (66, 4, 7)}
    if name not in cfg:
        return None
    bpm, bars, seed = cfg[name]
    samples = build_track(name, bars=bars, bpm=bpm, seed=seed)
    with wave.open(p, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(samples.tobytes())
    return p

# ---- SFX ----
def sfx_path(kind, cache_dir=CACHE_DIR):
    os.makedirs(cache_dir, exist_ok=True)
    p = os.path.join(cache_dir, f"sfx_{kind}.wav")
    if os.path.isfile(p):
        return p
    if kind == "hit":
        out = _mix(_noise(0.09, 0.4), _tone(140, 0.09, 0.3, "saw"))
    elif kind == "crit":
        out = _mix(_noise(0.13, 0.45), _tone(240, 0.13, 0.4, "square"), _tone(360, 0.13, 0.3, "square"))
    elif kind == "skill":
        out = _mix(_tone(440, 0.22, 0.3, "sine"), _tone(660, 0.18, 0.25, "sine"))
    elif kind == "coin":
        out = _mix(_tone(880, 0.09, 0.3, "tri"), _tone(1320, 0.07, 0.25, "tri"))
    elif kind == "potion":
        out = _mix(_tone(520, 0.12, 0.3, "sine"), _tone(390, 0.16, 0.25, "sine"))
    elif kind == "boss_roar":
        out = _mix(_tone(70, 0.6, 0.5, "saw"), _tone(110, 0.6, 0.35, "saw"), _noise(0.5, 0.3))
    else:
        return None
    with wave.open(p, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(out.tobytes())
    return p
