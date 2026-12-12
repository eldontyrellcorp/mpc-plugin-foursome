#!/usr/bin/env python3
"""make_presets.py - Foursome's factory programs.

    python3 tools/make_presets.py          (after a native build: it reads build/params.json)

Writes src/presets_gen.h: (parameter name, plain value) pairs applied on top of the defaults. Choices are
written by name and checked against build/params.json, so a typo fails loudly. If build/levels.json exists
(written by tests/preset_levels) each program's master Volume is nudged towards a common loudness.

The programs are written in musical units (Hz, octaves, seconds, semitones) through the helpers below, so a value
reads as what it does. Each channel has its own effect; the same one is set on every channel a program plays.

Prefixes: PD pads, ST stacks and basses, LD leads, FM frequency modulation, PC percussion, FX effects, 3V / 2V / 1V the
number of voices, CZ crazy, SQ the step sequencer. The first 80 keep their place; new programs only go at the end.
"""
import json
import math
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
params = json.load(open(os.path.join(ROOT, "build", "params.json")))["params"]
BY = {p["name"]: p for p in params}
PRESETS = []
LEVELS = {}
if os.path.isfile(os.path.join(ROOT, "build", "levels.json")):
    LEVELS = json.load(open(os.path.join(ROOT, "build", "levels.json")))
TARGET_RMS = 0.14

# ---- units: what a knob position means (the engine's laws) --------------------------------------------------------
def CUT(hz): return round(127 * math.log2(hz / 16.0) / 9.97)                   # 16 Hz .. 16 kHz
def ATK(s): return round(127 * math.log(max(s, 0.0005) / 0.0005) / math.log(10000))          # 0.5 ms .. 5 s
def DEC(s): return round(127 * math.log(max(s, 0.002) / 0.002) / math.log(5000))             # 2 ms .. 10 s (decay and release)
def LFO(hz): return round(127 * math.log(hz / 0.05) / math.log(5000))           # 0.05 .. 250 Hz
def EG(octs): return round(63 * octs / 6.0)                                      # VCF EG Int: octaves at full envelope (+-6)
def LFOF(octs): return round(127 * octs / 4.0)                                   # VCF LFO Int: octaves (0..4)
def VEG(st): return round(63 * st / 36.0)                                        # VCO EG Int: semitones (+-36)
def VIB(st): return round(63 * math.sqrt(st / 12.0))                             # VCO LFO Int, vibrato: semitones (0..12)
def PWM(d): return -round(63 * d / 0.7)                                          # VCO LFO Int below 0: pulse-width swing (0..0.7)
def FMP(st): return -round(63 * math.sqrt(st / 24.0))                           # FM, pitch: semitones per unit of the modulator
def FMF(octs): return round(63 * octs / 3.0)                                     # FM, filter: octaves (0..3)

FXN = ["Off", "Chorus", "Ensemble", "Flanger", "Phaser", "Delay", "Ping-Pong", "Hall", "Plate", "Room", "Drive",
       "Deep Verb", "Ambience", "Vintage Room", "Chamber", "Rich Plate", "Gated Verb", "Reverse Verb",
       "Chorus Verb", "Delay Verb", "Flange Verb", "Mod Dly Verb", "3-Tap Delay", "4-Tap Delay", "Tape Echo", "Decimator Dly",
       "Dimension", "Mood Filter", "Dual Pitch", "Vintage Pitch", "Rotary", "EQ", "Enhancer", "Compressor", "Multi Dist",
       "Amp", "Stereo Width", "Auto Pan", "Noise Gate"]
DIVN = ["1/32", "1/16T", "1/16", "1/8T", "1/16D", "1/8", "1/4T", "1/8D", "1/4", "1/2T", "1/4D", "1/2"]
def DIV(n): return round((DIVN.index(n) + 0.5) / 12 * 100)                       # a delay's note value, as P1
def DECAY(s, t="Hall"):                                                         # a reverb's decay, as P1
    base = {"Hall": 0.6, "Plate": 0.6, "Room": 0.3, "Deep Verb": 1.0, "Ambience": 0.2, "Rich Plate": 0.8, "Chamber": 0.4, "Chorus Verb": 0.4}[t]
    span = {"Hall": 16, "Plate": 16, "Room": 12, "Deep Verb": 20, "Ambience": 8, "Rich Plate": 15, "Chamber": 10, "Chorus Verb": 10}[t]
    return max(0, min(100, round(100 * math.log(max(s, base) / base) / math.log(span))))

NOTES = {"C": 0, "C#": 1, "D": 2, "D#": 3, "E": 4, "F": 5, "F#": 6, "G": 7, "G#": 8, "A": 9, "A#": 10, "B": 11}
def step(tok):                                                                  # a sequencer step: ".", "-" or a note name
    if tok == ".": return 0
    if tok == "-": return 1
    n = tok.rstrip("-0123456789")
    return 2 + NOTES[n] + 12 * (int(tok[len(n):]) + 1)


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

    def fx(self, which, name, mix=30, p1=50, p2=50):
        return self.ch(which, FX_Type=FXN.index(name), FX_Mix=mix, FX_P1=p1, FX_P2=p2)

    def mute(self, which):                      # a channel that takes no part: no notes reach it
        return self.ch(which, MIDI_Ch="16", Volume=0)

    def seq(self, text, div="1/16", gate=50, at_key=True, swing=50, **kw):
        toks = text.split()
        for k, t in enumerate(toks[:64]):
            self.v["Step %d" % (k + 1)] = step(t)
        for k in range(len(toks), min(64, len(toks) + 0)):
            pass
        self.v.update({"Seq Play": True, "Seq At Play": not at_key, "Seq Length": len(toks), "Seq Div": DIVN_SEQ.index(div),
                       "Seq Gate": gate, "Seq Swing": swing})
        for k, val in kw.items():
            self.v["Seq " + k.replace("_", " ")] = val
        return self


DIVN_SEQ = ["1/32", "1/16T", "1/32D", "1/16", "1/8T", "1/16D", "1/8", "1/4T", "1/8D", "1/4", "1/2T", "1/4D", "1/2", "1/1T", "1/2D", "1/1"]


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


# ======================================================================= the programs
CH = [1, 2, 3, 4]

# ---- 0-29: the original thirty, rewritten
Prog("Init")

Prog("PD Warm Saw").all(Wave="Saw", Octave="8'", Cutoff=CUT(1500), Resonance=20, VCF_EG_Int=EG(1.2), Attack=ATK(0.25), Decay=DEC(1.2), Sustain=100, Release=DEC(0.9),
                        VCF_LFO_Int=LFOF(0.25), LFO_Speed=LFO(0.35), Track="50%").ch(2, Tune=0.12).ch(3, Tune=-0.1).ch(4, Tune=0.06).spread((-35, -12, 12, 35)).fx(CH, "Chorus", 42, 22, 55)
Prog("PD Glass Tri").all(Wave="Triangle", Cutoff=CUT(7000), Resonance=6, Attack=ATK(0.12), Decay=DEC(1.0), Sustain=110, Release=DEC(1.4), VCF_EG_Int=EG(0.5)).ch([1, 3], Octave="4'").ch([2, 4], Octave="8'") \
    .spread((-45, -15, 15, 45)).fx(CH, "Plate", 30, DECAY(3, "Plate"), 62)
Prog("PD Pulse Choir").all(Wave="Square", Cutoff=CUT(2200), Resonance=22, VCF_EG_Int=EG(0.8), VCO_LFO_Int=PWM(0.35), LFO_Wave="Sine", Attack=ATK(0.15), Sustain=105, Release=DEC(0.8)) \
    .ch(1, LFO_Speed=LFO(0.31)).ch(2, LFO_Speed=LFO(0.37)).ch(3, LFO_Speed=LFO(0.43)).ch(4, LFO_Speed=LFO(0.5)).spread((-40, -14, 14, 40)).fx(CH, "Ensemble", 45, 30, 60)
Prog("PD Slow Swell").all(Wave="Saw", Octave="8'", Cutoff=CUT(500), Resonance=28, VCF_EG_Int=EG(3.2), Attack=ATK(1.6), Decay=DEC(3), Sustain=85, Release=DEC(2.5), Track="100%") \
    .ch([2, 4], Octave="16'").ch(3, Tune=-0.12).spread((-50, -18, 18, 50)).fx(CH, "Chorus Verb", 35, DECAY(3, "Chorus Verb"), 50)
