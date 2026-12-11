#!/usr/bin/env python3
"""make_skin.py - draws Foursome's touch UI for the MPC and writes it to skins/.

    python3 tools/make_skin.py            (after a native build: it reads build/params.json)

Writes skins/TUI.json, skins/Q-Links.json and every image they use, plus preview/*.png (each tab at the
default values, to check the layout without an MPC).

Three tabs:

  PANEL    all four synth channels at once, laid out like the hardware they are modelled on: one row per
           channel (TRIG, VCO, VCF, VCA, LFO, EG sections left to right) and a programming section underneath
           (master volume / tune, PLAYMODE, SELECT/SEQ, filter character, clock).
  CHANNEL  one channel at a time, large controls; the channel is chosen with a selector (a real parameter,
           so the controls shown follow it through IndexedEnabling).
  SETUP    the per-channel edit parameters and MIDI channels as a matrix of buttons.

Q-Links: the four knob rows are Cutoff / Resonance / VCF EG Int / Volume of channels 1-4 (a column per channel).

No maker's name or artwork: dark panel, white legends, red LEDs. Needs Pillow.
Format reference: docs/ui-reference.md of the MPC Plugin SDK.
"""

import json
import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from skin_common import *   # noqa: F401,F403

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "skins")
PREVIEW = os.path.join(ROOT, "preview")
FRAMES = 101
CHEEK = 12
MOD_Y = 560                                # page buttons under the screen
BTN_W, BTN_H = 40, 30                      # push button image
BTN_L = (54, 40)                           # the larger one (SETUP)
BPFX = "bt"
_panel_bg = None

# knob cells: (cell w, cell h, knob px, knob y, value y, value font, caption font)
KCELL = {
    "k": (46, 64, 34, 14, 50, 12, 9.0),
    "m": (64, 84, 46, 14, 66, 14, 10.5),
    "L": (74, 100, 58, 16, 78, 16, 11.5),
    "X": (88, 118, 70, 18, 94, 18, 12.5),
}
BIPOLAR = {"VCO EG Int", "VCO LFO Int", "FM", "VCF EG Int", "Pan", "Tune"}
MOMENTARY = {"Trig"}
SCALES = {
    "small": {"k": "k", "rot": 28, "rh": 19, "cap": 9.0, "leg": 8.0},
    "large": {"k": "X", "rot": 74, "rh": 30, "cap": 12.5, "leg": 12.0},
}
BUTTONS = ["PANEL", "CHANNEL", "SETUP"]


def panel_texture():
    """Matte black with a fine grain, drawn once."""
    global _panel_bg
    if _panel_bg is not None:
        return _panel_bg.copy()
    rnd = random.Random(7)
    img = Image.new("RGBA", (W, H), PANEL + (255,))
    grain = Image.new("L", (W, H))
    px = grain.load()
    for y in range(H):
        row = rnd.random() * 5
        for x in range(W):
            px[x, y] = int(row + rnd.random() * 7)
    light = Image.new("RGBA", (W, H), (255, 255, 255, 0))
    light.putalpha(grain)
    img.alpha_composite(light)
    _panel_bg = img
    return img.copy()


def section(img, x0, y0, x1, y1, title, accent=False):
    d = ImageDraw.Draw(img)
    col = RED if accent else (196, 196, 198)
    rr(d, (x0, y0, x1, y1), 7, fill=PANEL_HI + (255,), outline=col + (230,), width=1.3)
    tw = text_width(d, title, 12.5, spacing=2.0)
    rr(d, (x0 + 10, y0 - 3, x0 + 10 + tw + 14, y0 + 6), 0, fill=PANEL + (255,))
    # the gap behind the title shows the plain panel
    text(d, (x0 + 17, y0 + 1), title, 12.5, RED if accent else SILK, anchor="lm", spacing=2.0)


def silk(img, x, y, s, size=10.5, colour=SILK, anchor="mm", kind="bold", spacing=0.6):
    d = ImageDraw.Draw(img)
    text(d, (x, y), s, size, colour, kind=kind, anchor=anchor, spacing=spacing)


def ticks(img, cx, cy, r, n=11, big=(0, 5, 10), colour=SILK_DIM, centre=False):
    d = ImageDraw.Draw(img)
    for t in range(n):
        a = math.radians(225 - 270 * t / (n - 1))
        r0, r1 = r + 2, r + (6 if t in big else 4)
        line(d, (cx + r0 * math.cos(a), cy - r0 * math.sin(a)), (cx + r1 * math.cos(a), cy - r1 * math.sin(a)),
             (RED if (centre and t == 5) else colour), 1.4)


