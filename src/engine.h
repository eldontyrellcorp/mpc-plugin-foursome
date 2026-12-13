// engine.h - Foursome's sound engine: four independent synth channels, each VCO -> 24 dB ladder low-pass
// -> VCA with its own ADSR and LFO, plus the play modes that combine them.
//
// Reads the effective parameter array (plain values, indexed by params.h). Everything audible runs at
// 2 x the host rate and is decimated per channel; envelopes, LFOs and parameter smoothing run at the
// control rate (host rate / 2) - except audio-rate FM, which is per sample.
//
// SPDX-License-Identifier: GPL-3.0-only

#pragma once

#include "params.h"
#include "fx.h"
#include "dsp.h"
#include "filters.h"

#include <algorithm>
#include <cmath>
#include <cstdint>

namespace foursome {

struct Performance
{
    float bend = 0.0f;          // -1..1
    float wheel = 0.0f;         // 0..1
    float pressure = 0.0f;      // 0..1
    double bpm = 120.0;
    bool playing = false, ppqValid = false, tempoValid = false;
    double ppq = 0.0;           // song position at the start of the chunk
};

// the eight LFO clock divisions, in beats per LFO cycle: whole, 1/2, 1/4, 1/4T, 1/8, 1/8T, 1/16, 1/32
constexpr float kClockBeats[8] = { 4.0f, 2.0f, 1.0f, 2.0f / 3.0f, 0.5f, 1.0f / 3.0f, 0.25f, 0.125f };
inline const char* clockName(int i)
{
    static const char* n[8] = { "1/1", "1/2", "1/4", "1/4T", "1/8", "1/8T", "1/16", "1/32" };
    return n[i < 0 ? 0 : (i > 7 ? 7 : i)];
}

// the step sequencer's step lengths in quarter notes, and their names
constexpr double kDivQ[kClockDivs] = { 0.125, 1.0 / 6, 0.1875, 0.25, 1.0 / 3, 0.375, 0.5, 2.0 / 3, 0.75, 1.0, 4.0 / 3, 1.5, 2.0, 8.0 / 3, 3.0, 4.0 };
inline const char* divName(int i)
{
    static const char* n[kClockDivs] = { "1/32", "1/16T", "1/32D", "1/16", "1/8T", "1/16D", "1/8", "1/4T", "1/8D", "1/4", "1/2T", "1/4D", "1/2", "1/1T", "1/2D", "1/1" };
    return n[i < 0 ? 0 : (i >= kClockDivs ? kClockDivs - 1 : i)];
}
inline int stepNote(int v) { return v - 2; }                          // a step's value to its note (>= 0)

// ---- the TRIG button sequences: Select 1-4 play single notes, 5-16 these 16-step patterns ------------
// semitones above the base note, kRest = no note
constexpr int kRest = -1000;
constexpr int kNumSeq = 12;
constexpr int kSeqs[kNumSeq][16] = {
    { 0, 0, 12, 0, 0, 7, 0, 0, 0, 0, 12, 0, 10, 0, 7, 0 },                       // 5  pulsing octaves
    { 0, kRest, 0, 12, kRest, 0, 7, kRest, 0, kRest, 0, 12, kRest, 10, kRest, 7 }, // 6  offbeat bass
    { 0, 3, 7, 12, 7, 3, 0, 3, 7, 12, 15, 12, 7, 3, 0, kRest },                  // 7  minor arpeggio
    { 0, 4, 7, 12, 7, 4, 0, 4, 7, 12, 16, 12, 7, 4, 0, kRest },                  // 8  major arpeggio
    { 0, 0, kRest, 0, 3, kRest, 0, 5, kRest, 0, 7, kRest, 5, 3, kRest, 0 },      // 9  walking
    { 12, kRest, 7, kRest, 10, kRest, 5, kRest, 12, kRest, 7, kRest, 3, kRest, 5, kRest }, // 10 slow melody
    { 0, 12, 0, 12, 0, 12, 0, 12, 7, 19, 7, 19, 5, 17, 5, 17 },                  // 11 octave jumps
    { 0, kRest, kRest, 0, kRest, kRest, 0, kRest, 0, kRest, kRest, 0, kRest, 0, kRest, kRest }, // 12 tresillo
    { 0, 7, 12, 7, 0, 7, 12, 19, 0, 7, 12, 7, 5, 12, 17, 12 },                   // 13 fifths
    { 0, 2, 3, 5, 7, 8, 10, 12, 10, 8, 7, 5, 3, 2, 0, kRest },                   // 14 scale run
    { 7, 7, 7, kRest, 5, 5, 5, kRest, 3, 3, 3, kRest, 0, 0, 0, kRest },          // 15 stepping down
    { 0, 12, 7, 12, 3, 12, 7, 12, 0, 12, 7, 12, 10, 12, 7, 12 },                 // 16 pedal
};

inline float exp2f_(float x) { return std::exp2(x); }

// Each oscillator is calibrated by hand with trimpots on the real thing, so each has its own small error:
// a tuning offset (cents) and a V/octave scale error (fraction), both scaled by the Analog knob.
constexpr float kTuneErrCents[kChannels] = { 3.4f, -5.1f, 5.6f, -2.3f };
constexpr float kScaleErr[kChannels] = { 0.0011f, -0.0016f, 0.0009f, -0.0007f };

struct Chan
{
    // ---- audio
    Osc osc;
    Noise noise;
    Env env;
    MoogLadder filt;
    Decimator2x dec;
    float dcX = 0.0f, dcY = 0.0f;
    float oscOut = 0.0f;                  // the raw oscillator output (neighbouring oscillators pull on each other)
    float drift = 0.0f, drift2 = 0.0f;    // slow random pitch wander, normalised
    float prevOut = 0.0f;                 // this channel's last (internal-rate) output: the FM source for the next one
    // ---- LFO
    float lfoPhase = 0.0f, lfoVal = 0.0f, lfoHeld = 0.0f;
    // ---- note
    bool gate = false;
    bool sounding = false;                // gate on, or still in release
    int note = 60;
    float vel = 1.0f;
    float pitch = 60.0f;                  // glided note, semitones
    uint32_t age = 0;
    float gateLevel = 0.0f;               // the organ-like "gate" VCA envelope
    // ---- smoothed control values
    float cutOct = 0.0f, res = 0.0f, tune = 0.0f, vol = 0.0f, pan = 0.5f, amp = 0.0f;
    // ---- per control tick, constant over the 4 internal samples
    float baseSemis = 60.0f, duty = 0.5f, ampStep = 0.0f, cutHz = 1000.0f, kLoop = 0.0f, fmPitch = 0.0f, fmCut = 0.0f, level = 1.0f;
    bool sync = false, noiseWave = false;
    int wave = wSaw;
    float trigPrev = 0.0f;
};

class Engine
{
public:
    void bind(const float* effective) { E_ = effective; }

