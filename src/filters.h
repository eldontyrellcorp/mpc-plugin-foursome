// filters.h - Foursome's filter: a four-pole (24 dB/oct) transistor-ladder low-pass in the style of the
// classic Moog cascade, with the behaviour that makes that circuit recognisable:
//
//   * four identical one-pole stages, each driven through a tanh (the differential pair), so loud
//     signals are rounded off stage by stage instead of hard-clipped at the end;
//   * global feedback from the fourth stage back to the input: resonance. The loop is solved without a
//     one-sample delay (zero-delay feedback), so the cutoff pitch stays exact at any resonance and the
//     filter self-oscillates as a clean sine that tracks the cutoff;
//   * the passband loses level as resonance rises (the feedback subtracts from the input) - the well-known
//     "bass loss" - with an optional compensation amount;
//   * the oscillation amplitude is set by the saturation, so it grows with drive instead of exploding.
//
// Runs at the voice's internal rate (2 x host). fc is clamped well below Nyquist.
//
// SPDX-License-Identifier: GPL-3.0-only

#pragma once

#include <cmath>

namespace foursome {

// rational tanh approximation (error < 0.5 %, monotonic, saturates cleanly)
inline float fastTanh(float x)
{
    if (x > 3.0f) return 1.0f;
    if (x < -3.0f) return -1.0f;
    const float x2 = x * x;
    return x * (27.0f + x2) / (27.0f + 9.0f * x2);
}

// Resonance knob (0..1) -> loop gain k. A linear four-pole ladder oscillates at k = 4; the tanh stages lower
// the effective loop gain for large signals, so the knob reaches k a little above 4 at "3 o'clock"
// (0.75), where the filter just starts to oscillate, and keeps going to about k = 5.75 at full (a loud, saturated oscillation).
inline float resonanceToK(float res01)
{
    if (res01 <= 0.0f) return 0.0f;
    constexpr float kOsc = 0.75f;                   // knob position where self-oscillation begins
    if (res01 < kOsc) { const float t = res01 / kOsc; return 4.05f * t * t * (0.55f + 0.45f * t); }
    const float t = (res01 - kOsc) / (1.0f - kOsc);
    return 4.05f + 1.7f * t;
}

class MoogLadder
{
public:
    void reset() { for (float& v : z_) v = 0.0f; y4_ = 0.0f; }

    // fc in Hz, fs the rate this runs at, k loop gain (resonanceToK), comp 0..1: how much of the
    // resonance bass loss is made up (0 = authentic).
    void set(float fc, float fs, float k, float comp)
    {
        const float maxFc = 0.42f * fs;
        if (fc > maxFc) fc = maxFc;
        if (fc < 8.0f) fc = 8.0f;
        // cheap tan(pi fc / fs): polynomial in the range used would drift at high fc, so use the real thing
        g_ = std::tan(3.14159265f * fc / fs);
        G_ = g_ / (1.0f + g_);
        beta_ = 1.0f / (1.0f + g_);
        G2_ = G_ * G_; G3_ = G2_ * G_; G4_ = G2_ * G2_;
        k_ = k;
        makeup_ = 1.0f + comp * k;                // restores the passband at low frequencies
    }

    // x: input (about +-1 for a full-scale oscillator); drive scales the signal into the saturating stages
    float process(float x, float drive)
    {
        // linear zero-delay solution of the feedback loop: u = (x - k S) / (1 + k G^4)
        const float S = G3_ * beta_ * z_[0] + G2_ * beta_ * z_[1] + G_ * beta_ * z_[2] + beta_ * z_[3];
        float u = (x * drive - k_ * S) / (1.0f + k_ * G4_);
        // four stages, each fed through tanh
        float in = fastTanh(u * 0.5f) * 2.0f;                       // knee at about +-1: clean at normal levels, saturating when driven
        float y[4];
        for (int i = 0; i < 4; ++i)
        {
            y[i] = G_ * in + beta_ * z_[i];
            z_[i] = 2.0f * y[i] - z_[i];
            in = fastTanh(y[i] * 0.5f) * 2.0f;
        }
        y4_ = y[3];
        return y4_ * makeup_ / (drive > 1.0f ? std::sqrt(drive) : 1.0f);
    }

    float lastStage() const { return y4_; }

private:
    float z_[4] = {};
    float y4_ = 0.0f;
    float g_ = 0.1f, G_ = 0.09f, beta_ = 0.9f, G2_ = 0.0f, G3_ = 0.0f, G4_ = 0.0f, k_ = 0.0f, makeup_ = 1.0f;
};

} // namespace foursome
