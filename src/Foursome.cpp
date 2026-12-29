// Foursome - four independent analogue-style synth channels for the MPC, by Stephane Schmitz.
//
// Each channel is a complete voice: oscillator (sine / triangle / square / saw / noise, 32'-4' or a
// fixed HI / LO pitch), a 24 dB/oct transistor-ladder low-pass with self-oscillation, VCA, ADSR and
// LFO. Channels 2-4 can sync to, and frequency-modulate (pitch or filter cutoff) the channel before
// them. The channels can be played alone, stacked, round-robin, or as a four-voice polyphonic synth.
// The emphasis is on the filter (filters.h). No maker's name, artwork or patches are used. See DESIGN.md.
//
// SPDX-License-Identifier: GPL-3.0-only

#include "mpc_plugin.h"
#include "params.h"
#include "engine.h"
#include "fx.h"
#include "presets_gen.h"

#include <array>
#include <chrono>
#include <atomic>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <string>
#include <vector>

using namespace foursome;

class Foursome : public mpc::Plugin
{
public:
    Foursome() : mpc::Plugin(makeInfo())
    {
        auto knob = [&](const std::string& id, const std::string& name, float def) { addParam(mpc::floatParam(id.c_str(), name.c_str(), 0.0f, 127.0f, def, "", 0)); };
        auto bip = [&](const std::string& id, const std::string& name, float def) { addParam(mpc::floatParam(id.c_str(), name.c_str(), -64.0f, 63.0f, def, "", 0)); };
        auto flag = [&](const std::string& id, const std::string& name, bool def) { addParam(mpc::boolParam(id.c_str(), name.c_str(), def)); };

        // ---- global ------------------------------------------------------------------------------
        knob("vol", "Volume", 100);
        addParam(mpc::floatParam("mtune", "Master Tune", -100.0f, 100.0f, 0.0f, "ct", 0));
        addParam(mpc::choiceParam("pmode", "Playmode", { "Mono 1", "Mono 2", "Poly 1", "Poly 2", "Duo 1", "Duo 2" }, pmPoly1));
        knob("drive", "Filter Drive", 30);
        knob("comp", "Res Comp", 0);
        addParam(mpc::intParam("sel", "Select", 1, 16, 1));
        flag("iclk", "Int Clock", false);
        addParam(mpc::intParam("tempo", "Tempo", 40, 240, 120, "BPM"));
        addParam(mpc::intParam("bend", "Bend Range", 1, 12, 2, "st"));
        flag("ref", "440 Hz", false);
        knob("analog", "Analog", 64);

        // ---- the four channels -----------------------------------------------------------------------
        const std::vector<std::string> midi = { "Omni", "1", "2", "3", "4", "5", "6", "7", "8", "9", "10", "11", "12", "13", "14", "15", "16" };
        for (int c = 1; c <= kChannels; ++c)
        {
            const std::string n = "Ch" + std::to_string(c) + " ", id = "c" + std::to_string(c);
            addParam(mpc::choiceParam((id + "wave").c_str(), (n + "Wave").c_str(), { "Sine", "Triangle", "Square", "Saw", "Noise" }, wvSaw));
            addParam(mpc::choiceParam((id + "oct").c_str(), (n + "Octave").c_str(), { "32'", "16'", "8'", "4'", "HI", "LO" }, oc8));
            knob(id + "glide", n + "Glide", 0);
            bip(id + "veg", n + "VCO EG Int", 0);
            addParam(mpc::floatParam((id + "tune").c_str(), (n + "Tune").c_str(), -7.0f, 7.0f, 0.0f, "st", 1));
            bip(id + "vlfo", n + "VCO LFO Int", 0);
            addParam(mpc::choiceParam((id + "sync").c_str(), (n + "Sync").c_str(), { "Off", "VCO", "LFO" }, syOff));
            bip(id + "fm", n + "FM", 0);
            knob(id + "cut", n + "Cutoff", 90);
            knob(id + "res", n + "Resonance", 0);
            bip(id + "feg", n + "VCF EG Int", 0);
            knob(id + "flfo", n + "VCF LFO Int", 0);
            addParam(mpc::choiceParam((id + "trk").c_str(), (n + "Track").c_str(), { "0%", "50%", "100%" }, 1));
            addParam(mpc::choiceParam((id + "vca").c_str(), (n + "VCA Mode").c_str(), { "EG", "Gate", "On" }, vcaEg));
            bip(id + "pan", n + "Pan", 0);
            knob(id + "vol", n + "Volume", 100);
            addParam(mpc::choiceParam((id + "lw").c_str(), (n + "LFO Wave").c_str(), { "S&H", "Sine", "Saw", "Square" }, lwSine));
            knob(id + "ls", n + "LFO Speed", 64);
            knob(id + "a", n + "Attack", 0);
            knob(id + "d", n + "Decay", 64);
            knob(id + "s", n + "Sustain", 100);
            knob(id + "r", n + "Release", 40);
            flag(id + "trig", n + "Trig", false);
            flag(id + "pb", n + "Pitch Bend", true);
            flag(id + "pwm", n + "Mod Wheel PWM", true);
            flag(id + "at", n + "Aftertouch VCF", true);
            flag(id + "vel", n + "Velocity", true);
            flag(id + "ag", n + "Auto Glide", false);
            flag(id + "leg", n + "Legato", false);
            flag(id + "lck", n + "LFO Clock Sync", false);
            addParam(mpc::choiceParam((id + "midi").c_str(), (n + "MIDI Ch").c_str(), midi, 0));
        }
        addParam(mpc::choiceParam("vch", "Channel Select", { "Ch 1", "Ch 2", "Ch 3", "Ch 4" }, 0));      // panel view

        // ---- appended: one effect per channel (the types are Noema's), then the step sequencer ----------------------------
        for (int c = 1; c <= kChannels; ++c)
        {
            const std::string n = "Ch" + std::to_string(c) + " FX ", id = "c" + std::to_string(c) + "fx";
            addParam(mpc::intParam((id + "t").c_str(), (n + "Type").c_str(), 0, foursomefx::kNumFx - 1, 0));
            addParam(mpc::intParam((id + "m").c_str(), (n + "Mix").c_str(), 0, 100, 30, "%"));
            addParam(mpc::intParam((id + "1").c_str(), (n + "P1").c_str(), 0, 100, 50, "%"));
            addParam(mpc::intParam((id + "2").c_str(), (n + "P2").c_str(), 0, 100, 50, "%"));
        }
        flag("sqon", "Seq Play", false);
        flag("sqap", "Seq At Play", false);
        addParam(mpc::intParam("sqlen", "Seq Length", 1, kSeqSteps, 16));
        addParam(mpc::intParam("sqdiv", "Seq Div", 0, kClockDivs - 1, 3));
        addParam(mpc::intParam("sqsw", "Seq Swing", 25, 75, 50, "%"));
        addParam(mpc::intParam("sqgate", "Seq Gate", 0, 100, 47, "%"));
        addParam(mpc::intParam("sqgp", "Seq Gate Prob", 0, 100, 100, "%"));
        addParam(mpc::intParam("sqnp", "Seq Note Prob", 0, 100, 0, "%"));
        addParam(mpc::intParam("sqpage", "Seq Page", 1, 4, 1));
        flag("sqrec", "Seq Record", false);
        flag("sqrest", "Seq Rest", false);
        flag("sqtie", "Seq Tie", false);
        static const int kDefSeq[16] = { 0 + 2 + 48, 0, 12 + 50, 0 + 50, 0, 7 + 50, 0, 0 + 50, 12 + 50, 0, 10 + 50, 0, 7 + 50, 0, 3 + 50, 0 };
        for (int k = 0; k < kSeqSteps; ++k)
            addParam(mpc::intParam(("st" + std::to_string(k + 1)).c_str(), ("Step " + std::to_string(k + 1)).c_str(), 0, 129, k < 16 ? kDefSeq[k] : 0));
        flag("rand", "Randomize", false);

        if (numParams() != kNumParams) mpc::log("Foursome: parameter count %d != %d", numParams(), (int)kNumParams);
        for (int i = 0; i < kNumParams; ++i) E_[i] = param(i).def;
        engine_.bind(E_);
        buildCcMap();
        addPresets();
    }

