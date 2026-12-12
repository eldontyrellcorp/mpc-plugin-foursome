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
BTN_W, BTN_H = 62, 46                      # push button image
BPFX = "btl"
_panel_bg = None

# knob cells: (cell w, cell h, knob px, knob y, value y, value font, caption font)
KCELL = {
    "Z": (120, 118, 74, 24, 102, 17, 12.5),
    "W": (200, 118, 74, 24, 102, 17, 12.5),          # the same knob in a wide cell (long values: the effects' names)
    "S": (150, 118, 74, 24, 102, 17, 12.5),          # the sequencer's steps
}
STRIP = {"Z": "Z", "W": "Z", "S": "Z"}                # the film strip each cell uses
BIPOLAR = {"VCO EG Int", "VCO LFO Int", "FM", "VCF EG Int", "Pan", "Tune"}
MOMENTARY = {"Trig"}   # RANDOM PATCH is a plain tap button: no press from a momentary one reached the plugin (checked on the device)
BUTTONS = ["VCO", "VCF / VCA", "EG / LFO", "FX", "SEQ", "MASTER", "SETUP"]
BTN_L = (62, 46)                           # the push button (TRIG, switches)
MOD_Y = 568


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


def ticks(img, cx, cy, r, n=11, big=(0, 5, 10), colour=SILK_DIM, centre=False, ends=None):
    d = ImageDraw.Draw(img)
    for t in range(n):
        a = math.radians(225 - 270 * t / (n - 1))
        r0, r1 = r + 2, r + (6 if t in big else 4)
        line(d, (cx + r0 * math.cos(a), cy - r0 * math.sin(a)), (cx + r1 * math.cos(a), cy - r1 * math.sin(a)),
             (RED if (centre and t == 5) else colour), 1.4)
    if ends:                                                             # the printed scale numerals at both ends
        for t, lab in ((0, ends[0]), (n - 1, ends[1])):
            a = math.radians(225 - 270 * t / (n - 1))
            text(d, (cx + (r + 11) * math.cos(a), cy - (r + 11) * math.sin(a)), lab, 9.0, SILK, kind="medium", anchor="mm")