def knob_strip(path, size):
    """A black knob with a knurled edge and a white pointer, FRAMES frames (min at 7 o'clock)."""
    S = size
    strip = Image.new("RGBA", (S, S * FRAMES), (0, 0, 0, 0))
    base = canvas(S, S)
    c = S / 2
    r = S / 2 - 1.5
    sh = canvas(S, S)
    ImageDraw.Draw(sh).ellipse(((c - r * 0.95) * SS, (c - r * 0.85) * SS, (c + r * 0.97) * SS, (c + r * 1.05) * SS), fill=(0, 0, 0, 200))
    base.alpha_composite(sh.filter(ImageFilter.GaussianBlur(max(2, S / 24) * SS)))
    d = ImageDraw.Draw(base)
    disc(d, c, c, r, fill=(14, 14, 16), outline=(70, 70, 76), width=1.0)
    n = max(24, int(S * 0.55))
    for k in range(n):
        a = 2 * math.pi * k / n
        line(d, (c + (r - 4) * math.cos(a), c + (r - 4) * math.sin(a)), (c + r * math.cos(a), c + r * math.sin(a)), (46, 46, 52), 1.0)
    cap_r = r * 0.74
    cap = vgrad(int(cap_r * 2 * SS), int(cap_r * 2 * SS), (64, 64, 70), (22, 22, 25))
    m = Image.new("L", cap.size, 0)
    ImageDraw.Draw(m).ellipse((0, 0, cap.width - 1, cap.height - 1), fill=255)
    base.paste(cap, (int((c - cap_r) * SS), int((c - cap_r) * SS)), m)
    for f in range(FRAMES):
        v = f / (FRAMES - 1)
        img = base.copy()
        d = ImageDraw.Draw(img)
        a = math.radians(225 - 270 * v)
        line(d, (c + cap_r * 0.18 * math.cos(a), c - cap_r * 0.18 * math.sin(a)),
             (c + cap_r * 0.92 * math.cos(a), c - cap_r * 0.92 * math.sin(a)), (246, 246, 242), max(2.0, S / 22))
        strip.paste(down(img), (0, f * S))
    strip.save(path, optimize=True)


def push_button(path, on, w=BTN_W, h=BTN_H, big=False):
    """A small rubber push button with a red LED above it (strips, toggles)."""
    img = canvas(w, h)
    d = ImageDraw.Draw(img)
    lx, ly = w / 2, 6.5
    if on:
        glow = canvas(w, h)
        ImageDraw.Draw(glow).ellipse(((lx - 11) * SS, (ly - 8) * SS, (lx + 11) * SS, (ly + 8) * SS), fill=LED_ON + (160,))
        img.alpha_composite(glow.filter(ImageFilter.GaussianBlur(3.5 * SS)))
        d = ImageDraw.Draw(img)
    disc(d, lx, ly, 4.2, fill=(10, 10, 11))
    disc(d, lx, ly, 3.2, fill=(255, 120, 100) if on else LED_OFF)
    by0, by1 = 14, h - 1
    rr(d, (4, by0 + 1.5, w - 4, by1 + 1.5), 5, fill=(6, 6, 7))
    body = vgrad(int((w - 8) * SS), int((by1 - by0) * SS), (96, 96, 102) if on else (78, 78, 84), (50, 50, 55))
    m = Image.new("L", body.size, 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, body.width - 1, body.height - 1), radius=5 * SS, fill=255)
    img.paste(body, (int(4 * SS), int(by0 * SS)), m)
    d = ImageDraw.Draw(img)
    rr(d, (4, by0, w - 4, by1), 5, outline=(112, 112, 118, 255) if on else (92, 92, 98, 255), width=1.0)
    down(img).save(path, optimize=True)


def enabling(vis):
    out = []
    for (pname, lo, hi, n) in vis:
        idx = C.index[pname]
        out.append("IndexedEnabling/%d/%d/Parameter %d" % (lo, n, idx) if lo == hi else "RangedEnabling/%d/%d/%d/Parameter %d" % (lo, hi, n, idx))
    return out


def V(pname, lo, hi=None):
    """A visibility condition: the choice parameter pname is at step lo..hi."""
    n = len(C.pinfo(pname)["choices"]) or 2
    return (pname, lo, lo if hi is None else hi, n)


def entry_for(tab, name, comp, rect, vis, focus="Yes"):
    tab.entries.append(entry(name, comp, obj(("version", 1), ("handleName", "Data")), rect,
                             remap=[("Data", "Parameter %d" % C.index[name])], enabling=enabling(vis) or None,
                             focus=focus, invalid="Hide"))



# ----------------------------------------------------------------------------------------------------- artwork
def new_background(header):
    img = panel_texture().resize((W * SS, H * SS), Image.NEAREST)
    d = ImageDraw.Draw(img)
    rr(d, (CHEEK, 10, CHEEK + 6, 34), 2, fill=RED + (255,))
    text(d, (CHEEK + 18, 21), "FOURSOME", 26, SILK, anchor="lm", spacing=5.0)
    text(d, (CHEEK + 205, 25), "FOUR-VOICE ANALOGUE SYNTHESIZER", 11, SILK_DIM, kind="medium", anchor="lm", spacing=2.4)
    if header:
        text(d, (W - CHEEK - 4, 21), header, 16, RED, anchor="rm", spacing=2.0)
    line(d, (CHEEK, 38), (W - CHEEK, 38), (70, 70, 74), 1.0)
    return img