    void setSampleRate(float sr)
    {
        sr_ = sr; fs_ = 2.0f * sr; ctrlRate_ = sr * 0.5f;
        smoothA_ = 1.0f - std::exp(-1.0f / (0.004f * ctrlRate_));
        for (auto& c : ch_) c.env.setSampleRate(ctrlRate_);
        for (auto& f : fx_) f.prepare(sr);
        reset();
    }

    void reset()
    {
        for (int i = 0; i < kChannels; ++i)
        {
            Chan& c = ch_[i];
            c.osc.reset(0.13f * (float)i); c.env.kill(); c.filt.reset(); c.dec.reset();
            c.dcX = c.dcY = c.prevOut = c.oscOut = 0.0f; c.drift = c.drift2 = 0.0f; c.gate = c.sounding = false; c.gateLevel = 0.0f; c.amp = 0.0f;
            c.lfoPhase = 0.0f; c.lfoVal = 0.0f; c.noise.s = 22222u + 7919u * (uint32_t)i; c.lfoHeld = 0.0f;
            c.trigPrev = 0.0f;
            seqOn_[i] = false;
            fx_[i].reset();
        }
        stepSeqStop();
        for (int g = 0; g < kChannels; ++g) { heldCount_[g] = 0; rr_[g] = 0; for (int s = 0; s < kChannels; ++s) slotGate_[g][s] = false; }
        clock_ = 0;
        snap();
    }

    // jump all smoothed values to their targets (after a program load)
    void snap() { snap_ = true; }

    // ---------------------------------------------------------------------------------------------
    // MIDI-ish entry points. midiCh 0..15.
    void noteOn(int midiCh, int note, float vel)
    {
        if (stepSeqActive())
        {
            // the step sequencer owns the voices: a key transposes it (C3 = as written) and starts it (AT KEY)
            seqKeys_.push(note);
            seqTranspose_ = note - 60;
            return;
        }
        forGroups(midiCh, [&](int leader) { groupOn(leader, note, vel); });
    }
    void noteOff(int midiCh, int note)
    {
        if (stepSeqActive())
        {
            seqKeys_.erase(note);
            if (!seqKeys_.empty()) seqTranspose_ = seqKeys_.back() - 60;
            return;
        }
        forGroups(midiCh, [&](int leader) { groupOff(leader, note); });
    }
    void allNotesOff()
    {
        seqKeys_.clear();
        stepSeqStop();
        for (int g = 0; g < kChannels; ++g) { heldCount_[g] = 0; for (int s = 0; s < kChannels; ++s) slotGate_[g][s] = false; }
        for (auto& c : ch_) releaseChan(c);
    }