def knob_strip(path, size):
    """A black machined knob seen from above: a fluted skirt, a turned cap with a conic sheen and a bold white
    pointer line. FRAMES frames, minimum at 7 o'clock, maximum at 5 o'clock."""
    S = size
    strip = Image.new("RGBA", (S, S * FRAMES), (0, 0, 0, 0))
    base = canvas(S, S)
    c = S / 2
    r = S / 2 - 1.5
    sh = canvas(S, S)
    ImageDraw.Draw(sh).ellipse(((c - r * 0.96) * SS, (c - r * 0.80) * SS, (c + r * 0.98) * SS, (c + r * 1.10) * SS), fill=(0, 0, 0, 215))
    base.alpha_composite(sh.filter(ImageFilter.GaussianBlur(max(2, S / 20) * SS)))
    d = ImageDraw.Draw(base)
    disc(d, c, c, r, fill=(9, 9, 10), outline=(84, 84, 90), width=1.2)
    # fluted skirt: alternating light / dark flutes, brighter towards the upper left (a light from there)
    n = max(30, int(S * 0.62))
    for k in range(n):
        a0 = 2 * math.pi * k / n
        lit = 0.5 + 0.5 * math.cos(a0 - math.radians(135))
        g = int(22 + 34 * lit) if k % 2 == 0 else int(10 + 10 * lit)
        line(d, (c + (r * 0.80) * math.cos(a0), c + (r * 0.80) * math.sin(a0)), (c + (r - 0.8) * math.cos(a0), c + (r - 0.8) * math.sin(a0)), (g, g, g + 3), max(1.0, S / 38))
    cap_r = r * 0.80
    disc(d, c, c, cap_r + 1.2, fill=(4, 4, 5))
    # the cap: a conic sheen (two opposite highlights, like a turned surface) drawn as thin wedges
    cap = canvas(S, S)
    cd = ImageDraw.Draw(cap)
    wedges = 120
    for k in range(wedges):
        a0 = 2 * math.pi * k / wedges
        a1 = 2 * math.pi * (k + 1.4) / wedges
        sheen = max(0.0, math.cos(2 * (a0 - math.radians(130)))) ** 2
        g = int(26 + 52 * sheen)
        cd.polygon([((c) * SS, (c) * SS), ((c + cap_r * math.cos(a0)) * SS, (c + cap_r * math.sin(a0)) * SS),
                    ((c + cap_r * math.cos(a1)) * SS, (c + cap_r * math.sin(a1)) * SS)], fill=(g, g, g + 3, 255))
    mask = Image.new("L", cap.size, 0)
    ImageDraw.Draw(mask).ellipse(((c - cap_r) * SS, (c - cap_r) * SS, (c + cap_r) * SS, (c + cap_r) * SS), fill=255)
    base.paste(cap, (0, 0), mask)
    d = ImageDraw.Draw(base)
    # a dished centre and the cap's edge bevel
    disc(d, c, c, cap_r * 0.52, fill=(18, 18, 20), outline=(46, 46, 50), width=1.0)
    ring = canvas(S, S)
    ImageDraw.Draw(ring).ellipse(((c - cap_r) * SS, (c - cap_r) * SS, (c + cap_r) * SS, (c + cap_r) * SS), outline=(120, 120, 126, 150), width=int(1.2 * SS))
    base.alpha_composite(ring)
    for f in range(FRAMES):
        v = f / (FRAMES - 1)
        img = base.copy()
        d = ImageDraw.Draw(img)
        a = math.radians(225 - 270 * v)
        ca, sa = math.cos(a), -math.sin(a)
        w = max(2.4, S / 17)
        line(d, (c + r * 0.10 * ca, c + r * 0.10 * sa + 0.8), (c + r * 0.97 * ca, c + r * 0.97 * sa + 0.8), (0, 0, 0), w + 1.6)   # a shadow under the line
        line(d, (c + r * 0.10 * ca, c + r * 0.10 * sa), (c + r * 0.97 * ca, c + r * 0.97 * sa), (250, 250, 246), w)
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
    def __init__(self, name, button, header, sub=0):
        self.name, self.button, self.sub = name, button, sub
        self.bg = new_background(header)
        self.entries, self.previews = [], []
        self.qlinks = {q: -1 for q in range(1, 17)}
        self.qbounds = []
        self.bank = "Column"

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
        entry("knob", "Knob", obj(("version", 3), ("knobType", "FilmStrip"), ("filmStrip", "knob_%s.png" % STRIP[size]), ("numFrames", FRAMES),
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
    plain = short.startswith(("FX", "Step", "Seq"))
    ticks(tab.bg, cx, cy, ks / 2 + 1, centre=bi, ends=None if plain else (("-", "+") if bi else ("0", "10")))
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
    BTN_W, BTN_H = BTN_L
    BPFX = "btl"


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

ONLY_FROM_CH2 = {"FM", "Sync"}
ROW_RH = 30                                  # touch rows of the LED lists
LBL_W = 74                                   # the channel number / TRIG column
PITCH, ROW_H, Y0 = 125, 122, 46

# the tab layouts: (tab name, header, [(box title, [(kind, field, caption)])], the four Q-Link columns)
VCO_G = [("VCO", [("rot", "Wave", "WAVE"), ("rot", "Octave", "OCTAVE"), ("k", "Glide", "GLIDE"), ("k", "VCO EG Int", "EG INT"), ("k", "Tune", "TUNE"),
                  ("k", "VCO LFO Int", "LFO INT"), ("k", "FM", "FM"), ("list", "Sync", "SYNC")])]
VCF_G = [("VCF", [("k", "Cutoff", "CUTOFF"), ("k", "Resonance", "RESON."), ("k", "VCF EG Int", "EG INT"), ("k", "VCF LFO Int", "LFO INT"), ("list", "Track", "TRACK")]),
         ("VCA", [("list", "VCA Mode", "MODE"), ("k", "Pan", "PAN"), ("k", "Volume", "VOLUME")])]
EG_G = [("EG", [("k", "Attack", "ATTACK"), ("k", "Decay", "DECAY"), ("k", "Sustain", "SUSTAIN"), ("k", "Release", "RELEASE")]),
        ("LFO", [("rot", "LFO Wave", "WAVE"), ("k", "LFO Speed", "SPEED")])]
LISTS = {"Sync": (["VCO", "OFF", "LFO"], [1, 0, 2]), "Track": (["100%", "50%", "0%"], [2, 1, 0]), "VCA Mode": (["EG", "GATE", "ON"], [0, 1, 2])}
ROTS = {"Wave": (WAVE_L, 64), "Octave": (OCT_L, 64), "LFO Wave": (LFOW_L, 64)}


def natural_w(kind, field):
    if kind in ("k", "kw"):
        return KCELL["Z" if kind == "k" else "W"][0]
    if kind == "rot":
        return ROTS[field][1] + 38
    return list_w(LISTS[field][0], 13) + 8


def channel_label(tab, ch, y):
    d = ImageDraw.Draw(tab.bg)
    text(d, (CHEEK + 30, y + 24), str(ch + 1), 36, SILK, anchor="mm")
    toggle(tab, "Ch%d Trig" % (ch + 1), CHEEK + 2, y + 44, "TRIG", cap_size=10.5)


def build_rows(tab, groups, qcols):
    """One row per channel; a Q-Link bank per parameter column (the four channels stacked)."""
    use_big(True)
    bg = tab.bg
    tab.bank = "Column"
    x_left, x_right = CHEEK + LBL_W, W - CHEEK
    items = [it for _t, its in groups for it in its]
    ng = len(groups)
    avail = x_right - x_left - ng * 20 - (ng - 1) * 8
    nat = sum(natural_w(k, f) for k, f, _c in items)
    extra = max(0.0, min(40.0, (avail - nat) / len(items)))
    spans = {}
    for ch in range(kChannels):
        y = Y0 + ch * PITCH
        channel_label(tab, ch, y)
        x = x_left
        for title, its in groups:
            bw = 20 + sum(natural_w(k, f) + extra for k, f, _c in its)
            section(bg, x, y, x + bw, y + ROW_H, title)
            ix = x + 10
            for kind, field, cap in its:
                w = natural_w(kind, field)
                cw = w + extra
                ox = ix + extra / 2
                name = "Ch%d %s" % (ch + 1, field)
                spans[field] = (ix, cw)
                if field in ONLY_FROM_CH2 and ch == 0:
                    ix += cw
                    continue
                if kind in ("k", "kw"):
                    knob(tab, name, ox, y + 2, "Z" if kind == "k" else "W", cap)
                elif kind == "rot":
                    labels, px = ROTS[field]
                    rot(tab, name, ox, y + 5, labels, px, leg=11.5)
                    silk(bg, ox + w / 2, y + ROW_H - 7, cap, 11.5, colour=SILK, kind="bold")
                else:
                    labels, order = LISTS[field]
                    lh = len(labels) * ROW_RH
                    list_sel(tab, name, ox + 4, y + 20 + (ROW_H - 20 - lh) / 2, labels, rh=ROW_RH, order=order, caption=cap, size=13)
                ix += cw
            x += bw + 8
    for j, field in enumerate(qcols):
        for ch in range(kChannels):
            if field in ONLY_FROM_CH2 and ch == 0:
                continue
            tab.qlinks[13 + j - 4 * ch] = C.index["Ch%d %s" % (ch + 1, field)]
    tab.qbounds = ["%d %d %d %d" % (spans[f][0], Y0 - 2, spans[f][1], PITCH * kChannels) for f in qcols]


def build_vco(tab):
    build_rows(tab, VCO_G, ["Tune", "Glide", "VCO EG Int", "VCO LFO Int"])


def build_vcf(tab):
    build_rows(tab, VCF_G, ["Cutoff", "Resonance", "VCF EG Int", "Volume"])


def build_eg(tab):
    build_rows(tab, EG_G, ["Attack", "Decay", "Sustain", "Release"])



FX_G = [("EFFECT", [("kw", "FX Type", "TYPE"), ("kw", "FX Mix", "MIX"), ("kw", "FX P1", "PARAMETER 1"), ("kw", "FX P2", "PARAMETER 2")])]


def build_fx(tab):
    build_rows(tab, FX_G, ["FX Type", "FX Mix", "FX P1", "FX P2"])


def free_rows(tab, rows, first_note=None):
    """MASTER-style tab: each row a box of up to four controls, one Q-Link bank per row."""
    use_big(True)
    bg = tab.bg
    tab.bank = "RowTopDown"
    bounds = []
    for r, (title, its) in enumerate(rows):
        y = Y0 + r * PITCH
        x0, x1 = CHEEK, W - CHEEK
        section(bg, x0, y, x1, y + ROW_H, title)
        sx0 = x0 + 150
        slot = (x1 - sx0) / 4
        for i, (kind, name, cap) in enumerate(its):
            cx = sx0 + slot * (i + 0.5)
            if kind == "k":
                knob(tab, name, cx - KCELL["Z"][0] / 2, y + 2, "Z", cap)
            elif kind == "t":
                toggle(tab, name, cx - BTN_W / 2, y + 22, cap, cap_size=11.5)
            tab.qlinks[13 + i - 4 * r] = C.index[name]
        bounds.append("%d %d %d %d" % (x0, y - 2, x1 - x0, ROW_H + 4))
    tab.qbounds = bounds


def build_seq_ctrl(tab):
    free_rows(tab, [
        ("TIMING", [("k", "Seq Length", "LENGTH"), ("k", "Seq Div", "STEP LENGTH"), ("k", "Seq Swing", "SWING"), ("k", "Seq Gate", "GATE")]),
        ("PROBABILITY / PLAY", [("k", "Seq Gate Prob", "GATE PROB"), ("k", "Seq Note Prob", "NOTE PROB"), ("t", "Seq Play", "PLAY"), ("t", "Seq At Play", "AT PLAY / AT KEY")]),
        ("RECORD", [("t", "Seq Record", "RECORD"), ("t", "Seq Rest", "REST"), ("t", "Seq Tie", "TIE")]),
    ])
    d = ImageDraw.Draw(tab.bg)
    y = Y0 + 3 * PITCH
    section(tab.bg, CHEEK, y, W - CHEEK, y + ROW_H, "HOW IT PLAYS")
    for k, ln in enumerate(["The sequence plays through PLAYMODE: M1 all four channels in unison, M2 / P1 / P2 the channels in turn, D1 / D2 the two units.",
                            "AT KEY: it runs while a key is held, the key transposes it (C4, middle C, = as written).  AT PLAY: it runs on its own.",
                            "RECORD: play notes to fill the steps from 1 (or the step playing); REST and TIE add those steps.  Clock: the MPC's, or INT CLOCK."]):
        silk(tab.bg, CHEEK + 24, y + 28 + 28 * k, ln, 12.5, colour=SILK, kind="medium", anchor="lm")


def build_seq(tab, page):
    use_big(True)
    bg = tab.bg
    tab.bank = "RowTopDown"
    cw = KCELL["S"][0]
    SP = 118
    section(bg, CHEEK, Y0, CHEEK + 4 * cw + 10, Y0 + 4 * SP + 6, "STEPS %d - %d" % (16 * page + 1, 16 * page + 16))
    for r in range(4):
        for c in range(4):
            k = 16 * page + 4 * r + c
            name = "Step %d" % (k + 1)
            knob(tab, name, CHEEK + 5 + c * cw, Y0 + 6 + r * SP, "S", "STEP %d" % (k + 1))
            tab.qlinks[13 + c - 4 * r] = C.index[name]
    tab.qbounds = ["%d %d %d %d" % (CHEEK + 3, Y0 + 3 + r * SP, 4 * cw + 4, SP - 2) for r in range(4)]
    x0 = CHEEK + 4 * cw + 24
    x1 = W - CHEEK
    section(bg, x0, Y0, x1, Y0 + ROW_H, "TRANSPORT")
    slot = (x1 - x0) / 5
    for i, (name, cap) in enumerate([("Seq Play", "PLAY"), ("Seq At Play", "AT PLAY"), ("Seq Record", "RECORD"), ("Seq Rest", "REST"), ("Seq Tie", "TIE")]):
        toggle(tab, name, x0 + slot * (i + 0.5) - BTN_W / 2, Y0 + 22, cap, cap_size=11.5)
    section(bg, x0, Y0 + PITCH, x1, Y0 + PITCH + ROW_H, "TIMING")
    kx = x0 + 90
    slot = (x1 - kx) / 4
    for i, (name, cap) in enumerate([("Seq Length", "LENGTH"), ("Seq Div", "STEP LENGTH"), ("Seq Swing", "SWING"), ("Seq Gate", "GATE")]):
        knob(tab, name, kx + slot * (i + 0.5) - KCELL["Z"][0] / 2, Y0 + PITCH + 2, "Z", cap)
    section(bg, x0, Y0 + 2 * PITCH, x1, Y0 + 2 * PITCH + ROW_H, "PROBABILITY")
    for i, (name, cap) in enumerate([("Seq Gate Prob", "GATE PROB"), ("Seq Note Prob", "NOTE PROB")]):
        knob(tab, name, kx + slot * (i + 0.5) - KCELL["Z"][0] / 2, Y0 + 2 * PITCH + 2, "Z", cap)
    silk(bg, kx + slot * 3, Y0 + 2 * PITCH + 56, "Press SEQ again for the", 12, colour=SILK_DIM, kind="medium")
    silk(bg, kx + slot * 3, Y0 + 2 * PITCH + 74, "next 16 steps", 12, colour=SILK_DIM, kind="medium")


def build_master(tab):
    use_big(True)
    bg = tab.bg
    tab.bank = "RowTopDown"
    rows = [
        ("MASTER", [("k", "Volume", "VOLUME"), ("k", "Master Tune", "MASTER TUNE"), ("t", "440 Hz", "440 Hz TONE"), ("k", "Bend Range", "BEND RANGE")]),
        ("FILTER CHARACTER", [("k", "Filter Drive", "DRIVE"), ("k", "Res Comp", "BASS COMP"), ("k", "Analog", "ANALOG")]),
        ("CLOCK", [("t", "Int Clock", "INT CLOCK"), ("k", "Tempo", "TEMPO")]),
        ("PLAYMODE / SELECT", [("pm", "Playmode", "PLAYMODE"), ("sel", "Select", "SELECT  (1-4 NOTES, 5-16 SEQUENCES)"), ("t", "Randomize", "RANDOM PATCH")]),
    ]
    bounds = []
    for r, (title, its) in enumerate(rows):
        y = Y0 + r * PITCH
        x0, x1 = CHEEK, W - CHEEK
        section(bg, x0, y, x1, y + ROW_H, title)
        sx0 = x0 + 150
        slot = (x1 - sx0) / 4
        for i, (kind, name, cap) in enumerate(its):
            cx = sx0 + slot * (i + 0.5)
            if kind == "k":
                knob(tab, name, cx - KCELL["Z"][0] / 2, y + 2, "Z", cap)
            elif kind == "t":
                toggle(tab, name, cx - BTN_W / 2, y + 22, cap, cap_size=11.5)
            elif kind == "pm":
                cell = 72 + 38
                rot(tab, name, cx - cell / 2, y + 2, ["M1", "M2", "P1", "P2", "D1", "D2"], 72, leg=13.0)
                silk(bg, cx, y + ROW_H - 9, cap, 11.5)
            else:
                cell = 76 + 38
                rot(tab, name, cx - cell / 2, y + 4, [str(k) for k in range(1, 17)], 76, leg=10.5)
                silk(bg, cx, y + ROW_H - 7, "SELECT", 11.5)
                silk(bg, cx + 95, y + 52, "1-4  NOTES", 10, colour=SILK_DIM, kind="medium", anchor="lm")
                silk(bg, cx + 95, y + 70, "5-16  SEQUENCES", 10, colour=SILK_DIM, kind="medium", anchor="lm")
        names = [n for _k, n, _c in its]
        for i, n in enumerate(names):
            tab.qlinks[13 + i - 4 * r] = C.index[n]
        bounds.append("%d %d %d %d" % (x0, y - 2, x1 - x0, ROW_H + 4))
    tab.qbounds = bounds


SETUP_COLS = [("MIDI CH", "MIDI Ch"), ("1  PITCH BENDER\n(VCO)", "Pitch Bend"), ("2  MOD WHEEL\n(PWM)", "Mod Wheel PWM"), ("3  AFTER TOUCH\n(VCF)", "Aftertouch VCF"),
              ("4  VELOCITY\n(VCA EG)", "Velocity"), ("5  AUTO\nGLIDE", "Auto Glide"), ("6  LEGATO", "Legato"), ("7  LFO WAVE\nMIDI CLOCK SYNC", "LFO Clock Sync")]


def build_setup(tab):
    use_big(True)
    bg = tab.bg
    tab.bank = "Column"
    pitch, y0 = 118, 80
    x_left, x_right = CHEEK + LBL_W, W - CHEEK
    cw = (x_right - x_left) / len(SETUP_COLS)
    d = ImageDraw.Draw(bg)
    for i, (cap, field) in enumerate(SETUP_COLS):
        for k, ln in enumerate(cap.split("\n")):
            n = len(cap.split("\n"))
            text(d, (x_left + i * cw + cw / 2, 62 + (k - (n - 1) / 2) * 14), ln, 11.5, SILK, anchor="mm", spacing=0.4)
    for ch in range(kChannels):
        y = y0 + ch * pitch
        rr(d, (CHEEK, y, x_right, y + pitch - 6), 7, fill=PANEL_HI + (255,), outline=(196, 196, 198, 230), width=1.3)
        text(d, (CHEEK + 34, y + 46), "CH", 14, SILK_DIM, anchor="mm", spacing=1.5)
        text(d, (CHEEK + 34, y + 70), str(ch + 1), 34, SILK, anchor="mm")
        for i, (cap, field) in enumerate(SETUP_COLS):
            cx = x_left + i * cw + cw / 2
            if field == "MIDI Ch":
                knob(tab, "Ch%d MIDI Ch" % (ch + 1), cx - KCELL["Z"][0] / 2, y - 12, "Z", " ")
            else:
                toggle(tab, "Ch%d %s" % (ch + 1, field), cx - BTN_W / 2, y + 26, "")
    for j, (cap, field) in enumerate(SETUP_COLS[:4]):
        for ch in range(kChannels):
            tab.qlinks[13 + j - 4 * ch] = C.index["Ch%d %s" % (ch + 1, field)]
    tab.qbounds = ["%d %d %d %d" % (x_left + j * cw + 4, y0 - 2, cw - 8, pitch * kChannels) for j in range(4)]


def page_buttons(img, b_on, label=None):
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
        text(d, ((bx0 + bx1) / 2, by1 - 11), label if (on and label) else cap, 14, SILK if on else SILK_DIM, anchor="mm", spacing=1.2)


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

    for nm in sorted(set(STRIP.values())):
        knob_strip(os.path.join(OUT, "knob_%s.png" % nm), KCELL[nm][2])
    for px in (64, 72, 76):
        knob_strip(os.path.join(OUT, "rot_%d.png" % px), px)
    push_button(os.path.join(OUT, "btl_on.png"), True, *BTN_L)
    push_button(os.path.join(OUT, "btl_off.png"), False, *BTN_L)

    tabs, qmaps, all_tabs = [], [], []
    builders = [("VCO", build_vco, 0, 0, "VCO", None), ("VCF/VCA", build_vcf, 1, 0, "VCF / VCA", None), ("EG/LFO", build_eg, 2, 0, "EG / LFO", None),
                ("FX", build_fx, 3, 0, "EFFECTS - ONE PER CHANNEL", None)]
    for pg in range(4):
        builders.append(("SEQ %d-%d" % (16 * pg + 1, 16 * pg + 16), (lambda t, pg=pg: build_seq(t, pg)), 4, pg, "SEQUENCER  %d - %d" % (16 * pg + 1, 16 * pg + 16), "SEQ %d-%d" % (16 * pg + 1, 16 * pg + 16)))
    builders.append(("SEQ CTRL", build_seq_ctrl, 4, 4, "SEQUENCER  CONTROLS", "SEQ CTRL"))
    builders += [("MASTER", build_master, 5, 0, "MASTER", None), ("SETUP", build_setup, 6, 0, "SETUP", None)]
    for name, fn, b, sub, header, label in builders:
        tab = Tab(name, b, header, sub)
        fn(tab)
        page_buttons(tab.bg, b, label)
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
        tabs.append(obj(("version", 1), ("tabName", tab.name), ("fnKeyIndex", tab.button), ("fnKeySubIndex", tab.sub), ("componentDefinition", root),
                        ("qlinkBoundsData", tab.qbounds)))
        qmaps.append(obj(("Tab", tab.button + 1), ("SubTab", tab.sub + 1), ("Bank Direction", tab.bank),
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
                s = img_of("knob_" + STRIP[extra])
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
        img.convert("RGB").save(os.path.join(PREVIEW, "%02d_%s.png" % (ti + 1, tab.name.replace("/", "_").replace(" ", "_"))))


if __name__ == "__main__":
    main()
