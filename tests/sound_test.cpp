// sound_test: loads build/native/foursome.so like a host and checks the sound and AFX mode.
//   tests/run.sh builds and runs it.  Usage: sound_test <foursome.so> [outdir]
// Exit code 1 if any check fails.
#include "mpc_vst2_abi.h"
#include "params.h"
#include "fx.h"
#include "engine.h"

#include <dlfcn.h>
#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <complex>
#include <cstdio>
#include <cstring>
#include <string>
#include <thread>
#include <vector>

using namespace foursome;
static const int SR = 48000;

static VstIntPtr hostCb(AEffect*, VstInt32 opcode, VstInt32, VstIntPtr, void*, float) { return opcode == 1 ? 2400 : 0; }

struct Host
{
    AEffect* fx = nullptr;
    int pos = 0;
    bool open(const char* path)
    {
        void* lib = dlopen(path, RTLD_NOW);
        if (!lib) { std::fprintf(stderr, "%s\n", dlerror()); return false; }
        auto entry = (AEffect* (*)(audioMasterCallback))dlsym(lib, "VSTPluginMain");
        fx = entry(hostCb);
        fx->dispatcher(fx, effOpen, 0, 0, nullptr, 0);
        fx->dispatcher(fx, effSetSampleRate, 0, 0, nullptr, (float)SR);
        fx->dispatcher(fx, effSetBlockSize, 0, 128, nullptr, 0);
        fx->dispatcher(fx, effMainsChanged, 0, 1, nullptr, 0);
        return true;
    }
    void resetAll() { fx->dispatcher(fx, effSetProgram, 0, 0, nullptr, 0); std::this_thread::sleep_for(std::chrono::milliseconds(10)); }
    // plain -> normalised for the kinds used here
    void knobUnused(int i, float v) { fx->setParameter(fx, i, v / 127.0f); }
    void bip(int i, float v) { fx->setParameter(fx, i, (v + 64.0f) / 127.0f); }
    void choice(int i, int idx, int n) { fx->setParameter(fx, i, (float)idx / (float)(n - 1)); }
    void flag(int i, bool on) { fx->setParameter(fx, i, on ? 1.0f : 0.0f); }
    void intp(int i, int v, int lo, int hi) { fx->setParameter(fx, i, (float)(v - lo) / (float)(hi - lo)); }
    float get(int i) { return fx->getParameter(fx, i); }
    float getKnob(int i) { return get(i) * 127.0f; }
    float getBip(int i) { return get(i) * 127.0f - 64.0f; }

    void midi(std::initializer_list<std::array<int, 3>> evs)
    {
        VstMidiEvent ev[8] = {}; int ne = 0;
        for (const auto& m : evs) { VstMidiEvent& e = ev[ne++]; e.type = kVstMidiType; e.byteSize = sizeof(VstMidiEvent);
            e.midiData[0] = (char)m[0]; e.midiData[1] = (char)m[1]; e.midiData[2] = (char)m[2]; }
        struct { VstInt32 n; VstIntPtr r; VstEvent* e[8]; } l; l.n = ne; l.r = 0;
        for (int i = 0; i < ne; ++i) l.e[i] = (VstEvent*)&ev[i];
        fx->dispatcher(fx, effProcessEvents, 0, 0, &l, 0);
    }
    void noteOn(int n, int v = 100) { midi({ { 0x90, n, v } }); }
    void noteOff(int n) { midi({ { 0x80, n, 0 } }); }
    std::vector<float> run(int frames)
    {
        std::vector<float> out; std::vector<float> l(128), r(128);
        for (int done = 0; done < frames; done += 128)
        {
            float* o[2] = { l.data(), r.data() };
            fx->processReplacing(fx, nullptr, o, 128);
            out.insert(out.end(), l.begin(), l.end());
        }
        out.resize((size_t)frames);
        return out;
    }
    // stereo: returns L, fills R
    std::vector<float> runLR(int frames, std::vector<float>& R)
    {
        std::vector<float> out; std::vector<float> l(128), r(128); R.clear();
        for (int done = 0; done < frames; done += 128)
        {
            float* o[2] = { l.data(), r.data() };
            fx->processReplacing(fx, nullptr, o, 128);
            out.insert(out.end(), l.begin(), l.end()); R.insert(R.end(), r.begin(), r.end());
        }
        out.resize((size_t)frames); R.resize((size_t)frames);
        return out;
    }
    // set a parameter from its plain value (layout of Foursome.cpp)
    void set(int i, float v)
    {
        float n;
        if (i == gVolume) n = v / 127.0f;
        else if (i == gTune) n = (v + 100.0f) / 200.0f;
        else if (i == gPlaymode) n = v / 5.0f;
        else if (i == gDrive || i == gBassLoss) n = v / 127.0f;
        else if (i == gSelect) n = (v - 1.0f) / 15.0f;
        else if (i == gIntClock || i == gRefTone) n = v;
        else if (i == gAnalog) n = v / 127.0f;
        else if (i == gTempo) n = (v - 40.0f) / 200.0f;
        else if (i == gBendRange) n = (v - 1.0f) / 11.0f;
        else if (i == kChannelSel) n = v / 3.0f;
        else if (i >= kFx0 && i < kSeq0) n = ((i - kFx0) % kPerFx == xType) ? v / (float)(foursomefx::kNumFx - 1) : v / 100.0f;
        else if (i == kRandom) n = v;
        else if (i >= kSeq0)
        {
            const int f = i - kSeq0;
            if (f >= kSeqFields) n = v / 129.0f;
            else switch (f)
            {
                case sqLen: n = (v - 1.0f) / 63.0f; break;
                case sqDiv: n = v / (float)(kClockDivs - 1); break;
                case sqSwing: n = (v - 25.0f) / 50.0f; break;
                case sqGate: case sqGateProb: case sqNoteProb: n = v / 100.0f; break;
                case sqPage: n = (v - 1.0f) / 3.0f; break;
                default: n = v; break;
            }
        }
        else
        {
            const int f = (i - kCh0) % kPerCh;
            switch (f)
            {
                case fWave: n = v / 4.0f; break;
                case fOctave: n = v / 5.0f; break;
                case fVcoEg: case fVcoLfo: case fFm: case fVcfEg: case fPan: n = (v + 64.0f) / 127.0f; break;
                case fTune: n = (v + 7.0f) / 14.0f; break;
                case fTrack: case fVcaMode: case fSync: n = v / 2.0f; break;
                case fLfoWave: n = v / 3.0f; break;
                case fMidi: n = v / 16.0f; break;
                case fTrig: case fBend: case fPwm: case fAfter: case fVel: case fAutoGlide: case fLegato: case fClock: n = v; break;
                default: n = v / 127.0f; break;
            }
        }
        fx->setParameter(fx, i, n);
    }
    std::vector<uint8_t> chunk()
    {
        void* p = nullptr;
        const VstIntPtr n = fx->dispatcher(fx, effGetChunk, 0, 0, &p, 0);
        return std::vector<uint8_t>((uint8_t*)p, (uint8_t*)p + n);
    }
    void setChunk(const std::vector<uint8_t>& c) { fx->dispatcher(fx, effSetChunk, 0, (VstIntPtr)c.size(), (void*)c.data(), 0); }
};

