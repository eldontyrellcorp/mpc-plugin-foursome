// params.h - Foursome's parameter indices. The order is permanent (saved in projects): only append.
//
// Index 0 is the master Volume. Then the global parameters, then four identical blocks of kPerCh
// parameters (one per synth channel), then the panel view parameter.
//
// SPDX-License-Identifier: GPL-3.0-only

#pragma once

namespace foursome {

enum Global
{
    gVolume = 0, gTune, gPlaymode, gDrive, gBassLoss, gSelect, gIntClock, gTempo, gBendRange, gRefTone, gAnalog,
    kNumGlobal
};

// the fields of one channel block
enum Field
{
    fWave = 0, fOctave, fGlide, fVcoEg, fTune, fVcoLfo, fSync, fFm,   // fSync: 0 off, 1 VCO sync, 2 LFO sync (the SYNC switch)
    fCutoff, fRes, fVcfEg, fVcfLfo, fTrack,
    fVcaMode, fPan, fVol,
    fLfoWave, fLfoSpeed,
    fAtk, fDec, fSus, fRel,
    fTrig,
    fBend, fPwm, fAfter, fVel, fAutoGlide, fLegato, fClock, fMidi,
    kPerCh
};

constexpr int kChannels = 4;
constexpr int kCh0 = kNumGlobal;
constexpr int chParam(int ch, int field) { return kCh0 + ch * kPerCh + field; }
constexpr int kChannelSel = kCh0 + kChannels * kPerCh;         // panel view: which channel the CHANNEL page shows
constexpr int kNumParams = kChannelSel + 1;

enum Playmode { pmMono1 = 0, pmMono2, pmPoly1, pmPoly2, pmDuo1, pmDuo2 };
enum WaveSel { wvSine = 0, wvTri, wvSquare, wvSaw, wvNoise };
enum Octave { ocSub32 = 0, oc16, oc8, oc4, ocHi, ocLo };
enum VcaMode { vcaEg = 0, vcaGate, vcaOn };
enum SyncSel { syOff = 0, syVco, syLfo };
enum LfoWave { lwSH = 0, lwSine, lwSaw, lwSquare };

} // namespace foursome
