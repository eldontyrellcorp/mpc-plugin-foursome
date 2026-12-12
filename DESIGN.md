# Foursome design notes

## Parameters
228 parameters, ids / order permanent once released (append only). 0 is the master Volume. Then 11 globals, then four
identical 31-parameter channel blocks (`chParam(ch, field)` in params.h), then the panel view selector, then (appended) 16 effect parameters (per channel: type, mix, p1, p2), 12 sequencer controls and 64 steps.

## Engine (engine.h)
Everything audible runs at 2x the host rate with a 47-tap half-band decimator per channel. Envelopes, LFOs, drift and
parameter smoothing run at the control rate (host / 2); audio-rate FM and sync are per sample. Channels are
rendered in order 1..4 so a channel can read the previous channel's output / oscillator phase from the same sample.

Voice assignment works on *groups* (channels with the same MIDI channel; in Duo modes all four, driven by channel 1's
MIDI channel). A group has *slots*: Mono 1 = one slot holding every member (unison), Mono 2 / Poly = one per channel,
Duo = two units of two. Poly 1 and Mono 1 / Duo 1 keep a held-note stack, so releasing a note returns to or re-voices the
notes still held.

## Filter (filters.h)
Each stage: `y = G tanh(in) + beta z`, trapezoidal state update, with `G = g/(1+g)`, `g = tan(pi fc / fs)`. The
feedback `u = (x - k S) / (1 + k G^4)` is the delay-free solution of the linear loop (S = the stages' state
contribution), then the stages saturate (soft knee, `2 tanh(x/2)`). This keeps the cutoff / self-oscillation pitch exact
(measured within ~1-5 cents) while giving the amplitude-dependent softening. `resonanceToK` maps the knob so that
oscillation begins just past 0.75 (3 o'clock). The output is multiplied by `1 + comp*k` (Res Comp) to restore the
passband loss.

## Oscillators (dsp.h) and analogue character
PolyBLEP saw / pulse, PolyBLAMP triangle, hard sync with reset correction. Sine is produced from the triangle core
through a tanh shaper (`sineShaped`, ~ -40 dB 5th harmonic at Analog 100 %). In `engine.h`: per-channel static tuning
error (`kTuneErrCents`) and V/octave scale error (`kScaleErr`), drift = 0.15 Hz low-passed noise (about 2.6 cents rms)
plus a 3 Hz wobble, a high-pitch flattening, and a pull of 0.12 % * Analog from the neighbouring oscillator's output.

## Effects and sequencer
`fx.h` / `fx_blocks.h` are Noema's effect code (namespaces renamed); `Engine::fx_[c]` runs after channel c's pan, at the host rate,
with a fixed 0.5 input scale for headroom. `Engine::stepSeq()` (run from `control()`, i.e. at half the host rate) is Envoy's clock
and step logic: it counts steps from the MPC's ppq while the host plays, else from TEMPO, and drives `groupOn / groupOff` of every
group, so PLAYMODE decides who sounds. The 64 steps are ordinary integer parameters (0 rest, 1 tie, 2 + note), so programs, projects and
the host's own saving carry them; RECORD, REST and TIE write them from the plugin and tell the host (`notify` / `tellHost`).

## UI
`tools/make_skin.py` generates `skins/` and `preview/`. The channel tabs (`build_rows`) are described by groups of
(kind, field, caption); one row per channel, items spread over the width. Q-Link banks are `Column`: the stacked
copies of one parameter (channels 1-4, top to bottom) are Q-Links `13 + column - 4 * channel`. MASTER uses
`RowTopDown` (`13 + slot - 4 * row`). Channel 1 has no FM / SYNC controls (it has no previous channel).

## Tests
`tests/filter_test` (ladder alone), `sound_test` (host-like), `preset_levels` (every program audible, not clipping;
writes `build/levels.json` for `tests/balance.sh`), SDK `host_sim`.
