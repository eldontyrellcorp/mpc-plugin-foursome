// filter_test: the ladder on its own: response, slope, resonance peak, bass loss, self-oscillation threshold
// and pitch, stability under abuse. Exit code 1 on any failure.
#include "filters.h"
#include <cstdio>
#include <cstdlib>
#include <cmath>
#include <vector>
using namespace foursome;

static const float FS = 96000.0f;
static int fails = 0;
static void check(bool ok, const char* what, double v)
{
    std::printf("  %-58s %10.3f  %s\n", what, v, ok ? "ok" : "FAIL");
    if (!ok) ++fails;
}

// steady-state gain (dB) of a sine at f, filter set to fc / res
static double gainDb(float fc, float res, float f, float amp = 0.01f, float comp = 0.0f)
{
    MoogLadder m; m.set(fc, FS, resonanceToK(res), comp);
    const int N = (int)(FS * 0.5);
    double ein = 0, eout = 0;
    for (int n = 0; n < N; ++n)
    {
        const float x = amp * std::sin(2.0 * M_PI * f * n / FS);
        const float y = m.process(x, 1.0f);
        if (n > N / 2) { ein += x * x; eout += y * y; }
    }
    return 10.0 * std::log10(eout / ein + 1e-30);
}

// frequency of the strongest component of the free-running output (zero-crossing count), and its rms
static void oscillation(float fc, float res, double& hz, double& rms, float drive = 1.0f)
{
    MoogLadder m; m.set(fc, FS, resonanceToK(res), 0.0f);
    const int N = (int)(FS * 1.5);
    int crossings = 0; float prev = 0; double e = 0; int cnt = 0; long first = -1, last = -1;
    for (int n = 0; n < N; ++n)
    {
        const float x = n < 64 ? 0.01f : 0.0f;          // a tiny kick
        const float y = m.process(x, drive);
        if (n > N / 3)
        {
            e += y * y; ++cnt;
            if (prev <= 0 && y > 0) { ++crossings; if (first < 0) first = n; last = n; }
        }
        prev = y;
    }
    rms = std::sqrt(e / cnt);
    hz = crossings > 1 ? (crossings - 1) * (double)FS / (double)(last - first) : 0.0;
}

int main()
{
    std::printf("response, no resonance, fc = 1 kHz\n");
    const double g1 = gainDb(1000, 0, 100), g2 = gainDb(1000, 0, 1000), g3 = gainDb(1000, 0, 2000), g4 = gainDb(1000, 0, 4000), g5 = gainDb(1000, 0, 8000);
    check(std::fabs(g1) < 0.3, "passband (100 Hz) flat (dB)", g1);
    check(std::fabs(g2 + 12.0) < 1.0, "at cutoff: -12 dB (four poles at fc) (dB)", g2);
    check(std::fabs((g4 - g3) + 24.0) < 3.0, "slope 2 kHz -> 4 kHz about -24 dB/oct (dB)", g4 - g3);
    check(std::fabs((g5 - g4) + 24.0) < 2.0, "slope 4 kHz -> 8 kHz about -24 dB/oct (dB)", g5 - g4);

    std::printf("resonance\n");
    double prevPeak = -100;
    for (float r : { 0.2f, 0.4f, 0.6f, 0.7f })
    {
        const double pk = gainDb(1000, r, 1000);
        char b[80]; std::snprintf(b, sizeof b, "res %.2f: gain at cutoff (dB), rising", r);
        check(pk > prevPeak, b, pk); prevPeak = pk;
    }
    const double p0 = gainDb(1000, 0.0f, 50), p6 = gainDb(1000, 0.6f, 50), p6c = gainDb(1000, 0.6f, 50, 0.01f, 1.0f);
    check(p6 < p0 - 3.0, "bass loss: passband drops as res rises (dB)", p6 - p0);
    check(std::fabs(p6c - p0) < 1.5, "full compensation restores the passband (dB)", p6c - p0);

    std::printf("self-oscillation\n");
    double hz, rms;
    oscillation(1000, 0.70f, hz, rms);  check(rms < 1e-3, "res 0.70 does not oscillate (rms)", rms);
    oscillation(1000, 0.80f, hz, rms);  check(rms > 0.05, "res 0.80 oscillates (rms)", rms);
    oscillation(1000, 1.00f, hz, rms);  check(rms > 0.1 && rms < 1.2, "res 1.00 oscillates, bounded (rms)", rms);
    for (float fc : { 55.f, 110.f, 220.f, 440.f, 880.f, 1760.f, 3520.f, 7040.f })
    {
        oscillation(fc, 0.9f, hz, rms);
        const double cents = 1200.0 * std::log2(hz / fc);
        char b[80]; std::snprintf(b, sizeof b, "oscillation pitch at fc %.0f Hz (cents off)", fc);
        check(hz > 0 && std::fabs(cents) < 25.0, b, cents);
    }

    std::printf("stability\n");
    bool ok = true; double worst = 0;
    unsigned s = 12345;
    MoogLadder m;
    for (int trial = 0; trial < 400 && ok; ++trial)
    {
        s = s * 1664525u + 1013904223u; const float fc = 20.0f * std::pow(1000.0f, (s >> 8) / 16777216.0f);
        s = s * 1664525u + 1013904223u; const float res = (s >> 8) / 16777216.0f;
        s = s * 1664525u + 1013904223u; const float drive = 0.2f + 6.0f * ((s >> 8) / 16777216.0f);
        m.reset();
        for (int n = 0; n < 4000; ++n)
        {
            if (n % 200 == 0) { s = s * 1664525u + 1013904223u; m.set(fc * (0.5f + 2.0f * ((s >> 8) / 16777216.0f)), FS, resonanceToK(res), 0.3f); }
            s = s * 1664525u + 1013904223u;
            const float x = ((s >> 8) / 16777216.0f - 0.5f) * 8.0f;
            const float y = m.process(x, drive);
            worst = std::fmax(worst, std::fabs(y));
            if (!std::isfinite(y) || std::fabs(y) > 30.0f) { ok = false; break; }
        }
    }
    check(ok, "400 random fc/res/drive/noise runs stay finite and bounded (max |y|)", worst);

    std::printf(fails ? "FILTER TEST: %d FAILED\n" : "FILTER TEST: OK\n", fails);
    return fails ? 1 : 0;
}