Prog("PD Dark Drone", "Mono 1").ch(1, Wave="Saw", Octave="16'", Cutoff=CUT(420), Resonance=30).ch(2, Wave="Saw", Octave="16'", Tune=0.1, Cutoff=CUT(520), Resonance=26) \
    .ch(3, Wave="Triangle", Octave="8'", Cutoff=CUT(900)).ch(4, Wave="Sine", Octave="32'", Cutoff=CUT(2000)).all(VCF_LFO_Int=LFOF(1.0), LFO_Speed=LFO(0.12), Attack=ATK(1.2), Sustain=127, Release=DEC(2.5)) \
    .spread((-45, -15, 15, 45)).fx([1, 3], "Deep Verb", 38, DECAY(5, "Deep Verb"), 40)
Prog("ST Fat Unison", "Mono 1").all(Wave="Saw", Octave="8'", Cutoff=CUT(2400), Resonance=18, VCF_EG_Int=EG(1.5), Attack=ATK(0.004), Decay=DEC(0.5), Sustain=80, Release=DEC(0.25), Track="50%") \
    .ch(1, Tune=-0.2).ch(2, Tune=-0.07).ch(3, Tune=0.07).ch(4, Tune=0.2).spread((-60, -20, 20, 60)).fx(2, "Plate", 14, DECAY(1.5, "Plate"), 55)
Prog("ST Sub + Saw", "Mono 1").ch(1, Wave="Sine", Octave="32'", Cutoff=127, Sustain=127, Release=DEC(0.15)).ch(2, Wave="Saw", Octave="16'", Cutoff=CUT(450), Resonance=28, VCF_EG_Int=EG(2.5), Decay=DEC(0.3), Sustain=45, Release=DEC(0.15), Track="100%") \
    .ch(3, Wave="Square", Octave="8'", Cutoff=CUT(1400), VCF_EG_Int=EG(1.5), Decay=DEC(0.25), Sustain=30, Volume=70, Release=DEC(0.15)).mute(4).spread((0, -10, 25, 0))
Prog("ST Acid Ladder", "Mono 1", Filter_Drive=70, Res_Comp=60).mute([2, 3, 4]).ch(1, Wave="Saw", Octave="16'", Cutoff=CUT(280), Resonance=92, VCF_EG_Int=EG(3.8), Decay=DEC(0.22), Sustain=0, Release=DEC(0.08), Glide=30, Auto_Glide=True, Track="50%", Volume=127) \
    .fx(1, "Delay", 22, DIV("1/8D"), 38)
Prog("ST Square Bass", "Mono 1").ch(1, Wave="Square", Octave="16'", Cutoff=CUT(520), Resonance=30, VCF_EG_Int=EG(2.2), Decay=DEC(0.22), Sustain=55, Release=DEC(0.12), Track="100%") \
    .ch(2, Wave="Sine", Octave="32'", Cutoff=127, Sustain=127, Volume=80, Release=DEC(0.12)).mute([3, 4])
Prog("ST Sync Bass", "Mono 1").ch(1, Wave="Saw", Octave="16'", Cutoff=127, Volume=0).ch(2, Wave="Saw", Octave="16'", Sync="VCO", Tune=5, VCO_EG_Int=VEG(14), Cutoff=CUT(1800), Resonance=20, VCF_EG_Int=EG(1.0), Decay=DEC(0.35), Sustain=70, Release=DEC(0.12)) \
    .mute([3, 4]).fx(2, "Drive", 30, 40, 55)
Prog("ST Moog Bass", "Mono 1", Filter_Drive=55, Res_Comp=35).ch(1, Wave="Saw", Octave="16'", Cutoff=CUT(260), Resonance=48, VCF_EG_Int=EG(3.5), Decay=DEC(0.28), Sustain=30, Release=DEC(0.1), Track="100%") \
    .ch(2, Wave="Square", Octave="32'", Cutoff=CUT(220), VCF_EG_Int=EG(2.0), Decay=DEC(0.3), Sustain=70, Volume=80, Release=DEC(0.1)).mute([3, 4])
Prog("ST Wide Pluck", "Mono 2").all(Wave="Saw", Octave="8'", Cutoff=CUT(700), Resonance=32, VCF_EG_Int=EG(3.2), Decay=DEC(0.4), Sustain=0, Release=DEC(0.35), Track="100%") \
    .spread((-55, 55, -20, 20)).fx(CH, "Ping-Pong", 26, DIV("1/8D"), 40)
Prog("LD Sync Lead", "Mono 1").ch(1, Wave="Square", Octave="8'", Cutoff=127, Volume=0).ch(2, Wave="Saw", Octave="8'", Sync="VCO", Tune=3, VCO_EG_Int=VEG(10), Cutoff=CUT(5000), Resonance=14, Decay=DEC(0.6), Sustain=90, Attack=ATK(0.01), Release=DEC(0.25), \
                                                  Glide=18, VCO_LFO_Int=VIB(0.2), LFO_Wave="Sine", LFO_Speed=LFO(5.5), Track="100%").mute([3, 4]).fx(2, "Delay", 30, DIV("1/8D"), 38)
Prog("LD Brass Duo", "Duo 1").all(Wave="Saw", Octave="8'", Cutoff=CUT(900), Resonance=16, VCF_EG_Int=EG(2.4), Attack=ATK(0.05), Decay=DEC(0.5), Sustain=85, Release=DEC(0.2), Track="100%") \
    .ch([1, 3], Tune=0.1).ch([2, 4], Tune=-0.1).spread((-30, 30, -30, 30)).fx(CH, "Chorus", 25, 20, 50)
Prog("LD Duo Poly", "Duo 2").all(Wave="Square", Octave="8'", Cutoff=CUT(2500), Resonance=22, VCF_EG_Int=EG(1.0), Decay=DEC(0.4), Sustain=85, Release=DEC(0.3), VCO_LFO_Int=PWM(0.25), LFO_Wave="Sine", LFO_Speed=LFO(0.5)) \
    .spread((-25, 25, -25, 25)).fx(CH, "Plate", 18, DECAY(1.8, "Plate"), 55)
Prog("LD Glide Saw", "Mono 1").all(Wave="Saw", Octave="8'", Cutoff=CUT(3200), Resonance=24, Glide=45, Auto_Glide=True, Attack=ATK(0.008), Sustain=100, Release=DEC(0.3), VCO_LFO_Int=VIB(0.15), LFO_Speed=LFO(5)) \
    .ch(2, Tune=0.1).ch(3, Tune=-0.1).mute(4).spread((-25, 0, 25, 0)).fx(2, "Delay", 25, DIV("1/4"), 35)
Prog("FM Bell", "Mono 1").ch(1, Wave="Sine", Octave="4'", Tune=5.5, Cutoff=127, Attack=ATK(0.001), Decay=DEC(1.0), Sustain=0, Release=DEC(1.0), Volume=0) \
    .ch(2, Wave="Sine", Octave="8'", FM=FMP(14), Cutoff=127, Attack=ATK(0.001), Decay=DEC(2.8), Sustain=0, Release=DEC(2.0)).mute([3, 4]).fx(2, "Plate", 30, DECAY(3, "Plate"), 65)
Prog("FM Metal Bass", "Mono 1").ch(1, Wave="Square", Octave="16'", Cutoff=127, Decay=DEC(0.3), Sustain=20, Volume=0).ch(2, Wave="Sine", Octave="16'", FM=FMP(22), Cutoff=CUT(3000), Decay=DEC(0.35), Sustain=60, Release=DEC(0.15)) \
    .mute([3, 4]).fx(2, "Drive", 25, 35, 55)
Prog("FM Filter Mod", "Mono 1").ch(1, Wave="Saw", Octave="4'", Cutoff=127, Sustain=127, Volume=0).ch(2, Wave="Saw", Octave="16'", Cutoff=CUT(300), Resonance=50, FM=FMF(1.2), Track="100%", VCF_EG_Int=EG(2.2), Decay=DEC(0.4), Sustain=55, Release=DEC(0.15)) \
    .mute([3, 4]).fx(2, "Phaser", 30, 20, 40)