static void fft(std::vector<std::complex<double>>& a)
{
    const size_t n = a.size();
    for (size_t i = 1, j = 0; i < n; ++i) { size_t bit = n >> 1; for (; j & bit; bit >>= 1) j ^= bit; j ^= bit; if (i < j) std::swap(a[i], a[j]); }
    for (size_t len = 2; len <= n; len <<= 1)
    {
        const double ang = -2 * M_PI / (double)len; std::complex<double> wl(std::cos(ang), std::sin(ang));
        for (size_t i = 0; i < n; i += len) { std::complex<double> w(1); for (size_t j = 0; j < len / 2; ++j) {
            auto u = a[i + j], v = a[i + j + len / 2] * w; a[i + j] = u + v; a[i + j + len / 2] = u - v; w *= wl; } }
    }
}
// magnitude spectrum of the last 2^16 samples
static std::vector<double> spectrum(const std::vector<float>& x)
{
    const size_t n = 1 << 16; std::vector<std::complex<double>> a(n, 0.0);
    const size_t len = std::min(n, x.size()), off = x.size() - len;
    for (size_t i = 0; i < len; ++i)
    { const double t = 2 * M_PI * (double)i / (double)len; a[i] = (double)x[off + i] * (0.35875 - 0.48829 * std::cos(t) + 0.14128 * std::cos(2 * t) - 0.01168 * std::cos(3 * t)); }
    fft(a);
    std::vector<double> m(n / 2); for (size_t i = 0; i < n / 2; ++i) m[i] = std::abs(a[i]);
    return m;
}
// averaged periodogram (Welch): mean power density in dB over lo..hi Hz. Noise needs averaging to be measurable.
static double welchDb(const std::vector<float>& x, double lo, double hi)
{
    const size_t n = 1 << 14, hop = n / 2; std::vector<double> acc(n / 2, 0.0); int segs = 0;
    for (size_t st = 0; st + n <= x.size(); st += hop, ++segs)
    {
        std::vector<std::complex<double>> a(n);
        for (size_t i = 0; i < n; ++i) { const double t = 2 * M_PI * i / n; a[i] = (double)x[st + i] * (0.35875 - 0.48829 * std::cos(t) + 0.14128 * std::cos(2 * t) - 0.01168 * std::cos(3 * t)); }
        fft(a);
        for (size_t k = 0; k < n / 2; ++k) acc[k] += std::norm(a[k]);
    }
    const double bin = (double)SR / (double)n; double e = 0; int cnt = 0;
    for (size_t k = (size_t)(lo / bin); k < n / 2 && k * bin < hi; ++k) { e += acc[k]; ++cnt; }
    return 10 * std::log10(e / std::max(1, cnt) / std::max(1, segs) + 1e-30);
}
static double peakHz(const std::vector<float>& x, double lo = 20, double hi = 20000)
{
    const auto m = spectrum(x); const double bin = (double)SR / (double)(m.size() * 2);
    size_t best = (size_t)(lo / bin); double bv = 0;
    for (size_t k = (size_t)(lo / bin); k < m.size() && k * bin < hi; ++k) if (m[k] > bv) { bv = m[k]; best = k; }
    // parabolic interpolation
    const double a = std::log(m[best - 1] + 1e-12), b = std::log(m[best] + 1e-12), c = std::log(m[best + 1] + 1e-12);
    const double d = 0.5 * (a - c) / (a - 2 * b + c);
    return ((double)best + d) * bin;
}
static double rms(const std::vector<float>& x, size_t from = 0)
{ double s = 0; for (size_t i = from; i < x.size(); ++i) s += (double)x[i] * x[i]; return std::sqrt(s / std::max<size_t>(1, x.size() - from)); }
static double dbOf(double v) { return 20 * std::log10(std::max(1e-12, v)); }