    // the TRIG buttons (parameter edges are detected here): single notes or a sequence, on the channel's group
    void trigPress(int c, float vel = 1.0f)
    {
        const int sel = std::max(1, std::min(16, (int)std::lround(E_[gSelect])));
        if (sel <= 4) { trigNote_[c] = 36 + 12 * (sel - 1); groupOn(leaderOf(c), trigNote_[c], vel); trigHeld_[c] = true; return; }
        if (seqOn_[c]) { seqOn_[c] = false; seqStopNote(c); return; }
        seqOn_[c] = true; seqStep_[c] = 0; seqTime_[c] = 0.0f; seqSel_ = sel;
    }
    void trigRelease(int c)
    {
        if (trigHeld_[c]) { trigHeld_[c] = false; groupOff(leaderOf(c), trigNote_[c]); }
    }
    bool sequenceRunning(int c) const { return seqOn_[c]; }
    bool gateOn(int c) const { return ch_[c].gate; }

    // ---------------------------------------------------------------------------------------------
    // render n host samples into l / r (added to what is there)
    void render(float* l, float* r, int n, const Performance& perf)
    {
        perf_ = perf;
        for (int i = 0; i < n; ++i)
        {
            if ((clock_++ & 1) == 0) control(i);
            float sl = 0.0f, sr = 0.0f;
            // two internal samples per host sample
            float o[kChannels][2];
            for (int h = 0; h < 2; ++h)
                for (int c = 0; c < kChannels; ++c) o[c][h] = voiceSample(c);
            for (int c = 0; c < kChannels; ++c)
            {
                Chan& ch = ch_[c];
                float y = ch.dec.process(o[c][0], o[c][1]) * ch.vol;
                // DC blocker (PWM and the filter can leave a little)
                const float d = y - ch.dcX + 0.9995f * ch.dcY; ch.dcX = y; ch.dcY = d;
                const float ang = ch.pan * 1.5707963f;
                float cl = d * std::cos(ang), cr = d * std::sin(ang);       // equal-power: centre 0.707 each, an edge 1 / 0
                if (fx_[c].type != foursomefx::FxOff)
                {
                    cl *= kFxIn; cr *= kFxIn;
                    fx_[c].process(cl, cr);
                    cl *= 1.0f / kFxIn; cr *= 1.0f / kFxIn;
                }
                sl += cl;
                sr += cr;
            }
            const float m = masterGain_;
            float outL = sl * m, outR = sr * m;
            if (E_[gRefTone] >= 0.5f) { const float t = 0.2f * std::sin(refPh_); refPh_ += 6.2831853f * 440.0f / sr_; if (refPh_ > 6.2831853f) refPh_ -= 6.2831853f; outL += t; outR += t; }
            l[i] += fastTanh(outL);
            if (r) r[i] += fastTanh(outR);
        }
    }

    // the effects: called once per block, before render()
    void setupFx(int blockFrames, double bpm)
    {
        for (int c = 0; c < kChannels; ++c)
        {
            const int t = std::max(0, std::min((int)foursomefx::kNumFx - 1, (int)std::lround(E_[fxParam(c, xType)])));
            fx_[c].setup(t, E_[fxParam(c, xMix)] / 100.0f, E_[fxParam(c, xP1)] / 100.0f, E_[fxParam(c, xP2)] / 100.0f, bpm, blockFrames);
        }
    }
    // the step now playing (0..63), or -1; the plugin reads it for the lights and for recording
    int currentStep() const { return seqRunning_ ? seqCur_ : -1; }
    bool stepSeqActive() const { return E_[seqParam(sqPlay)] >= 0.5f; }

    // sequencer clock: called per host sample from render() through control(); tempo from the host or the internal clock
    float beatsPerSecond() const { return (float)((E_[gIntClock] < 0.5f && perf_.tempoValid ? perf_.bpm : (double)E_[gTempo]) / 60.0); }
    bool useHostClock() const { return E_[gIntClock] < 0.5f && perf_.playing; }

private:
    // ---- groups ----------------------------------------------------------------------------------
    int mode() const { return (int)std::lround(E_[gPlaymode]); }
    int midiOf(int c) const { return (int)std::lround(E_[chParam(c, fMidi)]); }     // 0 = omni, 1..16
    bool duo() const { const int m = mode(); return m == pmDuo1 || m == pmDuo2; }
    int keyOf(int c) const { return duo() ? midiOf(0) : midiOf(c); }
    int leaderOf(int c) const { const int k = keyOf(c); for (int i = 0; i < c; ++i) if (keyOf(i) == k) return i; return c; }
    template <class F> void forGroups(int midiCh, F f)
    {
        for (int c = 0; c < kChannels; ++c)
        {
            if (leaderOf(c) != c) continue;
            const int k = keyOf(c);
            if (k == 0 || k == midiCh + 1) f(c);
        }
    }
    int members(int leader, int* out) const
    {
        int n = 0;
        for (int c = leader; c < kChannels; ++c) if (keyOf(c) == keyOf(leader) && leaderOf(c) == leader) out[n++] = c;
        return n;
    }
    // slots of a group: Mono1 = one slot holding every member; Duo = two units; else one slot per member
    int slotsOf(int nMembers, int& perSlot) const
    {
        const int m = mode();
        if (nMembers == 1 || m == pmMono1) { perSlot = nMembers; return 1; }
        if (m == pmDuo1 || m == pmDuo2) { perSlot = nMembers / 2 > 0 ? nMembers / 2 : 1; return nMembers >= 2 ? 2 : 1; }
        perSlot = 1; return nMembers;
    }