    void prepare(double sampleRate, int) override
    {
        sr_ = (float)sampleRate;
        engine_.setSampleRate(sr_);
        reset();
    }

    void reset() override
    {
        engine_.reset();
        bend_ = wheel_ = pressure_ = 0.0f;
        for (int i = 0; i < kNumParams; ++i) E_[i] = get(i);
        engine_.snap();
    }

    bool formatValue(int index, float plain, std::string& out) override
    {
        char b[32];
        if (index == gTune) { std::snprintf(b, sizeof b, "%+d ct", (int)std::lround(plain)); out = b; return true; }
        if (index == gBassLoss || index == gDrive) return false;
        if (index >= kFx0 && index < kSeq0)
        {
            const int c = (index - kFx0) / kPerFx, f = (index - kFx0) % kPerFx;
            const int t = std::max(0, std::min((int)foursomefx::kNumFx - 1, (int)std::lround(get(fxParam(c, xType)))));
            if (f == xType) { out = foursomefx::fxNames()[std::max(0, std::min((int)foursomefx::kNumFx - 1, (int)std::lround(plain)))]; return true; }
            if (f == xMix) { std::snprintf(b, sizeof b, "%d%%", (int)std::lround(plain)); out = b; return true; }
            char t2[40]; foursomefx::fxParamText(t, f == xP1 ? 0 : 1, plain / 100.0f, t2, sizeof t2); out = t2; return true;
        }
        if (index >= kSeq0 && index < kNumParams)
        {
            const int f = index - kSeq0;
            if (f == sqLen) { std::snprintf(b, sizeof b, "%d steps", (int)std::lround(plain)); out = b; return true; }
            if (f == sqDiv) { out = divName((int)std::lround(plain)); return true; }
            if (f == sqSwing || f == sqGate || f == sqGateProb || f == sqNoteProb) { std::snprintf(b, sizeof b, "%d%%", (int)std::lround(plain)); out = b; return true; }
            if (f == sqPage) { const int p = (int)std::lround(plain); std::snprintf(b, sizeof b, "%d-%d", 16 * (p - 1) + 1, 16 * p); out = b; return true; }
            if (f >= kSeqFields)
            {
                const int v = (int)std::lround(plain);
                static const char* nn[12] = { "C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B" };
                if (v == kStepRest) out = "Rest"; else if (v == kStepTie) out = "Tie";
                else { std::snprintf(b, sizeof b, "%s%d", nn[(v - 2) % 12], (v - 2) / 12 - 1); out = b; }
                return true;
            }
        }
        if (index >= kCh0 && index < kChannelSel)
        {
            const int ch = (index - kCh0) / kPerCh, f = (index - kCh0) % kPerCh;
            switch (f)
            {
                case fGlide: if (plain < 0.5f) { out = "Off"; return true; } return false;
                case fLfoSpeed:
                    if (ch > 0 && (int)std::lround(get(chParam(ch, fSync))) == syLfo) { std::snprintf(b, sizeof b, "%d deg", (int)std::lround(plain / 127.0f * 180.0f)); out = b; return true; }
                    if (getBool(chParam(ch, fClock))) { out = clockName((int)std::min(7.0f, plain / 127.0f * 8.0f)); return true; }
                    { const float hz = 0.05f * std::pow(5000.0f, plain / 127.0f); std::snprintf(b, sizeof b, hz < 10.0f ? "%.2f Hz" : "%.0f Hz", hz); out = b; return true; }
                case fTune: std::snprintf(b, sizeof b, "%+.1f st", plain); out = b; return true;
                default: return false;
            }
        }
        return false;
    }

