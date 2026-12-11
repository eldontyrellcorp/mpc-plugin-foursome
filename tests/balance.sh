#!/bin/sh
# Level-balance the factory programs: build -> render every program -> regenerate with the levels -> rebuild -> check.
set -e
cd "$(dirname "$0")/.."
python3 tools/build.py --target native >/dev/null
rm -f build/levels.json
python3 tools/make_presets.py >/dev/null
python3 tools/build.py --target native >/dev/null
./tests/run.sh >/dev/null 2>&1 || true
python3 tools/make_presets.py
python3 tools/build.py --target native >/dev/null
./tests/run.sh | grep -E "programs|sound_test|Result"
