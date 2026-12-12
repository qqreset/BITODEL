"""
Движок «Битодела»: синтез звуков, рендер паттерна, экспорт WAV / MIDI, формат файла бита (.json).
Все звуки синтезируются кодом — никаких сэмплов не нужно.
"""
import json
import struct

import numpy as np
import soundfile as sf
from scipy import signal

SR = 44100
FORMAT = "bitodel-1"
STEPS = 32                      # 2 такта по 16-м долям
DRUM_ROWS = ["kick", "snare", "clap", "hat", "ohat", "perc"]
DRUM_NAMES = {"kick": "Кик", "snare": "Снейр", "clap": "Клэп", "hat": "Хэт",
              "ohat": "Откр. хэт", "perc": "Перк"}
NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
SCALES = {
    "minor": [0, 2, 3, 5, 7, 8, 10],
    "major": [0, 2, 4, 5, 7, 9, 11],
    "phrygian": [0, 1, 3, 5, 7, 8, 10],
    "harmonic": [0, 2, 3, 5, 7, 8, 11],
}
SCALE_NAMES = {"minor": "минор", "major": "мажор", "phrygian": "фригийский", "harmonic": "гарм. минор"}
MELODY_SOUNDS = {"bell": "Колокол", "pluck": "Пронзит.", "supersaw": "Суперсо", "pad": "Пэд", "dark": "Тёмный"}

DEFAULT_BEAT = {
    "format": FORMAT,
    "name": "Новый бит",
    "bpm": 150,
    "swing": 0,
    "key": 0,
    "scale": "minor",
    "steps": STEPS,
    "drums": {r: [] for r in DRUM_ROWS},
    "bass808": [],
    "melody": [],
    "mix": {"kick": 90, "snare": 80, "clap": 70, "hat": 55, "perc": 50, "bass808": 90, "melody": 60, "master": 90},
    "sound": {"bass_decay": 700, "bass_drive": 30, "bass_glide": 60, "melody": "bell", "reverb": 25, "dirt": 0},
}


def midi_hz(n):
    return 440.0 * 2.0 ** ((n - 69) / 12.0)


def note_name(n):
    return f"{NOTE_NAMES[n % 12]}{n // 12 - 1}"


# ----------------------------------------------------------------------------
# Файл бита
# ----------------------------------------------------------------------------
def normalize_beat(b):
    """Приводит словарь к допустимому виду (на случай ручных правок json)."""
    out = json.loads(json.dumps(DEFAULT_BEAT))
    if not isinstance(b, dict):
        return out
    for k in ("name", "scale"):
        if k in b:
            out[k] = str(b[k])
    out["bpm"] = float(np.clip(b.get("bpm", out["bpm"]), 50, 240))
    out["swing"] = float(np.clip(b.get("swing", 0), 0, 100))
    out["key"] = int(b.get("key", 0)) % 12
    if out["scale"] not in SCALES:
        out["scale"] = "minor"
    for r in DRUM_ROWS:
        lst = []
        for e in (b.get("drums") or {}).get(r, []):
            try:
                s = int(e["s"])
                if 0 <= s < STEPS:
                    lst.append({"s": s, "v": float(np.clip(e.get("v", 1.0), 0.05, 1.0)),
                                "roll": int(np.clip(e.get("roll", 1), 1, 4))})
            except (KeyError, TypeError, ValueError):
                pass
        out["drums"][r] = lst
    for part in ("bass808", "melody"):
        lst = []
        for e in b.get(part, []):
            try:
                s, n = int(e["s"]), int(e["n"])
                if 0 <= s < STEPS and 12 <= n <= 108:
                    ln = int(np.clip(e.get("len", 1), 1, STEPS - s))
                    lst.append({"s": s, "n": n, "len": ln, "v": float(np.clip(e.get("v", 1.0), 0.05, 1.0))})
            except (KeyError, TypeError, ValueError):
                pass
        out[part] = lst
    for k, v in (b.get("mix") or {}).items():
        if k in out["mix"]:
            out["mix"][k] = float(np.clip(v, 0, 100))
    snd = b.get("sound") or {}
    for k in ("bass_decay", "bass_drive", "bass_glide", "reverb", "dirt"):
        if k in snd:
            out["sound"][k] = float(snd[k])
    if snd.get("melody") in MELODY_SOUNDS:
        out["sound"]["melody"] = snd["melody"]
    return out