    void groupOn(int leader, int note, float vel)
    {
        int mem[kChannels]; const int nm = members(leader, mem);
        int per; const int ns = slotsOf(nm, per);
        const int m = nm == 1 ? pmMono1 : mode();
        // held-note memory (Mono1, Poly1)
        if (m == pmMono1 || m == pmPoly1 || m == pmDuo1) pushHeld(leader, note, vel);
        int s = 0;
        if (m == pmMono1) s = 0;
        else if (m == pmMono2 || m == pmDuo1)
        {
            // already sounding in a slot? retrigger that one, else the next slot in turn
            s = -1; for (int i = 0; i < ns; ++i) if (slotGate_[leader][i] && slotNote_[leader][i] == note) s = i;
            if (s < 0) { s = rr_[leader] % ns; rr_[leader] = (rr_[leader] + 1) % ns; }
        }
        else
        {
            s = -1; for (int i = 0; i < ns; ++i) if (slotGate_[leader][i] && slotNote_[leader][i] == note) s = i;
            if (s < 0) { uint32_t best = 0xFFFFFFFFu; for (int i = 0; i < ns; ++i) if (!slotGate_[leader][i] && slotAge_[leader][i] < best) { best = slotAge_[leader][i]; s = i; } }
            if (s < 0) { uint32_t best = 0xFFFFFFFFu; for (int i = 0; i < ns; ++i) if (slotAge_[leader][i] < best) { best = slotAge_[leader][i]; s = i; } }
        }
        startSlot(leader, mem, per, s, note, vel, true);
    }

    void groupOff(int leader, int note)
    {
        int mem[kChannels]; const int nm = members(leader, mem);
        int per; const int ns = slotsOf(nm, per);
        const int m = nm == 1 ? pmMono1 : mode();
        const bool mem1 = (m == pmMono1 || m == pmPoly1 || m == pmDuo1);
        if (mem1) dropHeld(leader, note);
        if (m == pmMono1)
        {
            if (heldCount_[leader] > 0)
            {
                const Held& h = held_[leader][heldCount_[leader] - 1];
                if (slotNote_[leader][0] != h.note) startSlot(leader, mem, per, 0, h.note, h.vel, false);     // back to the previous key, no retrigger
            }
            else if (slotGate_[leader][0]) stopSlot(leader, mem, per, 0);
            return;
        }
        for (int s = 0; s < ns; ++s)
            if (slotGate_[leader][s] && slotNote_[leader][s] == note)
            {
                stopSlot(leader, mem, per, s);
                if (m == pmPoly1)
                {
                    // a held note that has no voice yet takes this one
                    for (int i = heldCount_[leader] - 1; i >= 0; --i)
                    {
                        bool playing = false;
                        for (int t = 0; t < ns; ++t) if (slotGate_[leader][t] && slotNote_[leader][t] == held_[leader][i].note) playing = true;
                        if (!playing) { startSlot(leader, mem, per, s, held_[leader][i].note, held_[leader][i].vel, true); break; }
                    }
                }
            }
    }

    void startSlot(int leader, const int* mem, int per, int s, int note, float vel, bool retrig)
    {
        slotGate_[leader][s] = true; slotNote_[leader][s] = note; slotAge_[leader][s] = ++ageCounter_;
        for (int j = 0; j < per; ++j) { const int c = mem[s * per + j]; if (c < kChannels) triggerChan(ch_[c], c, note, vel, retrig); }
    }
    void stopSlot(int leader, const int* mem, int per, int s)
    {
        slotGate_[leader][s] = false; slotAge_[leader][s] = ++ageCounter_;
        for (int j = 0; j < per; ++j) releaseChan(ch_[mem[s * per + j]]);
    }

    struct Held { int note; float vel; };
    void pushHeld(int g, int note, float vel)
    {
        dropHeld(g, note);
        if (heldCount_[g] < 16) held_[g][heldCount_[g]++] = { note, vel };
        else { for (int i = 1; i < 16; ++i) held_[g][i - 1] = held_[g][i]; held_[g][15] = { note, vel }; }
    }
    void dropHeld(int g, int note)
    {
        int j = 0;
        for (int i = 0; i < heldCount_[g]; ++i) if (held_[g][i].note != note) held_[g][j++] = held_[g][i];
        heldCount_[g] = j;
    }

