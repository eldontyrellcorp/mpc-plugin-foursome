#!/bin/sh
# Tests of the native build (run the SDK's tools/build.py first; SDK is the MPC Plugin SDK checkout):
#   filter_test  the ladder on its own: response, slope, resonance, self-oscillation threshold and pitch, stability
#   sound_test   the built plugin like a host: pitch, filter cutoff / slope / tracking, play modes, routing, sync, TRIG
#   host_sim     the SDK's MPC host simulator
set -e
cd "$(dirname "$0")/.."
SDK=${SDK:-../mpc-plugin-builder-sdk}
mkdir -p build/tests
CXX=${CXX:-g++}
$CXX -std=c++17 -O2 -Wall -I"$SDK/framework" -Isrc tests/filter_test.cpp -o build/tests/filter_test
$CXX -std=c++17 -O2 -Wall -I"$SDK/framework" -Isrc tests/sound_test.cpp -ldl -o build/tests/sound_test
echo "=== filter"; ./build/tests/filter_test | tail -3
echo "=== sound"; ./build/tests/sound_test build/native/foursome.so build/tests
$CXX -std=c++17 -O2 -I"$SDK/framework" -Isrc tests/preset_levels.cpp -ldl -o build/tests/preset_levels
echo "=== presets"; ./build/tests/preset_levels build/native/foursome.so build/levels.json | tail -1
echo "=== host_sim"; "$SDK/.sdk-tools/host_sim" build/native/foursome.so test --seconds 3 --notes 36 --wav build/test.wav | tail -1
