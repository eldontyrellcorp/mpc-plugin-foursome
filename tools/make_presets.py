#!/usr/bin/env python3
"""make_presets.py - Foursome's factory programs.

    python3 tools/make_presets.py          (after a native build: it reads build/params.json)

Writes src/presets_gen.h: (parameter name, plain value) pairs applied on top of the defaults. Choices are
written by name and checked against build/params.json, so a typo fails loudly. If build/levels.json exists
(written by tests/preset_levels) each program's master Volume is nudged towards a common loudness.

Prefixes: PD pads, ST stacks and basses, LD leads, FM frequency modulation, PC percussion, FX effects.
"""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
params = json.load(open(os.path.join(ROOT, "build", "params.json")))["params"]
BY = {p["name"]: p for p in params}
PRESETS = []
LEVELS = {}
if os.path.isfile(os.path.join(ROOT, "build", "levels.json")):
    LEVELS = json.load(open(os.path.join(ROOT, "build", "levels.json")))
TARGET_RMS = 0.14


class Prog:
    def __init__(self, name, mode="Poly 1", **glob):
        assert len(name) <= 16, name
        self.name, self.v = name, {"Playmode": mode}
        for k, val in glob.items():
            self.v[k.replace("_", " ")] = val
        PRESETS.append(self)

    def ch(self, which, **kw):
        for c in ([which] if isinstance(which, int) else which):
            for k, val in kw.items():
                self.v["Ch%d %s" % (c, k.replace("_", " "))] = val
        return self

    def all(self, **kw):
        return self.ch([1, 2, 3, 4], **kw)

    def spread(self, amounts=(-40, -14, 14, 40)):
        for c, a in enumerate(amounts, 1):
            self.v["Ch%d Pan" % c] = a
        return self


def plain(n, v):
    if n not in BY:
        raise SystemExit("unknown parameter %r" % n)
    if isinstance(v, bool):
        return 1.0 if v else 0.0
    if isinstance(v, str):
        ch = BY[n].get("choices") or []
        if v not in ch:
            raise SystemExit("%s: %r not in %r" % (n, v, ch))
        return float(ch.index(v))
    return float(v)