    void parameterChanged(int index, float plain) override
    {
        // a short tap can set and clear the button between two audio blocks: catch the press here, not by polling
        if (index == kRandom && plain >= 0.5f) randReq_.store(true);
        // regrouping channels or changing the play mode while keys are down would leave notes behind
        if (index == gPlaymode || index == seqParam(sqPlay) || index == seqParam(sqAtPlay) || (index >= kCh0 && index < kChannelSel && (index - kCh0) % kPerCh == fMidi)) panic_.store(true);
        if (index == seqParam(sqRecord)) recStart_.store(true);
    }

    void process(mpc::ProcessContext& ctx) override
    {
        const int n = ctx.numFrames;
        float* outL = ctx.outputs[0];
        float* outR = ctx.numOutputs > 1 ? ctx.outputs[1] : outL;
        std::fill(outL, outL + n, 0.0f);
        if (outR != outL) std::fill(outR, outR + n, 0.0f);
        for (int i = 0; i < kNumParams; ++i) E_[i] = get(i);
        if (panic_.exchange(false)) engine_.allNotesOff();
        tellHost();
        if (recStart_.exchange(false)) recPtr_ = 0;
        {
            const bool r = randReq_.exchange(false) || E_[kRandom] >= 0.5f;
            if (r)
            {
                randomise();
                setNormalised(kRandom, 0.0f);          // the button springs back at once: a saved project never holds it pressed
                for (int i = 0; i < kNumParams; ++i) E_[i] = get(i);
                engine_.snap();
            }
            prevRand_ = false;
        }
        if (E_[seqParam(sqRestBtn)] >= 0.5f) { recordStep(kStepRest); setNormalised(seqParam(sqRestBtn), 0.0f); notify(seqParam(sqRestBtn)); }
        if (E_[seqParam(sqTieBtn)] >= 0.5f) { recordStep(kStepTie); setNormalised(seqParam(sqTieBtn), 0.0f); notify(seqParam(sqTieBtn)); }

        Performance perf;
        const bool tempo = ctx.transport.tempoValid;
        perf.bpm = tempo ? ctx.transport.bpm : (double)E_[gTempo];
        perf.playing = ctx.transport.playing && tempo;
        perf.ppqValid = ctx.transport.ppqValid;
        perf.tempoValid = tempo;

        engine_.setupFx(n, perf.bpm);
        int pos = 0, ev = 0;
        while (pos < n)
        {
            while (ev < ctx.numMidiEvents && ctx.midi[ev].sampleOffset <= pos) handleMidi(ctx.midi[ev++]);
            int chunk = std::min(32, n - pos);
            if (ev < ctx.numMidiEvents) chunk = std::min(chunk, std::max(1, ctx.midi[ev].sampleOffset - pos));
            perf.bend = bend_; perf.wheel = wheel_; perf.pressure = pressure_;
            perf.ppq = ctx.transport.ppqPos + (double)pos * perf.bpm / (60.0 * (double)ctx.sampleRate);
            engine_.render(outL + pos, outR != outL ? outR + pos : nullptr, chunk, perf);
            pos += chunk;
        }
        tellHost();
    }

private:
    static mpc::PluginInfo makeInfo()
    {
        mpc::PluginInfo info;
        info.name = "Foursome";
        info.vendor = "Stephane Schmitz";
        info.uniqueId = MPC_FOURCC('S', 'z', 'F', 's');          // == plugin.json "uid"
        info.version = 1100;      // 1.1.0.0
        info.isInstrument = true;
        info.numInputs = 0;
        info.numOutputs = 2;
        info.tailSamples = 0;
        return info;
    }

