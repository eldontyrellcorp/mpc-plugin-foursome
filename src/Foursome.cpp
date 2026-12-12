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
#include <atomic>
#include <cmath>
#include <cstdio>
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

        if (numParams() != kNumParams) mpc::log("Foursome: parameter count %d != %d", numParams(), (int)kNumParams);
        for (int i = 0; i < kNumParams; ++i) E_[i] = param(i).def;
        engine_.bind(E_);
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

    void parameterChanged(int index, float) override
    {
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
        if (E_[seqParam(sqRestBtn)] >= 0.5f) { recordStep(kStepRest); setNormalised(seqParam(sqRestBtn), 0.0f); notify(seqParam(sqRestBtn)); }
        if (E_[seqParam(sqTieBtn)] >= 0.5f) { recordStep(kStepTie); setNormalised(seqParam(sqTieBtn), 0.0f); notify(seqParam(sqTieBtn)); }

        Performance perf;
        const bool tempo = ctx.transport.tempoValid;
        perf.bpm = tempo ? ctx.transport.bpm : (double)E_[gTempo];
        perf.playing = ctx.transport.playing && tempo;
        perf.ppqValid = ctx.transport.ppqValid;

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
        info.version = 100;                                       // 0.1.0.0
        info.isInstrument = true;
        info.numInputs = 0;
        info.numOutputs = 2;
        info.tailSamples = 0;
        return info;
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

    Engine engine_;
    std::atomic<bool> recStart_{ false };
    std::array<std::atomic<uint32_t>, (kNumParams + 31) / 32> notify_{};
    int recPtr_ = 0;
    float sr_ = 48000.0f;
    float E_[kNumParams] = {};
    float bend_ = 0.0f, wheel_ = 0.0f, pressure_ = 0.0f;
    std::atomic<bool> panic_{ false };
};

MPC_PLUGIN_ENTRY(Foursome)