# ---- pads (polyphonic)
Prog("Init")
Prog("PD Warm Saw").all(Wave="Saw", Cutoff=62, Resonance=22, VCF_EG_Int=18, Attack=50, Decay=80, Sustain=95, Release=80, VCO_LFO_Int=4, LFO_Speed=40).spread((-30, -10, 10, 30)).ch(2, Tune=0.25).ch(3, Tune=-0.2)
Prog("PD Glass Tri").all(Wave="Triangle", Octave="4'", Cutoff=100, Resonance=10, Attack=60, Sustain=100, Release=90, Pan=0).spread().ch([2, 4], Octave="8'")
Prog("PD Pulse Choir").all(Wave="Square", Cutoff=58, Resonance=28, VCO_LFO_Int=-30, LFO_Speed=45, Attack=70, Sustain=100, Release=85).ch([2, 4], LFO_Speed=52).spread()
Prog("PD Slow Swell").all(Wave="Saw", Cutoff=30, Resonance=30, VCF_EG_Int=40, Attack=95, Decay=100, Sustain=70, Release=100, Track="100%").spread((-45, -15, 15, 45))
Prog("PD Dark Drone", "Mono 1").all(Wave="Saw", Octave="32'", Cutoff=44, Resonance=35, VCF_LFO_Int=14, LFO_Speed=20, Attack=40, Sustain=127, Release=90).ch(2, Octave="16'", Tune=0.4).ch(3, Wave="Square", Octave="16'").ch(4, Wave="Triangle").spread()
# ---- stacks and basses (mono)
Prog("ST Fat Unison", "Mono 1").all(Wave="Saw", Cutoff=80, Resonance=15, VCF_EG_Int=25, Decay=70, Sustain=70, Release=40).ch(1, Tune=-0.18).ch(2, Tune=0.11).ch(3, Tune=-0.07).ch(4, Tune=0.2).spread((-50, -20, 20, 50), )
Prog("ST Sub + Saw", "Mono 1").ch(1, Wave="Sine", Octave="32'", Cutoff=127, Sustain=127, Release=25).ch(2, Wave="Saw", Octave="16'", Cutoff=50, Resonance=45, VCF_EG_Int=30, Decay=60, Sustain=40, Release=25).ch([3, 4], Volume=0)
Prog("ST Acid Ladder", "Mono 1", Filter_Drive=70, Res_Comp=75).all(Volume=0).ch(1, Wave="Saw", Octave="16'", Cutoff=34, Resonance=105, VCF_EG_Int=45, Decay=40, Sustain=0, Release=20, Track="50%", Glide=30, Auto_Glide=True, Volume=127)
Prog("ST Square Bass", "Mono 1").all(Volume=0).ch(1, Wave="Square", Octave="16'", Cutoff=40, Resonance=40, VCF_EG_Int=40, VCO_LFO_Int=-15, LFO_Speed=35, Decay=55, Sustain=50, Release=25, Volume=127)
Prog("ST Sync Bass", "Mono 1").ch([1, 2], Wave="Saw", Octave="16'", Cutoff=60, Resonance=25, VCF_EG_Int=30, Decay=60, Sustain=60).ch(2, Sync="VCO", Tune=7, VCO_EG_Int=14, Octave="8'", Volume=127).ch(1, Volume=0).ch([3, 4], Volume=0)
Prog("ST Moog Bass", "Mono 1", Filter_Drive=55, Res_Comp=30).all(Volume=0).ch(1, Wave="Saw", Octave="16'", Cutoff=45, Resonance=55, VCF_EG_Int=38, Decay=50, Sustain=35, Release=30, Track="100%", Volume=127).ch(2, Wave="Square", Octave="32'", Cutoff=40, Resonance=0, Volume=90, Decay=50, Sustain=60)
Prog("ST Wide Pluck", "Mono 2").all(Wave="Saw", Cutoff=62, Resonance=45, VCF_EG_Int=40, Decay=62, Sustain=0, Release=40, Track="100%").spread((-55, 55, -20, 20))
# ---- leads
Prog("LD Sync Lead", "Mono 1").all(Volume=0).ch(1, Wave="Square", Octave="8'", Volume=0).ch(2, Wave="Saw", Octave="8'", Sync="VCO", Tune=5, VCO_EG_Int=18, Cutoff=100, Resonance=20, Decay=80, Sustain=100, Release=40, Glide=20, Volume=127)
Prog("LD Brass Duo", "Duo 1").all(Wave="Saw", Cutoff=45, Resonance=18, VCF_EG_Int=38, Attack=20, Decay=70, Sustain=80, Release=35).ch([1, 3], Tune=0.1).ch([2, 4], Tune=-0.1).spread((-30, 30, -30, 30))
Prog("LD Duo Poly", "Duo 2").all(Wave="Square", Cutoff=70, Resonance=25, VCF_EG_Int=20, Decay=80, Sustain=85, Release=45).spread((-25, 25, -25, 25))
Prog("LD Glide Saw", "Mono 1").all(Wave="Saw", Cutoff=88, Resonance=30, Glide=45, Auto_Glide=True, Decay=90, Sustain=100, Release=45, VCO_LFO_Int=6, LFO_Speed=60).ch(2, Tune=0.15).ch(3, Tune=-0.15).ch(4, Volume=0)
# ---- FM
Prog("FM Bell", "Mono 1").ch(1, Wave="Sine", Octave="4'", Cutoff=127, Decay=75, Sustain=0, Release=70, Volume=0).ch(2, Wave="Sine", Octave="8'", FM=-36, Cutoff=127, Decay=95, Sustain=0, Release=80, Volume=127).ch([3, 4], Volume=0)
Prog("FM Metal Bass", "Mono 1").ch(1, Wave="Square", Octave="16'", Cutoff=127, Decay=55, Sustain=40, Volume=0).ch(2, Wave="Sine", Octave="16'", FM=-52, Cutoff=100, Decay=60, Sustain=60, Release=30, Volume=127).ch([3, 4], Volume=0)
Prog("FM Filter Mod", "Mono 1").ch(1, Wave="Saw", Octave="4'", Cutoff=127, Volume=0).ch(2, Wave="Saw", Octave="16'", Cutoff=35, Resonance=70, FM=40, Track="100%", Decay=60, Sustain=60, Volume=127).ch([3, 4], Volume=0)
Prog("FM Chain", "Mono 1").ch(1, Wave="Sine", Octave="4'", Volume=0).ch(2, Wave="Sine", Octave="8'", FM=-20, Volume=0).ch(3, Wave="Sine", Octave="8'", FM=-30, Volume=0, Decay=80, Sustain=40).ch(4, Wave="Sine", Octave="16'", FM=-28, Volume=127, Decay=85, Sustain=40, Release=50)
# ---- percussion and effects
Prog("PC Zap Kick", "Mono 1").all(Volume=0).ch(1, Wave="Sine", Octave="32'", VCO_EG_Int=40, Cutoff=127, Decay=45, Sustain=0, Release=20, Volume=127, VCA_Mode="EG", Track="0%")
Prog("PC Noise Hat", "Mono 1").all(Volume=0).ch(1, Wave="Noise", Cutoff=110, Resonance=20, VCF_EG_Int=-10, Decay=48, Sustain=0, Release=30, Volume=127)
Prog("PC Tom Poly").all(Wave="Sine", Octave="16'", VCO_EG_Int=22, Cutoff=127, Decay=58, Sustain=0, Release=30).spread((-30, -10, 10, 30))
Prog("FX Laser", "Mono 1").all(Volume=0).ch(1, Wave="Saw", Octave="4'", VCO_EG_Int=-60, Cutoff=90, Resonance=50, Decay=72, Sustain=0, Release=40, Volume=127)
Prog("FX Whistle", "Mono 1", Filter_Drive=10, Analog=40).all(Volume=0).ch(1, Wave="Noise", Cutoff=55, Resonance=127, Track="100%", Decay=100, Sustain=127, Release=40, Volume=120, VCF_EG_Int=0)
Prog("FX S&H Random", "Mono 1").all(Volume=0).ch(1, Wave="Square", Cutoff=60, Resonance=50, VCO_LFO_Int=24, VCF_LFO_Int=70, LFO_Wave="S&H", LFO_Speed=82, Decay=80, Sustain=100, Volume=127)
Prog("FX Tape Wobble").all(Wave="Saw", Cutoff=65, Resonance=15, VCO_LFO_Int=10, LFO_Speed=26, Attack=30, Sustain=100, Release=60).ch(2, LFO_Speed=31).spread()
Prog("FX Sci-Fi Sweep", "Mono 1").all(Wave="Saw", Cutoff=30, Resonance=85, VCF_LFO_Int=100, LFO_Wave="Saw", LFO_Speed=30, Attack=60, Sustain=100, Release=70).ch(2, Sync="LFO", LFO_Speed=60).ch(3, Sync="LFO", LFO_Speed=100).ch(4, Sync="LFO", LFO_Speed=127).spread()
Prog("FX Clock Gate", "Mono 1").all(Wave="Saw", Cutoff=70, Resonance=25, Attack=0, Sustain=127, VCA_Mode="On", VCO_LFO_Int=0, VCF_LFO_Int=80, LFO_Wave="Square", LFO_Clock_Sync=True, LFO_Speed=100).ch(2, LFO_Speed=80).ch(3, LFO_Speed=60).ch(4, LFO_Speed=45).spread()