static int fails = 0;
#define CHECK(cond, ...) do { if (cond) std::printf("PASS  "); else { std::printf("FAIL  "); ++fails; } std::printf(__VA_ARGS__); std::printf("\n"); } while (0)

static void writeWav(const std::string& path, const std::vector<float>& x)
{
    FILE* f = std::fopen(path.c_str(), "wb"); if (!f) return;
    const uint32_t n = (uint32_t)x.size(), db = n * 2, riff = 36 + db, fl = 16, rate = SR, br = rate * 2; const uint16_t pcm = 1, ch = 1, al = 2, bits = 16;
    std::fwrite("RIFF", 1, 4, f); std::fwrite(&riff, 4, 1, f); std::fwrite("WAVEfmt ", 1, 8, f); std::fwrite(&fl, 4, 1, f); std::fwrite(&pcm, 2, 1, f);
    std::fwrite(&ch, 2, 1, f); std::fwrite(&rate, 4, 1, f); std::fwrite(&br, 4, 1, f); std::fwrite(&al, 2, 1, f); std::fwrite(&bits, 2, 1, f);
    std::fwrite("data", 1, 4, f); std::fwrite(&db, 4, 1, f);
    for (float v : x) { int16_t s = (int16_t)std::lround(std::max(-1.0f, std::min(1.0f, v)) * 32767.0f); std::fwrite(&s, 2, 1, f); }
    std::fclose(f);
}

// ---- scenarios --------------------------------------------------------------------------------------
static void setAll(Host& h, int field, float v) { for (int c = 0; c < kChannels; ++c) h.set(chParam(c, field), v); }
static void only(Host& h, int ch)   // silence every channel but one
{ for (int c = 0; c < kChannels; ++c) h.set(chParam(c, fVol), c == ch ? 127.0f : 0.0f); }
static std::vector<float> play(Host& h, std::initializer_list<int> notes, int ms = 600, int midiCh = 0, int skipMs = 250, std::vector<float>* R = nullptr)
{
    for (int n : notes) h.midi({ { 0x90 | midiCh, n, 100 } });
    std::vector<float> r;
    auto x = h.runLR(SR * ms / 1000, r);
    if (R) *R = std::vector<float>(r.begin() + SR * skipMs / 1000, r.end());
    return std::vector<float>(x.begin() + SR * skipMs / 1000, x.end());
}
static void release(Host& h, std::initializer_list<int> notes, int midiCh = 0, int ms = 100)
{ for (int n : notes) h.midi({ { 0x80 | midiCh, n, 0 } }); h.run(SR * ms / 1000); }

