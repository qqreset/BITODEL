"""
Генератор битов по стилям. Каждый вызов даёт новый вариант (seed можно повторить).
Стили «мэдкид» собраны по описанию жанров jerk и pixie, это не копия конкретных треков.
"""
import copy
import random

import engine as E

STYLES = {
    "jerk": "Мэдкид · jerk",
    "pixie": "Мэдкид · pixie",
    "rage": "Грязный рейдж",
    "trap": "Трэп",
}


def deg_note(scale, key, deg, base):
    iv = E.SCALES[scale]
    o, d = divmod(deg, 7)
    return base + key + iv[d] + 12 * o


def bass_root(key):
    return 24 + key + (12 if key < 5 else 0)       # 29..40, нормально слышно


def _add(beat, row, steps, v=1.0, roll=1, jitter=0.08, rng=None):
    for s in steps:
        vv = v + (rng.uniform(-jitter, jitter) if rng else 0)
        beat["drums"][row].append({"s": s, "v": round(max(0.15, min(1.0, vv)), 2), "roll": roll})


def _motif(rng, scale, key, base, length, density, lens, span=9, start_deg=0):
    """Короткая мелодия-петля: движение по ступеням лада."""
    k = max(2, int(length * density))
    pos = sorted(rng.sample(range(length), k))
    deg = start_deg
    notes = []
    for i, p in enumerate(pos):
        deg += rng.choice([-2, -1, -1, 0, 1, 1, 2, 3, -3])
        deg = max(-2, min(span, deg))
        nxt = pos[i + 1] if i + 1 < len(pos) else length
        ln = max(1, min(rng.choice(lens), nxt - p))
        notes.append({"s": p, "n": deg_note(scale, key, deg, base), "len": ln, "v": round(rng.uniform(0.75, 1.0), 2)})
    return notes