Prog("FM Chain", "Mono 1").ch(1, Wave="Sine", Octave="8'", Cutoff=127, Decay=DEC(0.9), Sustain=30, Volume=0).ch(2, Wave="Sine", Octave="8'", FM=FMP(6), Cutoff=127, Decay=DEC(0.7), Sustain=30, Volume=0) \
    .ch(3, Wave="Sine", Octave="4'", FM=FMP(9), Cutoff=127, Decay=DEC(0.5), Sustain=30, Volume=0).ch(4, Wave="Sine", Octave="8'", FM=FMP(12), Cutoff=127, Decay=DEC(1.2), Sustain=40, Release=DEC(1.0)).fx(4, "Chamber", 25, DECAY(1.5, "Chamber"), 55)
Prog("PC Zap Kick", "Mono 1").mute([2, 3, 4]).ch(1, Wave="Sine", Octave="32'", VCO_EG_Int=VEG(30), Cutoff=127, Attack=ATK(0.0005), Decay=DEC(0.28), Sustain=0, Release=DEC(0.1), Track="0%", Volume=127).fx(1, "Drive", 22, 30, 60)
Prog("PC Noise Hat", "Mono 1").mute([2, 3, 4]).ch(1, Wave="Noise", Cutoff=CUT(12000), Resonance=18, Attack=ATK(0.0005), Decay=DEC(0.06), Sustain=0, Release=DEC(0.05), Volume=127, Track="0%")
Prog("PC Tom Poly").all(Wave="Sine", Octave="16'", VCO_EG_Int=VEG(12), Cutoff=127, Decay=DEC(0.35), Sustain=0, Release=DEC(0.15)).spread((-30, -10, 10, 30)).fx(CH, "Room", 22, 40, 55)
Prog("FX Laser", "Mono 1").mute([2, 3, 4]).ch(1, Wave="Saw", Octave="4'", VCO_EG_Int=VEG(30), Cutoff=CUT(6000), Resonance=45, VCF_EG_Int=EG(-2), Decay=DEC(0.25), Sustain=0, Release=DEC(0.1), Volume=110).fx(1, "Delay", 25, DIV("1/8"), 40)
Prog("FX Whistle", "Mono 1", Filter_Drive=10).mute([2, 3, 4]).ch(1, Wave="Noise", Octave="8'", Cutoff=CUT(900), Resonance=110, Track="100%", Attack=ATK(0.05), Sustain=127, Release=DEC(0.4), Glide=40, VCO_LFO_Int=VIB(0.3), LFO_Wave="Sine", LFO_Speed=LFO(5), Volume=118) \
    .fx(1, "Hall", 25, DECAY(2.5), 55)
Prog("FX S&H Random", "Mono 1").mute([2, 3, 4]).ch(1, Wave="Square", Octave="8'", Cutoff=CUT(1200), Resonance=45, VCF_LFO_Int=LFOF(2), VCO_LFO_Int=VIB(7), LFO_Wave="S&H", LFO_Speed=LFO(6), Decay=DEC(0.5), Sustain=100, Volume=127).fx(1, "Ping-Pong", 30, DIV("1/8"), 40)
Prog("FX Tape Wobble").all(Wave="Saw", Octave="8'", Cutoff=CUT(2200), Resonance=12, VCO_LFO_Int=VIB(0.18), LFO_Wave="Sine", Attack=ATK(0.03), Sustain=100, Release=DEC(0.5)) \
    .ch(1, LFO_Speed=LFO(0.7)).ch(2, LFO_Speed=LFO(0.9)).ch(3, LFO_Speed=LFO(0.8)).ch(4, LFO_Speed=LFO(1.1)).spread().fx(CH, "Tape Echo", 25, 60, 40)
Prog("FX Sci-Fi Sweep", "Mono 1").all(Wave="Saw", Octave="8'", Cutoff=CUT(300), Resonance=70, VCF_LFO_Int=LFOF(3.2), LFO_Wave="Saw", LFO_Speed=LFO(0.25), Attack=ATK(0.4), Sustain=127, Release=DEC(1.5)) \
    .ch(2, Tune=0.15, LFO_Speed=LFO(0.31)).ch(3, Tune=-0.15, LFO_Speed=LFO(0.19)).ch(4, Octave="16'", LFO_Speed=LFO(0.4)).spread().fx([1, 3], "Flanger", 45, 20, 60).fx([2, 4], "Hall", 25, DECAY(3), 50)
Prog("FX Clock Gate", "Mono 1", Int_Clock=True, Tempo=120).all(Wave="Saw", Octave="8'", Cutoff=CUT(250), Resonance=55, VCF_LFO_Int=LFOF(3.5), LFO_Wave="Square", LFO_Clock_Sync=True, Sustain=127, Attack=0, Release=DEC(0.15)) \
    .ch(1, LFO_Speed=72).ch(2, LFO_Speed=72, Tune=0.12).ch(3, LFO_Speed=88, Octave="16'").ch(4, LFO_Speed=104, Octave="4'").spread().fx(CH, "Delay", 22, DIV("1/8D"), 35)

# ---- 30-79: the voices bank, rewritten
# four voices, polyphonic
Prog("PD Lad Strings").all(Wave="Saw", Octave="8'", Cutoff=CUT(3000), Resonance=12, VCF_EG_Int=EG(0.6), VCO_LFO_Int=VIB(0.12), LFO_Wave="Sine", Attack=ATK(0.45), Decay=DEC(1.5), Sustain=100, Release=DEC(0.9)) \
    .ch(1, LFO_Speed=LFO(5.1), Tune=0.0).ch(2, LFO_Speed=LFO(5.6), Tune=0.1).ch(3, LFO_Speed=LFO(4.8), Tune=-0.09).ch(4, LFO_Speed=LFO(5.3), Tune=0.05).spread((-40, -14, 14, 40)).fx(CH, "Ensemble", 50, 30, 55)
Prog("PD Vox Humana").all(Wave="Square", Octave="8'", Cutoff=CUT(1100), Resonance=45, VCF_EG_Int=EG(0.7), VCO_LFO_Int=PWM(0.3), LFO_Wave="Sine", Attack=ATK(0.12), Sustain=110, Release=DEC(0.5)) \
    .ch(1, LFO_Speed=LFO(0.9)).ch(2, LFO_Speed=LFO(1.1)).ch(3, LFO_Speed=LFO(1.3)).ch(4, LFO_Speed=LFO(1.0)).spread((-20, 20, -35, 35)).fx(CH, "Chorus", 35, 28, 50)
Prog("PD Brass Sect").all(Wave="Saw", Octave="8'", Cutoff=CUT(500), Resonance=14, VCF_EG_Int=EG(3.0), Attack=ATK(0.07), Decay=DEC(0.5), Sustain=80, Release=DEC(0.2), Track="100%") \
    .ch(2, Tune=0.08).ch(3, Tune=-0.08).spread((-30, -10, 10, 30)).fx(CH, "Room", 18, 45, 60)
Prog("PD Cathedral").ch(1, Wave="Sine", Octave="16'").ch(2, Wave="Triangle", Octave="8'").ch(3, Wave="Sine", Octave="4'").ch(4, Wave="Triangle", Octave="4'").all(Cutoff=CUT(8000), VCA_Mode="Gate", Attack=0, Release=0, Sustain=127, Volume=90) \
    .spread((-45, -15, 15, 45)).fx(CH, "Rotary", 70, 20, 40)
Prog("PD Wobble Pad").all(Wave="Saw", Octave="8'", Cutoff=CUT(450), Resonance=48, VCF_LFO_Int=LFOF(2.2), LFO_Wave="Sine", Attack=ATK(0.5), Sustain=110, Release=DEC(1.0)) \
    .ch(1, LFO_Speed=LFO(0.34)).ch(2, LFO_Speed=LFO(0.41)).ch(3, LFO_Speed=LFO(0.52)).ch(4, LFO_Speed=LFO(0.6)).spread().fx(CH, "Phaser", 35, 18, 45)