    void triggerChan(Chan& c, int idx, int note, float vel, bool retrig)
    {
        const bool was = c.gate;
        const bool legato = E_[chParam(idx, fLegato)] >= 0.5f;
        const bool autoGlide = E_[chParam(idx, fAutoGlide)] >= 0.5f;
        const bool glide = E_[chParam(idx, fGlide)] >= 0.5f && (!autoGlide || was);
        c.gate = true; c.sounding = true; c.note = note; c.vel = vel; c.age = ++ageCounter_;
        if (!glide || !c.env.active()) c.pitch = (float)note;                 // a fresh note starts at pitch; glide only from a sounding one
        if (retrig && !(legato && was)) c.env.noteOn();
        else if (!c.env.active()) c.env.noteOn();
    }
    void releaseChan(Chan& c) { c.gate = false; c.env.noteOff(); }

    // ---- sequencer ----------------------------------------------------------------------------------
    void seqStopNote(int c) { if (seqNoteOn_[c]) { seqNoteOn_[c] = false; groupOff(leaderOf(c), seqNote_[c]); } }
    void sequencers()
    {
        const float stepSec = 0.25f / beatsPerSecond();        // 16th notes
        for (int c = 0; c < kChannels; ++c)
        {
            if (!seqOn_[c]) continue;
            seqTime_[c] -= 1.0f / ctrlRate_;
            if (seqNoteOn_[c] && seqTime_[c] < stepSec * 0.4f) seqStopNote(c);        // gate: 60 % of the step
            if (seqTime_[c] <= 0.0f)
            {
                seqTime_[c] += stepSec;
                const int sel = std::max(5, std::min(16, seqSel_));
                const int v = kSeqs[sel - 5][seqStep_[c] & 15];
                seqStep_[c] = (seqStep_[c] + 1) & 15;
                seqStopNote(c);
                if (v != kRest) { seqNote_[c] = 36 + v; seqNoteOn_[c] = true; groupOn(leaderOf(c), seqNote_[c], 0.9f); }
            }
        }
    }

    // ---- the step sequencer (as Envoy's: notes, rests and ties, a clock division, swing, gate length, probabilities) -------
    // It plays through the same group logic as the keys, so PLAYMODE decides who sounds each step: MONO 1 all four in
    // unison, MONO 2 / POLY the channels in turn, DUO the two units.
    template <class F> void forAllGroups(F f) { for (int c = 0; c < kChannels; ++c) if (leaderOf(c) == c) f(c); }
    void seqNoteOn(int note) { seqNote_v_ = note; seqSounding_ = true; forAllGroups([&](int g) { groupOn(g, note, 0.9f); }); }
    void seqNoteOff() { if (seqSounding_) { seqSounding_ = false; const int n = seqNote_v_; forAllGroups([&](int g) { groupOff(g, n); }); } }
    void stepSeqStop() { seqNoteOff(); seqRunning_ = false; seqCount_ = 0; seqStepAbs_ = -1; seqGateOff_ = -1.0; seqCur_ = 0; }
    int stepValue(int k) const { return (int)std::lround(E_[stepParam(k)]); }
    float rnd01() { rng_ = rng_ * 1664525u + 1013904223u; return (float)(rng_ >> 8) * (1.0f / 16777216.0f); }

    void stepSeq(double hostPpq)
    {
        if (!stepSeqActive()) { if (seqRunning_ || seqSounding_) stepSeqStop(); seqKeys_.clear(); return; }
        const bool atPlay = E_[seqParam(sqAtPlay)] >= 0.5f;
        if (!seqRunning_)
        {
            if (!atPlay && seqKeys_.empty()) return;
            seqRunning_ = true; seqCount_ = 0; seqStepAbs_ = -1; seqFreeQ_ = 0.0; seqGateOff_ = -1.0;
        }
        else if (!atPlay && seqKeys_.empty()) { stepSeqStop(); return; }
        const double dq = (double)beatsPerSecond() / (double)ctrlRate_;           // quarter notes per control tick
        const double q = useHostClock() && perf_.ppqValid ? hostPpq : seqFreeQ_;
        seqFreeQ_ += dq;
        const double L = kDivQ[std::max(0, std::min(kClockDivs - 1, (int)std::lround(E_[seqParam(sqDiv)])))];
        const double sw = std::max(0.25, std::min(0.75, (double)E_[seqParam(sqSwing)] / 100.0));
        const double pair = std::floor(q / (2.0 * L)), in = q - pair * 2.0 * L;
        const int second = in >= 2.0 * sw * L ? 1 : 0;
        const long long abs = (long long)pair * 2 + second;
        const double start = pair * 2.0 * L + (second ? 2.0 * sw * L : 0.0);
        const double len = second ? 2.0 * (1.0 - sw) * L : 2.0 * sw * L;
        const bool hostLocked = useHostClock() && perf_.ppqValid;
        if (abs != seqStepAbs_)
        {
            const bool first = seqStepAbs_ < 0 && !seqSounding_;
            const bool late = hostLocked && first && (q - start) > 0.15 * len;   // started mid-step: wait for the next grid step
            seqStepAbs_ = abs;
            if (late) return;
            seqGateOff_ = -1.0;
            const int n = std::max(1, std::min(kSeqSteps, (int)std::lround(E_[seqParam(sqLen)])));
            // host-locked: the pattern position follows the song position, so recording, playback and loops stay aligned
            const int pos = hostLocked ? (int)(((abs % n) + n) % n) : (int)(seqCount_ % n);
            ++seqCount_;
            seqCur_ = pos;
            const double g = 0.0625 + 0.9375 * (double)E_[seqParam(sqGate)] / 100.0;
            const double off = g >= 0.999 ? -1.0 : start + g * len;
            int v = stepValue(pos);
            const int next = stepValue((pos + 1) % n);
            if (v >= 2 && E_[seqParam(sqGateProb)] < 99.5f && rnd01() * 100.0f > E_[seqParam(sqGateProb)]) v = kStepRest;
            if (v == kStepTie) { if (next != kStepTie) seqGateOff_ = off; }
            else if (v < kStepTie) seqNoteOff();
            else
            {
                int note = stepNote(v);
                if (E_[seqParam(sqNoteProb)] > 0.1f && rnd01() * 100.0f < E_[seqParam(sqNoteProb)])
                {
                    int pool[kSeqSteps], np = 0;
                    for (int k = 0; k < n; ++k) { const int w = stepValue(k); if (w >= 2) pool[np++] = stepNote(w); }
                    note = np > 1 ? pool[(int)(rnd01() * (float)np) % np] : note + (int)std::lround((rnd01() - 0.5f) * 24.0f);
                }
                seqNoteOff();
                seqNoteOn(std::max(0, std::min(127, note + seqTranspose_)));
                seqGateOff_ = next == kStepTie ? -1.0 : off;
            }
        }
        if (seqGateOff_ >= 0.0 && q >= seqGateOff_) { seqGateOff_ = -1.0; seqNoteOff(); }
    }