def glyph(img, kind, cx, cy, w=16, h=11, colour=SILK):
    """A tiny waveform symbol, centred on cx, cy."""
    d = ImageDraw.Draw(img)
    pts = []
    n = 24
    if kind == "sine":
        pts = [(cx - w / 2 + w * t / n, cy - h / 2 * math.sin(2 * math.pi * t / n)) for t in range(n + 1)]
    elif kind == "tri":
        pts = [(cx - w / 2, cy), (cx - w / 4, cy - h / 2), (cx + w / 4, cy + h / 2), (cx + w / 2, cy)]
    elif kind == "square":
        pts = [(cx - w / 2, cy + h / 2), (cx - w / 2, cy - h / 2), (cx, cy - h / 2), (cx, cy + h / 2), (cx + w / 2, cy + h / 2), (cx + w / 2, cy - h / 2)]
    elif kind == "saw":
        pts = [(cx - w / 2, cy + h / 2), (cx, cy - h / 2), (cx, cy + h / 2), (cx + w / 2, cy - h / 2)]
    elif kind == "saw_down":
        pts = [(cx - w / 2, cy - h / 2), (cx - w / 2, cy + h / 2), (cx, cy - h / 2), (cx, cy + h / 2)]
    elif kind == "noise":
        r = random.Random(3)
        pts = [(cx - w / 2 + w * t / 11, cy + (r.random() - 0.5) * h) for t in range(12)]
    elif kind == "sh":
        ys = [0.3, -0.4, 0.1, -0.1, 0.45]
        for i, v in enumerate(ys):
            pts.append((cx - w / 2 + w * i / 5, cy - v * h)); pts.append((cx - w / 2 + w * (i + 1) / 5, cy - v * h))
    for a, b in zip(pts, pts[1:]):
        line(d, a, b, colour, 1.4)


class Ctx:
    pass


C = Ctx()
C.defs = {}
C.rowimgs = set()


class Tab:
    def __init__(self, name, button, header):
        self.name, self.button = name, button
        self.bg = new_background(header)
        self.entries, self.previews = [], []
        self.qlinks = {q: -1 for q in range(1, 17)}
        self.qbounds = []

    def ql(self, group, names):
        for c, n in enumerate(names):
            if n:
                self.qlinks[13 + c - 4 * group] = C.index[n]

    def vis_ok(self, vis):
        for (pname, lo, hi, _n) in vis:
            p = C.pinfo(pname)
            n = len(p["choices"]) if p.get("choices") else 2
            cur = int(round(p["default"] * (n - 1)))
            if not lo <= cur <= hi:
                return False
        return True


def V(pname, lo, hi=None):
    n = len(C.pinfo(pname).get("choices") or []) or 2
    return (pname, lo, lo if hi is None else hi, n)


VALUE = "ffeeeeea"