Prog("PD Dust Storm", Filter_Drive=40).all(Wave="Noise", Cutoff=CUT(800), Resonance=100, Track="100%", VCF_LFO_Int=LFOF(0.15), LFO_Wave="Sine", LFO_Speed=LFO(0.3), Attack=ATK(0.4), Sustain=110, Release=DEC(1.0), Volume=70) \
    .spread((-50, -18, 18, 50)).fx(CH, "Hall", 30, DECAY(3), 50)
Prog("PD Chaos Choir").all(Wave="Saw", Octave="8'", Cutoff=CUT(1800), Resonance=18, Attack=ATK(0.3), Sustain=110, Release=DEC(0.8)).ch([2, 3, 4], FM=FMP(1.2)).ch([1, 3], Wave="Square") \
    .ch(2, Tune=0.07).ch(3, Tune=-0.07).spread().fx(CH, "Chorus Verb", 30, DECAY(2.2, "Chorus Verb"), 45)
Prog("PD Drift Mach", Analog=127).all(Wave="Saw", Octave="8'", Cutoff=CUT(1300), Resonance=26, VCF_EG_Int=EG(0.6), Attack=ATK(0.5), Sustain=105, Release=DEC(1.0), Glide=18, VCO_LFO_Int=VIB(0.1), LFO_Speed=LFO(0.4)) \
    .ch(2, Octave="16'").ch(4, Octave="4'").spread().fx(CH, "Tape Echo", 22, 55, 35)
# three voices
Prog("3V Power Chord", "Mono 1").ch(1, Wave="Saw", Octave="16'").ch(2, Wave="Saw", Octave="16'", Tune=7).ch(3, Wave="Square", Octave="8'", Volume=80).all(Cutoff=CUT(1100), Resonance=18, VCF_EG_Int=EG(2.0), Decay=DEC(0.6), Sustain=70, Release=DEC(0.15), Track="100%") \
    .mute(4).spread((-30, 30, 0, 0)).fx([1, 2, 3], "Drive", 30, 45, 55)
Prog("3V Minor Stab", "Mono 1", Res_Comp=30).all(Wave="Saw", Octave="8'", Cutoff=CUT(500), Resonance=24, VCF_EG_Int=EG(3.2), Decay=DEC(0.28), Sustain=0, Release=DEC(0.2), Track="100%").ch(2, Tune=3).ch(3, Tune=7) \
    .mute(4).spread((-30, 0, 30, 0)).fx([1, 2, 3], "Plate", 22, DECAY(1.4, "Plate"), 55)
Prog("3V Poly Trio").all(Wave="Triangle", Octave="8'", Cutoff=CUT(3500), Resonance=14, VCF_EG_Int=EG(1.0), Attack=ATK(0.01), Decay=DEC(0.6), Sustain=60, Release=DEC(0.35)).ch(1, Wave="Square").ch(3, Wave="Saw") \
    .mute(4).spread((-35, 0, 35, 0)).fx([1, 2, 3], "Chorus", 30, 25, 55)
Prog("3V Bounce Trio", "Mono 2").all(Wave="Square", Octave="8'", Cutoff=CUT(500), Resonance=40, VCF_EG_Int=EG(3.0), Decay=DEC(0.25), Sustain=0, Release=DEC(0.3), Track="100%").ch(2, Tune=0.12).ch(3, Tune=-0.12) \
    .mute(4).spread((-60, 0, 60, 0)).fx([1, 2, 3], "Delay", 25, DIV("1/8"), 40)
Prog("3V Sync Sweep", "Mono 1").ch(1, Wave="Square", Octave="8'", Cutoff=127, Volume=0).ch(2, Wave="Saw", Octave="8'", Sync="VCO", VCO_EG_Int=VEG(12), Cutoff=CUT(4000), Decay=DEC(0.7), Sustain=60) \
    .ch(3, Wave="Saw", Octave="16'", Sync="VCO", Tune=2, VCO_EG_Int=VEG(7), Cutoff=CUT(2500), Decay=DEC(0.8), Sustain=60, Volume=80).mute(4).spread((-20, 20, 0, 0)).fx([2, 3], "Chorus", 25, 20, 50)
Prog("3V Sub FM Growl", "Mono 1", Filter_Drive=50).ch(1, Wave="Sine", Octave="32'", Cutoff=127, Sustain=127).ch(2, Wave="Saw", Octave="16'", FM=FMP(6), Cutoff=CUT(400), Resonance=45, VCF_EG_Int=EG(2.5), Decay=DEC(0.4), Sustain=50, Volume=0) \
    .ch(3, Wave="Square", Octave="16'", FM=FMF(0.9), Cutoff=CUT(380), Resonance=38, VCF_EG_Int=EG(2.2), Decay=DEC(0.4), Sustain=50, Track="100%", Volume=100).mute(4).fx(3, "Drive", 30, 50, 55)
# two voices
Prog("2V Sync Scream", "Mono 1").ch(1, Wave="Square", Octave="8'", Cutoff=127, Volume=0).ch(2, Wave="Saw", Octave="8'", Sync="VCO", VCO_EG_Int=VEG(14), Tune=3, Cutoff=CUT(5500), Resonance=20, Decay=DEC(0.9), Sustain=80, Release=DEC(0.25), Glide=14, Track="100%") \
    .mute([3, 4]).fx(2, "Delay", 24, DIV("1/8D"), 35)
Prog("2V Detune Bass", "Mono 1").all(Wave="Saw", Octave="16'", Cutoff=CUT(380), Resonance=32, VCF_EG_Int=EG(3.0), Decay=DEC(0.3), Sustain=50, Release=DEC(0.12), Track="100%").ch(2, Tune=0.14).mute([3, 4]).spread((-40, 40, 0, 0)).fx([1, 2], "Chorus", 20, 18, 50)
Prog("2V FM Clang", "Mono 1").ch(1, Wave="Sine", Octave="8'", Tune=3.5, Cutoff=127, Decay=DEC(0.8), Sustain=10, Release=DEC(0.6), Volume=0).ch(2, Wave="Sine", Octave="8'", FM=FMP(18), Cutoff=127, Decay=DEC(1.6), Sustain=10, Release=DEC(1.2)) \
    .mute([3, 4]).fx(2, "Plate", 24, DECAY(2, "Plate"), 60)
Prog("2V Filter Wow", "Mono 1").ch(1, Wave="Triangle", Octave="4'", Cutoff=127, Sustain=127, Volume=0).ch(2, Wave="Saw", Octave="16'", FM=FMF(1.5), Cutoff=CUT(260), Resonance=60, VCF_EG_Int=EG(2.5), Decay=DEC(0.5), Sustain=50, Track="100%", Glide=22) \
    .mute([3, 4]).fx(2, "Mood Filter", 40, 40, 60)
Prog("2V Ping Pong", "Mono 2").all(Wave="Triangle", Octave="8'", Cutoff=CUT(2600), Resonance=24, VCF_EG_Int=EG(1.5), Decay=DEC(0.25), Sustain=0, Release=DEC(0.2), VCO_EG_Int=VEG(-3)).ch(1, Pan=-60).ch(2, Pan=60, Tune=0.05) \
    .mute([3, 4]).fx([1, 2], "Ping-Pong", 30, DIV("1/8D"), 45)
Prog("2V Octave Fifth", "Mono 1").ch(1, Wave="Saw", Octave="8'").ch(2, Wave="Square", Octave="4'", Tune=7, Volume=80).all(Cutoff=CUT(2400), Resonance=18, Attack=ATK(0.01), Decay=DEC(0.8), Sustain=100, Release=DEC(0.3), VCF_EG_Int=EG(1.0)) \
    .mute([3, 4]).spread((-30, 30, 0, 0)).fx([1, 2], "Ensemble", 30, 25, 50)
# one voice
Prog("1V Acid Squelch", "Mono 1", Filter_Drive=75, Res_Comp=70).mute([2, 3, 4]).ch(1, Wave="Saw", Octave="16'", Cutoff=CUT(240), Resonance=96, VCF_EG_Int=EG(4.2), Decay=DEC(0.2), Sustain=0, Release=DEC(0.08), Glide=34, Auto_Glide=True, Track="50%") \
    .fx(1, "Delay", 25, DIV("1/8D"), 40)