    // MIDI CC -> control, by the control's name. The standard "sound controller" numbers where one fits, the rest on
    // numbers the MIDI spec leaves undefined or general purpose. A name that starts "Ch# " is each channel strip's
    // own control: the CC moves it on every strip that listens to the event's MIDI channel (or to all, OMNI), so four
    // MIDI channels play and tweak four sounds. The others (master volume, tune, tempo, sequencer) answer on any channel.
    // CC 1 (mod wheel) and CC 120/123 (all notes off) are handled apart. Keep README.md's table in step.
    struct CcMap { int cc; const char* name; };
    static const CcMap* ccMap(int& n)
    {
        static const CcMap map[] = {
            {3, "Volume"},
            {5, "Ch# Glide"},
            {7, "Ch# Volume"},
            {9, "Ch# Wave"},
            {10, "Ch# Pan"},
            {14, "Ch# Octave"},
            {15, "Ch# VCO EG Int"},
            {16, "Ch# Sync"},
            {17, "Ch# FM"},
            {18, "Ch# VCF EG Int"},
            {19, "Ch# VCF LFO Int"},
            {20, "Ch# Track"},
            {21, "Ch# VCA Mode"},
            {22, "Ch# LFO Wave"},
            {23, "Ch# FX P1"},
            {24, "Ch# FX P2"},
            {25, "Ch# Trig"},
            {26, "Ch# Pitch Bend"},
            {27, "Ch# Mod Wheel PWM"},
            {28, "Ch# Aftertouch VCF"},
            {29, "Ch# Velocity"},
            {30, "Ch# Auto Glide"},
            {31, "Ch# Legato"},
            {71, "Ch# Resonance"},
            {72, "Ch# Release"},
            {73, "Ch# Attack"},
            {74, "Ch# Cutoff"},
            {75, "Ch# Decay"},
            {76, "Ch# LFO Speed"},
            {77, "Ch# VCO LFO Int"},
            {79, "Ch# Sustain"},
            {80, "Ch# LFO Clock Sync"},
            {81, "Master Tune"},
            {82, "Playmode"},
            {83, "Filter Drive"},
            {85, "Res Comp"},
            {86, "Int Clock"},
            {87, "Tempo"},
            {89, "Bend Range"},
            {90, "Analog"},
            {91, "Ch# FX Mix"},
            {94, "Ch# Tune"},
            {102, "Seq Play"},
            {103, "Seq At Play"},
            {104, "Seq Gate"},
            {105, "Seq Swing"}
        };
        n = (int)(sizeof(map) / sizeof(map[0]));
        return map;
    }
    void buildCcMap()
    {
        for (auto& row : ccParam_) row.fill(-1);
        int n = 0;
        const CcMap* map = ccMap(n);
        for (int k = 0; k < n; ++k)
        {
            const bool strip = std::strncmp(map[k].name, "Ch# ", 4) == 0;
            ccGlobal_[(size_t)map[k].cc] = !strip;
            for (int c = 0; c < (strip ? kChannels : 1); ++c)
            {
                const std::string want = strip ? "Ch" + std::to_string(c + 1) + " " + (map[k].name + 4) : std::string(map[k].name);
                for (int i = 0; i < numParams(); ++i)
                    if (param(i).name == want) { ccParam_[(size_t)map[k].cc][(size_t)c] = (short)i; break; }
                if (ccParam_[(size_t)map[k].cc][(size_t)c] < 0) mpc::log("Foursome: CC %d: no parameter %s", map[k].cc, want.c_str());
            }
        }
    }