def save_beat(path, beat):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(beat, f, ensure_ascii=False, indent=1)


def load_beat(path):
    with open(path, "r", encoding="utf-8") as f:
        return normalize_beat(json.load(f))


# ----------------------------------------------------------------------------
# Синтез звуков
# ----------------------------------------------------------------------------
_rng = np.random.default_rng(7)
_cache = {}


def _t(n):
    return np.arange(n) / SR


def _sos(kind, freq, order=4):
    return signal.butter(order, freq, btype=kind, fs=SR, output="sos")


def _noise(n, seed=0):
    return np.random.default_rng(seed).standard_normal(n)


def make_kick():
    n = int(0.55 * SR)
    t = _t(n)
    f = 46 + 130 * np.exp(-t / 0.028)
    phase = 2 * np.pi * np.cumsum(f) / SR
    body = np.sin(phase) * np.exp(-t / 0.20)
    click = signal.sosfilt(_sos("high", 1500), _noise(n, 1)) * np.exp(-t / 0.004) * 0.25
    out = np.tanh((body + click) * 1.9)
    out *= np.minimum(1.0, t / 0.001)
    out[-int(0.02 * SR):] *= np.linspace(1, 0, int(0.02 * SR))
    return out.astype(np.float32)


def make_snare():
    n = int(0.35 * SR)
    t = _t(n)
    noise = signal.sosfilt(_sos("band", [1800, 9000], 2), _noise(n, 2)) * np.exp(-t / 0.075)
    tone = np.sin(2 * np.pi * (185 + 60 * np.exp(-t / 0.02)) * t) * np.exp(-t / 0.05)
    out = np.tanh((noise * 1.4 + tone * 0.7) * 1.3)
    out[-int(0.02 * SR):] *= np.linspace(1, 0, int(0.02 * SR))
    return out.astype(np.float32)


def make_clap():
    n = int(0.45 * SR)
    t = _t(n)
    base = signal.sosfilt(_sos("band", [900, 3800], 2), _noise(n, 3))
    env = np.zeros(n)
    for k, off in enumerate([0.0, 0.011, 0.022]):
        i = int(off * SR)
        env[i:] += np.exp(-np.arange(n - i) / SR / 0.006) * (0.8 - 0.1 * k)
    env += np.exp(-np.maximum(t - 0.03, 0) / 0.09) * (t > 0.03) * 0.7
    out = np.tanh(base * env * 1.6)
    out[-int(0.03 * SR):] *= np.linspace(1, 0, int(0.03 * SR))
    return out.astype(np.float32)


def make_hat(open_=False):
    n = int((0.45 if open_ else 0.12) * SR)
    t = _t(n)
    freqs = np.array([205.3, 304.4, 369.6, 522.7, 540.0, 800.0]) * 2.6
    metal = sum(np.sign(np.sin(2 * np.pi * f * t)) for f in freqs)
    metal = signal.sosfilt(_sos("high", 7000), metal + _noise(n, 4) * 2.0)
    tau = 0.16 if open_ else 0.018
    out = metal * np.exp(-t / tau)
    out *= np.minimum(1.0, t / 0.0008)
    out = out / (np.max(np.abs(out)) + 1e-9) * 0.8
    out[-int(0.01 * SR):] *= np.linspace(1, 0, int(0.01 * SR))
    return out.astype(np.float32)


def make_perc():
    n = int(0.18 * SR)
    t = _t(n)
    f = 380 + 700 * np.exp(-t / 0.012)
    tone = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / 0.035)
    click = signal.sosfilt(_sos("band", [2000, 7000], 2), _noise(n, 5)) * np.exp(-t / 0.006)
    out = np.tanh(tone * 1.2 + click * 0.9)
    out[-int(0.01 * SR):] *= np.linspace(1, 0, int(0.01 * SR))
    return out.astype(np.float32)


def get_drum(name):
    if name not in _cache:
        _cache[name] = {"kick": make_kick, "snare": make_snare, "clap": make_clap,
                        "hat": lambda: make_hat(False), "ohat": lambda: make_hat(True),
                        "perc": make_perc}[name]()
    return _cache[name]


