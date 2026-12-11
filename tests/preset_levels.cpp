// preset_levels: plays one note (C3) per factory program and measures the loudest 100 ms (rms, both channels).
// Writes build/levels.json (tools/make_presets.py uses it to balance the programs) and fails on a silent or clipping program.
//   Usage: preset_levels <foursome.so> [levels.json]
#define main sound_test_main
#include "sound_test.cpp"
#undef main

int main(int argc, char** argv)
{
    if (argc < 2) return 2;
    Host h; if (!h.open(argv[1])) return 2;
    const int n = h.fx->numPrograms; int bad = 0;
    std::string json = "{\n";
    for (int p = 0; p < n; ++p)
    {
        h.fx->dispatcher(h.fx, effSetProgram, 0, p, nullptr, 0);
        std::this_thread::sleep_for(std::chrono::milliseconds(30));
        char name[64] = {}; h.fx->dispatcher(h.fx, effGetProgramName, 0, 0, name, 0);
        h.midi({ { 0x90, 48, 100 } });
        std::vector<float> R; auto L = h.runLR(SR * 14 / 10, R);
        h.midi({ { 0x80, 48, 0 } }); h.run(SR);
        double pk = 0, loud = 0; const int win = SR / 10;
        for (size_t i = 0; i + win <= L.size(); i += win / 2)
        {
            double e = 0; for (int j = 0; j < win; ++j) { e += (double)L[i + j] * L[i + j] + (double)R[i + j] * R[i + j]; }
            loud = std::max(loud, std::sqrt(e / win));
        }
        for (size_t i = 0; i < L.size(); ++i) pk = std::max(pk, (double)std::max(std::fabs(L[i]), std::fabs(R[i])));
        const bool ok = loud > 0.004 && pk <= 1.0 && std::isfinite(loud);
        std::printf("%-18s loudest 100 ms rms %.3f  peak %.2f  %s\n", name, loud, pk, ok ? "" : "<-- CHECK");
        bad += !ok;
        char b[160]; std::snprintf(b, sizeof b, "  \"%s\": %.5f%s\n", name, loud, p + 1 < n ? "," : ""); json += b;
    }
    json += "}\n";
    if (argc > 2) { FILE* f = std::fopen(argv[2], "w"); if (f) { std::fputs(json.c_str(), f); std::fclose(f); } }
    std::printf("%d programs, %d to check\n", n, bad);
    return bad ? 1 : 0;
}