    // A controller moves its control (and the host's screen with it); a switch takes its position from an equal part
    // of 0..127.
    void controlChange(int midiChannel, int cc, int value)
    {
        if (cc < 0 || cc > 127) return;
        const float x = (float)std::max(0, std::min(127, value)) / 127.0f;
        for (int c = 0; c < kChannels; ++c)
        {
            const int i = ccParam_[(size_t)cc][(size_t)c];
            if (i < 0) continue;
            if (!ccGlobal_[(size_t)cc])
            {
                const int listens = (int)std::lround(E_[chParam(c, fMidi)]);      // 0 = omni, 1..16
                if (listens != 0 && listens != midiChannel + 1) continue;
            }
            const mpc::Param& p = param(i);
            const int steps = p.kind == mpc::Param::Kind::Choice ? (int)p.choices.size() : (p.kind == mpc::Param::Kind::Bool ? 2 : 0);
            setNormalised(i, steps >= 2 ? (float)std::max(0, std::min(steps - 1, (int)(x * (float)steps))) / (float)(steps - 1) : x);
            E_[i] = get(i);
            notify(i);
            if (ccGlobal_[(size_t)cc]) break;
        }
    }

    void handleMidi(const mpc::MidiEvent& e)
    {
        if (e.isNoteOn() && E_[seqParam(sqRecord)] >= 0.5f) recordStep(kStepTie + 1 + e.note());
        if (e.isNoteOn()) engine_.noteOn(e.channel(), e.note(), e.velocity() / 127.0f);
        else if (e.isNoteOff()) engine_.noteOff(e.channel(), e.note());
        else if (e.isPitchBend()) bend_ = (float)(((int)e.data[2] << 7 | (int)e.data[1]) - 8192) / 8192.0f;
        else if (e.isAftertouch()) pressure_ = e.data[1] / 127.0f;
        else if (e.isController())
        {
            if (e.data[1] == 1) wheel_ = e.data[2] / 127.0f;
            else if (e.data[1] == 120 || e.data[1] == 123) engine_.allNotesOff();
            else controlChange(e.channel(), e.data[1], e.data[2]);
        }
    }