def synth_808(freq, freq_from, glide_s, n_hold, decay_s, drive):
    """Одна нота 808: n_hold — сколько сэмплов держится нота."""
    rel = int(0.03 * SR)
    n = n_hold + rel
    t = _t(n)
    f_end = np.full(n, freq)
    if freq_from and glide_s > 0:
        f_end = freq + (freq_from - freq) * np.exp(-t / max(glide_s, 1e-4))
    f = f_end * (1.0 + 0.45 * np.exp(-t / 0.010))      # "бух" в начале
    phase = 2 * np.pi * np.cumsum(f) / SR
    s = np.sin(phase)
    env = np.exp(-t / max(decay_s, 0.05)) * np.minimum(1.0, t / 0.003)
    env[n_hold:] *= np.linspace(1, 0, rel)
    g = 1.0 + drive * 5.0
    s = np.tanh(s * g) / np.tanh(g)
    s = s + 0.12 * drive * np.sin(2 * phase)           # лёгкие гармоники, чтобы слышно на колонках
    return (s * env).astype(np.float32)


def synth_melody_note(kind, freq, n_hold, seed=0):
    rel_s = {"bell": 0.5, "pluck": 0.15, "supersaw": 0.12, "pad": 0.5, "dark": 0.12}[kind]
    rel = int(rel_s * SR)
    n = n_hold + rel
    t = _t(n)
    if kind == "bell":
        idx = 3.0 * np.exp(-t / 0.35)
        s = np.sin(2 * np.pi * freq * t + idx * np.sin(2 * np.pi * freq * 3.5 * t))
        s += 0.3 * np.sin(2 * np.pi * freq * 2 * t) * np.exp(-t / 0.15)
        env = np.exp(-t / 0.7) * np.minimum(1.0, t / 0.002)
    elif kind == "pluck":
        s = sum(signal.sawtooth(2 * np.pi * freq * (1 + d) * t) for d in (-0.004, 0.0, 0.004))
        s = signal.sosfilt(_sos("low", min(freq * 4 + 1800, 9000), 2), s)
        env = np.exp(-t / 0.22) * np.minimum(1.0, t / 0.002)
    elif kind == "supersaw":
        s = sum(signal.sawtooth(2 * np.pi * freq * (1 + d) * t + 0.7 * i)
                for i, d in enumerate((-0.012, -0.006, 0.0, 0.006, 0.012)))
        s = signal.sosfilt(_sos("low", min(freq * 6 + 2500, 11000), 2), s)
        env = np.minimum(1.0, t / 0.006) * (0.55 + 0.45 * np.exp(-t / 0.25))
    elif kind == "pad":
        s = sum(np.sin(2 * np.pi * freq * (1 + d) * t) + 0.35 * signal.sawtooth(2 * np.pi * freq * (1 + d) * t)
                for d in (-0.003, 0.0, 0.003))
        s = signal.sosfilt(_sos("low", 2200, 2), s)
        env = np.minimum(1.0, t / 0.18)
    else:  # dark
        s = (signal.sawtooth(2 * np.pi * freq * t) + signal.square(2 * np.pi * freq * 1.005 * t)
             + signal.sawtooth(2 * np.pi * freq * 0.5 * t))
        s = signal.sosfilt(_sos("low", min(freq * 2.5 + 700, 3500), 2), s)
        s = np.tanh(s * 1.5)
        env = np.minimum(1.0, t / 0.004) * (0.5 + 0.5 * np.exp(-t / 0.2))
    env = env.copy()
    env[n_hold:] *= np.linspace(1, 0, rel) if kind != "bell" else np.exp(-np.arange(rel) / SR / 0.25)
    out = s * env
    out = out / (np.max(np.abs(out)) + 1e-9) * 0.7
    return out.astype(np.float32)


def _reverb_ir(seconds=1.6):
    n = int(seconds * SR)
    t = _t(n)
    ir = _noise(n, 11) * np.exp(-t / (seconds / 4.5))
    ir = signal.sosfilt(_sos("low", 6500, 2), ir)
    ir = signal.sosfilt(_sos("high", 250, 2), ir)
    ir[: int(0.012 * SR)] *= np.linspace(0, 1, int(0.012 * SR))
    return (ir / np.sqrt(np.sum(ir ** 2))).astype(np.float32)