    // ---- control tick (every 2 host samples) -----------------------------------------------------------
    static float lerpSnap(float cur, float target, float a, bool snap) { return snap ? target : cur + (target - cur) * a; }

    void control(int sampleInChunk)
    {
        const bool snap = snap_; snap_ = false;
        const float a = smoothA_;
        const float master = E_[gVolume] / 127.0f;
        masterGain_ = master * master * 1.35f;
        const float masterSemis = E_[gTune] / 100.0f;
        const int bendRange = (int)std::lround(E_[gBendRange]);
        const float drive = 0.5f + 2.5f * (E_[gDrive] / 127.0f);
        drive_ = drive;
        const float comp = E_[gBassLoss] / 127.0f;
        const float an = E_[gAnalog] / 127.0f;
        analog_ = an;
        // drift: low-passed noise (0.15 Hz) plus a faint faster wobble (3 Hz), unit rms each
        const float dA = std::exp(-6.2831853f * 0.15f / ctrlRate_), dB = std::exp(-6.2831853f * 3.0f / ctrlRate_);
        const float dGa = std::sqrt(3.0f * (1.0f + dA) / (1.0f - dA)), dGb = std::sqrt(3.0f * (1.0f + dB) / (1.0f - dB));
        if (sequencerNeeded()) sequencers();
        const double ppq = perf_.ppq + (double)sampleInChunk * perf_.bpm / (60.0 * (double)sr_);
        stepSeq(ppq);

        // trig buttons: edges of the momentary parameters
        for (int i = 0; i < kChannels; ++i)
        {
            const float t = E_[chParam(i, fTrig)];
            if (t >= 0.5f && ch_[i].trigPrev < 0.5f) trigPress(i);
            else if (t < 0.5f && ch_[i].trigPrev >= 0.5f) trigRelease(i);
            ch_[i].trigPrev = t;
        }

        for (int i = 0; i < kChannels; ++i)
        {
            Chan& c = ch_[i];
            auto P = [&](int f) { return E_[chParam(i, f)]; };

            // ---- LFO (S&H, sine, falling saw, square)
            const float lspd = P(fLfoSpeed) / 127.0f;
            const bool lsync = i > 0 && (int)std::lround(P(fSync)) == syLfo;
            const bool clk = P(fClock) >= 0.5f;
            float ph = c.lfoPhase;
            const float prevPh = ph;
            if (lsync) ph = ch_[i - 1].lfoPhase + lspd * 0.5f;
            else if (clk)
            {
                const float beats = kClockBeats[std::min(7, (int)(lspd * 8.0f))];
                if (perf_.playing && perf_.ppqValid && E_[gIntClock] < 0.5f) ph = (float)std::fmod(ppq / (double)beats, 1.0);
                else ph += beatsPerSecond() / beats / ctrlRate_;
            }
            else ph += 0.05f * std::pow(5000.0f, lspd) / ctrlRate_;       // 0.05 .. 250 Hz
            ph -= std::floor(ph);
            if (ph < prevPh - 0.5f || (lsync && ph != prevPh && ph < 0.02f && prevPh > 0.98f)) c.lfoHeld = c.noise.next();
            c.lfoPhase = ph;
            switch ((int)std::lround(P(fLfoWave)))
            {
                case lwSH: c.lfoVal = c.lfoHeld; break;
                case lwSine: c.lfoVal = std::sin(6.2831853f * ph); break;
                case lwSaw: c.lfoVal = 1.0f - 2.0f * ph; break;
                default: c.lfoVal = ph < 0.5f ? 1.0f : -1.0f; break;
            }

            // ---- envelope
            const float eA = 0.0005f * std::pow(10000.0f, P(fAtk) / 127.0f);
            const float eD = 0.002f * std::pow(5000.0f, P(fDec) / 127.0f);
            const float eR = 0.002f * std::pow(5000.0f, P(fRel) / 127.0f);
            c.env.set(eA, eD, P(fSus) / 127.0f, eR, false, false);
            const float env = c.env.next();
            if (c.sounding && !c.gate && !c.env.active()) c.sounding = false;

            // ---- glide
            const float gl = P(fGlide);
            if (gl >= 0.5f) { const float tau = 0.005f * std::pow(800.0f, gl / 127.0f); c.pitch += ((float)c.note - c.pitch) * (1.0f - std::exp(-1.0f / (tau * ctrlRate_))); }
            else c.pitch = (float)c.note;

            // ---- pitch
            const int oc = (int)std::lround(P(fOctave));
            float semis;
            if (oc == ocHi) semis = 84.0f; else if (oc == ocLo) semis = 24.0f;
            else semis = c.pitch + (oc == ocSub32 ? -24.0f : oc == oc16 ? -12.0f : oc == oc8 ? 0.0f : 12.0f);
            c.tune = lerpSnap(c.tune, P(fTune), a, snap);
            semis += c.tune + masterSemis;
            if (an > 0.0f)
            {
                c.drift = dA * c.drift + (1.0f - dA) * c.noise.next();
                c.drift2 = dB * c.drift2 + (1.0f - dB) * c.noise.next();
                const float cents = kTuneErrCents[i] + 2.6f * dGa * c.drift + 0.35f * dGb * c.drift2;      // cents
                semis += an * (cents * 0.01f) + an * (semis - 69.0f) * kScaleErr[i];
            }
            if (P(fBend) >= 0.5f) semis += perf_.bend * (float)bendRange;
            semis += 36.0f * (P(fVcoEg) / 63.0f) * env;
            const float lfoI = P(fVcoLfo) / 63.0f;                                  // + pitch, - pulse width
            if (lfoI > 0.0f) semis += 12.0f * lfoI * lfoI * c.lfoVal;
            c.baseSemis = semis;
            float pw = 0.5f;
            if (lfoI < 0.0f) pw += 0.7f * (-lfoI) * c.lfoVal;
            if (P(fPwm) >= 0.5f) pw -= 0.45f * perf_.wheel;
            c.duty = std::min(0.98f, std::max(0.02f, pw));
            c.wave = P(fWave) < 0.5f ? wSine : (P(fWave) < 1.5f ? wTri : (P(fWave) < 2.5f ? wPulse : wSaw));
            c.noiseWave = P(fWave) > 3.5f;
            c.sync = i > 0 && (int)std::lround(P(fSync)) == syVco;
            const float fm = P(fFm) / 63.0f;
            c.fmPitch = (i > 0 && fm < -0.01f) ? 24.0f * fm * fm : 0.0f;           // semitones per unit of the previous channel's output
            c.fmCut = (i > 0 && fm > 0.01f) ? 3.0f * fm : 0.0f;                     // octaves

            // ---- filter
            float oct = (P(fCutoff) / 127.0f) * 9.97f;                              // 16 Hz .. 16 kHz
            oct += 6.0f * (P(fVcfEg) / 63.0f) * env;
            oct += 4.0f * (P(fVcfLfo) / 127.0f) * c.lfoVal;
            const int tr = (int)std::lround(P(fTrack));
            oct += (tr == 2 ? 1.0f : tr == 1 ? 0.5f : 0.0f) * (c.pitch - 60.0f) / 12.0f;
            if (P(fAfter) >= 0.5f) oct += 5.0f * perf_.pressure;
            c.cutOct = lerpSnap(c.cutOct, oct, a, snap);
            c.cutHz = 16.0f * std::exp2(c.cutOct);
            c.res = lerpSnap(c.res, P(fRes) / 127.0f, a, snap);
            c.kLoop = resonanceToK(c.res);
            c.filt.set(c.cutHz, fs_, c.kLoop, comp);

            // ---- VCA
            const int vm = (int)std::lround(P(fVcaMode));
            float target;
            if (vm == vcaEg) target = env * (P(fVel) >= 0.5f ? 0.3f + 0.7f * c.vel : 1.0f);
            else if (vm == vcaGate)
            {
                // organ-like: ~2 ms in, ~5 ms out
                const float up = 1.0f - std::exp(-1.0f / (0.002f * ctrlRate_)), dn = 1.0f - std::exp(-1.0f / (0.005f * ctrlRate_));
                c.gateLevel += ((c.gate ? 1.0f : 0.0f) - c.gateLevel) * (c.gate ? up : dn);
                target = c.gateLevel * (P(fVel) >= 0.5f ? 0.3f + 0.7f * c.vel : 1.0f);
            }
            else target = 1.0f;
            if (snap) c.amp = target;
            c.ampStep = (target - c.amp) * 0.25f;                                    // ramp over the 4 internal samples
            const float v = P(fVol) / 127.0f;
            c.vol = lerpSnap(c.vol, v * v * 0.9f, a, snap);
            c.pan = lerpSnap(c.pan, (P(fPan) + 64.0f) / 127.0f, a, snap);
            c.level = 0.5f;
        }
    }