    // ------------------------------------------------------------------------------------------------
    // programs: src/presets_gen.h (tools/make_presets.py): (parameter name, plain value) on top of the defaults
    void addPresets()
    {
        std::vector<float> base((size_t)numParams());
        for (int i = 0; i < numParams(); ++i) base[(size_t)i] = param(i).def;
        for (int p = 0; p < kNumPresets; ++p)
        {
            const PresetDef& def = kPresets[p];
            std::vector<float> v = base;
            for (int k = 0; k < def.count; ++k)
            {
                int idx = -1;
                for (int i = 0; i < numParams(); ++i) if (param(i).name == def.values[k].name) { idx = i; break; }
                if (idx >= 0) v[(size_t)idx] = def.values[k].value;
                else mpc::log("Foursome: program %s: unknown parameter %s", def.name, def.values[k].name);
            }
            addProgram(def.name, v);
        }
    }

    // RECORD: the notes played, then the REST and TIE buttons, fill the steps one after the other from step 1 (while the
    // sequence runs, a note goes to the step playing). The values are told to the host so its knobs show them.
    void recordStep(int value)
    {
        const int cur = engine_.currentStep();
        const int k = cur >= 0 ? cur : recPtr_++;
        if (k >= kSeqSteps) return;
        setNormalised(stepParam(k), param(stepParam(k)).toNormalised((float)value));
        notify(stepParam(k));
        if (cur < 0 && recPtr_ > (int)std::lround(E_[seqParam(sqLen)]) ) { setNormalised(seqParam(sqLen), param(seqParam(sqLen)).toNormalised((float)recPtr_)); notify(seqParam(sqLen)); }
    }
    void notify(int i) { notify_[(size_t)(i >> 5)].fetch_or(1u << (i & 31), std::memory_order_relaxed); }
    void tellHost()
    {
        for (int w = 0; w < (int)notify_.size(); ++w)
            for (uint32_t bits = notify_[(size_t)w].exchange(0, std::memory_order_relaxed); bits != 0; bits &= bits - 1)
                notifyHostParameterChanged(w * 32 + __builtin_ctz(bits));
    }

    // ---- RANDOM PATCH: a new sound, drawn from one of six kinds (pad, bass, lead, pluck, drone, effect) so it is playable, not noise.
    // The routing (playmode, MIDI channels), master settings and the sequencer are left alone. Runs in the audio thread: no allocation.
    uint32_t rnd32() { rng_ ^= rng_ << 13; rng_ ^= rng_ >> 17; rng_ ^= rng_ << 5; return rng_; }
    float rnd() { return (float)(rnd32() >> 8) * (1.0f / 16777216.0f); }
    float rr(float a, float b) { return a + (b - a) * rnd(); }
    float rlog(float a, float b) { return a * std::pow(b / a, rnd()); }
    int ri(int n) { return (int)(rnd() * (float)n) % n; }
    bool chance(float p) { return rnd() < p; }
    void put(int i, float plain) { setNormalised(i, param(i).toNormalised(plain)); notify(i); }
    static float cutKnob(float hz) { return 127.0f * std::log2(hz / 16.0f) / 9.97f; }
    static float timeKnob(float s, float lo, float range) { return 127.0f * std::log(std::max(s, lo) / lo) / std::log(range); }

