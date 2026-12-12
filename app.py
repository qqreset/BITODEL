"""
БИТОДЕЛ — простой конструктор битов. Запуск: python app.py
"""
import json
import math
import os
import subprocess
import sys
import tempfile
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog

import numpy as np

import engine as E
import generator as G

# ---------------------------------------------------------------- оформление
BG = "#070d16"
PANEL = "#0c1623"
BORDER = "#1c3a52"
ACCENT = "#3ed0e8"
ACCENT_DIM = "#1d6574"
TEXT = "#d6e6f2"
MUTED = "#6b8296"
FONT = ("Segoe UI", 9)
FONT_B = ("Segoe UI", 9, "bold")
FONT_T = ("Segoe UI", 10, "bold")
FONT_H = ("Segoe UI", 18, "bold")

LW = 74          # ширина колонки с подписями
CW = 24          # ширина клетки (1/16)
HDR = 16         # высота заголовка с номерами долей
RH = 22          # высота строки барабанов
PROWS = 24       # строк в пиано-ролле (2 октавы)
PRH = 11         # высота строки пиано-ролла


def blend(c1, c2, f):
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#%02x%02x%02x" % tuple(int(a[i] + (b[i] - a[i]) * f) for i in range(3))


# ---------------------------------------------------------------- виджеты
class Knob(tk.Canvas):
    """Ручка: тянуть мышью вверх/вниз, колёсико — тонко, двойной клик — сброс."""

    def __init__(self, master, label, var, lo, hi, default, fmt="{:.0f}", size=46):
        self.size = size
        super().__init__(master, width=size + 20, height=size + 36, bg=PANEL, highlightthickness=0)
        self.label, self.var, self.lo, self.hi, self.default, self.fmt = label, var, lo, hi, default, fmt
        self._y0 = 0
        self._v0 = 0.0
        self.bind("<ButtonPress-1>", self._press)
        self.bind("<B1-Motion>", self._drag)
        self.bind("<Double-Button-1>", lambda e: self.var.set(self.default))
        self.bind("<MouseWheel>", lambda e: self._nudge(1 if e.delta > 0 else -1))
        self.bind("<Button-4>", lambda e: self._nudge(+1))
        self.bind("<Button-5>", lambda e: self._nudge(-1))
        self.var.trace_add("write", lambda *a: self.redraw())
        self.redraw()

    def _frac(self):
        try:
            v = float(self.var.get())
        except (tk.TclError, ValueError):
            v = self.default
        return min(1.0, max(0.0, (v - self.lo) / (self.hi - self.lo)))

    def _press(self, e):
        self._y0 = e.y
        self._v0 = float(self.var.get())

    def _drag(self, e):
        v = self._v0 + (self._y0 - e.y) / 150.0 * (self.hi - self.lo)
        self.var.set(round(min(self.hi, max(self.lo, v)), 3))

    def _nudge(self, d):
        v = float(self.var.get()) + d * (self.hi - self.lo) / 100.0
        self.var.set(round(min(self.hi, max(self.lo, v)), 3))

    def redraw(self):
        self.delete("all")
        w = self.size + 20
        cx, cy, r = w / 2, 16 + self.size / 2, self.size / 2 - 3
        self.create_text(w / 2, 7, text=self.label, fill=MUTED, font=("Segoe UI", 8))
        box = (cx - r, cy - r, cx + r, cy + r)
        self.create_arc(*box, start=-45, extent=270, style="arc", outline="#17293a", width=4)
        f = self._frac()
        if f > 0.001:
            self.create_arc(*box, start=225 - f * 270, extent=f * 270, style="arc", outline=ACCENT, width=4)
        ang = math.radians(225 - f * 270)
        self.create_oval(cx - r + 6, cy - r + 6, cx + r - 6, cy + r - 6, fill="#0a1b29", outline=BORDER)
        self.create_line(cx + (r - 14) * math.cos(ang), cy - (r - 14) * math.sin(ang),
                         cx + (r - 6) * math.cos(ang), cy - (r - 6) * math.sin(ang),
                         fill=ACCENT, width=2, capstyle="round")
        try:
            txt = self.fmt.format(float(self.var.get()))
        except (tk.TclError, ValueError):
            txt = ""
        self.create_text(w / 2, self.size + 26, text=txt, fill=TEXT, font=FONT_B)