out = ["// generated by tools/make_presets.py - do not edit", "#pragma once",
       "struct PresetValue { const char* name; float value; };",
       "struct PresetDef { const char* name; int count; const PresetValue* values; };"]
for i, pr in enumerate(PRESETS):
    v = dict(pr.v)
    r = LEVELS.get(pr.name)
    if r and r > 1e-4:
        vol = float(v.get("Volume", 100.0))
        v["Volume"] = max(40.0, min(127.0, vol * (TARGET_RMS / r) ** 0.5))
    vals = [(k, plain(k, x)) for k, x in v.items()]
    out.append("static const PresetValue kP%03d[] = { %s };" % (i, ", ".join('{ "%s", %.4ff }' % x for x in vals)))
out.append("static const PresetDef kPresets[] = {")
for i, pr in enumerate(PRESETS):
    out.append('    { "%s", %d, kP%03d },' % (pr.name, len(pr.v) + (1 if LEVELS.get(pr.name) and "Volume" not in pr.v else 0), i))
out.append("};")
out.append("static constexpr int kNumPresets = %d;" % len(PRESETS))
open(os.path.join(ROOT, "src", "presets_gen.h"), "w").write("\n".join(out) + "\n")
print("%d programs%s" % (len(PRESETS), " (levels applied)" if LEVELS else ""))