_IR = None


def reverb(x, amount):
    global _IR
    if amount <= 0:
        return x
    if _IR is None:
        _IR = _reverb_ir()
    wet = signal.fftconvolve(x, _IR)[: len(x)]
    return x + wet * (amount / 100.0) * 0.9


# ----------------------------------------------------------------------------
# Рендер
# ----------------------------------------------------------------------------
def _place(buf, sample, pos, gain):
    if pos >= len(buf) or pos < 0:
        return
    end = min(len(buf), pos + len(sample))
    buf[pos:end] += sample[: end - pos] * gain


def render(beat, loops=1, fold=False, stems=False):
    """
    beat: словарь бита. loops: сколько раз повторить паттерн.
    fold=True: хвосты заворачиваются на начало (для бесшовной петли при прослушивании).
    stems=True: возвращает словарь дорожек, иначе — стерео массив [2, N].
    """
    beat = normalize_beat(beat)
    step = 60.0 / beat["bpm"] / 4.0
    step_n = int(round(step * SR))
    loop_n = step_n * STEPS
    tail_n = int(3.2 * SR)
    total = loop_n * loops + tail_n
    swing_off = int(beat["swing"] / 100.0 * step_n / 3.0)

    def pos(loop, s):
        return loop * loop_n + s * step_n + (swing_off if s % 2 == 1 else 0)

    tracks = {}
    mix = beat["mix"]
    # --- барабаны
    for r in DRUM_ROWS:
        buf = np.zeros(total, np.float32)
        smp = get_drum(r)
        vol = mix["hat" if r == "ohat" else r] / 100.0
        for lp in range(loops):
            for e in beat["drums"][r]:
                roll = e.get("roll", 1)
                for k in range(roll):
                    p = pos(lp, e["s"]) + int(k * step_n / roll)
                    g = e["v"] * vol * (1.0 - 0.12 * k)
                    _place(buf, smp, p, g)
        tracks[r] = buf
    # --- 808
    snd = beat["sound"]
    buf = np.zeros(total, np.float32)
    notes = sorted(beat["bass808"], key=lambda e: e["s"])
    vol = mix["bass808"] / 100.0
    for lp in range(loops):
        prev = None
        for e in notes:
            hold = e["len"] * step_n
            f = midi_hz(e["n"])
            f_from = None
            if prev is not None and snd["bass_glide"] > 0 and e["s"] * step_n - (prev["s"] + prev["len"]) * step_n <= step_n:
                f_from = midi_hz(prev["n"])
            smp = synth_808(f, f_from, snd["bass_glide"] / 1000.0, hold, snd["bass_decay"] / 1000.0,
                            snd["bass_drive"] / 100.0)
            _place(buf, smp, pos(lp, e["s"]), e["v"] * vol)
            prev = e
    tracks["bass808"] = buf
    # --- мелодия
    buf = np.zeros(total, np.float32)
    vol = mix["melody"] / 100.0
    kind = snd["melody"]
    cache = {}
    for lp in range(loops):
        for e in beat["melody"]:
            key = (e["n"], e["len"])
            if key not in cache:
                cache[key] = synth_melody_note(kind, midi_hz(e["n"]), e["len"] * step_n)
            _place(buf, cache[key], pos(lp, e["s"]), e["v"] * vol)
    tracks["melody"] = reverb(buf, snd["reverb"])

    # --- заворот хвостов для бесшовной петли
    if fold:
        for k, b in list(tracks.items()):
            body = b[:loop_n].copy()
            tail = b[loop_n:loop_n + tail_n]
            m = min(len(tail), len(body))
            body[:m] += tail[:m]
            tracks[k] = body
    master = mix["master"] / 100.0

    def finish(x):
        return x * master

    if stems:
        return {k: finish(v) for k, v in tracks.items()}, beat

    L = np.zeros(len(tracks["kick"]), np.float32)
    R = np.zeros_like(L)
    for k, v in tracks.items():
        if k == "melody":
            d = int(0.013 * SR)
            delayed = np.concatenate([np.zeros(d, np.float32), v[:-d]])
            L += v * 0.9
            R += v * 0.55 + delayed * 0.45
        else:
            L += v
            R += v
    out = np.stack([L, R])
    dirt = snd["dirt"] / 100.0
    if dirt > 0:
        hold = int(1 + dirt * 3)
        crushed = np.repeat(out[:, ::hold], hold, axis=1)[:, : out.shape[1]]
        out = out * (1 - 0.6 * dirt) + crushed * 0.6 * dirt
        out = np.tanh(out * (1 + 2.5 * dirt)) / np.tanh(1 + 2.5 * dirt)
    out = out * master
    # мягкий лимитер и приведение к -1 dBFS
    out = np.tanh(out * 1.1) / np.tanh(1.1)
    peak = float(np.max(np.abs(out))) + 1e-9
    out = out * (0.89 / peak)
    return out.astype(np.float32), beat