Prog("1V Whistler", "Mono 1", Filter_Drive=5).mute([2, 3, 4]).ch(1, Wave="Noise", Octave="8'", Cutoff=CUT(700), Resonance=118, Track="100%", Attack=ATK(0.03), Sustain=127, Release=DEC(0.4), Glide=40, VCF_LFO_Int=LFOF(0.05), LFO_Speed=LFO(6), Volume=118).fx(1, "Delay", 22, DIV("1/4"), 35)
Prog("1V Noise Snare", "Mono 1", Filter_Drive=100).mute([2, 3, 4]).ch(1, Wave="Noise", Cutoff=CUT(7000), Resonance=24, VCF_EG_Int=EG(-1.5), Decay=DEC(0.2), Sustain=0, Release=DEC(0.15), Volume=127, Track="0%").fx(1, "Room", 30, 40, 55)
Prog("1V S&H Bleeps", "Mono 1").mute([2, 3, 4]).ch(1, Wave="Square", Octave="4'", Cutoff=CUT(2400), Resonance=40, VCO_LFO_Int=VIB(9), LFO_Wave="S&H", LFO_Speed=LFO(8), VCF_LFO_Int=LFOF(1.0), Decay=DEC(0.12), Sustain=0, Release=DEC(0.1), Volume=127) \
    .fx(1, "Ping-Pong", 35, DIV("1/16D"), 45)
Prog("1V PWM Strings", "Mono 1").mute([2, 3, 4]).ch(1, Wave="Square", Octave="8'", Cutoff=CUT(2400), Resonance=18, VCO_LFO_Int=PWM(0.4), LFO_Wave="Sine", LFO_Speed=LFO(0.6), Attack=ATK(0.3), Decay=DEC(1.0), Sustain=110, Release=DEC(0.6)).fx(1, "Ensemble", 50, 28, 60)
Prog("1V Laser Gun", "Mono 1").mute([2, 3, 4]).ch(1, Wave="Saw", Octave="4'", VCO_EG_Int=VEG(34), Cutoff=CUT(5000), Resonance=55, VCF_EG_Int=EG(-2.5), Decay=DEC(0.18), Sustain=0, Release=DEC(0.08), Volume=110).fx(1, "Delay", 22, DIV("1/16D"), 40)
Prog("1V Boom Kick", "Mono 1").mute([2, 3, 4]).ch(1, Wave="Sine", Octave="32'", VCO_EG_Int=VEG(26), Cutoff=127, Attack=ATK(0.0005), Decay=DEC(0.35), Sustain=0, Release=DEC(0.15), Volume=127, Track="0%").fx(1, "Drive", 25, 25, 60)
Prog("1V Sub Press", "Mono 1").mute([2, 3, 4]).ch(1, Wave="Sine", Octave="32'", Cutoff=127, Attack=ATK(0.01), Sustain=127, Release=DEC(0.25), Volume=127)
# crazy
Prog("CZ FM Spiral", "Mono 1").ch(1, Wave="Sine", Octave="8'", Cutoff=127, Decay=DEC(1.2), Sustain=30, Volume=0).ch(2, Wave="Sine", Octave="8'", Tune=0.03, FM=FMP(3), Cutoff=127, Decay=DEC(0.9), Sustain=30, Volume=0) \
    .ch(3, Wave="Sine", Octave="4'", FM=FMP(5), Cutoff=127, Decay=DEC(0.7), Sustain=25, Volume=0).ch(4, Wave="Sine", Octave="8'", Tune=-0.05, FM=FMP(7), Cutoff=127, Decay=DEC(1.8), Sustain=35, Release=DEC(1.5)).fx(4, "Hall", 30, DECAY(3), 55)
Prog("CZ Filter Fdbk", "Mono 1", Filter_Drive=60, Res_Comp=40).ch(1, Wave="Saw", Octave="4'", Cutoff=127, Sustain=127, Volume=0).ch(2, Wave="Saw", Octave="16'", FM=FMF(0.8), Cutoff=CUT(400), Resonance=55, Track="100%", Decay=DEC(0.5), Sustain=60, Volume=0, VCF_EG_Int=EG(1.5)) \
    .ch(3, Wave="Saw", Octave="16'", FM=FMF(1.2), Cutoff=CUT(380), Resonance=60, Track="100%", Decay=DEC(0.6), Sustain=60, Volume=0, VCF_EG_Int=EG(1.5)).ch(4, Wave="Square", Octave="16'", FM=FMF(1.6), Cutoff=CUT(360), Resonance=64, Track="100%", Decay=DEC(0.8), Sustain=60, Release=DEC(0.4), VCF_EG_Int=EG(1.5)) \
    .fx(4, "Phaser", 35, 15, 55)
Prog("CZ Sync Cascade", "Mono 1").ch(1, Wave="Square", Octave="8'", Cutoff=127, Volume=0).ch(2, Wave="Saw", Octave="8'", Sync="VCO", Tune=2.5, VCO_EG_Int=VEG(12), Decay=DEC(0.8), Sustain=40, Cutoff=127, Volume=0) \
    .ch(3, Wave="Saw", Octave="8'", Sync="VCO", Tune=-3.1, VCO_EG_Int=VEG(-10), Decay=DEC(0.6), Sustain=40, Cutoff=127, Volume=0).ch(4, Wave="Saw", Octave="16'", Sync="VCO", Tune=4.4, VCO_EG_Int=VEG(16), Decay=DEC(1.2), Sustain=50, Release=DEC(0.4), Cutoff=CUT(3500), Resonance=22) \
    .fx(4, "Delay", 25, DIV("1/8D"), 40)
Prog("CZ LFO Phase", "Mono 1").all(Wave="Saw", Octave="8'", Cutoff=CUT(350), Resonance=55, VCF_LFO_Int=LFOF(2.8), LFO_Wave="Sine", LFO_Speed=LFO(0.4), Attack=ATK(0.2), Sustain=110, Release=DEC(1.0)) \
    .ch([2, 3, 4], Sync="LFO", LFO_Speed=40).ch(2, Tune=0.1).ch(3, Tune=-0.1).spread((-55, -20, 20, 55)).fx([1, 4], "Chorus", 30, 20, 50)
Prog("CZ Alien Choir").ch(1, Wave="Noise", Cutoff=CUT(900), Resonance=105, Track="100%", Volume=60).ch(2, Wave="Square", Octave="8'", Cutoff=CUT(1500), Resonance=60, VCO_LFO_Int=PWM(0.3)) \
    .ch(3, Wave="Saw", Octave="8'", Cutoff=CUT(700), Resonance=70, VCF_LFO_Int=LFOF(1.2)).ch(4, Wave="Triangle", Octave="4'", Cutoff=CUT(2500), Resonance=50, VCO_LFO_Int=VIB(0.3)) \
    .all(LFO_Wave="S&H", LFO_Speed=LFO(0.8), Attack=ATK(0.4), Sustain=110, Release=DEC(1.0)).spread((-50, -15, 15, 50)).fx(CH, "Chorus Verb", 35, DECAY(2.5, "Chorus Verb"), 50)
Prog("CZ Siren Wars", "Mono 1").all(Wave="Square", Octave="8'", Cutoff=CUT(2800), Resonance=26, VCO_LFO_Int=VIB(6), LFO_Wave="Saw", Sustain=127, Attack=ATK(0.01), Release=DEC(0.3)) \
    .ch(1, LFO_Speed=LFO(0.6)).ch(2, LFO_Speed=LFO(0.8), Octave="4'").ch(3, LFO_Speed=LFO(0.45), Octave="16'").ch(4, LFO_Speed=LFO(1.1), Glide=50).spread().fx([1, 3], "Delay", 20, DIV("1/4"), 35)
Prog("CZ Wall Of Saw", "Mono 1", Analog=127).all(Wave="Saw", Octave="8'", Cutoff=CUT(2600), Resonance=16, VCF_EG_Int=EG(0.8), Decay=DEC(1.0), Sustain=90, Release=DEC(0.6)) \
    .ch(1, Tune=-0.35).ch(2, Tune=-0.1, Octave="16'").ch(3, Tune=0.12, Octave="4'").ch(4, Tune=0.4).spread((-60, -25, 25, 60)).fx([1, 4], "Chorus", 30, 20, 60)
