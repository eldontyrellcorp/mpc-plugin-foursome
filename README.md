# Foursome

Four independent analogue-style synth channels for the Akai MPC (standalone, VST2-ABI plugin for the MPC
Plugin SDK): each channel is a complete voice (oscillator, 24 dB ladder low-pass filter, VCA, ADSR, LFO) that
can be played alone, stacked, round-robin, or as a four-voice polyphonic synth. It is an original
implementation shaped after the published manual and descriptions of a four-voice analogue synthesizer; it uses
no maker's name, artwork, samples or factory patches, and is not affiliated with anyone.

Manufacturer "Stephane Schmitz", name "Foursome", uid `SzFs` (the manufacturer is taken from the author's
other plugins; change them in `plugin.json` and `PluginInfo` together if you prefer others).

## What it has

- **Filter (the focus)**: a four-pole transistor-ladder low-pass, 24 dB/oct, in every channel. Four tanh-saturated
  one-pole stages with global feedback solved without delay. It self-oscillates as a clean sine from about
  3 o'clock on RESONANCE and tracks the keyboard (TRACK 0 / 50 / 100 %; at 100 % it plays chromatically, within a
  few cents). Like the real circuit, the passband loses level as resonance rises (bass loss); *Res Comp* makes up
  as much of it as you like. *Filter Drive* sets how hard the signal hits the stages. Cutoff is modulated by EG
  (positive or negative), LFO, aftertouch, keyboard, and audio-rate FM from the previous channel.
- **Oscillators**: sine, triangle, square (pulse width from LFO INT turned left, and the mod wheel), saw, noise;
  32' / 16' / 8' / 4', or HI / LO fixed pitch. Glide (plus auto-glide), bipolar EG pitch amount, LFO vibrato,
  tune. Channels 2-4 can hard-sync to, or FM (pitch or filter) from, the channel before. Band-limited, 2x oversampled.
- **Analogue character** (*Analog* knob; 0 = ideal): each oscillator has its own calibration error (tuning and
  V/octave scale), slow random drift, a flattening at high pitch, a triangle-to-sine converter with a small odd-harmonic
  residue, and neighbouring oscillators pull a little on each other.
- **VCA** EG / GATE (organ-like) / ON, pan, volume. **EG** ADSR. **LFO** per channel: S&H, sine, saw, square;
  0.05-250 Hz; can follow the previous channel's LFO with a 0-180 degree phase shift, or be clocked from the
  host / an internal clock in 8 divisions (1/1 ... 1/32).
- **Play modes** (PLAYMODE): Mono 1 (combined channels in unison), Mono 2 (successive notes to successive channels),
  Poly 1 (4 voices with held-note memory), Poly 2 (no memory), Duo 1 / Duo 2 (two 2-channel units). Channels are
  combined by giving them the same MIDI channel (*MIDI Ch*, default Omni).
- **TRIG** per channel plays a note (SELECT 1-4) or one of 12 built-in sequences (SELECT 5-16); per-channel edit
  options (pitch bend, mod wheel PWM, aftertouch to filter, velocity, auto glide, legato, LFO clock sync) on SETUP.
- **100 factory programs**, level-balanced: pads, stacks and basses, leads, FM, percussion, 1-4 voice programs, "crazy" cross-modulation patches, 16 programs for the step sequencer and 9 that show the per-voice effects.

## Effects (one per voice)

Each of the four channels has its own effect slot after its pan: 38 effect types (chorus, ensemble, flanger, phaser, delay,
ping-pong, three more delays, tape echo, 13 reverbs, drive, rotary, dimension, mood filter, pitch shifters, EQ, compressor,
width, auto pan, gate ...), a MIX and two parameters. They are the effects of Noema (same author, ported from its source).
In Poly and Mono 2 modes the notes rotate over the channels, so a program that wants one sound sets the same effect on all
four; a program can also give each voice a different one (FX Per Voice).

## Random patch

The RANDOM PATCH button (MASTER, and the third knob of the last Q-Link row) draws a new sound: it picks one of six kinds (pad, bass,
lead, pluck, drone, sweep), then sets every channel's oscillator, filter, envelope, LFO, pan, tuning and effect around it, and
sometimes adds sync, FM, glide or vibrato. Playmode, MIDI channels, master volume and tune, tempo, the sequencer and the steps are left
alone. The button springs back at once, so a saved project never holds it pressed.