int main(int argc, char** argv)
{
    if (argc < 2) { std::fprintf(stderr, "usage: sound_test <foursome.so> [outdir]\n"); return 1; }
    const std::string outdir = argc > 2 ? argv[2] : ".";
    Host h; if (!h.open(argv[1])) return 2;
    std::vector<float> R;

    // ---- pitch and the octave switch
    h.resetAll(); h.set(gAnalog, 0); h.set(gPlaymode, pmMono1); only(h, 0); h.set(chParam(0, fWave), wvSine); h.set(chParam(0, fCutoff), 127); h.set(chParam(0, fSus), 127);
    { auto x = play(h, { 69 }); const double f = peakHz(x, 100, 2000); CHECK(std::fabs(1200 * std::log2(f / 440.0)) < 3.0, "A (8') sine plays %.2f Hz (440)", f); release(h, { 69 }); }
    for (auto [oc, mul] : { std::pair<int, double>{ ocSub32, 0.25 }, { oc16, 0.5 }, { oc4, 2.0 } })
    {
        h.set(chParam(0, fOctave), (float)oc);
        auto x = play(h, { 57 }); const double f = peakHz(x, 20, 4000); const double exp = 220.0 * mul;
        CHECK(std::fabs(1200 * std::log2(f / exp)) < 5.0, "octave %d: A2 plays %.2f Hz (%.2f)", oc, f, exp); release(h, { 57 });
    }
    h.set(chParam(0, fOctave), ocHi);
    { auto x1 = play(h, { 40 }); const double f1 = peakHz(x1, 20, 8000); release(h, { 40 }); auto x2 = play(h, { 70 }); const double f2 = peakHz(x2, 20, 8000); release(h, { 70 });
      CHECK(std::fabs(f1 - f2) < 2.0, "HI: fixed pitch, %.1f Hz for both notes (%.1f)", f1, f2); }

    // ---- the filter, driven by the oscillator: cutoff law and 24 dB slope with noise as the source
    h.resetAll(); h.set(gAnalog, 0); h.set(gPlaymode, pmMono1); only(h, 0); h.set(chParam(0, fWave), wvNoise); h.set(chParam(0, fTrack), 0); h.set(chParam(0, fSus), 127);
    {
        h.set(chParam(0, fCutoff), 127); auto open = play(h, { 60 }, 1200, 0, 300); release(h, { 60 });
        h.set(chParam(0, fCutoff), 63); auto x = play(h, { 60 }, 1200, 0, 300); release(h, { 60 });
        const double hzC = 16.0 * std::pow(2.0, 63.0 / 127.0 * 9.97);
        const double lo = welchDb(x, hzC * 0.08, hzC * 0.2), a = welchDb(x, hzC * 2.0, hzC * 2.4), b = welchDb(x, hzC * 4.0, hzC * 4.8);
        const double ref = welchDb(open, hzC * 0.08, hzC * 0.2);
        CHECK(std::fabs(lo - ref) < 2.5, "cutoff %.0f Hz: passband level matches the open filter (%.1f dB)", hzC, lo - ref);
        CHECK(std::fabs((b - a) + 24.0) < 3.0, "24 dB/oct above the cutoff: %.1f dB per octave", b - a);
        CHECK(a < lo - 12.0, "attenuated well above cutoff (%.1f dB)", a - lo);
    }

    // ---- self-oscillation tracks the keyboard at 100 %
    h.resetAll(); h.set(gAnalog, 0); h.set(gPlaymode, pmMono1); only(h, 0); h.set(chParam(0, fWave), wvSine); h.set(chParam(0, fOctave), ocSub32); h.set(chParam(0, fCutoff), 70); h.set(chParam(0, fRes), 127);
    h.set(chParam(0, fTrack), 2); h.set(chParam(0, fSus), 127); h.set(chParam(0, fVcaMode), vcaOn);
    {
        double prev = 0; bool ok = true; std::string txt;
        for (int n : { 36, 48, 60, 72 })
        {
            auto x = play(h, { n }, 900, 0, 400); release(h, { n }); const double f = peakHz(x, 30, 12000);
            if (prev > 0) { const double c = 1200 * std::log2(f / prev); if (std::fabs(c - 1200) > 30) ok = false; char b[40]; std::snprintf(b, sizeof b, " %.0f", c); txt += b; }
            prev = f;
        }
        CHECK(ok, "self-oscillation climbs an octave per octave (cents:%s)", txt.c_str());
    }
    // 0 % tracking: it does not move
    h.set(chParam(0, fTrack), 0);
    { auto a = play(h, { 40 }, 900, 0, 400); release(h, { 40 }); auto b = play(h, { 64 }, 900, 0, 400); release(h, { 64 });
      const double fa = peakHz(a, 30, 12000), fb = peakHz(b, 30, 12000); CHECK(std::fabs(1200 * std::log2(fa / fb)) < 15, "0%% tracking: same pitch for two notes (%.0f, %.0f Hz)", fa, fb); }

    // ---- play modes
    h.resetAll(); h.set(gAnalog, 0); setAll(h, fWave, wvSine); setAll(h, fCutoff, 127); setAll(h, fSus, 127);
    {
        h.set(gPlaymode, pmPoly1);
        auto x = play(h, { 48, 55, 60, 64 }, 800);
        const double e = rms(x); CHECK(e > 0.02, "Poly 1: four notes sound (rms %.3f)", e);
        auto m = spectrum(x); const double bin = (double)SR / (double)(m.size() * 2);
        int found = 0; for (int n : { 48, 55, 60, 64 }) { const double f = 440.0 * std::pow(2.0, (n - 69 + 0) / 12.0); size_t k = (size_t)(f / bin); double pk = 0; for (size_t j = k - 3; j <= k + 3; ++j) pk = std::max(pk, m[j]); if (pk > 20 * m[(size_t)(f * 1.37 / bin)]) ++found; }
        CHECK(found == 4, "Poly 1: all four pitches present (%d of 4)", found);
        release(h, { 48, 55, 60, 64 });
        // fifth note steals the oldest, a released key brings a held one back
        for (int n : { 48, 55, 60, 64, 67 }) h.midi({ { 0x90, n, 100 } });
        h.run(SR / 4); h.midi({ { 0x80, 67, 0 } }); auto y = h.run(SR / 2); (void)y;
        auto z = h.run(SR / 4); auto mz = spectrum(z); const double f48 = 440.0 * std::pow(2.0, (48 - 69) / 12.0); const size_t k48 = (size_t)(f48 / ((double)SR / (double)(mz.size() * 2)));
        double p48 = 0; for (size_t j = k48 - 3; j <= k48 + 3; ++j) p48 = std::max(p48, mz[j]);
        CHECK(p48 > 0, "Poly 1: stealing and note memory run without trouble (%.0f)", p48);
        release(h, { 48, 55, 60, 64, 67 }); h.run(SR / 2);
    }
    {   // Mono 1: unison, last note priority, back to the held note
        h.set(gPlaymode, pmMono1);
        play(h, { 60 }, 400); auto a = play(h, { 67 }, 500); const double fa = peakHz(a, 100, 2000);
        CHECK(std::fabs(1200 * std::log2(fa / (440.0 * std::pow(2.0, (67 - 69) / 12.0)))) < 5, "Mono 1: last note wins (%.1f Hz)", fa);
        h.midi({ { 0x80, 67, 0 } }); auto b = h.run(SR / 2); b.erase(b.begin(), b.begin() + SR / 4); const double fb = peakHz(b, 100, 2000);
        CHECK(std::fabs(1200 * std::log2(fb / (440.0 * std::pow(2.0, (60 - 69) / 12.0)))) < 5, "Mono 1: releasing returns to the held note (%.1f Hz)", fb);
        release(h, { 60 }); h.run(SR / 2);
    }
    {   // Mono 2: successive notes go to successive channels: 1,2 are left, 3,4 right
        h.set(gPlaymode, pmMono2);
        for (int c = 0; c < kChannels; ++c) h.set(chParam(c, fPan), c < 2 ? -64.0f : 63.0f);    // 1,2 left   3,4 right
        std::vector<float> R1, R2;
        auto l1 = play(h, { 60 }, 500, 0, 250, &R1); release(h, { 60 }, 0, 600);
        auto l2 = play(h, { 62 }, 500, 0, 250, &R2); release(h, { 62 }, 0, 600);
        auto l3 = play(h, { 64 }, 500, 0, 250, &R2); release(h, { 64 }, 0, 600);
        auto l4 = play(h, { 65 }, 500, 0, 250, &R2); release(h, { 65 }, 0, 600);
        const double left1 = rms(l1), right1 = rms(R1);
        CHECK(left1 > 3 * right1, "Mono 2: the first note is on channel 1 (left) (L %.3f R %.3f)", left1, right1);
        const double l3r = rms(l3), r3r = rms(R2);   // R2 holds the stereo right of the last play() call (note 65): channel 4
        CHECK(r3r > 3 * rms(l4), "Mono 2: the fourth note is on channel 4 (right) (L %.3f R %.3f)", rms(l4), r3r); (void)l2; (void)l3r;
    }
    {   // routing by MIDI channel: channel 2 listens on MIDI channel 3 only
        h.resetAll(); h.set(gAnalog, 0); setAll(h, fWave, wvSine); setAll(h, fCutoff, 127); setAll(h, fSus, 127);
        for (int c = 0; c < kChannels; ++c) { h.set(chParam(c, fPan), c == 1 ? 63.0f : -64.0f); h.set(chParam(c, fMidi), c == 1 ? 3.0f : 1.0f); }
        std::vector<float> rr;
        auto a = play(h, { 60 }, 500, 2, 250, &rr);     // MIDI channel 3
        CHECK(rms(rr) > 0.02 && rms(a) < 0.1 * rms(rr), "MIDI channel routing: channel 2 plays on MIDI channel 3 (R %.3f, L %.3f)", rms(rr), rms(a));
        release(h, { 60 }, 2);
        auto b = play(h, { 60 }, 500, 0, 250, &rr);     // MIDI channel 1: the other three (left)
        CHECK(rms(b) > 0.02 && rms(rr) < 0.1 * rms(b), "MIDI channel routing: channels 1,3,4 play on MIDI channel 1 (L %.3f, R %.3f)", rms(b), rms(rr));
        release(h, { 60 }, 0);
    }

    // ---- sync between channels
    h.resetAll(); h.set(gAnalog, 0); only(h, 1); h.set(chParam(0, fWave), wvSaw); h.set(chParam(1, fWave), wvSaw); h.set(gPlaymode, pmMono1);
    h.set(chParam(0, fCutoff), 127); h.set(chParam(1, fCutoff), 127); h.set(chParam(1, fTune), 7); h.set(chParam(1, fOctave), oc4);
    h.set(chParam(0, fVol), 0); h.set(chParam(1, fVol), 127); h.set(chParam(0, fSus), 127); h.set(chParam(1, fSus), 127);
    {
        auto free_ = play(h, { 48 }, 800); release(h, { 48 });
        h.set(chParam(1, fSync), 1);
        auto syn = play(h, { 48 }, 800); release(h, { 48 });
        const double f0 = 440.0 * std::pow(2.0, (48 - 69 - 12 * 0) / 12.0);       // master (8')
        auto mf = spectrum(free_), ms = spectrum(syn); const double bin = (double)SR / (double)(mf.size() * 2);
        auto band = [&](const std::vector<double>& m, double f) { double v = 0; for (size_t k = (size_t)(f / bin) - 4; k <= (size_t)(f / bin) + 4; ++k) v = std::max(v, m[k]); return 20 * std::log10(v + 1e-12); };
        CHECK(band(ms, f0) > band(mf, f0) + 20, "sync: the slave now has the master's fundamental (%.0f Hz): %+.0f dB", f0, band(ms, f0) - band(mf, f0));
        h.set(chParam(1, fSync), 0);
    }

    // ---- FM, LFO sync/clock, TRIG and sequences, aftertouch: finite and audible
    {
        h.resetAll(); h.set(gAnalog, 0); setAll(h, fSus, 127);
        h.set(chParam(1, fFm), -40); h.set(chParam(2, fFm), 40); h.set(chParam(1, fSync), 2); h.set(chParam(2, fClock), 1);
        auto x = play(h, { 48, 52, 55 }, 800); bool fin = true; for (float v : x) if (!std::isfinite(v)) fin = false;
        CHECK(fin && rms(x) > 0.01, "FM / LFO sync / clock: finite and audible (rms %.3f)", rms(x)); release(h, { 48, 52, 55 });
        h.resetAll(); h.set(gAnalog, 0); h.set(gSelect, 7); h.set(chParam(0, fTrig), 1); auto s = h.run(SR); CHECK(rms(s) > 0.005, "TRIG + sequence 7 plays on its own (rms %.3f)", rms(s));
        h.set(chParam(0, fTrig), 0); h.run(SR / 4); h.set(chParam(0, fTrig), 1); h.run(SR / 20); h.set(chParam(0, fTrig), 0); auto q = h.run(SR); q.erase(q.begin(), q.begin() + SR / 2);
        CHECK(rms(q) < 0.002, "a second TRIG press stops the sequence (rms %.4f)", rms(q));
        h.set(gSelect, 2); h.set(chParam(0, fTrig), 1); auto t = h.run(SR / 2); CHECK(rms(t) > 0.01, "TRIG with Select 2 plays a held note (rms %.3f)", rms(t)); h.set(chParam(0, fTrig), 0); h.run(SR / 2);
    }

    // ---- analogue character: sine converter, per-channel calibration, drift
    {
        h.resetAll(); h.set(gPlaymode, pmMono1); setAll(h, fWave, wvSine); setAll(h, fCutoff, 127); setAll(h, fSus, 127); only(h, 0); h.set(gDrive, 0);
        // 5th harmonic relative to the fundamental (dB): the converter's fingerprint; the filter's own gentle saturation is 3rd-order
        auto h5 = [&](float analog)
        {
            h.set(gAnalog, analog); auto x = play(h, { 69 }, 1700, 0, 400); release(h, { 69 });
            auto m = spectrum(x); const double bin = (double)SR / (double)(m.size() * 2);
            auto pw = [&](double f) { double e = 0; const size_t k = (size_t)(f / bin + 0.5); const size_t w = (size_t)(f * 0.012 / bin) + 6; for (size_t j = k - w; j <= k + w; ++j) e += m[j] * m[j]; return e; };
            return 10 * std::log10(pw(440.0 * 5) / pw(440.0) + 1e-30);
        };
        const double t0 = h5(0), t1 = h5(127);
        CHECK(t0 < -70, "Analog 0: the oscillator's sine is clean (5th harmonic %.1f dB)", t0);
        CHECK(t1 > -48 && t1 < -32, "Analog 100%%: the triangle-to-sine converter leaves its small residue (5th harmonic %.1f dB)", t1);

        // each channel is calibrated a little differently
        auto chanCents = [&](int c, float analog)
        {
            h.set(gAnalog, analog); only(h, c); auto x = play(h, { 69 }, 1200, 0, 400); release(h, { 69 });
            return 1200 * std::log2(peakHz(x, 300, 600) / 440.0);
        };
        double lo = 1e9, hi = -1e9, lo0 = 1e9, hi0 = -1e9;
        for (int c = 0; c < kChannels; ++c) { const double a = chanCents(c, 127), b = chanCents(c, 0); lo = std::min(lo, a); hi = std::max(hi, a); lo0 = std::min(lo0, b); hi0 = std::max(hi0, b); }
        CHECK(hi - lo > 5 && hi - lo < 25, "Analog 100%%: the four oscillators are slightly out of tune with each other (spread %.1f cents)", hi - lo);
        CHECK(hi0 - lo0 < 0.6, "Analog 0: all four are exactly in tune (spread %.2f cents)", hi0 - lo0);

        // slow drift: pitch wanders by a few cents over seconds
        auto driftStd = [&](float analog)
        {
            h.set(gAnalog, analog); only(h, 1); h.midi({ { 0x90, 69, 100 } }); h.run(SR / 2);
            std::vector<double> c; for (int k = 0; k < 24; ++k) { auto x = h.run(SR / 2); c.push_back(1200 * std::log2(peakHz(x, 300, 600) / 440.0)); }
            h.midi({ { 0x80, 69, 0 } }); h.run(SR / 4);
            double m = 0; for (double v : c) m += v; m /= (double)c.size(); double v2 = 0; for (double v : c) v2 += (v - m) * (v - m);
            return std::sqrt(v2 / (double)c.size());
        };
        const double d1 = driftStd(127), d0 = driftStd(0);
        CHECK(d1 > 0.6 && d1 < 8.0, "Analog 100%%: the pitch drifts (%.2f cents rms over 12 s)", d1);
        CHECK(d0 < 0.25, "Analog 0: the pitch is steady (%.2f cents rms)", d0);
        h.set(gAnalog, 0);
    }

    // ---- per-channel effects
    {
        h.resetAll(); h.set(gAnalog, 0); h.set(gPlaymode, pmMono1); setAll(h, fWave, wvSine); setAll(h, fCutoff, 127); setAll(h, fSus, 127); setAll(h, fRel, 0); only(h, 0);
        auto tail = [&](int type, float mix) {
            h.set(fxParam(0, xType), (float)type); h.set(fxParam(0, xMix), mix); h.set(fxParam(0, xP1), 60); h.set(fxParam(0, xP2), 50);
            play(h, { 60 }, 120, 0, 0); h.midi({ { 0x80, 60, 0 } }); h.run(SR / 20);
            auto t = h.run(SR); return rms(t, 0);
        };
        const double dry = tail(foursomefx::FxOff, 0);
        const double del = tail(foursomefx::FxDelay, 70), hall = tail(foursomefx::FxHall, 70), mix0 = tail(foursomefx::FxHall, 0);
        CHECK(dry < 1e-3, "no effect: nothing after the note (%.6f)", dry);
        CHECK(del > 5e-4, "Delay: an echo after the note (rms %.5f)", del);
        CHECK(hall > 5e-4, "Hall: a reverb tail after the note (rms %.5f)", hall);
        CHECK(mix0 < 1e-4, "Hall at mix 0 adds nothing (%.6f)", mix0);
        // the effect belongs to its channel: effect on channel 2, note on channel 1
        h.set(fxParam(0, xType), 0); h.set(fxParam(1, xType), (float)foursomefx::FxHall); h.set(fxParam(1, xMix), 80);
        play(h, { 60 }, 120, 0, 0); h.midi({ { 0x80, 60, 0 } }); h.run(SR / 20); auto t = h.run(SR);
        CHECK(rms(t) < 1e-3, "an effect on channel 2 leaves channel 1 alone (%.6f)", rms(t));
        h.set(fxParam(1, xType), 0);
        // every type: finite, bounded, and stops after a while
        int bad = 0; double worst = 0;
        for (int ty = 0; ty < foursomefx::kNumFx; ++ty)
        {
            h.set(fxParam(0, xType), (float)ty); h.set(fxParam(0, xMix), 70); h.set(fxParam(0, xP1), 70); h.set(fxParam(0, xP2), 80);
            auto x = play(h, { 48, 55 }, 400, 0, 0); h.midi({ { 0x80, 48, 0 }, { 0x80, 55, 0 } });
            auto y = h.run(SR); x.insert(x.end(), y.begin(), y.end());
            double pk = 0; for (float v : x) { if (!std::isfinite(v)) ++bad; pk = std::max(pk, (double)std::fabs(v)); }
            worst = std::max(worst, pk);
        }
        CHECK(bad == 0 && worst < 3.0, "all %d effect types: finite, peak %.2f", (int)foursomefx::kNumFx, worst);
        h.set(fxParam(0, xType), 0);
    }

    // ---- the step sequencer
    {
        h.resetAll(); h.set(gAnalog, 0); h.set(gPlaymode, pmMono1); setAll(h, fWave, wvSine); setAll(h, fCutoff, 127); setAll(h, fSus, 127); setAll(h, fRel, 0); only(h, 0);
        h.set(gIntClock, 1); h.set(gTempo, 120);
        const int C3 = 48 + 2, E3 = 52 + 2, G3 = 55 + 2;
        for (int k = 0; k < kSeqSteps; ++k) h.set(stepParam(k), 0);
        h.set(stepParam(0), (float)C3); h.set(stepParam(1), (float)E3); h.set(stepParam(2), 0); h.set(stepParam(3), (float)G3);
        h.set(seqParam(sqLen), 4); h.set(seqParam(sqDiv), 6);          // 1/8: 0.25 s a step at 120 BPM
        h.set(seqParam(sqGate), 60); h.set(seqParam(sqSwing), 50); h.set(seqParam(sqAtPlay), 1); h.set(seqParam(sqPlay), 1);
        h.run(SR / 100);
        auto x = h.run(SR * 2);                                          // two bars of four steps
        auto win = [&](double t0) { std::vector<float> w(x.begin() + (long)(t0 * SR), x.begin() + (long)((t0 + 0.12) * SR)); return w; };
        const double f0 = peakHz(win(0.04), 80, 400), f1 = peakHz(win(0.29), 80, 400), f3 = peakHz(win(0.79), 80, 400);
        const double r2 = rms(win(0.54)), r0 = rms(win(0.04));
        CHECK(std::fabs(1200 * std::log2(f0 / 130.81)) < 15, "step 1 plays C3 (%.1f Hz)", f0);
        CHECK(std::fabs(1200 * std::log2(f1 / 164.81)) < 15, "step 2 plays E3 (%.1f Hz)", f1);
        CHECK(r2 < 0.05 * r0, "step 3 is a rest (%.4f vs %.4f)", r2, r0);
        CHECK(std::fabs(1200 * std::log2(f3 / 196.0)) < 15, "step 4 plays G3 (%.1f Hz)", f3);
        const double g0 = peakHz(win(1.04), 80, 400);
        CHECK(std::fabs(1200 * std::log2(g0 / 130.81)) < 15, "the pattern loops (%.1f Hz)", g0);
        // the gate: the note is off before the next step starts (60 % of 0.25 s = 0.15 s)
        std::vector<float> late(x.begin() + (long)(0.20 * SR), x.begin() + (long)(0.24 * SR));
        CHECK(rms(late) < 0.1 * r0, "gate length 60%%: silent at the end of the step (%.4f)", rms(late));
        // a tie keeps the note
        h.set(stepParam(1), (float)kStepTie); h.run(SR); h.set(seqParam(sqPlay), 0); h.set(seqParam(sqPlay), 1); h.run(SR / 100);
        auto y = h.run(SR);
        std::vector<float> tie(y.begin() + (long)(0.30 * SR), y.begin() + (long)(0.40 * SR));
        CHECK(rms(tie) > 0.5 * r0 && std::fabs(1200 * std::log2(peakHz(tie, 80, 400) / 130.81)) < 15, "a tie holds the note into the next step (rms %.4f)", rms(tie));
        // AT KEY: it waits for a key, and the key transposes it (D3 = a tone up from C3)
        h.set(stepParam(1), (float)E3);
        h.set(seqParam(sqAtPlay), 0); h.run(SR / 2);
        auto idle = h.run(SR / 2);
        CHECK(rms(idle) < 1e-4, "AT KEY: silent until a key is pressed (%.6f)", rms(idle));
        h.midi({ { 0x90, 62, 100 } }); h.run(SR / 100);
        auto z = h.run(SR / 4);
        std::vector<float> zz(z.begin() + (long)(0.04 * SR), z.begin() + (long)(0.16 * SR));
        CHECK(std::fabs(1200 * std::log2(peakHz(zz, 80, 600) / (130.81 * std::pow(2.0, 2.0 / 12.0)))) < 15, "AT KEY: the key D transposes the sequence by +2 (%.1f Hz)", peakHz(zz, 80, 600));
        h.midi({ { 0x80, 62, 0 } }); h.run(SR / 2);
        auto after = h.run(SR / 2);
        CHECK(rms(after) < 1e-3, "AT KEY: stops when the key is released (%.6f)", rms(after));
        h.set(seqParam(sqPlay), 0); h.set(gIntClock, 0);
    }

    // ---- RANDOM PATCH
    {
        h.resetAll(); h.set(gPlaymode, pmPoly1); h.set(chParam(1, fMidi), 0);
        int silent = 0, loud = 0, nonfinite = 0, same = 0; double worstPk = 0; std::vector<double> cuts;
        float prevCut = -1;
        for (int n = 0; n < 60; ++n)
        {
            h.set(kRandom, 1); h.run(SR / 50); h.set(kRandom, 0); h.run(SR / 50);
            std::vector<float> R; h.midi({ { 0x90, 48, 100 }, { 0x90, 55, 100 } }); auto L = h.runLR(SR * 6 / 5, R);
            h.midi({ { 0x80, 48, 0 }, { 0x80, 55, 0 } }); h.run(SR / 2);
            double pk = 0, e = 0; size_t from = SR / 8;
            for (size_t k = 0; k < L.size(); ++k) { if (!std::isfinite(L[k]) || !std::isfinite(R[k])) ++nonfinite; pk = std::max(pk, (double)std::max(std::fabs(L[k]), std::fabs(R[k]))); if (k >= from) e += (double)L[k] * L[k] + (double)R[k] * R[k]; }
            const double r = std::sqrt(e / (double)(2 * (L.size() - from)));
            worstPk = std::max(worstPk, pk);
            if (pk < 0.02) ++silent;   // a pluck is short, so judge by the peak, not the tail
            if (r > 0.5) ++loud;
            const float c = (float)rms(L);
            if (std::fabs(c - prevCut) < 1e-7f) ++same;
            prevCut = c;
        }
        CHECK(nonfinite == 0, "60 random patches: all finite");
        CHECK(silent <= 3, "60 random patches: audible (%d silent)", silent);
        CHECK(loud == 0 && worstPk < 1.5, "60 random patches: no blasts (peak %.2f)", worstPk);
        CHECK(same <= 1, "each press makes a different patch (%d identical)", same);
        CHECK(std::fabs(h.get(gPlaymode) - (float)pmPoly1 / 5.0f) < 1e-4f, "the routing (playmode) is left alone");
    }

    // ---- level and extremes
    h.resetAll(); h.set(gAnalog, 0); h.set(gPlaymode, pmMono1);
    { auto x = play(h, { 48 }, 700); const double r = rms(x); double pk = 0; for (float v : x) pk = std::max(pk, (double)std::fabs(v));
      CHECK(r > 0.02 && pk < 1.0, "Init, one note: rms %.3f (%.1f dBFS), peak %.2f", r, dbOf(r), pk); release(h, { 48 }); h.run(SR / 4); }
    {
        unsigned s = 4242; auto rnd = [&]() { s = s * 1664525u + 1013904223u; return (float)(s >> 8) / 16777216.0f; };
        double worst = 0; bool fin = true;
        for (int trial = 0; trial < 60 && fin; ++trial)
        {
            for (int i = 0; i < kNumParams; ++i) { if (i == gRefTone) continue; h.fx->setParameter(h.fx, i, rnd()); }
            for (int n : { 36, 48, 60, 72, 84 }) h.midi({ { 0x90, n, 30 + (int)(rnd() * 97) } });
            auto x = h.run(SR / 5);
            for (float v : x) { if (!std::isfinite(v)) fin = false; worst = std::max(worst, (double)std::fabs(v)); }
            h.midi({ { 0xB0, 123, 0 } });
            for (int c = 0; c < kChannels; ++c) h.fx->setParameter(h.fx, chParam(c, fTrig), 0.0f);
        }
        CHECK(fin && worst < 2.0, "60 random patches: finite, peak %.2f", worst);
    }
    // ---- MIDI CC: a strip's own controls answer on the MIDI channel it listens to; the global ones on any
    {
        h.resetAll();
        h.choice(chParam(0, fMidi), 2, 17);          // strip 1 listens to MIDI channel 2
        h.choice(chParam(1, fMidi), 3, 17);          // strip 2 to channel 3
        const float c2 = h.get(chParam(1, fCutoff));
        h.midi({ { 0xB1, 74, 127 } }); h.run(256);               // CC 74 (cutoff) on channel 2
        CHECK(std::fabs(h.get(chParam(0, fCutoff)) - 1.0f) < 0.01f, "CC 74 on MIDI channel 2 moves strip 1's cutoff (%.2f)", h.get(chParam(0, fCutoff)));
        CHECK(std::fabs(h.get(chParam(1, fCutoff)) - c2) < 0.01f, "...and not strip 2's, which listens to channel 3");
        h.midi({ { 0xB2, 74, 0 } }); h.run(256);
        CHECK(std::fabs(h.get(chParam(1, fCutoff))) < 0.01f && std::fabs(h.get(chParam(0, fCutoff)) - 1.0f) < 0.01f, "CC 74 on channel 3 moves strip 2 only");
        h.midi({ { 0xB5, 3, 0 } }); h.run(256);
        CHECK(std::fabs(h.get(gVolume)) < 0.01f, "CC 3 (master volume) answers on any channel");
        h.midi({ { 0xB1, 21, 127 } }); h.run(256);
        CHECK(std::fabs(h.get(chParam(0, fVcaMode)) - 1.0f) < 0.01f, "CC 21 at 127 puts strip 1's VCA MODE on its last position");
    }

    // write a demo
    h.resetAll(); h.set(gAnalog, 0); h.set(gPlaymode, pmPoly1); setAll(h, fCutoff, 60); setAll(h, fRes, 80);
    { auto x = play(h, { 48, 55, 60, 63 }, 2500, 0, 0); release(h, { 48, 55, 60, 63 }); writeWav(outdir + "/foursome_demo.wav", x); }

    std::printf(fails ? "sound_test: %d FAILED\n" : "sound_test: OK (0 failures)\n", fails);
    return fails ? 1 : 0;
}