Prog("CZ 4 Whistlers", "Mono 1", Filter_Drive=5).all(Wave="Noise", Resonance=118, Track="100%", Sustain=127, Attack=ATK(0.05), Release=DEC(0.5), Volume=88) \
    .ch(1, Cutoff=CUT(500)).ch(2, Cutoff=CUT(630)).ch(3, Cutoff=CUT(750)).ch(4, Cutoff=CUT(1000)).spread().fx(CH, "Hall", 25, DECAY(3), 55)
Prog("CZ Everything", "Mono 1", Filter_Drive=40, Res_Comp=45).ch(1, Wave="Square", Octave="8'", Cutoff=127, VCO_LFO_Int=PWM(0.35), LFO_Wave="Sine", LFO_Speed=LFO(0.7), Sustain=110, Volume=70) \
    .ch(2, Wave="Saw", Octave="8'", Sync="VCO", VCO_EG_Int=VEG(7), VCO_LFO_Int=VIB(0.2), LFO_Wave="Sine", LFO_Speed=LFO(5), Cutoff=CUT(3200), Resonance=30, VCF_EG_Int=EG(1.5), VCF_LFO_Int=LFOF(0.5), Decay=DEC(0.8), Sustain=60, Volume=90) \
    .ch(3, Wave="Triangle", Octave="16'", FM=FMF(0.7), Glide=22, Cutoff=CUT(900), Resonance=40, VCF_LFO_Int=LFOF(1.0), LFO_Speed=LFO(0.35), Decay=DEC(1.0), Sustain=70, Volume=100, Track="100%") \
    .ch(4, Wave="Saw", Octave="16'", FM=FMP(2), Cutoff=CUT(700), Resonance=42, VCF_EG_Int=EG(1.8), VCF_LFO_Int=LFOF(0.8), LFO_Wave="Saw", LFO_Speed=LFO(0.25), Decay=DEC(1.0), Sustain=65, Release=DEC(0.6), Volume=100, Track="100%") \
    .all(Attack=ATK(0.02)).spread((-45, -15, 15, 45)).fx(CH, "Chorus Verb", 28, DECAY(2.5, "Chorus Verb"), 50)
Prog("CZ Robot Voice", "Mono 1").ch(1, Wave="Square", Octave="16'", Cutoff=CUT(800), Resonance=70, VCO_LFO_Int=PWM(0.5), LFO_Speed=LFO(7)).ch(2, Wave="Saw", Octave="16'", Tune=0.4, Cutoff=CUT(1100), Resonance=64, VCF_LFO_Int=LFOF(1.5), LFO_Wave="S&H", LFO_Speed=LFO(6)) \
    .ch(3, Wave="Noise", Cutoff=CUT(1800), Resonance=60, Track="100%", Volume=50).ch(4, Wave="Triangle", Octave="8'", FM=FMP(2), Cutoff=CUT(1500), Resonance=50).all(Attack=ATK(0.003), Sustain=110, Release=DEC(0.1)).spread((-40, 40, -15, 15)).fx(CH, "Dimension", 40, 40, 50)
Prog("CZ Metal Gong", "Mono 1").ch(1, Wave="Sine", Octave="8'", Cutoff=127, Volume=0, Decay=DEC(3), Sustain=0, Release=DEC(2)).ch(2, Wave="Sine", Octave="8'", Tune=3.3, FM=FMP(4), Cutoff=127, Volume=0, Decay=DEC(4), Sustain=0, Release=DEC(2)) \
    .ch(3, Wave="Sine", Octave="4'", Tune=-5.7, FM=FMP(6), Cutoff=127, Volume=0, Decay=DEC(5), Sustain=0, Release=DEC(2)).ch(4, Wave="Sine", Octave="8'", Tune=6.1, FM=FMP(8), Cutoff=127, Decay=DEC(6), Sustain=0, Release=DEC(3)).fx(4, "Hall", 35, DECAY(4), 50)
Prog("CZ Alien Bed", "Mono 1", Analog=110).all(Wave="Saw", Octave="16'", Cutoff=CUT(600), Resonance=60, VCF_LFO_Int=LFOF(2.0), LFO_Wave="S&H", LFO_Speed=LFO(0.5), Attack=ATK(1.5), Sustain=127, Release=DEC(2.5)) \
    .ch(2, Octave="8'", Sync="LFO", LFO_Speed=20).ch(3, Wave="Square", Octave="8'", Sync="LFO", LFO_Speed=60).ch(4, Wave="Triangle", Octave="4'", Sync="LFO", LFO_Speed=100).spread().fx([1, 2, 3, 4], "Deep Verb", 40, DECAY(6, "Deep Verb"), 40)
Prog("CZ Pitch Dive").all(Wave="Triangle", Octave="8'", VCO_EG_Int=VEG(-30), Cutoff=CUT(6000), Resonance=30, Sustain=0, Release=DEC(0.3)) \
    .ch(1, Decay=DEC(0.35)).ch(2, Decay=DEC(0.5)).ch(3, Decay=DEC(0.7)).ch(4, Decay=DEC(1.0)).spread((-40, -14, 14, 40)).fx(CH, "Delay", 22, DIV("1/8"), 35)
Prog("CZ Spec Rain").all(Wave="Sine", Octave="4'", VCO_LFO_Int=VIB(12), LFO_Wave="S&H", Cutoff=127, Decay=DEC(0.5), Sustain=0, Release=DEC(0.3), Attack=0) \
    .ch(1, LFO_Speed=LFO(8)).ch(2, LFO_Speed=LFO(11)).ch(3, LFO_Speed=LFO(14)).ch(4, LFO_Speed=LFO(17)).spread((-60, -20, 20, 60)).fx(CH, "Plate", 35, DECAY(3, "Plate"), 65)
Prog("CZ Gated Rave", "Mono 1", Int_Clock=True, Tempo=132).all(Wave="Saw", Octave="8'", Cutoff=CUT(260), Resonance=60, VCF_LFO_Int=LFOF(3.4), LFO_Wave="Square", LFO_Clock_Sync=True, Sustain=127, Attack=0, Release=DEC(0.15)) \
    .ch(1, LFO_Speed=72).ch(2, LFO_Speed=72, Tune=0.12).ch(3, LFO_Speed=88, Octave="16'").ch(4, LFO_Speed=104, Octave="4'").spread().fx(CH, "Delay", 20, DIV("1/8D"), 40)
Prog("CZ Duo Duel", "Duo 1").ch(1, Wave="Square", Octave="8'", Cutoff=CUT(3500)).ch(2, Wave="Saw", Octave="8'", Sync="VCO", VCO_EG_Int=VEG(10), Cutoff=CUT(4500), Resonance=22, Decay=DEC(0.8), Sustain=70) \
    .ch(3, Wave="Sine", Octave="16'", Cutoff=127).ch(4, Wave="Saw", Octave="16'", FM=FMP(5), Cutoff=CUT(420), Resonance=40, VCF_EG_Int=EG(2.4), Decay=DEC(0.4), Sustain=40).spread((-40, -10, 10, 40)).fx(CH, "Delay", 20, DIV("1/8D"), 35)
Prog("CZ Wasp Swarm", "Mono 1", Analog=120).ch(1, Wave="Saw", Octave="8'", Cutoff=CUT(2200), Resonance=45, VCF_LFO_Int=LFOF(1.0), LFO_Wave="Saw", LFO_Speed=LFO(6)) \
    .ch(2, Wave="Saw", Octave="8'", Sync="VCO", Tune=1.9, VCO_LFO_Int=VIB(0.5), LFO_Wave="Sine", LFO_Speed=LFO(5.5), Cutoff=CUT(2400), Resonance=45) \
    .ch(3, Wave="Square", Octave="8'", Tune=-0.3, VCO_LFO_Int=PWM(0.4), LFO_Speed=LFO(7), Cutoff=CUT(2000), Resonance=40).ch(4, Wave="Saw", Octave="4'", Sync="VCO", Tune=-2.2, FM=FMP(1), Cutoff=CUT(3000), Resonance=40) \
    .all(Attack=ATK(0.02), Sustain=110, Release=DEC(0.2)).spread((-50, 50, -25, 25)).fx([1, 3], "Flanger", 30, 18, 55)