    bool sequencerNeeded() const { for (int c = 0; c < kChannels; ++c) if (seqOn_[c]) return true; return false; }

    // one internal-rate sample of one channel (already post VCA, pre volume / pan)
    float voiceSample(int idx)
    {
        Chan& c = ch_[idx];
        float semis = c.baseSemis;
        if (c.fmPitch != 0.0f) semis += c.fmPitch * ch_[idx - 1].prevOut;
        float hz = 440.0f * exp2f_((semis - 69.0f) * (1.0f / 12.0f));
        float pull = 1.0f;
        if (analog_ > 0.0f)
        {
            const float r = hz * (1.0f / 8000.0f);
            hz *= 1.0f - 0.012f * analog_ * r * r;                                    // the exponential converter flattens at high pitch
            pull = 1.0f + 0.0012f * analog_ * ch_[(idx + kChannels - 1) % kChannels].oscOut;   // neighbouring oscillators pull on each other
        }
        float dt = hz * pull / fs_; if (dt > 0.45f) dt = 0.45f; if (dt < 1e-6f) dt = 1e-6f;
        const float duty = std::max(c.duty, 2.0f * dt);
        float x;
        if (c.sync && idx > 0 && ch_[idx - 1].osc.wrapped()) x = c.osc.nextSynced(c.wave, dt, duty, ch_[idx - 1].osc.wrapFrac(), analog_);
        else if (c.sync && idx > 0) x = c.osc.nextSynced(c.wave, dt, duty, -1.0f, analog_);
        else x = c.osc.next(c.wave, dt, duty, analog_);
        c.oscOut = x;
        if (c.noiseWave) x = c.noise.next();
        if (c.fmCut != 0.0f) c.filt.set(c.cutHz * exp2f_(c.fmCut * ch_[idx - 1].prevOut * 2.0f), fs_, c.kLoop, E_[gBassLoss] / 127.0f);
        float y = c.filt.process(x * c.level, drive_);
        c.amp += c.ampStep;
        y *= c.amp * 1.6f;
        c.prevOut = y;
        return y;
    }