## Step sequencer

Ported from Envoy (same author): 64 steps, each a note, a REST or a TIE; length 1-64; step length from 1/32 to 1/1 (including
triplets and dotted); swing; gate length; gate probability and note probability; AT KEY (it runs while a key is held and the key
transposes it, C4 = as written) or AT PLAY (it runs on its own); RECORD (the notes you play fill the steps from 1, or the step
playing; the REST and TIE buttons add those). It runs on the MPC's clock while the MPC plays, else on TEMPO. It plays through
PLAYMODE: Mono 1 all four channels in unison (chords by tuning the channels), Mono 2 / Poly the channels in turn, Duo the two units.
Not ported: Envoy's arpeggiator, and a light that follows the playing step.

## UI

Seven function keys (the SEQ key has five sub-tabs: press it again to go on), big touch controls (74 px knobs, 62x46 buttons,
30 px list rows), knobs drawn as black fluted machined knobs with a white pointer and a printed 0-10 scale:

- **VCO**, **VCF / VCA**, **EG / LFO**, **FX**: one row per channel (number and TRIG on the left), the same control in the same
  column for all four channels.
- **SEQ** 1-16, 17-32, 33-48, 49-64: sixteen step knobs (the note names are the values) and the transport; **SEQ CTRL**: length,
  step length, swing, gate, probabilities, play, at play, record, rest, tie.
- **MASTER**: volume, master tune, 440 Hz tone, bend range, filter drive, bass comp, analog, internal clock, tempo,
  PLAYMODE and SELECT / SEQ.
- **SETUP**: MIDI channel and the per-channel edit options (pitch bend, mod wheel, aftertouch, velocity, auto glide, legato, LFO clock sync).

**Q-Links are active on every tab**, four knobs at a time. On the channel tabs each Q-Link bank is one parameter column, the four
knobs being channels 1-4 (VCO: Tune, Glide, EG Int, LFO Int; VCF / VCA: Cutoff, Resonance, EG Int, Volume; EG / LFO: Attack,
Decay, Sustain, Release; FX: Type, Mix, Param 1, Param 2; SETUP: MIDI Ch, Pitch Bend, Mod Wheel, Aftertouch). On SEQ each bank is a
row of four steps; on MASTER and SEQ CTRL each bank is a row of the screen. The active bank is outlined on screen.

## Build and test

    python3 tools/build.py            # arm32 + arm64 + native test build + validation
    python3 tools/make_presets.py     # after a build (reads build/params.json), then rebuild
    python3 tools/make_skin.py        # after a build, then rebuild
    ./tests/run.sh                    # ladder, sound, preset levels, host_sim
    ./tests/balance.sh                # re-balance the factory program levels

Install by copying `build/Stephane Schmitz - VST - Foursome` into a `VST2 Plugins` folder on the MPC drive.

## Status and limits

Verified here: builds for arm32 / arm64, SDK validator clean, host_sim passes; measured ladder response (-12 dB at
the cutoff, 24 dB/oct, self-oscillation threshold, pitch accuracy), pitch, tracking, play modes, routing, sync, analogue
character and a 60-patch parameter fuzz.

Assumptions (not in the manual): envelope times (attack 0.5 ms-5 s, decay / release 2 ms-10 s), cutoff range
(16 Hz-16 kHz), the fixed HI / LO oscillator pitches (about C6 / C1), modulation depths, the internal sequence
patterns, and the exact amounts of the analogue imperfections.

Not implemented: the EXT input (the plugin has no audio input), CV/gate, the 440 Hz tuning tone is a plain sine.
Pitch bend, mod wheel and aftertouch apply to every channel regardless of its MIDI channel.

**Not verified on hardware:** how the touch UI feels and fits on the MPC screen (only rendered previews were
checked, `preview/`; the Q-Link bank order was set from the SDK documentation, not tried on the device), and CPU load on the MPC (not measured; everything runs at 2x oversampling).