    void randomise()
    {
        enum { Pad, Bass, Lead, Pluck, Drone, Sweep };
        const int kind = ri(6);
        // the base sound (the channels vary around it)
        static const int waves[6][4] = { { wvSaw, wvSquare, wvTri, wvSaw }, { wvSaw, wvSquare, wvSine, wvSaw }, { wvSaw, wvSquare, wvSaw, wvSquare },
                                         { wvSaw, wvSquare, wvTri, wvSaw }, { wvSaw, wvTri, wvSine, wvSquare }, { wvSaw, wvSquare, wvTri, wvNoise } };
        static const int octs[6][4] = { { oc8, oc8, oc4, oc16 }, { oc16, oc16, ocSub32, oc8 }, { oc8, oc8, oc4, oc8 }, { oc8, oc8, oc4, oc16 }, { oc16, ocSub32, oc8, oc16 }, { oc8, oc16, oc4, oc8 } };
        static const float cutLo[6] = { 800, 150, 1500, 400, 200, 150 }, cutHi[6] = { 5000, 900, 8000, 3000, 1500, 6000 };
        static const float resHi[6] = { 40, 70, 50, 60, 70, 105 };
        static const float egLo[6] = { 0.0f, 1.5f, 0.5f, 2.0f, -0.5f, -2.0f }, egHi[6] = { 1.5f, 4.0f, 2.5f, 4.5f, 1.0f, 4.0f };
        static const float atkLo[6] = { 0.05f, 0.0005f, 0.0005f, 0.0005f, 0.15f, 0.0005f }, atkHi[6] = { 0.6f, 0.005f, 0.03f, 0.002f, 1.0f, 0.6f };
        static const float decLo[6] = { 0.5f, 0.15f, 0.3f, 0.1f, 1.0f, 0.2f }, decHi[6] = { 2.0f, 0.5f, 1.0f, 0.5f, 3.0f, 2.0f };
        static const float susLo[6] = { 80, 20, 70, 0, 127, 0 }, susHi[6] = { 120, 90, 120, 0, 127, 127 };
        static const float relLo[6] = { 0.3f, 0.05f, 0.1f, 0.1f, 1.0f, 0.1f }, relHi[6] = { 2.0f, 0.2f, 0.5f, 0.6f, 4.0f, 3.0f };
        const float baseCut = rlog(cutLo[kind], cutHi[kind]);
        const float baseRes = rr(8.0f, resHi[kind]) * (chance(0.5f) ? 0.5f : 1.0f);
        const float baseEg = rr(egLo[kind], egHi[kind]);
        const float lfoDepth = chance(0.4f) ? rr(0.2f, 2.0f) : 0.0f, lfoHz = rlog(0.2f, 7.0f);
        const bool vib = chance(0.3f), pwm = !vib && chance(0.4f);
        const float spreadA = rr(10.0f, 60.0f);
        const bool glide = (kind == Lead || kind == Bass) && chance(0.4f);
        put(gDrive, rr(20.0f, 70.0f));
        put(gBassLoss, kind == Bass || baseRes > 55.0f ? rr(20.0f, 70.0f) : rr(0.0f, 30.0f));
        // an effect for every channel: the same on all of them, or one each
        static const int fxs[] = { foursomefx::FxChorus, foursomefx::FxEnsemble, foursomefx::FxFlanger, foursomefx::FxPhaser, foursomefx::FxDelay, foursomefx::FxPingPong,
                                   foursomefx::FxHall, foursomefx::FxPlate, foursomefx::FxRoom, foursomefx::FxDeepVerb, foursomefx::FxAmbience, foursomefx::FxChorusVerb,
                                   foursomefx::FxDelayVerb, foursomefx::FxTapeEcho, foursomefx::FxDimension, foursomefx::FxMoodFilter, foursomefx::FxRotary,
                                   foursomefx::FxAutoPan, foursomefx::FxDrive, foursomefx::FxVintagePitch, foursomefx::FxRichPlate };
        const int nfx = (int)(sizeof fxs / sizeof fxs[0]);
        const bool fxOn = chance(0.8f), fxEach = chance(0.3f);
        const int fx0 = fxs[ri(nfx)];
        const float fxMix = rr(18.0f, 45.0f), fxP1 = rr(15.0f, 85.0f), fxP2 = rr(25.0f, 75.0f);
        for (int c = 0; c < kChannels; ++c)
        {
            const int i = c;
            const int fxt = fxOn ? (fxEach ? fxs[ri(nfx)] : fx0) : foursomefx::FxOff;
            put(fxParam(c, xType), (float)fxt); put(fxParam(c, xMix), fxMix); put(fxParam(c, xP1), fxP1); put(fxParam(c, xP2), fxP2);
            auto P = [&](int f, float v) { put(chParam(c, f), v); };
            int w = waves[kind][ri(4)];
            if (w == wvTri) w = wvTri;
            if (c == 0 && w == wvNoise) w = wvSaw;
            P(fWave, (float)w);
            P(fOctave, (float)octs[kind][c == 0 ? ri(2) : ri(4)]);
            const float cut = baseCut * std::pow(2.0f, rr(-0.4f, 0.4f));
            P(fCutoff, std::min(127.0f, std::max(20.0f, cutKnob(cut))));
            P(fRes, std::min(127.0f, baseRes * rr(0.7f, 1.2f)));
            P(fVcfEg, std::max(-63.0f, std::min(63.0f, 63.0f * (baseEg * rr(0.8f, 1.2f)) / 6.0f)));
            P(fVcfLfo, lfoDepth * 127.0f / 4.0f);
            P(fTrack, (kind == Bass || kind == Pluck || chance(0.4f)) ? 2.0f : (float)ri(2));
            P(fAtk, timeKnob(rlog(atkLo[kind], atkHi[kind]), 0.0005f, 10000.0f));
            P(fDec, timeKnob(rlog(decLo[kind], decHi[kind]), 0.002f, 5000.0f));
            P(fSus, rr(susLo[kind], susHi[kind]));
            P(fRel, timeKnob(rlog(relLo[kind], relHi[kind]), 0.002f, 5000.0f));
            P(fVcaMode, (kind == Drone && chance(0.15f)) ? (float)vcaGate : (float)vcaEg);
            P(fLfoWave, (float)(chance(0.15f) ? lwSH : (chance(0.6f) ? lwSine : (chance(0.5f) ? lwSaw : lwSquare))));
            P(fLfoSpeed, timeKnob(lfoHz * rr(0.8f, 1.25f), 0.05f, 5000.0f));
            P(fPan, (c % 2 == 0 ? -1.0f : 1.0f) * spreadA * (c < 2 ? 1.0f : 0.5f) * rr(0.6f, 1.0f));
            P(fVol, 100.0f);
            P(fTune, c == 0 ? 0.0f : (chance(0.15f) ? (float)(ri(5) - 2) * 2.0f + (chance(0.5f) ? 1.0f : 0.0f) : rr(-0.2f, 0.2f)));
            P(fVcoEg, (kind == Pluck || kind == Sweep) && chance(0.3f) ? rr(-24.0f, 24.0f) * 63.0f / 36.0f : 0.0f);
            P(fVcoLfo, vib ? 63.0f * std::sqrt(rr(0.05f, 0.4f) / 12.0f) : (pwm ? -rr(10.0f, 45.0f) : 0.0f));
            P(fGlide, glide ? rr(10.0f, 40.0f) : 0.0f);
            P(fAutoGlide, glide ? 1.0f : 0.0f);
            const bool mod = i > 0;
            const float pm = rnd();
            P(fSync, mod && pm < 0.12f ? (float)syVco : (mod && pm < 0.16f ? (float)syLfo : (float)syOff));
            if (mod && pm < 0.12f) P(fTune, rr(2.0f, 7.0f));
            P(fFm, mod && chance(0.15f) ? (chance(0.5f) ? -rr(18.0f, 40.0f) : rr(12.0f, 40.0f)) : 0.0f);
        }
        notify(kRandom);
    }

    uint32_t rng_ = 2463534242u ^ (uint32_t)std::chrono::steady_clock::now().time_since_epoch().count();
    bool prevRand_ = false;
    std::atomic<bool> randReq_{ false };
    Engine engine_;
    std::atomic<bool> recStart_{ false };
    std::array<std::atomic<uint32_t>, (kNumParams + 31) / 32> notify_{};
    int recPtr_ = 0;
    float sr_ = 48000.0f;
    float E_[kNumParams] = {};
    float bend_ = 0.0f, wheel_ = 0.0f, pressure_ = 0.0f;
    std::atomic<bool> panic_{ false };
    std::array<std::array<short, kChannels>, 128> ccParam_{};   // CC -> the parameter, per channel strip
    std::array<bool, 128> ccGlobal_{};                           // the CC's control is not a strip's own
};

MPC_PLUGIN_ENTRY(Foursome)
