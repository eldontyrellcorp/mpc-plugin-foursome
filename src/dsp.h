// dsp.h - Foursome's oscillator, envelope, noise and the 2x decimator (shared by the four channels).
//
// Everything here runs at the voice's internal rate (2 x the host rate). The oscillator is band-limited
// with 2-point PolyBLEP (saw, pulse) and PolyBLAMP (triangle); a hard-synced slave is corrected at its
// sync edges too.
//
// SPDX-License-Identifier: GPL-3.0-only

#pragma once

#include "dsp/math.h"

#include <cmath>
#include <cstdint>

namespace foursome {

constexpr float kTwoPi = 6.28318530717958f;

// ---- PolyBLEP / PolyBLAMP residuals (t = phase, dt = phase increment per sample) -----------------
inline float polyBlep(float t, float dt)
{
    if (t < dt) { const float x = t / dt; return x + x - x * x - 1.0f; }
    if (t > 1.0f - dt) { const float x = (t - 1.0f) / dt; return x * x + x + x + 1.0f; }
    return 0.0f;
}
// integral of the above: smooths a slope change. Multiply by (slope change per unit phase) * dt.
inline float polyBlamp(float t, float dt)
{
    if (t < dt) { const float x = 1.0f - t / dt; return x * x * x * (1.0f / 3.0f); }
    if (t > 1.0f - dt) { const float x = 1.0f + (t - 1.0f) / dt; return x * x * x * (1.0f / 3.0f); }
    return 0.0f;
}

enum Wave { wSine = 0, wTri, wSaw, wPulse };

// The analogue triangle-to-sine converter: the triangle core is bent by a differential-pair-like tanh, which
// leaves the small odd-harmonic residue (about -37 dB, 1-2 % THD) of the real circuit. shape 0 = a perfect
// sine, 1 = the converter.
inline float sineShaped(float p, float shape)
{
    const float ideal = std::sin(kTwoPi * p);
    if (shape <= 0.0f) return ideal;
    const float t = p < 0.25f ? 4.0f * p : (p < 0.75f ? 2.0f - 4.0f * p : 4.0f * p - 4.0f);     // triangle, 0 at p = 0, peak at 0.25
    const float x = 1.4f * t, x2 = x * x;
    const float th = x * (27.0f + x2) / (27.0f + 9.0f * x2);                                    // rational tanh
    const float a = 1.4f, a2 = a * a;
    const float norm = a * (27.0f + a2) / (27.0f + 9.0f * a2);
    return ideal + shape * (th / norm - ideal);
}

// ---- main oscillator ------------------------------------------------------------------------------
// Free-running or hard-synced (the slave). Output of a slave is delayed by one sample so the BLEP of
// a sync reset can also correct the sample before it.
class Osc
{
public:
    void reset(float ph = 0.0f) { phase_ = ph; pending_ = 0.0f; havePending_ = false; wrapped_ = false; wrapFrac_ = 0.0f; }
    bool wrapped() const { return wrapped_; }
    float wrapFrac() const { return wrapFrac_; }     // how far into the sample (0..1) the wrap happened, as a fraction elapsed since
    float phase() const { return phase_; }

    // advance one sample; dt = frequency / rate, duty 0..1 for pulse
    float next(int wave, float dt, float duty, float shape = 0.0f)
    {
        phase_ += dt;
        wrapped_ = false;
        if (phase_ >= 1.0f) { phase_ -= 1.0f; wrapped_ = true; wrapFrac_ = phase_ / dt; }
        return value(wave, phase_, dt, duty, shape);
    }