    const float* E_ = nullptr;
    float sr_ = 48000.0f, fs_ = 96000.0f, ctrlRate_ = 24000.0f, smoothA_ = 0.05f;
    Performance perf_;
    Chan ch_[kChannels];
    bool snap_ = true;
    uint32_t clock_ = 0, ageCounter_ = 0;
    float masterGain_ = 0.5f, drive_ = 1.0f, refPh_ = 0.0f, analog_ = 0.0f;

    // group state, indexed by group leader
    Held held_[kChannels][16] = {};
    int heldCount_[kChannels] = {};
    int rr_[kChannels] = {};
    bool slotGate_[kChannels][kChannels] = {};
    int slotNote_[kChannels][kChannels] = {};
    uint32_t slotAge_[kChannels][kChannels] = {};
    // TRIG / sequencer
    bool trigHeld_[kChannels] = {};
    int trigNote_[kChannels] = {};
    bool seqOn_[kChannels] = {}, seqNoteOn_[kChannels] = {};
    int seqStep_[kChannels] = {}, seqNote_[kChannels] = {}, seqSel_ = 5;
    float seqTime_[kChannels] = {};
    // the step sequencer
    struct KeyList   // the keys held while the step sequencer runs (fixed size: nothing allocates in the audio thread)
    {
        int n = 0, k[16] = {};
        bool empty() const { return n == 0; }
        void clear() { n = 0; }
        int back() const { return k[n - 1]; }
        void erase(int note) { int j = 0; for (int i = 0; i < n; ++i) if (k[i] != note) k[j++] = k[i]; n = j; }
        void push(int note) { erase(note); if (n == 16) { for (int i = 1; i < 16; ++i) k[i - 1] = k[i]; n = 15; } k[n++] = note; }
    } seqKeys_;
    bool seqRunning_ = false, seqSounding_ = false;
    int seqNote_v_ = 60, seqTranspose_ = 0, seqCur_ = 0;
    long long seqCount_ = 0, seqStepAbs_ = -1;
    double seqFreeQ_ = 0.0, seqGateOff_ = -1.0;
    uint32_t rng_ = 12345u;
    static constexpr float kFxIn = 0.5f;
    foursomefx::FxSlot fx_[kChannels];
};

} // namespace foursome