class Segmented(tk.Frame):
    def __init__(self, master, var, options, width=None):
        super().__init__(master, bg=PANEL)
        self.var = var
        self.btns = {}
        for val, text in options:
            b = tk.Label(self, text=text, font=FONT, padx=7, pady=3, bd=1, relief="solid",
                         cursor="hand2", width=width)
            b.pack(side="left", padx=1)
            b.bind("<Button-1>", lambda e, v=val: self.var.set(v))
            self.btns[val] = b
        var.trace_add("write", lambda *a: self.refresh())
        self.refresh()

    def refresh(self):
        cur = self.var.get()
        for v, b in self.btns.items():
            on = v == cur
            b.configure(bg=ACCENT_DIM if on else "#0a1b29", fg="#ffffff" if on else MUTED)


def section(master, title, **grid):
    outer = tk.Frame(master, bg=BORDER, padx=1, pady=1)
    outer.grid(sticky="nsew", padx=4, pady=4, **grid)
    inner = tk.Frame(outer, bg=PANEL)
    inner.pack(fill="both", expand=True)
    tk.Label(inner, text=title, bg=PANEL, fg=TEXT, font=FONT_T).pack(anchor="w", padx=8, pady=(6, 2))
    body = tk.Frame(inner, bg=PANEL)
    body.pack(fill="both", expand=True, padx=6, pady=(0, 6))
    return body


def button(master, text, cmd, accent=False, **pack):
    b = tk.Button(master, text=text, command=cmd, font=FONT_B, bd=0, padx=11, pady=6, cursor="hand2",
                  takefocus=0, bg=ACCENT if accent else "#12283a", fg="#04121c" if accent else TEXT,
                  activebackground="#6fe3f5" if accent else "#1c3a52",
                  activeforeground="#04121c" if accent else TEXT)
    b.pack(**pack)
    return b


class Player:
    """Зацикленное воспроизведение. На Windows — winsound, без доп. библиотек."""

    def __init__(self):
        self.proc = None
        self.alive = False

    def play_loop(self, path):
        self.stop()
        if sys.platform.startswith("win"):
            import winsound
            winsound.PlaySound(path, winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_LOOP)
            return
        cmds = [["afplay", path]] if sys.platform == "darwin" else \
            [["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet", path], ["aplay", "-q", path]]
        self.alive = True

        def run():
            while self.alive:
                for cmd in cmds:
                    try:
                        self.proc = subprocess.Popen(cmd)
                        self.proc.wait()
                        break
                    except FileNotFoundError:
                        continue
                else:
                    self.alive = False

        threading.Thread(target=run, daemon=True).start()

    def stop(self):
        self.alive = False
        if sys.platform.startswith("win"):
            import winsound
            winsound.PlaySound(None, winsound.SND_PURGE)
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
        self.proc = None