def render_loop(beat):
    out, _ = render(beat, loops=1, fold=True)
    return out


def trim_tail(out, thresh=1e-3):
    idx = np.where(np.max(np.abs(out), axis=0) > thresh)[0]
    return out if len(idx) == 0 else out[:, : min(out.shape[1], idx[-1] + int(0.05 * SR))]


def save_wav(path, audio, subtype="PCM_24"):
    sf.write(path, np.clip(audio.T, -1, 1), SR, subtype=subtype)


# ----------------------------------------------------------------------------
# MIDI (пишем файл вручную, без зависимостей)
# ----------------------------------------------------------------------------
GM_DRUMS = {"kick": 36, "snare": 38, "clap": 39, "hat": 42, "ohat": 46, "perc": 37}


def _vlq(n):
    out = [n & 0x7F]
    n >>= 7
    while n:
        out.append((n & 0x7F) | 0x80)
        n >>= 7
    return bytes(reversed(out))


def _track(events):
    """events: список (tick, order, bytes). Возвращает чанк MTrk."""
    events.sort(key=lambda e: (e[0], e[1]))
    data = b""
    last = 0
    for tick, _, msg in events:
        data += _vlq(tick - last) + msg
        last = tick
    data += _vlq(0) + b"\xff\x2f\x00"
    return b"MTrk" + struct.pack(">I", len(data)) + data


def export_midi(path, beat, loops=1):
    beat = normalize_beat(beat)
    ppq = 480
    tick = ppq // 4                       # длина 16-й
    loop_ticks = tick * STEPS
    swing = int(beat["swing"] / 100.0 * tick / 3.0)

    def t_of(lp, s):
        return lp * loop_ticks + s * tick + (swing if s % 2 else 0)

    def name_ev(text):
        b = text.encode("utf-8")
        return (0, -2, b"\xff\x03" + _vlq(len(b)) + b)

    tempo = int(60_000_000 / beat["bpm"])
    t0 = [(0, -3, b"\xff\x51\x03" + tempo.to_bytes(3, "big")), (0, -3, b"\xff\x58\x04\x04\x02\x18\x08"),
          name_ev(beat["name"])]
    drums = [name_ev("Drums")]
    for lp in range(loops):
        for r in DRUM_ROWS:
            for e in beat["drums"][r]:
                roll = e.get("roll", 1)
                for k in range(roll):
                    st = t_of(lp, e["s"]) + int(k * tick / roll)
                    vel = int(np.clip(e["v"] * 110 - 8 * k, 20, 127))
                    ln = max(10, int(tick / roll) - 2)
                    drums.append((st, 1, bytes([0x99, GM_DRUMS[r], vel])))
                    drums.append((st + ln, 0, bytes([0x89, GM_DRUMS[r], 0])))
    bass = [name_ev("808")]
    mel = [name_ev("Melody")]
    for lp in range(loops):
        for ev, part, ch in ((bass, "bass808", 0), (mel, "melody", 1)):
            for e in beat[part]:
                st = t_of(lp, e["s"])
                en = st + e["len"] * tick - 2
                vel = int(np.clip(e["v"] * 110, 20, 127))
                ev.append((st, 1, bytes([0x90 | ch, e["n"], vel])))
                ev.append((en, 0, bytes([0x80 | ch, e["n"], 0])))
    chunks = [_track(t0), _track(drums), _track(bass), _track(mel)]
    header = b"MThd" + struct.pack(">IHHH", 6, 1, len(chunks), ppq)
    with open(path, "wb") as f:
        f.write(header + b"".join(chunks))
