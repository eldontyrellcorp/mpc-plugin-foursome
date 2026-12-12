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

// ---- appended later (the order stays permanent): one effect per channel, then the step sequencer
enum FxField { xType = 0, xMix, xP1, xP2, kPerFx };                 // 0..38, then 0..100 %
constexpr int kFx0 = kChannelSel + 1;
constexpr int fxParam(int ch, int field) { return kFx0 + ch * kPerFx + field; }
constexpr int kSeq0 = kFx0 + kChannels * kPerFx;
enum SeqField { sqPlay = 0, sqAtPlay, sqLen, sqDiv, sqSwing, sqGate, sqGateProb, sqNoteProb, sqPage, sqRecord, sqRestBtn, sqTieBtn, kSeqFields };
constexpr int seqParam(int field) { return kSeq0 + field; }
constexpr int kSeqSteps = 64;
constexpr int kStep0 = kSeq0 + kSeqFields;                          // step k: 0 rest, 1 tie, 2 + note (0..127)
constexpr int stepParam(int k) { return kStep0 + k; }
constexpr int kRandom = kStep0 + kSeqSteps;                         // the RANDOM PATCH button (momentary)
constexpr int kNumParams = kRandom + 1;
constexpr int kStepRest = 0, kStepTie = 1;
constexpr int kClockDivs = 16;

enum Playmode { pmMono1 = 0, pmMono2, pmPoly1, pmPoly2, pmDuo1, pmDuo2 };
enum WaveSel { wvSine = 0, wvTri, wvSquare, wvSaw, wvNoise };
enum Octave { ocSub32 = 0, oc16, oc8, oc4, ocHi, ocLo };
enum VcaMode { vcaEg = 0, vcaGate, vcaOn };
enum SyncSel { syOff = 0, syVco, syLfo };
enum LfoWave { lwSH = 0, lwSine, lwSaw, lwSquare };

} // namespace foursome