# ---------------------------------------------------------------- приложение
class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("БИТОДЕЛ — конструктор битов")
        self.configure(bg=BG)
        self.minsize(1240, 790)
        try:
            self.state("zoomed")
        except tk.TclError:
            pass
        self.player = Player()
        self.playing = False
        self.t0 = 0.0
        self._after = None
        self._loading = False
        self._flip = 0
        self.vars = {}
        self.drums = {r: [] for r in E.DRUM_ROWS}
        self.bass = []
        self.mel = []
        self.view = tk.StringVar(value="bass808")
        self.note_len = tk.IntVar(value=2)
        self.base = {"bass808": 24, "melody": 60}
        self._paint = None
        self._drag_note = None
        self._build()
        self.bind_all("<space>", lambda e: self.toggle_play())
        self.protocol("WM_DELETE_WINDOW", self._close)
        self.new_random("jerk")
        self.after(40, self._tick)

    # ---- переменные
    def V(self, name, default, kind=None):
        if isinstance(default, str):
            v = tk.StringVar(value=default)
        elif isinstance(default, int) and kind != "float":
            v = tk.IntVar(value=default)
        else:
            v = tk.DoubleVar(value=default)
        v.trace_add("write", lambda *a: self.changed())
        self.vars[name] = v
        return v

    def K(self, parent, name, label, lo, hi, default, fmt="{:.0f}", size=46):
        v = self.V(name, float(default), "float")
        return Knob(parent, label, v, lo, hi, default, fmt, size)

    # ---- интерфейс
    def _build(self):
        top = tk.Frame(self, bg=BG)
        top.pack(fill="x", padx=12, pady=(10, 2))
        tk.Label(top, text="БИТОДЕЛ", bg=BG, fg=ACCENT, font=FONT_H).pack(side="left")
        tk.Label(top, text="  v1.0 · личная версия", bg=BG, fg=MUTED, font=FONT).pack(side="left", pady=(8, 0))
        button(top, "Дорожки…", self.export_stems, side="right", padx=3)
        button(top, "MIDI…", self.export_midi, side="right", padx=3)
        button(top, "WAV…", self.export_wav, True, side="right", padx=3)
        tk.Frame(top, bg=BG, width=14).pack(side="right")
        button(top, "Вставить бит", self.paste_beat, side="right", padx=3)
        button(top, "Сохранить бит…", self.save_beat, side="right", padx=3)
        button(top, "Открыть бит…", self.open_beat, side="right", padx=3)
        tk.Frame(top, bg=BG, width=14).pack(side="right")
        self.play_btn = button(top, "▶ Играть", self.toggle_play, True, side="right", padx=3)

        info = tk.Frame(self, bg=BG)
        info.pack(fill="x", padx=14)
        self.name = tk.StringVar(value="Новый бит")
        tk.Label(info, textvariable=self.name, bg=BG, fg=TEXT, font=FONT_B, anchor="w").pack(side="left")
        self.status = tk.Label(info, text="Пробел — играть/стоп", bg=BG, fg=MUTED, font=FONT)
        self.status.pack(side="right")

        grid = tk.Frame(self, bg=BG)
        grid.pack(fill="both", expand=True, padx=8, pady=2)
        for c in range(5):
            grid.columnconfigure(c, weight=1)

        # ТЕМП
        b = section(grid, "ТЕМП", row=0, column=0)
        fr = tk.Frame(b, bg=PANEL)
        fr.pack()
        self.K(fr, "bpm", "BPM", 60, 220, 150, "{:.0f}").pack(side="left")
        self.K(fr, "swing", "СВИНГ", 0, 100, 0, "{:.0f}%").pack(side="left")

        # ТОНАЛЬНОСТЬ
        b = section(grid, "ТОНАЛЬНОСТЬ", row=0, column=1)
        key_var = self.V("key", 0)
        for rows in (range(0, 6), range(6, 12)):
            fr = tk.Frame(b, bg=PANEL)
            fr.pack(anchor="w", pady=1)
            Segmented(fr, key_var, [(i, E.NOTE_NAMES[i]) for i in rows], width=2).pack()
        scale_var = self.V("scale", "minor")
        sc = tk.Frame(b, bg=PANEL)
        sc.pack(anchor="w", pady=(6, 0))
        Segmented(sc, scale_var, [("minor", "минор"), ("major", "мажор")]).pack(anchor="w")
        Segmented(sc, scale_var, [("phrygian", "фригийский"), ("harmonic", "гарм. минор")]).pack(anchor="w", pady=(2, 0))

        # ГРОМКОСТЬ
        b = section(grid, "ГРОМКОСТЬ", row=0, column=2)
        names = [("kick", "КИК"), ("snare", "СНЕЙР"), ("clap", "КЛЭП"), ("hat", "ХЭТЫ"),
                 ("perc", "ПЕРК"), ("bass808", "808"), ("melody", "МЕЛОДИЯ"), ("master", "МАСТЕР")]
        for rowset in (names[:4], names[4:]):
            fr = tk.Frame(b, bg=PANEL)
            fr.pack(anchor="w")
            for k, lbl in rowset:
                self.K(fr, "mix_" + k, lbl, 0, 100, E.DEFAULT_BEAT["mix"][k], "{:.0f}%", 40).pack(side="left")

        # ЗВУК
        b = section(grid, "ЗВУК", row=0, column=3)
        tk.Label(b, text="808 бас", bg=PANEL, fg=MUTED, font=FONT).pack(anchor="w")
        fr = tk.Frame(b, bg=PANEL)
        fr.pack(anchor="w")
        d = E.DEFAULT_BEAT["sound"]
        self.K(fr, "snd_bass_decay", "ДЛИНА", 100, 2000, d["bass_decay"], "{:.0f}мс", 40).pack(side="left")
        self.K(fr, "snd_bass_drive", "ГРЯЗЬ", 0, 100, d["bass_drive"], "{:.0f}%", 40).pack(side="left")
        self.K(fr, "snd_bass_glide", "ГЛАЙД", 0, 300, d["bass_glide"], "{:.0f}мс", 40).pack(side="left")
        fr = tk.Frame(b, bg=PANEL)
        fr.pack(anchor="w")
        self.K(fr, "snd_reverb", "РЕВЕРБ", 0, 100, d["reverb"], "{:.0f}%", 40).pack(side="left")
        self.K(fr, "snd_dirt", "ЛО-ФАЙ", 0, 100, d["dirt"], "{:.0f}%", 40).pack(side="left")
        mv = self.V("snd_melody", "bell")
        sb = tk.Frame(fr, bg=PANEL)
        sb.pack(side="left", padx=8)
        tk.Label(sb, text="Звук мелодии", bg=PANEL, fg=MUTED, font=FONT).pack(anchor="w")
        opts = list(E.MELODY_SOUNDS.items())
        Segmented(sb, mv, opts[:3]).pack(anchor="w", pady=1)
        Segmented(sb, mv, opts[3:]).pack(anchor="w")

        # ГЕНЕРАТОР
        b = section(grid, "СОЗДАТЬ БИТ", row=0, column=4)
        self.style = tk.StringVar(value="jerk")
        for val, text in G.STYLES.items():
            r = tk.Label(b, text=text, font=FONT, padx=10, pady=4, cursor="hand2", width=18, bd=1, relief="solid")
            r.pack(pady=1)
            r.bind("<Button-1>", lambda e, v=val: self._pick_style(v))
            self.style.trace_add("write", lambda *a, r=r, val=val: r.configure(
                bg=ACCENT_DIM if self.style.get() == val else "#0a1b29",
                fg="#fff" if self.style.get() == val else MUTED))
            r.configure(bg=ACCENT_DIM if self.style.get() == val else "#0a1b29",
                        fg="#fff" if self.style.get() == val else MUTED)
        row = tk.Frame(b, bg=PANEL)
        row.pack(pady=(6, 0))
        button(row, "Новый вариант", lambda: self.new_random(self.style.get()), True, side="left", padx=2)
        button(row, "Очистить", self.clear_all, side="left", padx=2)

        # БАРАБАНЫ
        s1 = tk.Frame(self, bg=BG)
        s1.pack(fill="x", padx=8)
        b = section(s1, "БАРАБАНЫ", row=0, column=0)
        wrap = tk.Frame(b, bg=PANEL)
        wrap.pack(fill="x")
        self.cv_d = tk.Canvas(wrap, width=LW + 32 * CW + 2, height=HDR + len(E.DRUM_ROWS) * RH + 2,
                              bg=PANEL, highlightthickness=0)
        self.cv_d.pack(side="left")
        self.cv_d.bind("<ButtonPress-1>", self._drum_press)
        self.cv_d.bind("<B1-Motion>", self._drum_motion)
        self.cv_d.bind("<ButtonRelease-1>", lambda e: self._release())
        self.cv_d.bind("<Button-3>", self._drum_right)
        self.cv_d.bind("<Button-2>", self._drum_right)
        tk.Label(wrap, bg=PANEL, fg=MUTED, font=FONT, justify="left", anchor="nw",
                 text="Клик по клетке — поставить или убрать удар.\nМожно вести мышью, чтобы рисовать.\n\n"
                      "Правый клик по хэту — ролл:\nx2, x3 (триоли), x4 — быстрые\nповторы внутри одной клетки."
                 ).pack(side="left", padx=18, anchor="n", pady=6)
        s1.columnconfigure(0, weight=1)

        # НОТЫ
        s2 = tk.Frame(self, bg=BG)
        s2.pack(fill="x", padx=8)
        b = section(s2, "НОТЫ", row=0, column=0)
        wrap = tk.Frame(b, bg=PANEL)
        wrap.pack(fill="x")
        self.cv_p = tk.Canvas(wrap, width=LW + 32 * CW + 2, height=HDR + PROWS * PRH + 2,
                              bg=PANEL, highlightthickness=0)
        self.cv_p.pack(side="left")
        self.cv_p.bind("<ButtonPress-1>", self._piano_press)
        self.cv_p.bind("<B1-Motion>", self._piano_motion)
        self.cv_p.bind("<ButtonRelease-1>", lambda e: self._release())
        tools = tk.Frame(wrap, bg=PANEL)
        tools.pack(side="left", padx=18, anchor="n", pady=2)
        tk.Label(tools, text="Что рисуем", bg=PANEL, fg=MUTED, font=FONT).pack(anchor="w")
        Segmented(tools, self.view, [("bass808", "808 бас"), ("melody", "Мелодия")]).pack(anchor="w", pady=(2, 8))
        self.view.trace_add("write", lambda *a: self.draw_piano())
        tk.Label(tools, text="Длина новой ноты (в долях 1/16)", bg=PANEL, fg=MUTED, font=FONT).pack(anchor="w")
        Segmented(tools, self.note_len, [(1, "1"), (2, "2"), (4, "4"), (8, "8"), (16, "16")], width=2).pack(anchor="w", pady=(2, 8))
        tk.Label(tools, text="Октава (видно 2 октавы)", bg=PANEL, fg=MUTED, font=FONT).pack(anchor="w")
        ob = tk.Frame(tools, bg=PANEL)
        ob.pack(anchor="w", pady=2)
        button(ob, "▲ выше", lambda: self._shift_octave(+12), side="left", padx=2)
        button(ob, "▼ ниже", lambda: self._shift_octave(-12), side="left", padx=2)
        tk.Label(tools, bg=PANEL, fg=MUTED, font=FONT, justify="left", anchor="w",
                 text="Клик — поставить ноту, клик по ноте —\nубрать. Тяните вправо, чтобы удлинить.\n"
                      "808 играет по одной ноте (монo)."
                 ).pack(anchor="w", pady=(8, 0))
        s2.columnconfigure(0, weight=1)

    def _pick_style(self, v):
        self.style.set(v)

    # ---- модель
    def get_beat(self):
        v = {k: x.get() for k, x in self.vars.items()}
        beat = {
            "format": E.FORMAT, "name": self.name.get(), "bpm": v["bpm"], "swing": v["swing"],
            "key": int(v["key"]), "scale": v["scale"], "steps": E.STEPS,
            "drums": self.drums, "bass808": self.bass, "melody": self.mel,
            "mix": {k: v["mix_" + k] for k in E.DEFAULT_BEAT["mix"]},
            "sound": {"bass_decay": v["snd_bass_decay"], "bass_drive": v["snd_bass_drive"],
                      "bass_glide": v["snd_bass_glide"], "melody": v["snd_melody"],
                      "reverb": v["snd_reverb"], "dirt": v["snd_dirt"]},
        }
        return E.normalize_beat(beat)

    def set_beat(self, beat):
        beat = E.normalize_beat(beat)
        self._loading = True
        try:
            self.name.set(beat["name"])
            self.vars["bpm"].set(beat["bpm"])
            self.vars["swing"].set(beat["swing"])
            self.vars["key"].set(beat["key"])
            self.vars["scale"].set(beat["scale"])
            for k, val in beat["mix"].items():
                self.vars["mix_" + k].set(val)
            for k in ("bass_decay", "bass_drive", "bass_glide", "reverb", "dirt"):
                self.vars["snd_" + k].set(beat["sound"][k])
            self.vars["snd_melody"].set(beat["sound"]["melody"])
            self.drums = beat["drums"]
            self.bass = beat["bass808"]
            self.mel = beat["melody"]
        finally:
            self._loading = False
        for part, lst in (("bass808", self.bass), ("melody", self.mel)):
            if lst:
                lo = min(e["n"] for e in lst)
                self.base[part] = max(12, lo // 12 * 12)
        self.draw_drums()
        self.draw_piano()
        self.changed()

    def changed(self):
        if self._loading:
            return
        if self.playing:
            if self._after:
                self.after_cancel(self._after)
            self._after = self.after(200, self._restart)

    def new_random(self, style):
        self.set_beat(G.generate(style))
        self.status.configure(text="Новый вариант · пробел — играть")

    def clear_all(self):
        self.drums = {r: [] for r in E.DRUM_ROWS}
        self.bass, self.mel = [], []
        self.name.set("Новый бит")
        self.draw_drums()
        self.draw_piano()
        self.changed()

    # ---- рисование: барабаны
    def _find(self, lst, s):
        for e in lst:
            if e["s"] == s:
                return e
        return None

    def draw_drums(self):
        c = self.cv_d
        c.delete("all")
        for s in range(E.STEPS):
            x = LW + s * CW
            if s % 4 == 0:
                c.create_text(x + 3, HDR / 2, text=str(s // 4 % 4 + 1), anchor="w", fill=MUTED if s % 16 else ACCENT,
                              font=("Segoe UI", 8, "bold" if s % 16 == 0 else "normal"))
        for ri, row in enumerate(E.DRUM_ROWS):
            y = HDR + ri * RH
            c.create_text(LW - 8, y + RH / 2, text=E.DRUM_NAMES[row], anchor="e", fill=TEXT, font=FONT)
            for s in range(E.STEPS):
                x = LW + s * CW
                e = self._find(self.drums[row], s)
                base = "#0e1f2f" if (s // 4) % 2 == 0 else "#0a1826"
                col = blend(ACCENT_DIM, ACCENT, e["v"]) if e else base
                c.create_rectangle(x + 1, y + 1, x + CW - 1, y + RH - 1, fill=col, outline="")
                if e and e.get("roll", 1) > 1:
                    c.create_text(x + CW / 2, y + RH / 2, text=f"x{e['roll']}", fill="#04121c", font=("Segoe UI", 8, "bold"))
        xb = LW + 16 * CW
        c.create_line(xb, HDR, xb, HDR + len(E.DRUM_ROWS) * RH, fill=BORDER, width=2)

    def _drum_cell(self, e):
        s = (e.x - LW) // CW
        r = (e.y - HDR) // RH
        if 0 <= s < E.STEPS and 0 <= r < len(E.DRUM_ROWS):
            return E.DRUM_ROWS[int(r)], int(s)
        return None

    def _drum_set(self, row, s, on):
        e = self._find(self.drums[row], s)
        if on and not e:
            self.drums[row].append({"s": s, "v": 1.0, "roll": 1})
        elif not on and e:
            self.drums[row].remove(e)

    def _drum_press(self, ev):
        cell = self._drum_cell(ev)
        if not cell:
            return
        row, s = cell
        self._paint = (self._find(self.drums[row], s) is None, cell)
        self._drum_set(row, s, self._paint[0])
        self.draw_drums()

    def _drum_motion(self, ev):
        cell = self._drum_cell(ev)
        if not cell or not self._paint or cell == self._paint[1]:
            return
        self._paint = (self._paint[0], cell)
        self._drum_set(cell[0], cell[1], self._paint[0])
        self.draw_drums()

    def _drum_right(self, ev):
        cell = self._drum_cell(ev)
        if not cell:
            return
        row, s = cell
        e = self._find(self.drums[row], s)
        if not e:
            self.drums[row].append({"s": s, "v": 1.0, "roll": 2})
        else:
            e["roll"] = e.get("roll", 1) % 4 + 1
        self.draw_drums()
        self.changed()

    def _release(self):
        if self._drag_note is not None and self.view.get() == "bass808":
            n = self._drag_note
            self.bass[:] = [e for e in self.bass
                            if e is n or e["s"] + e["len"] <= n["s"] or e["s"] >= n["s"] + n["len"]]
            self.draw_piano()
        self._paint = None
        self._drag_note = None
        self.changed()

    # ---- рисование: пиано-ролл
    def _notes(self):
        return self.bass if self.view.get() == "bass808" else self.mel

    def _shift_octave(self, d):
        part = self.view.get()
        self.base[part] = max(12, min(96, self.base[part] + d))
        self.draw_piano()

    def draw_piano(self):
        c = self.cv_p
        c.delete("all")
        part = self.view.get()
        base = self.base[part]
        key = self.vars["key"].get() if "key" in self.vars else 0
        sc = self.vars["scale"].get() if "scale" in self.vars else "minor"
        iv = set(E.SCALES.get(sc, E.SCALES["minor"]))
        for s in range(E.STEPS):
            if s % 4 == 0:
                c.create_text(LW + s * CW + 3, HDR / 2, text=str(s // 4 % 4 + 1), anchor="w",
                              fill=MUTED if s % 16 else ACCENT, font=("Segoe UI", 8, "bold" if s % 16 == 0 else "normal"))
        for r in range(PROWS):
            n = base + PROWS - 1 - r
            y = HDR + r * PRH
            rel = (n - key) % 12
            if rel == 0:
                col = "#12404f"
            elif rel in iv:
                col = "#0f2236"
            else:
                col = "#08111b"
            c.create_rectangle(LW, y, LW + 32 * CW, y + PRH, fill=col, outline="#0a1623")
            c.create_text(LW - 8, y + PRH / 2, text=E.note_name(n), anchor="e", font=("Segoe UI", 7),
                          fill=ACCENT if rel == 0 else (TEXT if rel in iv else "#3c5062"))
        for s in range(0, E.STEPS + 1, 4):
            x = LW + s * CW
            c.create_line(x, HDR, x, HDR + PROWS * PRH, fill="#1c3a52" if s % 16 == 0 else "#122739",
                          width=2 if s % 16 == 0 else 1)
        for e in self._notes():
            r = base + PROWS - 1 - e["n"]
            if 0 <= r < PROWS:
                x = LW + e["s"] * CW
                y = HDR + r * PRH
                c.create_rectangle(x + 1, y + 1, x + e["len"] * CW - 1, y + PRH - 1, fill=ACCENT, outline="#9bf0ff")
        hidden = sum(1 for e in self._notes() if not (base <= e["n"] < base + PROWS))
        if hidden:
            c.create_text(LW + 32 * CW - 4, HDR + 2, anchor="ne", text=f"нот вне экрана: {hidden}",
                          fill=MUTED, font=("Segoe UI", 8))

    def _piano_cell(self, ev):
        s = (ev.x - LW) // CW
        r = (ev.y - HDR) // PRH
        if 0 <= s < E.STEPS and 0 <= r < PROWS:
            return int(s), self.base[self.view.get()] + PROWS - 1 - int(r)
        return None

    def _piano_press(self, ev):
        cell = self._piano_cell(ev)
        if not cell:
            return
        s, n = cell
        notes = self._notes()
        for e in notes:
            if e["n"] == n and e["s"] <= s < e["s"] + e["len"]:
                notes.remove(e)
                self.draw_piano()
                self.changed()
                return
        ln = max(1, min(self.note_len.get(), E.STEPS - s))
        e = {"s": s, "n": n, "len": ln, "v": 1.0}
        notes.append(e)
        self._drag_note = e
        self.draw_piano()

    def _piano_motion(self, ev):
        e = self._drag_note
        if e is None:
            return
        s = int((ev.x - LW) // CW)
        ln = max(1, min(s - e["s"] + 1, E.STEPS - e["s"]))
        if ln != e["len"]:
            e["len"] = ln
            self.draw_piano()

    # ---- воспроизведение
    def _loop_seconds(self):
        return 480.0 / max(1.0, float(self.vars["bpm"].get()))

    def _render_and_play(self):
        out = E.render_loop(self.get_beat())
        self._flip ^= 1
        path = os.path.join(tempfile.gettempdir(), f"bitodel_loop_{self._flip}.wav")
        E.save_wav(path, out, "PCM_16")
        self.player.play_loop(path)
        self.t0 = time.time()

    def toggle_play(self):
        if self.playing:
            self.playing = False
            self.player.stop()
            self.play_btn.configure(text="▶ Играть")
            self.cv_d.delete("head")
            self.cv_p.delete("head")
            self.status.configure(text="Остановлено")
        else:
            try:
                self._render_and_play()
            except Exception as ex:
                messagebox.showerror("Ошибка", repr(ex))
                return
            self.playing = True
            self.play_btn.configure(text="■ Стоп")
            self.status.configure(text="Играет (изменения слышно сразу)")

    def _restart(self):
        self._after = None
        if self.playing:
            try:
                self._render_and_play()
            except Exception as ex:
                self.status.configure(text="Ошибка: " + repr(ex))

    def _tick(self):
        if self.playing:
            frac = ((time.time() - self.t0) % self._loop_seconds()) / self._loop_seconds()
            x = LW + frac * 32 * CW
            for c, h in ((self.cv_d, len(E.DRUM_ROWS) * RH), (self.cv_p, PROWS * PRH)):
                c.delete("head")
                c.create_line(x, HDR, x, HDR + h, fill="#ffd54a", width=2, tags="head")
        self.after(30, self._tick)

    # ---- файлы
    def _fname(self):
        return "".join(ch for ch in self.name.get() if ch.isalnum() or ch in " _-·").strip().replace(" ", "_")[:50] or "beat"

    def open_beat(self):
        path = filedialog.askopenfilename(title="Открыть бит", filetypes=[("Бит (.json)", "*.json"), ("Все файлы", "*.*")])
        if not path:
            return
        try:
            self.set_beat(E.load_beat(path))
            self.status.configure(text="Бит загружен")
        except Exception as ex:
            messagebox.showerror("Ошибка", f"Не удалось открыть бит:\n{ex}")

    def paste_beat(self):
        try:
            text = self.clipboard_get().strip()
            if text.startswith("```"):
                text = text.strip("`")
                text = text[text.find("{"):]
            self.set_beat(E.normalize_beat(json.loads(text)))
            self.status.configure(text="Бит вставлен из буфера")
        except Exception:
            messagebox.showinfo("Вставить бит", "В буфере обмена нет бита.\nСкопируйте текст бита (он начинается с { и заканчивается }) и нажмите снова.")

    def save_beat(self):
        path = filedialog.asksaveasfilename(title="Сохранить бит", defaultextension=".json",
                                            initialfile=self._fname() + ".json", filetypes=[("Бит (.json)", "*.json")])
        if path:
            E.save_beat(path, self.get_beat())
            self.status.configure(text="Бит сохранён")

    def _ask_loops(self):
        return simpledialog.askinteger("Повторы", "Сколько раз повторить бит?\n(1 повтор = 2 такта)",
                                       initialvalue=8, minvalue=1, maxvalue=64, parent=self)

    def export_wav(self):
        n = self._ask_loops()
        if not n:
            return
        path = filedialog.asksaveasfilename(title="Сохранить WAV", defaultextension=".wav",
                                            initialfile=self._fname() + ".wav", filetypes=[("WAV", "*.wav")])
        if not path:
            return
        out, _ = E.render(self.get_beat(), loops=n)
        E.save_wav(path, E.trim_tail(out))
        messagebox.showinfo("Битодел", f"Сохранено:\n{path}")

    def export_midi(self):
        n = self._ask_loops()
        if not n:
            return
        path = filedialog.asksaveasfilename(title="Сохранить MIDI", defaultextension=".mid",
                                            initialfile=self._fname() + ".mid", filetypes=[("MIDI", "*.mid")])
        if not path:
            return
        E.export_midi(path, self.get_beat(), loops=n)
        messagebox.showinfo("Битодел", f"Сохранено:\n{path}\n\nПеретащите файл в FL Studio — появятся дорожки: барабаны, 808, мелодия.")

    def export_stems(self):
        n = self._ask_loops()
        if not n:
            return
        folder = filedialog.askdirectory(title="Куда сохранить дорожки")
        if not folder:
            return
        stems, _ = E.render(self.get_beat(), loops=n, stems=True)
        base = self._fname()
        for k, v in stems.items():
            E.save_wav(os.path.join(folder, f"{base}_{k}.wav"), np.stack([v, v]))
        messagebox.showinfo("Битодел", f"Сохранено {len(stems)} дорожек в папку:\n{folder}")

    def _close(self):
        self.player.stop()
        self.destroy()


if __name__ == "__main__":
    App().mainloop()