    // slave: `masterWrapFrac` >= 0 when the master wrapped in this sample
    float nextSynced(int wave, float dt, float duty, float masterWrapFrac, float shape = 0.0f)
    {
        const float before = phase_;
        phase_ += dt;
        wrapped_ = false;
        if (phase_ >= 1.0f) { phase_ -= 1.0f; wrapped_ = true; wrapFrac_ = phase_ / dt; }
        float out;
        if (masterWrapFrac >= 0.0f)
        {
            const float f = masterWrapFrac > 1.0f ? 1.0f : masterWrapFrac;          // fraction of the sample elapsed since the reset
            // the slave's own value at the reset instant (before) vs the restarted wave at 0
            float pOld = before + dt * (1.0f - f);
            if (pOld >= 1.0f) pOld -= 1.0f;
            const float vOld = naive(wave, pOld, duty, shape), vNew = naive(wave, 0.0f, duty, shape);
            const float step = vNew - vOld;
            phase_ = dt * f;
            const float cur = valueAfterReset(wave, phase_, dt, duty, shape);
            // 2-point polyBLEP of the reset step: half on the sample before, half after
            const float corrPrev = 0.5f * step * f * f;
            const float corrCur = -0.5f * step * (1.0f - f) * (1.0f - f);
            out = havePending_ ? pending_ + corrPrev : 0.0f;
            pending_ = cur + corrCur;
        }
        else
        {
            out = havePending_ ? pending_ : 0.0f;
            pending_ = value(wave, phase_, dt, duty, shape);
        }
        havePending_ = true;
        return out;
    }

private:
    static float naive(int wave, float p, float duty, float shape)
    {
        switch (wave)
        {
            case wSine: return sineShaped(p, shape);
            case wTri:  return 4.0f * std::fabs(p - 0.5f) - 1.0f;
            case wSaw:  return 2.0f * p - 1.0f;
            default:    return p < duty ? 1.0f : -1.0f;
        }
    }
    static float value(int wave, float p, float dt, float duty, float shape)
    {
        switch (wave)
        {
            case wSine: return sineShaped(p, shape);
            case wTri:
            {
                float v = 4.0f * std::fabs(p - 0.5f) - 1.0f;
                // slope +4 -> -4 at the wrap (peak), -4 -> +4 at 0.5 (trough)
                v -= 4.0f * dt * polyBlamp(p, dt);
                float q = p + 0.5f; if (q >= 1.0f) q -= 1.0f;
                v += 4.0f * dt * polyBlamp(q, dt);
                return v;
            }
            case wSaw:  return 2.0f * p - 1.0f - polyBlep(p, dt);
            default:
            {
                float q = p - duty; if (q < 0.0f) q += 1.0f;
                return (p < duty ? 1.0f : -1.0f) + polyBlep(p, dt) - polyBlep(q, dt);
            }
        }
    }

    // the same wave, but without the correction for a natural wrap at phase 0 (a reset's step is corrected separately)
    static float valueAfterReset(int wave, float p, float dt, float duty, float shape)
    {
        switch (wave)
        {
            case wTri:
            {
                float v = 4.0f * std::fabs(p - 0.5f) - 1.0f;
                float q = p + 0.5f; if (q >= 1.0f) q -= 1.0f;
                return v + 4.0f * dt * polyBlamp(q, dt);
            }
            case wSaw: return 2.0f * p - 1.0f;
            case wPulse:
            {
                float q = p - duty; if (q < 0.0f) q += 1.0f;
                return (p < duty ? 1.0f : -1.0f) - polyBlep(q, dt);
            }
            default: return sineShaped(p, shape);
        }
    }

    float phase_ = 0.0f, pending_ = 0.0f, wrapFrac_ = 0.0f;
    bool havePending_ = false, wrapped_ = false;
};

// ---- noise ------------------------------------------------------------------------------------------
struct Noise
{
    uint32_t s = 22222u;
    float next() { s ^= s << 13; s ^= s >> 17; s ^= s << 5; return (float)(int32_t)s * (1.0f / 2147483648.0f); }
    float rand01() { s ^= s << 13; s ^= s >> 17; s ^= s << 5; return (float)(s >> 8) * (1.0f / 16777216.0f); }
};

// ---- envelope: ADSR with analogue-style exponential segments, loop and fixed-duration modes ------------
class Env
{
public:
    enum Stage { Idle = 0, Attack, Decay, Sustain, Release, Hold };

