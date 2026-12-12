// preset_render: plays C3 (held 1.5 s, then released) on every factory program and writes build/render/NN_name.wav
// (16-bit stereo) so the programs can be analysed (tools/analyse_presets.py) without a MPC.
//   Usage: preset_render <foursome.so> <outdir> [note]
#define main sound_test_main
#include "sound_test.cpp"
#undef main
#include <sys/stat.h>

static void wav(const char* path, const std::vector<float>& L, const std::vector<float>& R)
{
    FILE* f = std::fopen(path, "wb"); if (!f) return;
    const uint32_t n = (uint32_t)L.size(), bytes = n * 4, sr = (uint32_t)SR;
    auto w32 = [&](uint32_t v) { std::fwrite(&v, 4, 1, f); };
    auto w16 = [&](uint16_t v) { std::fwrite(&v, 2, 1, f); };
    std::fwrite("RIFF", 1, 4, f); w32(36 + bytes); std::fwrite("WAVEfmt ", 1, 8, f); w32(16); w16(1); w16(2); w32(sr); w32(sr * 4); w16(4); w16(16);
    std::fwrite("data", 1, 4, f); w32(bytes);
    for (uint32_t i = 0; i < n; ++i) { int16_t a = (int16_t)std::lround(std::max(-1.0f, std::min(1.0f, L[i])) * 32767.0f), b = (int16_t)std::lround(std::max(-1.0f, std::min(1.0f, R[i])) * 32767.0f); std::fwrite(&a, 2, 1, f); std::fwrite(&b, 2, 1, f); }
    std::fclose(f);
}

int main(int argc, char** argv)
{
    if (argc < 3) return 2;
    Host h; if (!h.open(argv[1])) return 2;
    mkdir(argv[2], 0755);
    const int note = argc > 3 ? std::atoi(argv[3]) : 48;
    for (int p = 0; p < h.fx->numPrograms; ++p)
    {
        h.fx->dispatcher(h.fx, effSetProgram, 0, p, nullptr, 0);
        std::this_thread::sleep_for(std::chrono::milliseconds(30));
        char name[64] = {}; h.fx->dispatcher(h.fx, effGetProgramName, 0, 0, name, 0);
        h.midi({ { 0x90, note, 100 } });
        std::vector<float> R; auto L = h.runLR(SR * 3 / 2, R);
        h.midi({ { 0x80, note, 0 } });
        std::vector<float> R2; auto L2 = h.runLR(SR, R2);
        L.insert(L.end(), L2.begin(), L2.end()); R.insert(R.end(), R2.begin(), R2.end());
        std::string fn = std::string(argv[2]) + "/" + (p < 10 ? "0" : "") + std::to_string(p) + "_" + name + ".wav";
        for (char& c : fn) if (c == ' ' || c == '&' || c == '+') c = '_';
        wav(fn.c_str(), L, R);
    }
    std::printf("%d programs rendered\n", h.fx->numPrograms);
    return 0;
}
