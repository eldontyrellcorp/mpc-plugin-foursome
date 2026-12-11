// placeholder until tools/make_presets.py has run
#pragma once
struct PresetValue { const char* name; float value; };
struct PresetDef { const char* name; int count; const PresetValue* values; };
static const PresetValue kP000[] = { { "Volume", 100.0f } };
static const PresetDef kPresets[] = { { "Init", 1, kP000 } };
static constexpr int kNumPresets = 1;