# ----------------------------------------------------------------------------------------------------- widgets
def comp_knob(size, bipolar):
    key = "knob_%s%s" % (size, "_bi" if bipolar else "")
    if key in C.defs:
        return key
    w, h, ks, ky, vy, vf, _cf = KCELL[size]
    C.defs[key] = component([
        focus_ring(w, h, 2.0),
        entry("knob", "Knob", obj(("version", 3), ("knobType", "FilmStrip"), ("filmStrip", "knob_%s.png" % size), ("numFrames", FRAMES),
                                  ("invert", False), ("dragOrientation", "Vertical"), ("handleName", "Data")), ((w - ks) // 2, ky, ks, ks)),
        label("Value", (0, vy, w, h - vy), vf, VALUE, "horizontallyCentred verticallyCentred"),
    ], "knob overlay bipolar" if bipolar else "knob overlay")
    return key


def knob(tab, name, x, y, size="k", caption=None, vis=()):
    w, h, ks, ky, vy, vf, cf = KCELL[size]
    short = name.split(" ", 1)[1] if name[:2] == "Ch" and name[2].isdigit() else name
    bi = short in BIPOLAR
    cx, cy = x + w / 2, y + ky + ks / 2
    silk(tab.bg, cx, y + 6, caption or short.upper(), cf)
    ticks(tab.bg, cx, cy, ks / 2 + 1, centre=bi)
    entry_for(tab, name, comp_knob(size, bi), (x, y, w, h), vis)
    tab.previews.append(("knob", name, size, (x, y, w, h), vis))
    return w


def comp_rot(px, n):
    key = "rot_%d" % px
    if key in C.defs:
        return key
    cell = px + 38
    C.defs[key] = component([
        focus_ring(cell, cell, 2.0),
        entry("knob", "Knob", obj(("version", 3), ("knobType", "FilmStrip"), ("filmStrip", "rot_%d.png" % px), ("numFrames", FRAMES),
                                  ("invert", False), ("dragOrientation", "Vertical"), ("handleName", "Data")), (19, 19, px, px)),
    ], "knob overlay")
    return key


def rot(tab, name, x, y, labels, px, leg=8.0, caption=None, vis=()):
    """A rotary switch: legends printed around a pointer knob (a choice parameter)."""
    cell = px + 38
    cx, cy = x + cell / 2, y + cell / 2
    n = len(labels)
    R = px / 2 + 14
    for k, lab in enumerate(labels):
        a = math.radians(225 - 270 * k / max(1, n - 1))
        px_, py_ = cx + R * math.cos(a), cy - R * math.sin(a)
        if isinstance(lab, tuple):
            glyph(tab.bg, lab[1], px_, py_, w=leg * 1.6, h=leg * 1.1)
        else:
            silk(tab.bg, px_, py_, lab, leg)
    if caption:
        silk(tab.bg, cx, y + cell + 0, caption, leg + 1, colour=SILK)
    entry_for(tab, name, comp_rot(px, n), (x, y, cell, cell), vis)
    tab.previews.append(("rot", name, px, (x, y, cell, cell), vis))
    return cell


ROW_HL = 19


def row_image(path, w, rh, on):
    img = canvas(w, rh)
    d = ImageDraw.Draw(img)
    lx, ly = 9, rh / 2
    if on:
        glow = canvas(w, rh)
        ImageDraw.Draw(glow).ellipse(((lx - 8) * SS, (ly - 8) * SS, (lx + 8) * SS, (ly + 8) * SS), fill=LED_ON + (190,))
        img.alpha_composite(glow.filter(ImageFilter.GaussianBlur(2.5 * SS)))
        d = ImageDraw.Draw(img)
    disc(d, lx, ly, 4.6, fill=(8, 8, 9))
    disc(d, lx, ly, 3.4, fill=(255, 110, 90) if on else LED_OFF)
    down(img).save(path, optimize=True)


def comp_list(n, w, rh, order):
    key = "list%d_%d_%d_%s" % (n, w, rh, "".join(str(o) for o in order))
    if key not in C.defs:
        C.rowimgs.add((w, rh))
        kids = [focus_ring(w, n * rh, 1.0)]
        for row, step in enumerate(order):
            kids.append(button("r%d" % row, "row_%d_%d_on.png" % (w, rh), "row_%d_%d_off.png" % (w, rh), step, n, (0, row * rh, w, rh)))
        C.defs[key] = component(kids, "knob overlay", double_click=False)
    return key


def list_w(labels, size=9.5):
    d = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
    return int(max(text_width(d, s_, size, spacing=0.4) for s_ in labels) + 26)


def list_sel(tab, name, x, y, labels, rh=ROW_HL, order=None, vis=(), caption=None, size=9.5):
    """A vertical LED list. labels are in display order; order[i] is the parameter step of row i."""
    n = len(labels)
    order = order or list(range(n))
    d = ImageDraw.Draw(tab.bg)
    w = list_w(labels, size)
    if caption:
        w = max(w, int(text_width(d, caption, 8.5, kind="medium", spacing=0.8)) + 4)
        text(d, (x + w / 2, y - 6), caption, 8.5, SILK_DIM, kind="medium", anchor="mm", spacing=0.8)
    for i, s_ in enumerate(labels):
        text(d, (x + 19, y + i * rh + rh / 2), s_, size, SILK, anchor="lm", spacing=0.4)
    entry_for(tab, name, comp_list(n, w, rh, order), (x, y, w, n * rh), vis)
    tab.previews.append(("list", name, order, (x, y, w, n * rh), vis, rh))
    return w


def comp_toggle(momentary):
    key = ("mom" if momentary else "tog") + BPFX
    if key in C.defs:
        return key
    if momentary:
        btn = button("b", BPFX + "_on.png", BPFX + "_off.png", 1, 1, (0, 0, BTN_W, BTN_H), gesture="Hold", handle="ResetOnGestureEnd/Data")
    else:
        btn = button("b", BPFX + "_on.png", BPFX + "_off.png", 1, 1, (0, 0, BTN_W, BTN_H))
    C.defs[key] = component([focus_ring(BTN_W, BTN_H + 14, 1.0), btn], "knob overlay", double_click=False)
    return key


def use_big(on):
    global BTN_W, BTN_H, BPFX
    BTN_W, BTN_H = BTN_L if on else (40, 30)
    BPFX = "btl" if on else "bt"


def toggle(tab, name, x, y, caption, vis=(), cap_size=9.0):
    momentary = name.split(" ", 1)[-1] in MOMENTARY
    d = ImageDraw.Draw(tab.bg)
    if caption:
        text(d, (x + BTN_W / 2, y + BTN_H + 7), caption, cap_size, SILK, anchor="mm", spacing=0.4)
    entry_for(tab, name, comp_toggle(momentary), (x, y, BTN_W, BTN_H + 14), vis)
    tab.previews.append(("toggle", name, BPFX, (x, y, BTN_W, BTN_H), vis))


def entry_for(tab, name, comp, rect, vis, focus="Yes"):
    tab.entries.append(entry(name, comp, obj(("version", 1), ("handleName", "Data")), rect,
                             remap=[("Data", "Parameter %d" % C.index[name])], enabling=enabling(vis) or None,
                             focus=focus, invalid="Hide"))


# ----------------------------------------------------------------------------------------------------- one channel's controls
WAVE_L = [("g", "sine"), ("g", "tri"), ("g", "square"), ("g", "saw"), ("g", "noise")]
OCT_L = ["32'", "16'", "8'", "4'", "HI", "LO"]
LFOW_L = [("g", "sh"), ("g", "sine"), ("g", "saw_down"), ("g", "square")]
SYNC_L, SYNC_ORDER = ["VCO", "OFF", "LFO"], [1, 0, 2]
TRACK_L, TRACK_ORDER = ["100%", "50%", "0%"], [2, 1, 0]

# (title, [(kind, field, caption)])
SECTIONS = [
    ("VCO", [("rot", "Wave", "WAVE"), ("rot", "Octave", "OCTAVE"), ("k", "Glide", "GLIDE"), ("k", "VCO EG Int", "EG INT"), ("k", "Tune", "TUNE"),
             ("k", "VCO LFO Int", "LFO INT"), ("k", "FM", "FM"), ("list", "Sync", "SYNC")]),
    ("VCF", [("k", "Cutoff", "CUTOFF"), ("k", "Resonance", "RESON."), ("k", "VCF EG Int", "EG INT"), ("k", "VCF LFO Int", "LFO INT"), ("list", "Track", "TRACK")]),
    ("VCA", [("list", "VCA Mode", "MODE"), ("k", "Pan", "PAN"), ("k", "Volume", "VOLUME")]),
    ("LFO", [("rot", "LFO Wave", "WAVE"), ("k", "LFO Speed", "SPEED")]),
    ("EG", [("k", "Attack", "ATTACK"), ("k", "Decay", "DECAY"), ("k", "Sustain", "SUSTAIN"), ("k", "Release", "RELEASE")]),
]
ONLY_FROM_CH2 = {"FM", "Sync"}


def item_size(kind, field, S):
    if kind == "k":
        return KCELL[S["k"]][0], KCELL[S["k"]][1]
    if kind == "rot":
        return S["rot"] + 38, S["rot"] + 38
    labels = {"Sync": SYNC_L, "Track": TRACK_L, "VCA Mode": ["EG", "GATE", "ON"]}[field]
    n = len(labels)
    return list_w(labels), n * S["rh"]


def section_size(items, S):
    w = sum(item_size(k, f, S)[0] for k, f, _c in items) + 16
    h = max(item_size(k, f, S)[1] for k, f, _c in items)
    return w, h


def place_channel(tab, ch, x, y, maxx, S, vis=(), gap=7, title_h=16):
    """Flow the five sections of channel ch from (x, y); wrap at maxx. Returns the y under the last row."""
    cx, cy, rowh = x, y, 0
    for title, items in SECTIONS:
        sw, sh = section_size(items, S)
        shh = sh + title_h + 6
        if cx + sw > maxx and cx > x:
            cx, cy = x, cy + rowh + gap + 6
            rowh = 0
        section(tab.bg, cx, cy, cx + sw, cy + shh, title)
        ix = cx + 8
        for kind, field, cap in items:
            name = "Ch%d %s" % (ch + 1, field)
            w, h = item_size(kind, field, S)
            iy = cy + title_h + 4 + (sh - h) // 2 if kind == "list" else cy + title_h + 2
            ivis = list(vis)
            if field in ONLY_FROM_CH2:
                if ch == 0:
                    ix += w
                    continue
            if kind == "k":
                knob(tab, name, ix, iy, S["k"], cap, vis=ivis)
            elif kind == "rot":
                labels = WAVE_L if field == "Wave" else (OCT_L if field == "Octave" else LFOW_L)
                rot(tab, name, ix, cy + title_h - 8, labels, S["rot"], leg=S["leg"], caption=None, vis=ivis)
                silk(tab.bg, ix + w / 2, cy + shh - 7 if S["rot"] > 40 else cy + shh - 5, cap, 8.5 if S["rot"] < 40 else 10, colour=SILK_DIM, kind="medium")
            else:
                labels, order = {"Sync": (SYNC_L, SYNC_ORDER), "Track": (TRACK_L, TRACK_ORDER), "VCA Mode": (["EG", "GATE", "ON"], None)}[field]
                list_sel(tab, name, ix, iy + 6, labels, rh=S["rh"], order=order, vis=ivis, caption=cap, size=9.5 if S["rh"] < 25 else 13)
            ix += w
        cx += sw + gap
        rowh = max(rowh, shh)
    return cy + rowh


# ----------------------------------------------------------------------------------------------------- the tabs
def build_panel(tab):
    use_big(False)
    S = SCALES["small"]
    bg = tab.bg
    RH = 91
    for ch in range(kChannels):
        y0 = 46 + ch * RH
        # channel number and TRIG
        text(ImageDraw.Draw(bg), (30, y0 + 24), str(ch + 1), 30, SILK, anchor="mm")
        toggle(tab, "Ch%d Trig" % (ch + 1), 11, y0 + 36, "TRIG")
        place_channel(tab, ch, 62, y0, 1272, S, gap=5, title_h=14)
        line(ImageDraw.Draw(bg), (CHEEK, y0 + RH - 3), (W - CHEEK, y0 + RH - 3), (44, 44, 48), 0.8) if False else None
    # ---- programming section
    y0 = 420
    pw = 1256
    section(bg, 12, y0, 12 + 232, y0 + 130, "MASTER")
    knob(tab, "Volume", 22, y0 + 20, "m", "VOLUME")
    knob(tab, "Master Tune", 92, y0 + 20, "m", "TUNE")
    toggle(tab, "440 Hz", 178, y0 + 24, "440 Hz")
    d = ImageDraw.Draw(bg)
    disc(d, 198, y0 + 108, 3.6, fill=(70, 150, 255))                      # the power / status LED
    silk(bg, 212, y0 + 108, "POWER", 8, colour=SILK_DIM, anchor="lm")
    section(bg, 252, y0, 252 + 190, y0 + 130, "PLAYMODE")
    rot(tab, "Playmode", 262, y0 + 14, ["M1", "M2", "P1", "P2", "D1", "D2"], 62, leg=10)
    silk(bg, 444 - 118 + 28, y0 + 118, "MONO  /  POLY  /  DUO", 8, colour=SILK_DIM, kind="medium")
    section(bg, 450, y0, 450 + 272, y0 + 130, "SELECT / SEQ")
    rot(tab, "Select", 466, y0 + 14, [str(i) for i in range(1, 17)], 70, leg=9.0)
    silk(bg, 466 + 180, y0 + 52, "1-4  NOTES", 8.5, colour=SILK_DIM, kind="medium", anchor="lm")
    silk(bg, 466 + 180, y0 + 68, "5-16  SEQUENCES", 8.5, colour=SILK_DIM, kind="medium", anchor="lm")
    section(bg, 730, y0, 730 + 222, y0 + 130, "CHARACTER")
    knob(tab, "Filter Drive", 738, y0 + 20, "m", "DRIVE")
    knob(tab, "Res Comp", 806, y0 + 20, "m", "BASS COMP")
    knob(tab, "Analog", 874, y0 + 20, "m", "ANALOG")
    section(bg, 960, y0, 960 + 200, y0 + 130, "CLOCK / BEND")
    toggle(tab, "Int Clock", 968, y0 + 24, "INT CLK")
    knob(tab, "Tempo", 1016, y0 + 20, "m", "TEMPO")
    knob(tab, "Bend Range", 1084, y0 + 20, "m", "BEND")
    # Q-Links: a column per channel
    tab.ql(3, ["Ch%d Cutoff" % (c + 1) for c in range(4)])
    tab.ql(2, ["Ch%d Resonance" % (c + 1) for c in range(4)])
    tab.ql(1, ["Ch%d VCF EG Int" % (c + 1) for c in range(4)])
    tab.ql(0, ["Ch%d Volume" % (c + 1) for c in range(4)])
    tab.qbounds = ["0 %d 1280 %d" % (46 + RH * i, RH) for i in range(4)]


def build_channel(tab):
    use_big(False)
    S = SCALES["large"]
    bg = tab.bg
    # the channel selector and its TRIG
    section(bg, 12, 52, 128, 290, "CHANNEL")
    list_sel(tab, "Channel Select", 26, 84, ["1", "2", "3", "4"], rh=34, caption=None, size=16)
    for ch in range(kChannels):
        toggle(tab, "Ch%d Trig" % (ch + 1), 40, 232, "TRIG", vis=[V("Channel Select", ch)])
    for ch in range(kChannels):
        place_channel(tab, ch, 136, 52, 1270, S, vis=[V("Channel Select", ch)], gap=8, title_h=18)
    tab.ql(3, ["Ch%d Cutoff" % (c + 1) for c in range(4)])
    tab.ql(2, ["Ch%d Resonance" % (c + 1) for c in range(4)])
    tab.ql(1, ["Ch%d VCF EG Int" % (c + 1) for c in range(4)])
    tab.ql(0, ["Ch%d Volume" % (c + 1) for c in range(4)])
    tab.qbounds = ["0 52 1280 400"] * 4


SETUP_COLS = [("MIDI CH", "MIDI Ch"), ("1  PITCH BENDER\n(VCO)", "Pitch Bend"), ("2  MOD WHEEL\n(PWM)", "Mod Wheel PWM"), ("3  AFTER TOUCH\n(VCF)", "Aftertouch VCF"),
              ("4  VELOCITY\n(VCA EG)", "Velocity"), ("5  AUTO GLIDE", "Auto Glide"), ("6  LEGATO", "Legato"), ("7  LFO WAVE\nMIDI CLOCK SYNC", "LFO Clock Sync")]


def build_setup(tab):
    use_big(True)
    bg = tab.bg
    section(bg, 12, 50, 1268, 540, "EDIT PARAMETERS PER CHANNEL")
    x0, cw = 130, 140
    d = ImageDraw.Draw(bg)
    for i, (cap, field) in enumerate(SETUP_COLS):
        for k, ln in enumerate(cap.split("\n")):
            text(d, (x0 + i * cw + cw / 2, 100 + k * 16), ln, 11, SILK, anchor="mm", spacing=0.4)
    for ch in range(kChannels):
        y = 150 + ch * 92
        text(d, (60, y + 34), "CH %d" % (ch + 1), 20, SILK, anchor="mm", spacing=1.0)
        for i, (cap, field) in enumerate(SETUP_COLS):
            x = x0 + i * cw + cw / 2
            if field == "MIDI Ch":
                knob(tab, "Ch%d MIDI Ch" % (ch + 1), x - 32, y - 2, "m", "MIDI CH")
            else:
                toggle(tab, "Ch%d %s" % (ch + 1, field), x - BTN_W / 2, y + 6, "")
        line(d, (24, y + 76), (1256, y + 76), (50, 50, 54), 0.8)
    for ch in range(kChannels):
        pass
    tab.ql(3, ["Volume", "Master Tune", "Filter Drive", "Analog"])
    tab.ql(2, ["Tempo", "Bend Range", "Select", "Playmode"])
    tab.qbounds = ["0 50 1280 490"] * 4
    use_big(False)


def page_buttons(img, b_on):
    d = ImageDraw.Draw(img)
    n = len(BUTTONS)
    x0, x1 = CHEEK + 14, W - CHEEK - 14
    bw = (x1 - x0) / n
    line(d, (x0, MOD_Y - 6), (x1, MOD_Y - 6), (60, 60, 64), 1.0)
    for i, cap in enumerate(BUTTONS):
        x = x0 + i * bw
        on = i == b_on
        bx0, by0, bx1, by1 = x + 12, MOD_Y + 2, x + bw - 12, MOD_Y + 40
        rr(d, (bx0, by0 + 2, bx1, by1 + 2), 6, fill=(6, 6, 7))
        rr(d, (bx0, by0, bx1, by1), 6, fill=(78, 78, 82) if on else (52, 52, 56), outline=(84, 84, 90), width=1)
        lx, ly = (bx0 + bx1) / 2, by0 + 8
        if on:
            glow = Image.new("RGBA", img.size, (0, 0, 0, 0))
            ImageDraw.Draw(glow).ellipse(((lx - 16) * SS, (ly - 9) * SS, (lx + 16) * SS, (ly + 9) * SS), fill=LED_ON + (160,))
            img.alpha_composite(glow.filter(ImageFilter.GaussianBlur(5 * SS)))
            d = ImageDraw.Draw(img)
        d.rounded_rectangle(((lx - 10) * SS, (ly - 2.5) * SS, (lx + 10) * SS, (ly + 2.5) * SS), radius=2 * SS, fill=(255, 120, 100) if on else LED_OFF)
        text(d, ((bx0 + bx1) / 2, by1 - 11), cap, 14, SILK if on else SILK_DIM, anchor="mm", spacing=1.2)


# ----------------------------------------------------------------------------------------------------- build
def main():
    global kChannels
    params_path = os.path.join(ROOT, "build", "params.json")
    if not os.path.isfile(params_path):
        raise SystemExit("build/params.json is missing: run tools/build.py first")
    plist = json.load(open(params_path))["params"]
    C.index = {p["name"]: p["index"] for p in plist}
    by_index = {p["index"]: p for p in plist}
    C.pinfo = lambda n: by_index[C.index[n]]
    kChannels = 4

    os.makedirs(OUT, exist_ok=True)
    os.makedirs(PREVIEW, exist_ok=True)
    for d_ in (OUT, PREVIEW):
        for f in os.listdir(d_):
            if f.endswith((".png", ".json")):
                os.remove(os.path.join(d_, f))

    for nm, (cw, chh, ks, *_r) in KCELL.items():
        knob_strip(os.path.join(OUT, "knob_%s.png" % nm), ks)
    for px in sorted({s["rot"] for s in SCALES.values()} | {62, 70}):
        knob_strip(os.path.join(OUT, "rot_%d.png" % px), px)
    push_button(os.path.join(OUT, "bt_on.png"), True)
    push_button(os.path.join(OUT, "bt_off.png"), False)
    push_button(os.path.join(OUT, "btl_on.png"), True, *BTN_L)
    push_button(os.path.join(OUT, "btl_off.png"), False, *BTN_L)

    tabs, qmaps, all_tabs = [], [], []
    builders = [("PANEL", build_panel), ("CHANNEL", build_channel), ("SETUP", build_setup)]
    for b, (name, fn) in enumerate(builders):
        tab = Tab(name, b, None if name == "PANEL" else name)
        fn(tab)
        page_buttons(tab.bg, b)
        all_tabs.append(tab)

    for w_, rh_ in C.rowimgs:
        row_image(os.path.join(OUT, "row_%d_%d_on.png" % (w_, rh_)), w_, rh_, True)
        row_image(os.path.join(OUT, "row_%d_%d_off.png" % (w_, rh_)), w_, rh_, False)

    for i, tab in enumerate(all_tabs):
        bg_name = "page_%02d.png" % (i + 1)
        down(tab.bg).convert("RGB").save(os.path.join(OUT, bg_name), optimize=True)
        children = [entry("panel", "Image", obj(("version", 2), ("imageType", "Regular"), ("colour", "0"), ("image", bg_name)), (0, 0, W, H))]
        children += tab.entries
        root = obj(("version", 2), ("actions", []),
                   ("backgroundData", obj(("version", 1), ("focussed", obj(("version", 1), ("colour", argb(PANEL)), ("image", ""))),
                                          ("unfocussed", obj(("version", 1), ("colour", argb(PANEL)), ("image", ""))))),
                   ("ignoreMousePresses", False), ("disableCoarseDataWheel", False), ("componentsData", children))
        tabs.append(obj(("version", 1), ("tabName", tab.name), ("fnKeyIndex", tab.button), ("fnKeySubIndex", 0), ("componentDefinition", root),
                        ("qlinkBoundsData", tab.qbounds)))
        qmaps.append(obj(("Tab", tab.button + 1), ("SubTab", 1), ("Bank Direction", "RowTopDown"),
                         ("Q-Links", O([("Q-Link %d" % q, tab.qlinks[q]) for q in range(1, 17)]))))

    C.defs["knob overlay"] = knob_overlay("Unipolar")
    C.defs["knob overlay bipolar"] = knob_overlay("Bipolar")
    C.defs["menu overlay"] = menu_overlay()
    tui = obj(("pageData", obj(
        ("version", 1),
        ("componentDefinitions", obj(("version", 2), ("importFiles", []),
                                     ("localComponentDefinitions", [obj(("key", k), ("value", v)) for k, v in C.defs.items()]))),
        ("replacementStrings", []),
        ("info", obj(("version", 1), ("type", "CompleteDescription"))),
        ("tabs", tabs))))
    open(os.path.join(OUT, "TUI.json"), "w").write(dumps(tui) + "\n")
    prog = ["Ch%d Cutoff" % (c + 1) for c in range(4)] + ["Ch%d Resonance" % (c + 1) for c in range(4)] + \
           ["Ch%d VCF EG Int" % (c + 1) for c in range(4)] + ["Ch%d Volume" % (c + 1) for c in range(4)]
    qfile = obj(("version", 4), ("info", obj(("version", 1), ("type", "CompleteDescription"))),
                ("Screen Mode Q-Links", obj(("version", 4), ("map", qmaps))),
                ("Program Mode Q-Links", O([("Q-Link %d" % (i + 1), C.index[n]) for i, n in enumerate(prog)])))
    open(os.path.join(OUT, "Q-Links.json"), "w").write(dumps(qfile) + "\n")

    make_previews(all_tabs)
    size = sum(os.path.getsize(os.path.join(OUT, f)) for f in os.listdir(OUT))
    print("skins/: %d tabs, %d components, %d images, %.1f MB; previews in preview/" % (
        len(tabs), len(C.defs), len([f for f in os.listdir(OUT) if f.endswith('.png')]), size / 1e6))


def make_previews(all_tabs):
    """Each tab at the default values; the MPC's own text (Titillium) is approximated with Roboto."""
    def img_of(n):
        return Image.open(os.path.join(OUT, n + ".png"))
    f = lambda s, k="bold": ImageFont.truetype(FONTS[k], s)
    for ti, tab in enumerate(all_tabs):
        img = Image.open(os.path.join(OUT, "page_%02d.png" % (ti + 1))).convert("RGBA")
        d = ImageDraw.Draw(img)
        for kind, n, extra, rect, vis, *rest in tab.previews:
            if not tab.vis_ok(vis):
                continue
            x, y, w, h = [int(round(q)) for q in rect]
            p = C.pinfo(n)
            v, disp = p["default"], p["display"]
            if kind == "knob":
                ks = KCELL[extra]
                fr = int(round(v * (FRAMES - 1)))
                s = img_of("knob_" + extra)
                img.alpha_composite(s.crop((0, fr * ks[2], ks[2], (fr + 1) * ks[2])), (x + (ks[0] - ks[2]) // 2, y + ks[3]))
                d.text((x + w / 2, y + ks[4] + (h - ks[4]) / 2), disp, font=f(ks[5] + 1, "medium"), fill=(236, 236, 232), anchor="mm")
            elif kind == "rot":
                fr = int(round(v * (FRAMES - 1)))
                s = img_of("rot_%d" % extra)
                img.alpha_composite(s.crop((0, fr * extra, extra, (fr + 1) * extra)), (x + 19, y + 19))
            elif kind == "list":
                order, rh = extra, rest[0]
                cur = int(round(v * (len(order) - 1)))
                for row, step in enumerate(order):
                    img.alpha_composite(img_of("row_%d_%d_%s" % (w, rh, "on" if step == cur else "off")), (x, y + row * rh))
            elif kind == "toggle":
                img.alpha_composite(img_of(extra + ("_on" if v >= 0.5 else "_off")), (x, y))
        img.convert("RGB").save(os.path.join(PREVIEW, "%02d_%s.png" % (ti + 1, tab.name)))


if __name__ == "__main__":
    main()