Prog("CZ Tidal Drone", "Mono 1", Analog=100).ch(1, Wave="Sine", Octave="32'", Cutoff=127, VCO_LFO_Int=VIB(0.1), LFO_Speed=LFO(0.15)).ch(2, Wave="Triangle", Octave="16'", Tune=0.03, FM=FMP(0.4), Cutoff=CUT(1500), VCO_LFO_Int=VIB(0.15), LFO_Speed=LFO(0.2)) \
    .ch(3, Wave="Saw", Octave="16'", Cutoff=CUT(300), Resonance=65, VCF_LFO_Int=LFOF(2.2), LFO_Wave="Sine", LFO_Speed=LFO(0.1)).ch(4, Wave="Noise", Cutoff=CUT(600), Resonance=100, Track="100%", VCF_LFO_Int=LFOF(0.6), LFO_Wave="Sine", LFO_Speed=LFO(0.14), Volume=60) \
    .all(Attack=ATK(2.0), Sustain=127, Release=DEC(3.0)).spread((-50, -15, 15, 50)).fx([2, 3, 4], "Deep Verb", 40, DECAY(6, "Deep Verb"), 40)
# ---- 76-79: the step sequencer (the keys start it and transpose it: C4 plays the notes as written)
Prog("SQ Pulse Mach", "Mono 1", Int_Clock=True, Tempo=124).mute([2, 3, 4]).ch(1, Wave="Square", Octave="8'", Cutoff=CUT(500), Resonance=55, VCF_EG_Int=EG(3.3), Decay=DEC(0.14), Sustain=0, Release=DEC(0.08), Track="50%", Volume=127) \
    .seq("C2 C2 C3 C2 . C2 C3 . C2 C2 C3 C2 . C2 A#1 .", "1/16", 55).fx(1, "Delay", 22, DIV("1/8D"), 35)
Prog("SQ Acid Arp", "Mono 1", Int_Clock=True, Tempo=132, Filter_Drive=70, Res_Comp=60).mute([2, 3, 4]).ch(1, Wave="Saw", Octave="8'", Cutoff=CUT(260), Resonance=92, VCF_EG_Int=EG(4.0), Decay=DEC(0.2), Sustain=0, Release=DEC(0.08), Glide=35, Auto_Glide=True, Volume=127) \
    .seq("C2 . C3 C2 D#2 - C3 G2 . C2 A#2 C3 . G2 C3 D#3", "1/16", 50).fx(1, "Delay", 25, DIV("1/8D"), 40)
Prog("SQ Oct Bounce", "Mono 2", Int_Clock=True, Tempo=118).all(Wave="Saw", Octave="8'", Cutoff=CUT(600), Resonance=40, VCF_EG_Int=EG(3.2), Decay=DEC(0.16), Sustain=0, Release=DEC(0.12), Track="100%").ch([2, 4], Wave="Square") \
    .spread((-50, 50, -20, 20)).seq("C3 C4 C3 C4 G3 G4 G3 G4 F3 F4 F3 F4 D#3 D#4 D#3 D#4", "1/16", 40).fx(CH, "Ping-Pong", 25, DIV("1/8D"), 40)
Prog("SQ Fifths FM", "Mono 1", Int_Clock=True, Tempo=110).ch(1, Wave="Sine", Octave="8'", Tune=3.5, Cutoff=127, Decay=DEC(0.3), Sustain=0, Volume=0).ch(2, Wave="Sine", Octave="8'", FM=FMP(12), Cutoff=127, Decay=DEC(0.9), Sustain=0, Release=DEC(0.8)) \
    .mute([3, 4]).seq("C3 G3 C4 G3 C3 G3 D4 G3 C3 G3 C4 G3 A#2 F3 A#3 F3", "1/8", 70).fx(2, "Plate", 30, DECAY(2.5, "Plate"), 60)

# ---- 80-99: appended - more sequences, and one effect per voice
Prog("SQ Berlin Pulse", "Mono 1", Int_Clock=True, Tempo=118).ch(1, Wave="Saw", Octave="8'").ch(2, Wave="Square", Octave="8'", Tune=0.1).all(Cutoff=CUT(700), Resonance=45, VCF_EG_Int=EG(2.6), Decay=DEC(0.16), Sustain=0, Release=DEC(0.1), VCF_LFO_Int=LFOF(0.5), LFO_Speed=LFO(0.2)) \
    .mute([3, 4]).spread((-25, 25, 0, 0)).seq("C2 C2 G2 C2 D#2 C2 G2 A#1 C2 C2 G2 C2 F2 C2 G2 D#2", "1/16", 45).fx(1, "Delay", 22, DIV("1/8D"), 40).fx(2, "Plate", 18, DECAY(2, "Plate"), 55)
Prog("SQ Techno Stab", "Mono 1", Int_Clock=True, Tempo=128).all(Wave="Saw", Octave="8'", Cutoff=CUT(800), Resonance=26, VCF_EG_Int=EG(3.0), Decay=DEC(0.16), Sustain=0, Release=DEC(0.12), Track="100%") \
    .ch(2, Tune=3).ch(3, Tune=7).ch(4, Tune=-2).spread((-35, -10, 10, 35)).seq("C3 . . C3 . . C3 . C3 . . . D#3 . . .", "1/16", 30).fx(CH, "Plate", 18, DECAY(1.5, "Plate"), 55)
Prog("SQ Trance Gate", "Mono 1", Int_Clock=True, Tempo=138, Analog=100).all(Wave="Saw", Octave="8'", Cutoff=CUT(2200), Resonance=20, VCF_EG_Int=EG(1.2), Decay=DEC(0.12), Sustain=60, Release=DEC(0.05)) \
    .ch(1, Tune=-0.2).ch(2, Tune=-0.07).ch(3, Tune=0.07).ch(4, Tune=0.2).spread((-60, -20, 20, 60)).seq("A2 A2 A2 A2 A2 A2 A2 A2 F2 F2 F2 F2 G2 G2 G2 G2", "1/16", 42).fx([1, 2], "Delay", 22, DIV("1/8D"), 40).fx([3, 4], "Chorus", 28, 22, 55)
Prog("SQ Bass Walk", "Mono 1", Int_Clock=True, Tempo=104, Filter_Drive=45).ch(1, Wave="Saw", Octave="8'", Cutoff=CUT(320), Resonance=34, VCF_EG_Int=EG(3.0), Decay=DEC(0.3), Sustain=40, Release=DEC(0.1), Track="100%") \
    .ch(2, Wave="Sine", Octave="16'", Cutoff=127, Sustain=127, Volume=80).mute([3, 4]).seq("C2 . C2 D#2 . F2 . G2 . G2 A#2 . G2 F2 D#2 .", "1/8", 70)
Prog("SQ Dub Chords", "Mono 1", Int_Clock=True, Tempo=76).all(Wave="Saw", Octave="8'", Cutoff=CUT(700), Resonance=30, VCF_EG_Int=EG(2.4), Decay=DEC(0.3), Sustain=0, Release=DEC(0.2), Track="100%") \
    .ch(2, Tune=3).ch(3, Tune=7).ch(4, Tune=10).spread((-30, -10, 10, 30)).seq("C3 . . . . . D#3 . . . . . G3 . . .", "1/8", 40).fx(CH, "Tape Echo", 42, 62, 55)
Prog("SQ Random Notes", "Mono 1", Int_Clock=True, Tempo=112).ch(1, Wave="Triangle", Octave="4'").ch(2, Wave="Sine", Octave="4'", Tune=0.08).all(Cutoff=CUT(6000), Resonance=14, VCF_EG_Int=EG(0.8), Decay=DEC(0.35), Sustain=0, Release=DEC(0.4)) \
    .mute([3, 4]).spread((-45, 45, 0, 0)).seq("C3 D#3 F3 G3 A#3 C4 D#4 F4 C3 D#3 F3 G3 A#3 C4 D#4 G4", "1/16", 30, Note_Prob=40, Gate_Prob=82).fx([1, 2], "Ping-Pong", 32, DIV("1/8D"), 45)
