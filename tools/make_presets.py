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


# ======================================================================= expansion bank: 50 programs (append only)
N_BEFORE = len(PRESETS)


def solo(pr, keep):
    """Use only the channels in keep: the others get MIDI channel 16, so they never receive a note and don't take a voice."""
    for c in range(1, 5):
        if c not in keep:
            pr.ch(c, MIDI_Ch="16", Volume=0)
    return pr


# ---- four voices, polyphonic
Prog("PD Lad Strings").all(Wave="Saw", Cutoff=68, Resonance=14, VCF_EG_Int=22, VCF_LFO_Int=6, LFO_Speed=36, Attack=55, Decay=80, Sustain=100, Release=85, VCO_LFO_Int=3).ch(2, Tune=0.12, LFO_Speed=41).ch(3, Tune=-0.1, LFO_Speed=33).ch(4, Tune=0.07, LFO_Speed=47).spread()
Prog("PD Vox Humana").all(Wave="Square", Cutoff=56, Resonance=40, VCO_LFO_Int=-28, VCF_LFO_Int=10, LFO_Wave="Sine", LFO_Speed=38, Attack=45, Sustain=110, Release=70).ch(2, LFO_Speed=45).ch(3, LFO_Speed=52).ch(4, LFO_Speed=41).spread((-20, 20, -35, 35))
Prog("PD Brass Sect").all(Wave="Saw", Cutoff=34, Resonance=14, VCF_EG_Int=48, Attack=22, Decay=62, Sustain=82, Release=38, Track="100%").ch(2, Tune=0.08).ch(3, Tune=-0.08).spread((-30, -10, 10, 30))
Prog("PD Cathedral").ch(1, Wave="Sine", Octave="16'").ch(2, Wave="Triangle", Octave="8'").ch(3, Wave="Sine", Octave="4'").ch(4, Wave="Triangle", Octave="4'").all(Cutoff=127, VCA_Mode="Gate", Attack=15, Release=45, Sustain=127, Volume=90).spread((-45, -15, 15, 45))
Prog("PD Wobble Pad").all(Wave="Saw", Cutoff=40, Resonance=48, VCF_LFO_Int=52, LFO_Wave="Sine", LFO_Speed=34, Attack=70, Sustain=110, Release=80).ch(2, LFO_Speed=39).ch(3, LFO_Speed=44).ch(4, LFO_Speed=50).spread()
Prog("PD Dust Storm", Filter_Drive=95, Res_Comp=80).all(Wave="Noise", Cutoff=62, Resonance=92, Track="100%", VCF_LFO_Int=8, LFO_Wave="S&H", LFO_Speed=30, Attack=50, Sustain=120, Release=80).spread((-50, -18, 18, 50))
Prog("PD Chaos Choir").all(Wave="Saw", Cutoff=70, Resonance=20, Attack=40, Sustain=110, Release=70).ch([2, 3, 4], FM=-14, Octave="8'").ch(1, Octave="4'").ch([1, 3], Wave="Square").spread()
Prog("PD Drift Mach", Analog=127).all(Wave="Saw", Cutoff=58, Resonance=26, VCF_EG_Int=14, Attack=75, Sustain=105, Release=90, Glide=18, VCO_LFO_Int=5, LFO_Speed=22).ch(2, Octave="16'").ch(4, Octave="4'").spread()
# ---- three voices
Prog("3V Power Chord", "Mono 1").ch(1, Wave="Saw", Octave="16'", Cutoff=52, Resonance=18, VCF_EG_Int=28, Decay=70, Sustain=70, Release=40).ch(2, Wave="Saw", Octave="16'", Tune=7, Cutoff=52, Resonance=18, VCF_EG_Int=28, Decay=70, Sustain=70, Release=40).ch(3, Wave="Square", Octave="8'", Cutoff=52, Resonance=18, VCF_EG_Int=28, Decay=70, Sustain=70, Release=40)
solo(PRESETS[-1], [1, 2, 3]).spread((-25, 25, 0, 0))
Prog("3V Minor Stab", "Mono 1", Res_Comp=60).all(Wave="Saw", Octave="8'", Cutoff=45, Resonance=24, VCF_EG_Int=40, Decay=48, Sustain=0, Release=30, Track="100%").ch(2, Tune=3).ch(3, Tune=7)
solo(PRESETS[-1], [1, 2, 3]).spread((-30, 0, 30, 0))
Prog("3V Poly Trio").all(Wave="Triangle", Cutoff=85, Resonance=18, VCF_EG_Int=25, Attack=8, Decay=75, Sustain=60, Release=50, VCO_LFO_Int=2).ch(1, Wave="Square").ch(3, Wave="Saw").spread((-35, 0, 35, 0))
solo(PRESETS[-1], [1, 2, 3])
Prog("3V Bounce Trio", "Mono 2").all(Wave="Square", Octave="8'", Cutoff=60, Resonance=40, VCF_EG_Int=36, Decay=44, Sustain=0, Release=26).ch(2, Tune=0.2, Decay=50).ch(3, Tune=-0.2, Decay=56)
solo(PRESETS[-1], [1, 2, 3]).spread((-60, 0, 60, 0))
Prog("3V Sync Sweep", "Mono 1").ch(1, Wave="Square", Octave="8'", Cutoff=100).ch(2, Wave="Saw", Octave="8'", Sync="VCO", VCO_EG_Int=36, Cutoff=100, Decay=72, Sustain=60).ch(3, Wave="Saw", Octave="16'", Sync="VCO", VCO_EG_Int=22, Cutoff=90, Decay=80, Sustain=60, Tune=2)
solo(PRESETS[-1], [1, 2, 3]).spread((-20, 20, 0, 0))
Prog("3V Sub FM Growl", "Mono 1", Filter_Drive=50).ch(1, Wave="Sine", Octave="32'", Cutoff=127).ch(2, Wave="Saw", Octave="16'", FM=-30, Cutoff=48, Resonance=50, VCF_EG_Int=30, Decay=60, Sustain=50).ch(3, Wave="Square", Octave="16'", FM=36, Cutoff=45, Resonance=40, Decay=60, Sustain=50, Track="100%")
solo(PRESETS[-1], [1, 2, 3])
# ---- two voices
Prog("2V Sync Scream", "Mono 1").ch(1, Wave="Square", Octave="8'", Cutoff=127).ch(2, Wave="Saw", Octave="8'", Sync="VCO", VCO_EG_Int=45, Tune=3, Cutoff=110, Resonance=20, Decay=90, Sustain=80, Release=30, Glide=14)
solo(PRESETS[-1], [1, 2]).spread((-15, 15, 0, 0))
Prog("2V Detune Bass", "Mono 1").all(Wave="Saw", Octave="16'", Cutoff=44, Resonance=32, VCF_EG_Int=34, Decay=52, Sustain=50, Release=24, Track="100%").ch(2, Tune=0.14)
solo(PRESETS[-1], [1, 2]).spread((-40, 40, 0, 0))
Prog("2V FM Clang", "Mono 1").ch(1, Wave="Sine", Octave="8'", Cutoff=127, Decay=60, Sustain=20, Release=60).ch(2, Wave="Saw", Octave="8'", FM=-58, Tune=1.5, Cutoff=127, Decay=72, Sustain=10, Release=70)
solo(PRESETS[-1], [1, 2])
Prog("2V Filter Wow", "Mono 1").ch(1, Wave="Triangle", Octave="4'", Cutoff=127).ch(2, Wave="Saw", Octave="16'", FM=52, Cutoff=30, Resonance=66, VCF_EG_Int=36, Decay=70, Sustain=50, Track="100%", Glide=22)
solo(PRESETS[-1], [1, 2])
Prog("2V Ping Pong", "Mono 2").all(Wave="Triangle", Octave="8'", Cutoff=70, Resonance=30, VCF_EG_Int=38, Decay=50, Sustain=0, Release=44, VCO_EG_Int=-6).ch(1, Pan=-60).ch(2, Pan=60, Tune=0.05)
solo(PRESETS[-1], [1, 2])
Prog("2V Octave Fifth", "Mono 1").ch(1, Wave="Saw", Octave="8'", Cutoff=75, Resonance=22, Attack=8, Decay=80, Sustain=100, Release=40, VCF_EG_Int=18).ch(2, Wave="Square", Octave="4'", Tune=7, Cutoff=75, Resonance=22, Attack=8, Decay=80, Sustain=100, Release=40, VCF_EG_Int=18)
solo(PRESETS[-1], [1, 2]).spread((-30, 30, 0, 0))
# ---- one voice
Prog("1V Acid Squelch", "Mono 1", Filter_Drive=75, Res_Comp=70).ch(1, Wave="Saw", Octave="16'", Cutoff=28, Resonance=108, VCF_EG_Int=52, Decay=38, Sustain=0, Release=20, Glide=34, Auto_Glide=True, Track="50%")
solo(PRESETS[-1], [1])
Prog("1V Whistler", "Mono 1", Filter_Drive=5).ch(1, Wave="Noise", Octave="8'", Cutoff=50, Resonance=127, Track="100%", Attack=25, Sustain=127, Release=50, Glide=40, VCF_LFO_Int=3, LFO_Speed=60, Volume=118)
solo(PRESETS[-1], [1])
Prog("1V Noise Snare", "Mono 1", Filter_Drive=100).ch(1, Wave="Noise", Cutoff=96, Resonance=34, VCF_EG_Int=-30, Decay=50, Sustain=0, Release=34, Volume=127)
solo(PRESETS[-1], [1])
Prog("1V S&H Bleeps", "Mono 1").ch(1, Wave="Square", Octave="4'", Cutoff=84, Resonance=44, VCO_LFO_Int=34, LFO_Wave="S&H", LFO_Speed=88, Decay=42, Sustain=0, Release=30, VCF_LFO_Int=24)
solo(PRESETS[-1], [1])
Prog("1V PWM Strings", "Mono 1").ch(1, Wave="Square", Octave="8'", Cutoff=62, Resonance=24, VCO_LFO_Int=-40, LFO_Wave="Sine", LFO_Speed=30, Attack=48, Decay=80, Sustain=110, Release=70)
solo(PRESETS[-1], [1])
Prog("1V Laser Gun", "Mono 1").ch(1, Wave="Saw", Octave="4'", VCO_EG_Int=-63, Cutoff=100, Resonance=60, VCF_EG_Int=-30, Decay=50, Sustain=0, Release=26)
solo(PRESETS[-1], [1])
Prog("1V Boom Kick", "Mono 1").ch(1, Wave="Sine", Octave="32'", VCO_EG_Int=48, Cutoff=100, Resonance=10, VCA_Mode="EG", Decay=52, Sustain=0, Release=30, Track="0%", Volume=127)
solo(PRESETS[-1], [1])
Prog("1V Sub Press", "Mono 1").ch(1, Wave="Sine", Octave="32'", Cutoff=127, Attack=10, Sustain=127, Release=40, Volume=127)
solo(PRESETS[-1], [1])
# ---- crazy: all four channels cross-modulating
Prog("CZ FM Spiral", "Mono 1").ch(1, Wave="Sine", Octave="8'", Cutoff=127, Decay=90, Sustain=40).ch(2, Wave="Sine", Octave="8'", FM=-24, Tune=0.03, Cutoff=127, Decay=80, Sustain=40).ch(3, Wave="Sine", Octave="4'", FM=-34, Cutoff=127, Decay=70, Sustain=30).ch(4, Wave="Sine", Octave="8'", FM=-44, Tune=-0.05, Cutoff=127, Decay=96, Sustain=40, Release=70, Volume=127).ch([1, 2, 3], Volume=0)
Prog("CZ Filter Fdbk", "Mono 1", Filter_Drive=60, Res_Comp=40).ch(1, Wave="Saw", Octave="4'", Cutoff=127, Volume=0).ch(2, Wave="Saw", Octave="16'", FM=30, Cutoff=35, Resonance=70, Track="100%", Decay=60, Sustain=50, Volume=0).ch(3, Wave="Saw", Octave="16'", FM=46, Cutoff=32, Resonance=76, Track="100%", Decay=70, Sustain=50, Volume=0).ch(4, Wave="Square", Octave="16'", FM=58, Cutoff=30, Resonance=82, Track="100%", Decay=80, Sustain=60, Release=50, Volume=127)
Prog("CZ Sync Cascade", "Mono 1").ch(1, Wave="Square", Octave="8'", Cutoff=127, Volume=0).ch(2, Wave="Saw", Octave="8'", Sync="VCO", Tune=2.5, VCO_EG_Int=40, Decay=70, Sustain=40, Cutoff=127, Volume=0).ch(3, Wave="Saw", Octave="8'", Sync="VCO", Tune=-3.1, VCO_EG_Int=-30, Decay=60, Sustain=40, Cutoff=127, Volume=0).ch(4, Wave="Saw", Octave="16'", Sync="VCO", Tune=4.4, VCO_EG_Int=50, Decay=85, Sustain=50, Release=40, Cutoff=100, Resonance=20, Volume=127)
Prog("CZ LFO Phase", "Mono 1").all(Wave="Saw", Octave="8'", Cutoff=34, Resonance=56, VCF_LFO_Int=68, LFO_Wave="Sine", LFO_Speed=42, Attack=30, Sustain=110, Release=70).ch([2, 3, 4], Sync="LFO", LFO_Speed=32).ch(2, Tune=0.1).ch(3, Tune=-0.1).spread((-55, -20, 20, 55))
Prog("CZ Alien Choir").ch(1, Wave="Noise", Cutoff=60, Resonance=100, Track="100%").ch(2, Wave="Square", Cutoff=50, Resonance=80, VCO_LFO_Int=-34).ch(3, Wave="Saw", Cutoff=44, Resonance=88, VCF_LFO_Int=40).ch(4, Wave="Triangle", Cutoff=70, Resonance=70, VCO_LFO_Int=12).all(LFO_Wave="S&H", LFO_Speed=26, Attack=60, Sustain=110, Release=80, VCF_LFO_Int=20).spread((-50, -15, 15, 50))
Prog("CZ Siren Wars", "Mono 1").all(Wave="Square", Octave="8'", Cutoff=88, Resonance=30, VCO_LFO_Int=63, LFO_Wave="Saw", Sustain=127, Attack=10, Release=60).ch(1, LFO_Speed=40).ch(2, LFO_Speed=52, Octave="4'").ch(3, LFO_Speed=33, Octave="16'").ch(4, LFO_Speed=61, Glide=50).spread()
Prog("CZ Wall Of Saw", "Mono 1", Analog=127).all(Wave="Saw", Cutoff=76, Resonance=16, VCF_EG_Int=16, Decay=90, Sustain=90, Release=60).ch(1, Tune=-0.35).ch(2, Tune=-0.1, Octave="16'").ch(3, Tune=0.12, Octave="4'").ch(4, Tune=0.4).spread((-60, -25, 25, 60))
Prog("CZ 4 Whistlers", "Mono 1", Filter_Drive=5).all(Wave="Noise", Resonance=127, Track="100%", Sustain=127, Attack=20, Release=60, Volume=88).ch(1, Cutoff=44).ch(2, Cutoff=58).ch(3, Cutoff=66).ch(4, Cutoff=79).spread()
Prog("CZ Everything", "Mono 1", Filter_Drive=45, Res_Comp=30).ch(1, Wave="Square", Octave="8'", Cutoff=100, VCO_LFO_Int=-20, LFO_Wave="Sine", LFO_Speed=60, Volume=0).ch(2, Wave="Saw", Octave="8'", Sync="VCO", FM=-24, VCO_EG_Int=30, VCO_LFO_Int=16, LFO_Wave="S&H", LFO_Speed=70, Cutoff=60, Resonance=60, VCF_EG_Int=40, VCF_LFO_Int=30, Decay=70, Sustain=40, Volume=0).ch(3, Wave="Triangle", Octave="16'", FM=40, Glide=30, Cutoff=50, Resonance=70, VCF_LFO_Int=50, LFO_Speed=45, Decay=80, Sustain=60, Volume=0).ch(4, Wave="Saw", Octave="16'", Sync="VCO", FM=-40, VCO_EG_Int=-22, Cutoff=45, Resonance=84, VCF_EG_Int=-30, VCF_LFO_Int=40, LFO_Wave="Saw", LFO_Speed=35, Decay=90, Sustain=50, Release=60, Volume=127)
Prog("CZ Robot Voice", "Mono 1").ch(1, Wave="Square", Octave="16'", Cutoff=44, Resonance=96, VCO_LFO_Int=-48, LFO_Speed=80).ch(2, Wave="Saw", Octave="16'", Tune=0.5, Cutoff=60, Resonance=92, VCF_LFO_Int=60, LFO_Wave="S&H", LFO_Speed=62).ch(3, Wave="Noise", Cutoff=70, Resonance=80, Track="100%", Volume=60).ch(4, Wave="Triangle", Octave="8'", FM=-20, Cutoff=60, Resonance=60).all(Attack=5, Sustain=110, Release=24).spread((-40, 40, -15, 15))
Prog("CZ Metal Gong", "Mono 1").ch(1, Wave="Sine", Octave="8'", Tune=0, Cutoff=127, Volume=0).ch(2, Wave="Sine", Octave="8'", Tune=3.3, FM=-30, Cutoff=127, Volume=0, Decay=110, Sustain=0, Release=100).ch(3, Wave="Sine", Octave="4'", Tune=-5.7, FM=-40, Cutoff=127, Volume=0, Decay=118, Sustain=0, Release=105).ch(4, Wave="Sine", Octave="8'", Tune=6.1, FM=-52, Cutoff=127, Decay=124, Sustain=0, Release=110, Volume=127)
Prog("CZ Alien Bed", "Mono 1", Analog=110).all(Wave="Saw", Octave="32'", Cutoff=34, Resonance=66, VCF_LFO_Int=58, LFO_Wave="S&H", LFO_Speed=12, Attack=105, Sustain=127, Release=110).ch(2, Octave="16'", Sync="LFO", LFO_Speed=20).ch(3, Wave="Square", Octave="16'", Sync="LFO", LFO_Speed=60).ch(4, Wave="Triangle", Octave="8'", Sync="LFO", LFO_Speed=100).spread()
Prog("CZ Pitch Dive").all(Wave="Triangle", Octave="8'", VCO_EG_Int=-63, Cutoff=100, Resonance=44, Sustain=0, Release=34).ch(1, Decay=44).ch(2, Decay=54).ch(3, Decay=64).ch(4, Decay=74).spread((-40, -14, 14, 40))
Prog("CZ Spec Rain").all(Wave="Sine", Octave="4'", VCO_LFO_Int=63, LFO_Wave="S&H", Cutoff=110, Decay=62, Sustain=0, Release=60, Attack=0).ch(1, LFO_Speed=70).ch(2, LFO_Speed=82).ch(3, LFO_Speed=94).ch(4, LFO_Speed=105).spread((-60, -20, 20, 60))
Prog("CZ Gated Rave", "Mono 1", Int_Clock=True, Tempo=132).all(Wave="Saw", Octave="8'", Cutoff=26, Resonance=70, VCF_LFO_Int=100, LFO_Wave="Square", LFO_Clock_Sync=True, Sustain=127, Attack=0, Release=24).ch(1, LFO_Speed=60).ch(2, LFO_Speed=70, Tune=0.12).ch(3, LFO_Speed=82, Octave="16'").ch(4, LFO_Speed=94, Octave="4'").spread()
Prog("CZ Duo Duel", "Duo 1").ch(1, Wave="Square", Octave="8'", Cutoff=110).ch(2, Wave="Saw", Octave="8'", Sync="VCO", VCO_EG_Int=36, Cutoff=100, Resonance=24, Decay=80, Sustain=70).ch(3, Wave="Sine", Octave="16'", Cutoff=127).ch(4, Wave="Saw", Octave="16'", FM=-34, Cutoff=48, Resonance=40, VCF_EG_Int=34, Decay=60, Sustain=40).spread((-40, -10, 10, 40))
Prog("CZ Wasp Swarm", "Mono 1", Analog=120).ch(1, Wave="Saw", Octave="8'", Cutoff=72, Resonance=50, VCF_LFO_Int=30, LFO_Wave="Saw", LFO_Speed=84).ch(2, Wave="Saw", Octave="8'", Sync="VCO", Tune=1.9, VCO_LFO_Int=24, LFO_Wave="Sine", LFO_Speed=77, Cutoff=70, Resonance=52).ch(3, Wave="Square", Octave="8'", Tune=-0.3, VCO_LFO_Int=-40, LFO_Speed=91, Cutoff=66, Resonance=46).ch(4, Wave="Saw", Octave="4'", Sync="VCO", Tune=-2.2, FM=-16, Cutoff=74, Resonance=44).all(Attack=12, Sustain=110, Release=36).spread((-50, 50, -25, 25))
Prog("CZ Tidal Drone", "Mono 1", Analog=100).ch(1, Wave="Sine", Octave="32'", Cutoff=127, VCO_LFO_Int=6, LFO_Speed=8).ch(2, Wave="Triangle", Octave="16'", Tune=0.03, FM=-8, Cutoff=100, VCO_LFO_Int=8, LFO_Speed=11).ch(3, Wave="Saw", Octave="16'", Cutoff=26, Resonance=72, VCF_LFO_Int=70, LFO_Wave="Sine", LFO_Speed=6).ch(4, Wave="Noise", Cutoff=48, Resonance=96, Track="100%", VCF_LFO_Int=40, LFO_Wave="Sine", LFO_Speed=9, Volume=70).all(Attack=110, Sustain=127, Release=115).spread((-50, -15, 15, 50))
# ---- built-in sequences (press a channel's TRIG: see SELECT)
Prog("SQ Pulse Mach", "Mono 1", Int_Clock=True, Tempo=124, Select=5).all(Wave="Square", Octave="16'", Cutoff=38, Resonance=62, VCF_EG_Int=44, Decay=44, Sustain=0, Release=22, Track="50%").ch([2, 3, 4], Volume=0).ch(1, Volume=127)
Prog("SQ Acid Arp", "Mono 1", Int_Clock=True, Tempo=138, Select=7, Filter_Drive=70, Res_Comp=60).ch(1, Wave="Saw", Octave="16'", Cutoff=30, Resonance=100, VCF_EG_Int=50, Decay=36, Sustain=0, Release=18, Glide=20).ch([2, 3, 4], Volume=0)
Prog("SQ Oct Bounce", "Mono 1", Int_Clock=True, Tempo=118, Select=11).all(Wave="Saw", Octave="8'", Cutoff=50, Resonance=44, VCF_EG_Int=40, Decay=40, Sustain=0, Release=20).ch(2, Wave="Square", Octave="16'").ch([3, 4], Volume=0).spread((-30, 30, 0, 0))
Prog("SQ Fifths FM", "Mono 1", Int_Clock=True, Tempo=110, Select=13).ch(1, Wave="Sine", Octave="8'", Cutoff=127, Volume=0).ch(2, Wave="Sine", Octave="8'", FM=-26, Cutoff=127, Decay=58, Sustain=0, Release=44, Volume=127).ch([3, 4], Volume=0)

assert len(PRESETS) - N_BEFORE == 50, len(PRESETS) - N_BEFORE
assert len({p.name for p in PRESETS}) == len(PRESETS), "duplicate program name"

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