def _repeat_motif(motif, length, vary_rng):
    out = []
    for rep in range(E.STEPS // length):
        for e in motif:
            n = dict(e)
            n["s"] = e["s"] + rep * length
            out.append(n)
    if vary_rng and len(out) > 4:                     # небольшая вариация в конце петли
        last = out[-1]
        last["n"] += vary_rng.choice([-2, -1, 2, 3, 5])
    return out


def generate(style="jerk", seed=None, key=None, scale=None):
    rng = random.Random(seed)
    beat = copy.deepcopy(E.DEFAULT_BEAT)
    beat["key"] = rng.randrange(12) if key is None else key
    k = beat["key"]
    d = beat["drums"]
    brt = bass_root(k)

    if style == "jerk":
        beat["bpm"] = rng.choice([142, 146, 148, 150, 152, 156])
        beat["swing"] = rng.choice([0, 0, 8, 14])
        beat["scale"] = scale or rng.choice(["minor", "minor", "phrygian", "major"])
        kicks = [0] + rng.sample([6, 10, 14, 22, 26, 30], rng.choice([2, 3]))
        _add(beat, "kick", kicks, 0.75, rng=rng)
        _add(beat, "snare", [4, 12, 20, 28], 1.0, rng=rng)
        _add(beat, "snare", rng.sample([7, 11, 15, 23, 27, 31], 2), 0.45, rng=rng)
        _add(beat, "clap", [4, 12, 20, 28], 0.65, rng=rng)
        hats = [s for s in range(0, 32, 2) if rng.random() > 0.12]
        _add(beat, "hat", hats, 0.55, rng=rng)
        for s in rng.sample([6, 14, 22, 30], 2):
            d["hat"] = [e for e in d["hat"] if e["s"] != s]
            _add(beat, "hat", [s], 0.7, roll=rng.choice([2, 3]), rng=rng)
        _add(beat, "ohat", rng.sample([10, 14, 26, 30], 1), 0.6, rng=rng)
        _add(beat, "perc", sorted(rng.sample([1, 3, 5, 9, 13, 17, 19, 21, 25, 29], 5)), 0.6, rng=rng)
        beat["bass808"] = [{"s": s, "n": brt, "len": 2, "v": 0.8} for s in kicks[:3]]
        base = 72 + k
        m = _motif(rng, beat["scale"], k, base, 16, 0.4, (1, 2), span=7)
        beat["melody"] = _repeat_motif(m, 16, rng)
        beat["mix"].update(kick=55, snare=95, clap=70, hat=45, perc=62, bass808=55, melody=72, master=90)
        beat["sound"].update(bass_decay=380, bass_drive=15, bass_glide=30, melody="bell", reverb=38, dirt=8)

    elif style == "pixie":
        beat["bpm"] = rng.choice([150, 154, 158, 160, 164, 168])
        beat["swing"] = rng.choice([0, 0, 6])
        beat["scale"] = scale or rng.choice(["minor", "major", "minor"])
        kicks = rng.choice([[0, 6, 10, 16, 22, 26], [0, 10, 16, 20, 26], [0, 3, 10, 16, 19, 26]])
        _add(beat, "kick", kicks, 0.9, rng=rng)
        _add(beat, "snare", [4, 12, 20, 28], 0.95, rng=rng)
        _add(beat, "clap", [4, 12, 20, 28], 0.6, rng=rng)
        _add(beat, "hat", [s for s in range(0, 32, 2)], 0.5, rng=rng)
        for s in rng.sample([6, 14, 22, 30], 3):
            d["hat"] = [e for e in d["hat"] if e["s"] != s]
            _add(beat, "hat", [s], 0.7, roll=rng.choice([2, 3, 4]), rng=rng)
        _add(beat, "ohat", [14, 30], 0.55, rng=rng)
        _add(beat, "perc", sorted(rng.sample(range(1, 32, 2), 4)), 0.5, rng=rng)
        prog = [0, 5, 2, 6] if beat["scale"] != "major" else [0, 4, 5, 3]
        bass, mel = [], []
        arp = rng.choice([[0, 1, 2, 1], [0, 2, 1, 2], [2, 1, 0, 1], [0, 1, 2, 3]])
        step_len = rng.choice([1, 2])
        for ci, deg in enumerate(prog):
            n_root = brt + E.SCALES[beat["scale"]][deg % 7]
            if n_root > brt + 11:
                n_root -= 12
            bass.append({"s": ci * 8, "n": n_root, "len": 7, "v": 0.9})
            tones = [deg, deg + 2, deg + 4, deg + 7]
            for j in range(0, 8, step_len):
                t = tones[arp[(j // step_len) % len(arp)]]
                mel.append({"s": ci * 8 + j, "n": deg_note(beat["scale"], k, t, 72 + k), "len": step_len, "v": 0.85})
        beat["bass808"], beat["melody"] = bass, mel
        beat["mix"].update(kick=85, snare=85, clap=60, hat=50, perc=45, bass808=82, melody=55, master=90)
        beat["sound"].update(bass_decay=800, bass_drive=30, bass_glide=70,
                             melody=rng.choice(["supersaw", "pluck", "bell"]), reverb=40, dirt=0)

    elif style == "rage":
        beat["bpm"] = rng.choice([140, 144, 146, 150])
        beat["scale"] = scale or rng.choice(["minor", "phrygian", "harmonic"])
        kicks = rng.choice([[0, 10, 16, 26], [0, 3, 10, 16, 19, 26], [0, 6, 10, 16, 22, 26], [0, 7, 10, 16, 23, 26]])
        _add(beat, "kick", kicks, 1.0, rng=rng)
        _add(beat, "snare", [8, 24], 1.0, rng=rng)
        _add(beat, "clap", [8, 24], 0.9, rng=rng)
        _add(beat, "snare", [30, 31], 0.6, rng=rng)
        _add(beat, "hat", [s for s in range(0, 32) if rng.random() > 0.25], 0.5, rng=rng)
        for s in [6, 14, 22, 29]:
            d["hat"] = [e for e in d["hat"] if e["s"] != s]
            _add(beat, "hat", [s], 0.75, roll=rng.choice([2, 3, 4]), rng=rng)
        _add(beat, "ohat", [12, 28], 0.55, rng=rng)
        _add(beat, "perc", sorted(rng.sample(range(32), 3)), 0.5, rng=rng)
        bass = []
        for i, s in enumerate(kicks):
            nxt = kicks[i + 1] if i + 1 < len(kicks) else 32
            semis = rng.choice([0, 0, 0, 3, 5, 7, -2]) if i else 0
            bass.append({"s": s, "n": brt + semis, "len": max(1, min(nxt - s, 8)), "v": 1.0})
        beat["bass808"] = bass
        m = _motif(rng, beat["scale"], k, 60 + k, 16, 0.45, (1, 2, 3), span=8)
        beat["melody"] = _repeat_motif(m, 16, rng)
        beat["mix"].update(kick=95, snare=85, clap=80, hat=50, perc=45, bass808=95, melody=55, master=90)
        beat["sound"].update(bass_decay=1000, bass_drive=70, bass_glide=90,
                             melody=rng.choice(["dark", "supersaw"]), reverb=20, dirt=40)

    else:  # trap
        beat["bpm"] = rng.choice([130, 136, 140, 142, 145])
        beat["scale"] = scale or rng.choice(["minor", "minor", "harmonic"])
        kicks = rng.choice([[0, 10, 16, 22], [0, 7, 10, 16, 26], [0, 3, 10, 16, 20, 26]])
        _add(beat, "kick", kicks, 1.0, rng=rng)
        _add(beat, "snare", [8, 24], 0.95, rng=rng)
        _add(beat, "clap", [8, 24], 0.8, rng=rng)
        _add(beat, "hat", [s for s in range(0, 32) if rng.random() > 0.2], 0.5, rng=rng)
        for s in [7, 15, 23, 31]:
            d["hat"] = [e for e in d["hat"] if e["s"] != s]
            _add(beat, "hat", [s], 0.7, roll=rng.choice([2, 3]), rng=rng)
        _add(beat, "ohat", [14, 30], 0.5, rng=rng)
        _add(beat, "perc", sorted(rng.sample(range(32), 3)), 0.45, rng=rng)
        bass = []
        for i, s in enumerate(kicks):
            nxt = kicks[i + 1] if i + 1 < len(kicks) else 32
            semis = rng.choice([0, 0, 0, 3, 5, 7]) if i else 0
            bass.append({"s": s, "n": brt + semis, "len": max(1, min(nxt - s, 8)), "v": 1.0})
        beat["bass808"] = bass
        m = _motif(rng, beat["scale"], k, 60 + k, 16, 0.4, (2, 3, 4), span=7)
        beat["melody"] = _repeat_motif(m, 16, rng)
        beat["mix"].update(kick=90, snare=80, clap=65, hat=55, perc=45, bass808=90, melody=55, master=90)
        beat["sound"].update(bass_decay=800, bass_drive=25, bass_glide=60,
                             melody=rng.choice(["pluck", "bell", "pad"]), reverb=25, dirt=0)

    beat["name"] = f"{STYLES[style]} · {E.NOTE_NAMES[k]} {E.SCALE_NAMES[beat['scale']]} · {int(beat['bpm'])} BPM"
    return E.normalize_beat(beat)