    void setSampleRate(float sr) { sr_ = sr; }
    // times in seconds
    void set(float a, float d, float s, float r, bool loop, bool fixed)
    {
        s = s < 0.0f ? 0.0f : (s > 1.0f ? 1.0f : s);
        sus_ = s; loop_ = loop; fixed_ = fixed;
        // attack aims at 1.3 so it reaches 1 in time a, like the analogue shape
        atkC_ = coef(a / 1.466f); atkT_ = fixed ? s * 1.3f : 1.3f;
        peak_ = fixed ? s : 1.0f;
        const float undershoot = 0.02f;
        const float span = (peak_ - s) + undershoot;
        decC_ = coef(d / std::log(std::fmax(span / undershoot, 1.05f)));
        decT_ = s - undershoot;
        relC_ = coef(r / 6.9f);
        holdSamples_ = (int)(d * sr_);
    }
    void noteOn() { stage_ = Attack; }                      // continues from the current level (no click)
    void noteOff() { if (stage_ != Idle) stage_ = Release; }
    void kill() { stage_ = Idle; level_ = 0.0f; }
    bool active() const { return stage_ != Idle; }
    float level() const { return level_; }
    Stage stage() const { return stage_; }

    float next()
    {
        switch (stage_)
        {
            case Idle: return 0.0f;
            case Attack:
                level_ += (atkT_ - level_) * atkC_;
                if (level_ >= peak_) { level_ = peak_; stage_ = fixed_ ? Hold : Decay; counter_ = holdSamples_; }
                break;
            case Decay:
                level_ += (decT_ - level_) * decC_;
                if (level_ <= sus_ + 1e-4f) { level_ = sus_; if (loop_) stage_ = Attack; else stage_ = Sustain; }
                break;
            case Sustain: level_ = sus_; break;
            case Hold:
                level_ = sus_;
                if (--counter_ <= 0) stage_ = Release;
                break;
            case Release:
                level_ += (-0.0005f - level_) * relC_;
                if (level_ <= 0.0f) { level_ = 0.0f; stage_ = Idle; }
                break;
        }
        return level_;
    }

private:
    float coef(float tau) const { return tau <= 1e-5f ? 1.0f : 1.0f - std::exp(-1.0f / (tau * sr_)); }
    float sr_ = 96000.0f, level_ = 0.0f, sus_ = 1.0f, peak_ = 1.0f;
    float atkC_ = 1.0f, atkT_ = 1.3f, decC_ = 0.001f, decT_ = 0.0f, relC_ = 0.001f;
    int holdSamples_ = 0, counter_ = 0;
    bool loop_ = false, fixed_ = false;
    Stage stage_ = Idle;
};

// ---- 2x decimator: 47-tap half-band FIR (Kaiser), ~90 dB stop-band ------------------------------------
class Decimator2x
{
public:
    static constexpr int kHalf = 23;                 // taps -23..23
    static constexpr int kTaps = 2 * kHalf + 1;
    Decimator2x()
    {
        const double beta = 8.0;
        double sum = 0.0;
        double h[kTaps];
        for (int n = -kHalf; n <= kHalf; ++n)
        {
            double v;
            if (n == 0) v = 0.5;
            else if (n % 2 == 0) v = 0.0;
            else v = std::sin(M_PI * n / 2.0) / (M_PI * n);
            const double r = (double)n / (double)(kHalf + 1);
            v *= bessel0(beta * std::sqrt(std::fmax(0.0, 1.0 - r * r))) / bessel0(beta);
            h[n + kHalf] = v; sum += v;
        }
        for (int n = 0; n < kTaps; ++n) h_[n] = (float)(h[n] / sum);
        reset();
    }
    void reset() { for (float& v : buf_) v = 0.0f; pos_ = 0; }

    // feed two input samples (older first), get one output
    float process(float x0, float x1)
    {
        push(x0); push(x1);
        // buf_ is a ring of the last kTaps samples; newest at pos_-1
        float acc = h_[kHalf] * at(kHalf);               // centre tap
        for (int j = 1; j <= kHalf; j += 2) acc += h_[kHalf + j] * (at(kHalf - j) + at(kHalf + j));
        return acc;
    }

private:
    static double bessel0(double x)
    {
        double s = 1.0, t = 1.0;
        for (int k = 1; k < 40; ++k) { t *= (x / (2.0 * k)) * (x / (2.0 * k)); s += t; }
        return s;
    }
    void push(float x) { buf_[pos_] = x; pos_ = (pos_ + 1) % kTaps; }
    // i = 0 is the newest sample, i = kTaps-1 the oldest
    float at(int i) const { return buf_[(pos_ - 1 - i + 2 * kTaps) % kTaps]; }

    float h_[kTaps] = {};
    float buf_[kTaps] = {};
    int pos_ = 0;
};

} // namespace foursome