Prog("SQ Ping Chords", "Mono 2", Int_Clock=True, Tempo=100).ch(1, Wave="Saw", Octave="8'").ch(2, Wave="Square", Octave="8'").ch(3, Wave="Saw", Octave="4'").ch(4, Wave="Triangle", Octave="8'") \
    .all(Cutoff=CUT(1600), Resonance=24, VCF_EG_Int=EG(1.2), Attack=ATK(0.01), Decay=DEC(0.5), Sustain=40, Release=DEC(0.4)).spread((-60, 60, -25, 25)) \
    .seq("C3 G3 D#4 G3 A#2 F3 A#3 F3 G#2 D#3 G#3 D#3 G2 D3 G3 D3", "1/8T", 55).fx(CH, "Ping-Pong", 28, DIV("1/8"), 45)
Prog("SQ Sync Arp", "Mono 1", Int_Clock=True, Tempo=126).ch(1, Wave="Square", Octave="8'", Cutoff=127, Volume=0).ch(2, Wave="Saw", Octave="8'", Sync="VCO", Tune=4, VCO_EG_Int=VEG(9), Cutoff=CUT(4500), Resonance=20, Decay=DEC(0.14), Sustain=0, Release=DEC(0.1)) \
    .mute([3, 4]).seq("C3 D#3 G3 C4 D#4 C4 G3 D#3 C3 F3 G#3 C4 F4 C4 G#3 F3", "1/16", 60).fx(2, "Delay", 28, DIV("1/8D"), 40)
Prog("SQ Wobble Bass", "Mono 1", Int_Clock=True, Tempo=140, Filter_Drive=55, Res_Comp=40).ch(1, Wave="Saw", Octave="16'", Cutoff=CUT(220), Resonance=62, VCF_LFO_Int=LFOF(3.0), LFO_Wave="Sine", LFO_Clock_Sync=True, LFO_Speed=72, Sustain=127, Release=DEC(0.08)) \
    .ch(2, Wave="Square", Octave="16'", Cutoff=CUT(200), Resonance=50, VCF_LFO_Int=LFOF(2.6), LFO_Wave="Sine", LFO_Clock_Sync=True, LFO_Speed=72, Sustain=127, Tune=0.1, Volume=90).mute([3, 4]) \
    .seq("C2 - - - C2 - - - D#2 - - - F2 - A#1 -", "1/8", 95).fx(1, "Drive", 25, 40, 55)
Prog("SQ Fifth Arp", "Mono 1", Int_Clock=True, Tempo=96).ch(1, Wave="Saw", Octave="8'").ch(2, Wave="Saw", Octave="8'", Tune=0.1).ch(3, Wave="Triangle", Octave="4'").ch(4, Wave="Square", Octave="16'", Volume=80) \
    .all(Cutoff=CUT(1500), Resonance=26, VCF_EG_Int=EG(1.5), Decay=DEC(0.5), Sustain=70, Release=DEC(0.5)).spread((-45, -15, 15, 45)).seq("C2 G2 C3 G2 C2 G2 D3 G2 A#1 F2 A#2 F2 G#1 D#2 G#2 D#2", "1/8", 90).fx(CH, "Chorus Verb", 25, DECAY(2.5, "Chorus Verb"), 50)
Prog("SQ FM Marimba", "Mono 1", Int_Clock=True, Tempo=120).ch(1, Wave="Sine", Octave="8'", Cutoff=127, Decay=DEC(0.12), Sustain=0, Volume=0).ch(2, Wave="Sine", Octave="4'", FM=FMP(10), Cutoff=127, Decay=DEC(0.3), Sustain=0, Release=DEC(0.25)).mute([3, 4]) \
    .seq("C3 D#3 G3 A#3 G3 D#3 C3 D#3 F3 G#3 C4 G#3 F3 G#3 G3 D#3", "1/16", 35).fx(2, "Room", 24, 45, 55)

Prog("FX Per Voice").ch(1, Wave="Saw", Octave="8'").ch(2, Wave="Square", Octave="8'").ch(3, Wave="Saw", Octave="8'").ch(4, Wave="Triangle", Octave="8'") \
    .all(Cutoff=CUT(2200), Resonance=22, VCF_EG_Int=EG(1.0), Attack=ATK(0.03), Decay=DEC(0.8), Sustain=85, Release=DEC(0.6)).spread((-50, -18, 18, 50)) \
    .fx(1, "Chorus", 55, 25, 55).fx(2, "Phaser", 55, 15, 55).fx(3, "Flanger", 50, 12, 55).fx(4, "Ensemble", 60, 30, 55)
Prog("FX Dub Keys").all(Wave="Square", Octave="8'", Cutoff=CUT(900), Resonance=34, VCF_EG_Int=EG(2.4), Decay=DEC(0.25), Sustain=0, Release=DEC(0.2), Track="100%", VCO_LFO_Int=PWM(0.2), LFO_Speed=LFO(0.8)) \
    .spread((-30, -10, 10, 30)).fx(CH, "Tape Echo", 45, 60, 60)
Prog("FX Reverse Pad").all(Wave="Saw", Octave="8'", Cutoff=CUT(1800), Resonance=16, VCF_EG_Int=EG(0.8), Attack=ATK(0.04), Decay=DEC(1.0), Sustain=70, Release=DEC(0.3)).ch(2, Tune=0.1).ch(3, Tune=-0.1) \
    .spread((-40, -14, 14, 40)).fx(CH, "Reverse Verb", 55, 55, 55)
Prog("FX Rotary Organ").ch(1, Wave="Sine", Octave="16'").ch(2, Wave="Sine", Octave="8'").ch(3, Wave="Square", Octave="4'", Volume=60).ch(4, Wave="Sine", Octave="4'") \
    .all(Cutoff=CUT(5000), VCA_Mode="Gate", Attack=0, Release=0, Sustain=127).spread((-20, 20, -10, 10)).fx(CH, "Rotary", 80, 70, 40)
Prog("FX 4-Tap Lead", "Mono 1").ch(1, Wave="Saw", Octave="8'").ch(2, Wave="Square", Octave="8'", Tune=0.1).all(Cutoff=CUT(3500), Resonance=22, VCF_EG_Int=EG(1.0), Attack=ATK(0.01), Decay=DEC(0.6), Sustain=85, Release=DEC(0.3), Glide=20, Auto_Glide=True, VCO_LFO_Int=VIB(0.15), LFO_Speed=LFO(5.2)) \
    .mute([3, 4]).spread((-20, 20, 0, 0)).fx([1, 2], "4-Tap Delay", 32, DIV("1/8D"), 45)
Prog("FX Shimmer Pad").all(Wave="Triangle", Octave="8'", Cutoff=CUT(5000), Resonance=8, Attack=ATK(0.6), Decay=DEC(1.5), Sustain=100, Release=DEC(2.0)).ch([2, 4], Wave="Saw", Cutoff=CUT(2000)).spread((-45, -15, 15, 45)).fx(CH, "Vintage Pitch", 40, 100, 50)
Prog("FX Auto Pan Pad").all(Wave="Saw", Octave="8'", Cutoff=CUT(1300), Resonance=20, VCF_EG_Int=EG(1.0), Attack=ATK(0.3), Decay=DEC(1.2), Sustain=90, Release=DEC(0.8)).ch(2, Tune=0.1).ch(3, Tune=-0.1) \
    .fx([1, 3], "Auto Pan", 80, 55, 80).fx([2, 4], "Chorus Verb", 30, DECAY(2.5, "Chorus Verb"), 50)
Prog("FX Gated Snare", "Mono 1").mute([2, 3, 4]).ch(1, Wave="Noise", Cutoff=CUT(6000), Resonance=26, VCF_EG_Int=EG(-1.2), Decay=DEC(0.12), Sustain=0, Release=DEC(0.08), Volume=127, Track="0%").fx(1, "Gated Verb", 60, 50, 55)
Prog("FX Mood Keys").all(Wave="Saw", Octave="8'", Cutoff=CUT(3500), Resonance=16, VCF_EG_Int=EG(0.6), Attack=ATK(0.01), Decay=DEC(0.7), Sustain=75, Release=DEC(0.3)).ch(2, Tune=0.1).ch(3, Tune=-0.1).spread((-40, -14, 14, 40)).fx(CH, "Mood Filter", 70, 45, 60)

assert len(PRESETS) == 100, len(PRESETS)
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
