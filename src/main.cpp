// main.cpp
// FmEngineApi のエンジンと IHWPlugin のプラグインの汎用テストツール (FMEngineTest)
//
// 使い方は README.md、パッチとテストスイートの書式は docs/patch-format.md。

#include "RtAudio.h"
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cstdint>
#include <functional>
#include <memory>
#include <string>
#include <vector>
#include <fstream>
#include <stdexcept>
#ifdef _WIN32
#  include <windows.h>
#else
#  include <dlfcn.h>
#  include <unistd.h>
#  include <time.h>
#  include <sys/stat.h>
#  include <errno.h>
#endif
#include "nlohmann/json.hpp"
#include "FmEngineApi.h"
#include "fitom/IHWPlugin.h"

using json = nlohmann::json;

// =========================================================
//  関数ポインタを束ねた構造体
//  DLL は実行時にロードするので、ヘッダの宣言は型を取るためだけに使う。
//  宣言した関数を直接呼ぶと、リンク時に DLL のインポートライブラリが要る。
// =========================================================
struct FmEngineApi {
    decltype(&FmEngine_Create)           Create           = nullptr;
    decltype(&FmEngine_Destroy)          Destroy          = nullptr;
    decltype(&FmEngine_Inquiry)          Inquiry          = nullptr;
    decltype(&FmEngine_GetSupportedChip) GetSupportedChip = nullptr;
    decltype(&FmEngine_AddChip)          AddChip          = nullptr;
    decltype(&FmEngine_GetChipName)      GetChipName      = nullptr;
    decltype(&FmEngine_GetSampleRate)    GetSampleRate    = nullptr;
    decltype(&FmEngine_Write)            Write            = nullptr;
    decltype(&FmEngine_SetGain)          SetGain          = nullptr;
    decltype(&FmEngine_GetGain)          GetGain          = nullptr;
    decltype(&FmEngine_Generate)         Generate         = nullptr;

    // 外部メモリの 3 関数は任意の組。エンジンが組をエクスポートしていなければ、
    // 3 つとも nullptr のままにする
    decltype(&FmEngine_GetMemoryCount)   GetMemoryCount   = nullptr;
    decltype(&FmEngine_GetMemoryName)    GetMemoryName    = nullptr;
    decltype(&FmEngine_SetMemory)        SetMemory        = nullptr;
};

// 必須と任意の分け方は FITOM 本体のロード (FITOM_X の HWPluginInstance::load) に揃える。
// FITOM が読めないプラグインを、このツールだけが読めてしまわないようにするため
struct HWPluginApi {
    decltype(&HWPlugin_GetName)    GetName    = nullptr;
    decltype(&HWPlugin_Init)       Init       = nullptr;
    decltype(&HWPlugin_Enumerate)  Enumerate  = nullptr;
    decltype(&HWPlugin_FreeString) FreeString = nullptr;
    decltype(&HWPlugin_Open)       Open       = nullptr;
    decltype(&HWPlugin_Close)      Close      = nullptr;
    decltype(&HWPlugin_Write)      Write      = nullptr;
    decltype(&HWPlugin_WriteBlock) WriteBlock = nullptr;
    decltype(&HWPlugin_Reset)      Reset      = nullptr;
    decltype(&HWPlugin_GetClock)   GetClock   = nullptr;
    decltype(&HWPlugin_GetPanpot)  GetPanpot  = nullptr;
    decltype(&HWPlugin_IsOpen)     IsOpen     = nullptr;

    decltype(&HWPlugin_Shutdown)   Shutdown   = nullptr;

    // 部位ごとのゲインの 4 関数とオフライン描画の 2 関数は、それぞれ先頭の関数の
    // 有無で組の有無を決める。このツールは部位ごとのゲインを呼ばないが、組が
    // 欠けたプラグインは FITOM と同じくロードに失敗させる
    decltype(&HWPlugin_GetPartCount) GetPartCount = nullptr;
    decltype(&HWPlugin_GetPartName)  GetPartName  = nullptr;
    decltype(&HWPlugin_SetPartGain)  SetPartGain  = nullptr;
    decltype(&HWPlugin_GetPartGain)  GetPartGain  = nullptr;

    decltype(&HWPlugin_InitOffline)  InitOffline  = nullptr;
    decltype(&HWPlugin_Render)       Render       = nullptr;
};

// =========================================================
//  DLL ローダー
// =========================================================
#ifdef _WIN32
using DllHandle = HMODULE;
static DllHandle dllOpen(const char* path)  { return LoadLibraryA(path); }
static void      dllClose(DllHandle h)      { FreeLibrary(h); }
static void*     dllSym(DllHandle h, const char* name) {
    return reinterpret_cast<void*>(GetProcAddress(h, name));
}
static std::string dllError() {
    DWORD e = GetLastError();
    char buf[256] = {};
    FormatMessageA(FORMAT_MESSAGE_FROM_SYSTEM, nullptr, e, 0, buf, sizeof(buf), nullptr);
    return buf;
}
#else
using DllHandle = void*;
static DllHandle dllOpen(const char* path)  { return dlopen(path, RTLD_LAZY); }
static void      dllClose(DllHandle h)      { dlclose(h); }
static void*     dllSym(DllHandle h, const char* name) { return dlsym(h, name); }
static std::string dllError() { const char* e = dlerror(); return e ? e : "unknown"; }
#endif

#define LOAD_SYM(api, h, prefix, name) \
    api.name = reinterpret_cast<decltype(api.name)>(dllSym(h, prefix #name)); \
    if (!api.name) { \
        fprintf(stderr, prefix "%s not found in DLL\n", #name); \
        dllClose(h); \
        return false; \
    }

#define LOAD_OPT(api, h, prefix, name) \
    api.name = reinterpret_cast<decltype(api.name)>(dllSym(h, prefix #name));

static DllHandle openDll(const char* path) {
    DllHandle h = dllOpen(path);
    if (!h)
        fprintf(stderr, "Cannot load DLL '%s': %s\n", path, dllError().c_str());
    return h;
}

static bool loadFmEngineApi(const char* dllPath, FmEngineApi& api, DllHandle& outHandle) {
    DllHandle h = openDll(dllPath);
    if (!h) return false;
    LOAD_SYM(api, h, "FmEngine_", Create)
    LOAD_SYM(api, h, "FmEngine_", Destroy)
    LOAD_SYM(api, h, "FmEngine_", Inquiry)
    LOAD_SYM(api, h, "FmEngine_", GetSupportedChip)
    LOAD_SYM(api, h, "FmEngine_", AddChip)
    LOAD_SYM(api, h, "FmEngine_", GetChipName)
    LOAD_SYM(api, h, "FmEngine_", GetSampleRate)
    LOAD_SYM(api, h, "FmEngine_", Write)
    LOAD_SYM(api, h, "FmEngine_", SetGain)
    LOAD_SYM(api, h, "FmEngine_", GetGain)
    LOAD_SYM(api, h, "FmEngine_", Generate)

    // FmEngine_GetMemoryCount が無い DLL が FmEngine_SetMemory をエクスポートしていても、
    // 第 3 引数がメモリの名前ではないので読み込まない
    LOAD_OPT(api, h, "FmEngine_", GetMemoryCount)
    if (api.GetMemoryCount) {
        LOAD_SYM(api, h, "FmEngine_", GetMemoryName)
        LOAD_SYM(api, h, "FmEngine_", SetMemory)
    }
    outHandle = h;
    return true;
}

static bool loadHWPluginApi(const char* dllPath, HWPluginApi& api, DllHandle& outHandle) {
    DllHandle h = openDll(dllPath);
    if (!h) return false;
    LOAD_SYM(api, h, "HWPlugin_", GetName)
    LOAD_SYM(api, h, "HWPlugin_", Init)
    LOAD_SYM(api, h, "HWPlugin_", Enumerate)
    LOAD_SYM(api, h, "HWPlugin_", FreeString)
    LOAD_SYM(api, h, "HWPlugin_", Open)
    LOAD_SYM(api, h, "HWPlugin_", Close)
    LOAD_SYM(api, h, "HWPlugin_", Write)
    LOAD_SYM(api, h, "HWPlugin_", WriteBlock)
    LOAD_SYM(api, h, "HWPlugin_", Reset)
    LOAD_SYM(api, h, "HWPlugin_", GetClock)
    LOAD_SYM(api, h, "HWPlugin_", GetPanpot)
    LOAD_SYM(api, h, "HWPlugin_", IsOpen)

    LOAD_OPT(api, h, "HWPlugin_", Shutdown)

    LOAD_OPT(api, h, "HWPlugin_", GetPartCount)
    if (api.GetPartCount) {
        LOAD_SYM(api, h, "HWPlugin_", GetPartName)
        LOAD_SYM(api, h, "HWPlugin_", SetPartGain)
        LOAD_SYM(api, h, "HWPlugin_", GetPartGain)
    }
    LOAD_OPT(api, h, "HWPlugin_", InitOffline)
    if (api.InitOffline) {
        LOAD_SYM(api, h, "HWPlugin_", Render)
    }
    outHandle = h;
    return true;
}

// =========================================================
//  ヘルパー
// =========================================================
static void sleepMs(uint32_t ms) {
#ifdef _WIN32
    Sleep(ms);
#else
    struct timespec ts{ static_cast<time_t>(ms / 1000),
                        static_cast<long>((ms % 1000) * 1000000L) };
    nanosleep(&ts, nullptr);
#endif
}

static std::string getExeDir() {
#ifdef _WIN32
    char buf[MAX_PATH] = {};
    GetModuleFileNameA(nullptr, buf, MAX_PATH);
    std::string path(buf);
#elif defined(__linux__)
    char buf[4096] = {};
    ssize_t len = readlink("/proc/self/exe", buf, sizeof(buf) - 1);
    if (len < 0) len = 0;
    buf[len] = '\0';
    std::string path(buf);
#else
    std::string path;
#endif
    const auto pos = path.find_last_of("\\/");
    return (pos != std::string::npos) ? path.substr(0, pos + 1) : "";
}

static std::vector<uint8_t> loadRomFile(const std::string& filename) {
    const std::string path = getExeDir() + filename;
    FILE* fp = fopen(path.c_str(), "rb");
    if (!fp) return {};
    fseek(fp, 0, SEEK_END);
    const long sz = ftell(fp);
    rewind(fp);
    if (sz <= 0) { fclose(fp); return {}; }
    std::vector<uint8_t> buf(sz);
    fread(buf.data(), 1, sz, fp);
    fclose(fp);
    return buf;
}

static uint32_t parseVal(const std::string& s) {
    return (uint32_t)std::stoul(s, nullptr, 0);
}

// =========================================================
//  ROM テーブル
//  エンジンが報告した外部メモリのうち、ここに載っているものに ROM ファイルを渡す
// =========================================================
struct RomEntry {
    std::string chipName;
    std::string memory;       // FmEngine_GetMemoryName が返す名前
    std::string filename;
    std::string description;
};

static const RomEntry kRomTable[] = {
    { "OPNA",  "RHYTHM",  "ym2608.rom",  "YM2608 rhythm ROM"  },
    { "OPNB",  "ADPCM_A", "ym2610.rom",  "YM2610 ADPCM-A ROM" },
    { "OPNB",  "ADPCM_B", "ym2610b.rom", "YM2610 ADPCM-B ROM" },
    { "OPNBB", "ADPCM_A", "ym2610.rom",  "YM2610 ADPCM-A ROM" },
    { "OPNBB", "ADPCM_B", "ym2610b.rom", "YM2610 ADPCM-B ROM" },
};

static const RomEntry* findRom(const std::string& chipName, const char* memory) {
    for (const auto& entry : kRomTable)
        if (entry.chipName == chipName && entry.memory == memory) return &entry;
    return nullptr;
}

// =========================================================
//  $ref 解決
// =========================================================
static bool loadJson(const char* path, json& out) {
    FILE* fp = fopen(path, "rb");
    if (!fp) { fprintf(stderr, "Cannot open: %s\n", path); return false; }
    fseek(fp, 0, SEEK_END);
    const long sz = ftell(fp); rewind(fp);
    std::string buf(sz, '\0');
    fread(buf.data(), 1, sz, fp);
    fclose(fp);
    try   { out = json::parse(buf); return true; }
    catch (const std::exception& e) {
        fprintf(stderr, "JSON parse error (%s): %s\n", path, e.what());
        return false;
    }
}

static std::string resolveRefPath(const std::string& basePath, const std::string& refPath) {
    const auto pos = basePath.find_last_of("\\/");
    if (pos == std::string::npos) return refPath;
    return basePath.substr(0, pos + 1) + refPath;
}

static void resolveChipRefs(json& chips, const std::string& currentPath,
                             std::vector<std::string>& visitedPaths,
                             int depth = 0) {
    if (depth > 8) return;
    for (auto it = chips.begin(); it != chips.end(); ++it) {
        const std::string chipName = it.key();
        json& chipDef = it.value();
        if (!chipDef.is_object() || !chipDef.contains("$ref")) continue;
        const std::string refFullPath =
            resolveRefPath(currentPath, chipDef["$ref"].get<std::string>());
        bool cyclic = false;
        for (const auto& p : visitedPaths) if (p == refFullPath) { cyclic = true; break; }
        if (cyclic) { chipDef = json::object(); continue; }
        json refRoot;
        if (!loadJson(refFullPath.c_str(), refRoot) ||
            !refRoot.contains("chips") || !refRoot["chips"].contains(chipName)) {
            chipDef = json::object(); continue;
        }
        visitedPaths.push_back(refFullPath);
        resolveChipRefs(refRoot["chips"], refFullPath, visitedPaths, depth + 1);
        visitedPaths.pop_back();
        chipDef = refRoot["chips"][chipName];
    }
}

// =========================================================
//  鳴らす先
//  FmEngineApi のエンジンと IHWPlugin のプラグインを、パッチの側から同じに扱う
// =========================================================
class Target {
public:
    virtual ~Target() = default;
    // false はそのチップをスキップする。理由は中で表示する
    virtual bool addChip(const std::string& chipName, uint32_t clock,
                         const json& chipDef, uint32_t& outId) = 0;
    virtual std::string chipLabel(uint32_t id) const = 0;
    virtual void write(uint32_t id, uint8_t reg, uint8_t val, uint32_t port) = 0;
    // オフライン描画のときだけ呼ぶ
    virtual void render(float* left, float* right, uint32_t frames) = 0;
};

class FmEngineTarget : public Target {
public:
    FmEngineTarget(const FmEngineApi& api, FmEngineHandle eng,
                   std::vector<std::vector<uint8_t>>& romBuffers)
        : api_(api), eng_(eng), romBuffers_(romBuffers) {}

    bool addChip(const std::string& chipName, uint32_t clock,
                 const json& chipDef, uint32_t& outId) override {
        uint32_t chip_id = 0;
        const FmResult res = api_.AddChip(eng_, chipName.c_str(), clock, &chip_id);
        if (res == FM_ERR_UNKNOWN_CHIP) {
            printf("  [SKIP] %s : unknown chip type\n", chipName.c_str());
            return false;
        }
        if (res != FM_OK) {
            printf("  [SKIP] %s : AddChip failed (code=%d)\n", chipName.c_str(), (int)res);
            return false;
        }

        const float baseGain = chipDef.value("gain", 1.0f);
        api_.SetGain(eng_, chip_id,
                     chipDef.value("gain_l", baseGain),
                     chipDef.value("gain_r", baseGain));

        loadMemories(chipName, chip_id);
        outId = chip_id;
        return true;
    }

    std::string chipLabel(uint32_t id) const override {
        return api_.GetChipName(eng_, id);
    }

    void write(uint32_t id, uint8_t reg, uint8_t val, uint32_t port) override {
        api_.Write(eng_, id, reg, val, port);
    }

    void render(float* left, float* right, uint32_t frames) override {
        api_.Generate(eng_, left, right, frames);
    }

private:
    void loadMemories(const std::string& chipName, uint32_t chip_id) {
        const uint32_t memCount = api_.GetMemoryCount ? api_.GetMemoryCount(eng_, chip_id) : 0;
        for (uint32_t m = 0; m < memCount; ++m) {
            const char* memory = api_.GetMemoryName(eng_, chip_id, m);
            if (!memory) {
                printf("    [MEM] %s #%u: FmEngine_GetMemoryName returned NULL\n",
                       chipName.c_str(), m);
                continue;
            }
            const RomEntry* entry = findRom(chipName, memory);
            if (!entry) {
                printf("    [MEM] %s %s: no ROM file is defined for it in this tool\n",
                       chipName.c_str(), memory);
                continue;
            }
            romBuffers_.push_back(loadRomFile(entry->filename));
            const auto& rom = romBuffers_.back();
            if (rom.empty()) {
                printf("    [ROM] %s: not found (%s) -- ADPCM will be silent\n",
                       entry->description.c_str(), entry->filename.c_str());
                continue;
            }
            const FmResult rr = api_.SetMemory(
                eng_, chip_id, memory, rom.data(), (uint32_t)rom.size());
            if (rr == FM_OK)
                printf("    [ROM] %s: loaded %zu bytes\n",
                       entry->description.c_str(), rom.size());
            else
                printf("    [ROM] %s: SetMemory failed (code=%d)\n",
                       entry->description.c_str(), (int)rr);
        }
    }

    const FmEngineApi& api_;
    FmEngineHandle     eng_;
    std::vector<std::vector<uint8_t>>& romBuffers_;
};

class HWPluginTarget : public Target {
public:
    HWPluginTarget(const HWPluginApi& api, const json& openParams)
        : api_(api), openParams_(openParams) {}

    ~HWPluginTarget() override {
        for (auto& d : devices_) api_.Close(d.handle);
    }

    bool addChip(const std::string& chipName, uint32_t clock,
                 const json& chipDef, uint32_t& outId) override {
        if (!openParams_.is_object() || !openParams_.contains(chipName)) {
            printf("  [SKIP] %s : the test suite entry has no \"open\" parameters for it\n",
                   chipName.c_str());
            return false;
        }
        HWHandle h = nullptr;
        const std::string params = openParams_[chipName].dump();
        const HWResult res = api_.Open(params.c_str(), &h);
        if (res != HW_OK || !h) {
            printf("  [SKIP] %s : HWPlugin_Open failed (code=%d) params=%s\n",
                   chipName.c_str(), (int)res, params.c_str());
            return false;
        }
        // クロックはプラグインのプロファイルが決め、パッチの値は届かない。
        // 違うクロックで鳴らしたものは、エンジンの経路の結果と比べられない
        const int pluginClock = api_.GetClock(h);
        if (pluginClock < 0 || (uint32_t)pluginClock != clock) {
            printf("  [SKIP] %s : clock differs (plugin %d Hz, patch %u Hz)\n",
                   chipName.c_str(), pluginClock, clock);
            api_.Close(h);
            return false;
        }
        if (chipDef.contains("gain") || chipDef.contains("gain_l") || chipDef.contains("gain_r"))
            printf("    [GAIN] %s: gain is not applied through a plugin\n", chipName.c_str());

        outId = (uint32_t)devices_.size();
        devices_.push_back({ h, chipName });
        return true;
    }

    std::string chipLabel(uint32_t id) const override {
        return devices_[id].chipName;
    }

    void write(uint32_t id, uint8_t reg, uint8_t val, uint32_t port) override {
        if (port > 0xFF) {
            printf("    [WARN] %s: port %u does not fit in the plugin address, write skipped\n",
                   devices_[id].chipName.c_str(), port);
            return;
        }
        api_.Write(devices_[id].handle, (uint16_t)(port << 8 | reg), val);
    }

    void render(float* left, float* right, uint32_t frames) override {
        interleaved_.resize((size_t)frames * 2);
        api_.Render(interleaved_.data(), frames);
        for (uint32_t i = 0; i < frames; ++i) {
            left[i]  = interleaved_[i * 2];
            right[i] = interleaved_[i * 2 + 1];
        }
    }

private:
    struct Device { HWHandle handle; std::string chipName; };
    const HWPluginApi& api_;
    const json&        openParams_;
    std::vector<Device> devices_;
    std::vector<float>  interleaved_;
};

// =========================================================
//  ファイルコンテキスト
// =========================================================
struct FileContext {
    json     root;
    std::string path;
    bool     valid = false;
    struct Slot { uint32_t id = 0; bool valid = false; };
    std::vector<Slot> slots;
};

static void applyRegs(Target& target, uint32_t chip_id, const json& regs,
                      uint32_t default_port = 0) {
    for (const auto& r : regs) {
        const uint32_t port = r.value("port", default_port);
        target.write(chip_id,
                     (uint8_t)parseVal(r["reg"].get<std::string>()),
                     (uint8_t)parseVal(r["val"].get<std::string>()),
                     port);
    }
}

static void addChipsFromFile(Target& target, FileContext& ctx) {
    if (!ctx.valid) return;
    if (!ctx.root.contains("chips") || !ctx.root["chips"].is_object()) return;

    const auto& chips = ctx.root["chips"];
    ctx.slots.reserve(chips.size());

    for (auto it = chips.begin(); it != chips.end(); ++it) {
        const std::string chipName = it.key();
        const auto& chipDef = it.value();

        uint32_t clock = 0;
        if (chipDef.contains("clock") && chipDef["clock"].is_number_unsigned()
            && chipDef["clock"].get<uint64_t>() <= UINT32_MAX)
            clock = chipDef["clock"].get<uint32_t>();
        if (clock == 0) {
            printf("  [SKIP] %s : \"clock\" must be a positive integer (Hz)\n", chipName.c_str());
            ctx.slots.push_back({0, false});
            continue;
        }

        uint32_t chip_id = 0;
        const bool ok = target.addChip(chipName, clock, chipDef, chip_id);
        ctx.slots.push_back({chip_id, ok});
    }
}

// パッチを先頭から鳴らす。音の長さは wait に任せる。リアルタイム再生では眠り、
// オフライン描画ではその長さだけ描画する
static void playPatches(Target& target, const std::vector<FileContext>& ctxs,
                        const std::function<void(uint32_t ms)>& wait) {
    for (const auto& ctx : ctxs) {
        if (!ctx.valid || !ctx.root.contains("chips") || !ctx.root["chips"].is_object())
            continue;

        const uint32_t global_note = ctx.root.contains("global")
            ? ctx.root["global"].value("note_ms", 800u) : 800u;
        const uint32_t global_rest = ctx.root.contains("global")
            ? ctx.root["global"].value("rest_ms", 200u) : 200u;

        const auto& chips = ctx.root["chips"];
        uint32_t slotIdx = 0;
        for (auto it = chips.begin(); it != chips.end(); ++it, ++slotIdx) {
            if (slotIdx >= ctx.slots.size() || !ctx.slots[slotIdx].valid) continue;
            const uint32_t chip_id = ctx.slots[slotIdx].id;
            const auto& chipDef = it.value();

            if (chipDef.contains("init"))
                applyRegs(target, chip_id, chipDef["init"]);

            printf("[%s] chip_id=%u\n", target.chipLabel(chip_id).c_str(), chip_id);

            if (!chipDef.contains("channels")) continue;

            for (const auto& chDef : chipDef["channels"]) {
                const uint32_t chPort  = chDef.value("port", 0u);
                const uint32_t note_ms = chDef.value("note_ms", global_note);
                const uint32_t rest_ms = chDef.value("rest_ms", global_rest);

                printf("  CH%u", chDef.value("ch", 0u));
                if (chDef.contains("_comment"))
                    printf(" %s", chDef["_comment"].get<std::string>().c_str());
                printf("\n");
                fflush(stdout);

                if (chDef.contains("init"))
                    applyRegs(target, chip_id, chDef["init"], chPort);
                if (chDef.contains("key_on"))
                    applyRegs(target, chip_id, chDef["key_on"], chPort);

                wait(note_ms);

                if (chDef.contains("key_off"))
                    applyRegs(target, chip_id, chDef["key_off"], chPort);

                wait(rest_ms);
            }
        }
        printf("\n");
    }
}

// =========================================================
//  テストスイート
// =========================================================

// 1エントリ分のパラメータ (未指定は空文字/0 = CLIデフォルトを使う)
struct SuiteEntry {
    std::string              engine;       // "" → CLI -e / デフォルト DLL
    std::string              plugin;       // "" → FmEngineApi のエンジンで鳴らす
    std::string              profile;      // "" → プラグインの既定の探索
    json                     open = json::object();  // チップ名 → HWPlugin_Open の引数
    uint32_t                 sampleRate;   // 0  → CLI -r / 48000
    std::string              device;       // "" → CLI -d / デフォルトデバイス
    std::vector<std::string> patches;      // パッチファイルパスリスト
    std::string              outputWav;    // "" → リアルタイム再生のみ / 指定→ WAV 出力
};

static bool isTestSuiteJson(const json& root) {
    return root.is_object() && root.contains("test_suite");
}

static std::vector<SuiteEntry> parseTestSuite(
    const json& root,
    const char* cliEngine,
    uint32_t    cliRate,
    const char* cliDevice)
{
    std::vector<SuiteEntry> entries;
    const auto& suite = root["test_suite"];
    if (!suite.is_array()) {
        fprintf(stderr, "test_suite must be a JSON array\n");
        return entries;
    }
    for (const auto& item : suite) {
        if (!item.is_object()) continue;
        SuiteEntry e;

        if (item.contains("plugin") && item["plugin"].is_string())
            e.plugin = item["plugin"].get<std::string>();
        if (!e.plugin.empty() && item.contains("engine")) {
            fprintf(stderr, "  [WARN] test_suite entry has both \"engine\" and \"plugin\", skipping\n");
            continue;
        }
        if (e.plugin.empty() && (item.contains("profile") || item.contains("open"))) {
            fprintf(stderr, "  [WARN] test_suite entry has \"profile\" or \"open\" "
                            "without \"plugin\", skipping\n");
            continue;
        }
        if (item.contains("profile") && item["profile"].is_string())
            e.profile = item["profile"].get<std::string>();
        if (item.contains("open")) {
            if (!item["open"].is_object()) {
                fprintf(stderr, "  [WARN] \"open\" must be an object keyed by chip name, skipping\n");
                continue;
            }
            e.open = item["open"];
        }

        // engine: JSON優先、なければCLI、なければ空(呼び出し側でデフォルトDLL適用)
        if (e.plugin.empty()) {
            if (item.contains("engine") && item["engine"].is_string())
                e.engine = item["engine"].get<std::string>();
            else if (cliEngine)
                e.engine = cliEngine;
        }

        if (item.contains("sample_rate") && item["sample_rate"].is_number_unsigned())
            e.sampleRate = item["sample_rate"].get<uint32_t>();
        else
            e.sampleRate = cliRate;  // cliRate は呼び出し元でデフォルト48000済み

        if (item.contains("device") && item["device"].is_string())
            e.device = item["device"].get<std::string>();
        else if (cliDevice)
            e.device = cliDevice;

        if (item.contains("output_wav") && item["output_wav"].is_string())
            e.outputWav = item["output_wav"].get<std::string>();

        if (item.contains("patches") && item["patches"].is_array()) {
            for (const auto& p : item["patches"]) {
                if (p.is_string())
                    e.patches.push_back(p.get<std::string>());
            }
        }
        if (e.patches.empty()) {
            fprintf(stderr, "  [WARN] test_suite entry has no patches, skipping\n");
            continue;
        }
        entries.push_back(std::move(e));
    }
    return entries;
}

// =========================================================
//  WAV ライター (16-bit PCM, ステレオ)
// =========================================================

static bool mkdirs(const std::string& path) {
    if (path.empty()) return true;
#ifdef _WIN32
    std::string p = path;
    for (char& c : p) if (c == '/') c = '\\';
    if (CreateDirectoryA(p.c_str(), nullptr) || GetLastError() == ERROR_ALREADY_EXISTS)
        return true;
    const auto pos = p.find_last_of("\\/");
    if (pos == std::string::npos || pos == 0) return false;
    if (!mkdirs(p.substr(0, pos))) return false;
    return CreateDirectoryA(p.c_str(), nullptr) || GetLastError() == ERROR_ALREADY_EXISTS;
#else
    std::string tmp = path;
    for (size_t i = 1; i < tmp.size(); ++i) {
        if (tmp[i] == '/' || tmp[i] == '\\') {
            tmp[i] = '\0';
            ::mkdir(tmp.c_str(), 0755);
            tmp[i] = '/';
        }
    }
    return ::mkdir(tmp.c_str(), 0755) == 0 || errno == EEXIST;
#endif
}

static void writeU16LE(std::ofstream& f, uint16_t v) {
    uint8_t buf[2] = { (uint8_t)(v & 0xFF), (uint8_t)(v >> 8) };
    f.write(reinterpret_cast<char*>(buf), 2);
}
static void writeU32LE(std::ofstream& f, uint32_t v) {
    uint8_t buf[4] = {
        (uint8_t)(v & 0xFF), (uint8_t)((v >> 8) & 0xFF),
        (uint8_t)((v >> 16) & 0xFF), (uint8_t)((v >> 24) & 0xFF)
    };
    f.write(reinterpret_cast<char*>(buf), 4);
}

static void writeWavHeader(std::ofstream& f, uint32_t sampleRate,
                            uint16_t channels, uint32_t dataSize) {
    const uint16_t bitsPerSample = 16;
    const uint32_t byteRate      = sampleRate * channels * (bitsPerSample / 8);
    const uint16_t blockAlign    = channels * (bitsPerSample / 8);

    f.write("RIFF", 4);
    writeU32LE(f, 36 + dataSize);
    f.write("WAVE", 4);
    f.write("fmt ", 4);
    writeU32LE(f, 16);
    writeU16LE(f, 1);               // PCM
    writeU16LE(f, channels);
    writeU32LE(f, sampleRate);
    writeU32LE(f, byteRate);
    writeU16LE(f, blockAlign);
    writeU16LE(f, bitsPerSample);
    f.write("data", 4);
    writeU32LE(f, dataSize);
}

static int16_t floatToS16(float v) {
    const int32_t s = static_cast<int32_t>(v * 32767.0f);
    if (s >  32767) return  32767;
    if (s < -32768) return -32768;
    return static_cast<int16_t>(s);
}

// =========================================================
//  オフラインレンダリング → WAV 出力
// =========================================================
static bool renderToWav(Target& target, const std::vector<FileContext>& ctxs,
                        uint32_t sampleRate, const std::string& outPath) {
    const auto dirPos = outPath.find_last_of("/\\");
    if (dirPos != std::string::npos && dirPos > 0) {
        mkdirs(outPath.substr(0, dirPos));
    }

    std::ofstream f(outPath, std::ios::binary | std::ios::trunc);
    if (!f.is_open()) {
        fprintf(stderr, "Cannot open WAV output: %s\n", outPath.c_str());
        return false;
    }

    // dataSize は描画し終えるまで分からないので、最後にヘッダーを書き直す
    writeWavHeader(f, sampleRate, 2, 0);

    const uint32_t BLOCK = 512;
    std::vector<float> bufL(BLOCK), bufR(BLOCK);
    uint32_t totalSamples = 0;

    playPatches(target, ctxs, [&](uint32_t ms) {
        uint32_t remain = (uint32_t)((uint64_t)ms * sampleRate / 1000);
        while (remain > 0) {
            const uint32_t n = (remain < BLOCK) ? remain : BLOCK;
            target.render(bufL.data(), bufR.data(), n);
            for (uint32_t s = 0; s < n; ++s) {
                const int16_t l = floatToS16(bufL[s]);
                const int16_t r = floatToS16(bufR[s]);
                f.write(reinterpret_cast<const char*>(&l), 2);
                f.write(reinterpret_cast<const char*>(&r), 2);
            }
            totalSamples += n;
            remain -= n;
        }
    });

    const uint32_t dataSize = totalSamples * 2 * 2; // stereo * 2bytes/sample
    f.seekp(0);
    writeWavHeader(f, sampleRate, 2, dataSize);
    f.close();

    printf("WAV exported: %s (%u samples, %.2f sec)\n",
           outPath.c_str(), totalSamples,
           (double)totalSamples / sampleRate);
    return true;
}

// =========================================================
//  RtAudio
// =========================================================
struct AudioState {
    FmEngineHandle  eng = nullptr;
    const FmEngineApi* api = nullptr;
    std::vector<float> workL;
    std::vector<float> workR;
};

static int rtAudioCallback(void* outBuf, void* /*inBuf*/,
                            unsigned int nFrames,
                            double /*streamTime*/,
                            RtAudioStreamStatus /*status*/,
                            void* userData) {
    auto* st = static_cast<AudioState*>(userData);
    if (!st->eng || !st->api) return 0;
    if (st->workL.size() < nFrames) st->workL.resize(nFrames, 0.0f);
    if (st->workR.size() < nFrames) st->workR.resize(nFrames, 0.0f);
    st->api->Generate(st->eng, st->workL.data(), st->workR.data(), nFrames);
    auto* dst = static_cast<float*>(outBuf);
    for (unsigned int i = 0; i < nFrames; ++i) {
        dst[i * 2    ] = st->workL[i];
        dst[i * 2 + 1] = st->workR[i];
    }
    return 0;
}

// エンジンの音を RtAudio のストリームに流しながらパッチを鳴らす
static bool playThroughRtAudio(const FmEngineApi& api, FmEngineHandle eng,
                               FmEngineTarget& target, const std::vector<FileContext>& ctxs,
                               uint32_t sampleRate, const char* deviceName) {
    RtAudio audio;
    if (audio.getDeviceCount() == 0) {
        fputs("RtAudio: no audio devices found\n", stderr);
        return false;
    }
    printf("Audio devices:\n");
    unsigned int selectedId = audio.getDefaultOutputDevice();
    {
        const unsigned int defaultId = audio.getDefaultOutputDevice();
        for (unsigned int id : audio.getDeviceIds()) {
            RtAudio::DeviceInfo info = audio.getDeviceInfo(id);
            if (info.outputChannels < 2) continue;
            const bool isDef = (id == defaultId);
            printf("  [%u] %s%s\n", id, info.name.c_str(), isDef ? " (default)" : "");
            if (deviceName && info.name.find(deviceName) != std::string::npos)
                selectedId = id;
        }
    }
    if (selectedId == 0) {
        for (unsigned int id : audio.getDeviceIds()) {
            if (audio.getDeviceInfo(id).outputChannels >= 2) { selectedId = id; break; }
        }
    }
    printf("\nUsing device id=%u\n\n", selectedId);

    AudioState audioState;
    audioState.eng = eng;
    audioState.api = &api;

    RtAudio::StreamParameters outParams;
    outParams.deviceId     = selectedId;
    outParams.nChannels    = 2;
    outParams.firstChannel = 0;

    unsigned int bufferFrames = 512;
    printf("Opening stream (device=%u, rate=%u, frames=%u)...\n",
           selectedId, sampleRate, bufferFrames);
    fflush(stdout);

    RtAudioErrorType err = audio.openStream(
        &outParams, nullptr,
        RTAUDIO_FLOAT32, sampleRate,
        &bufferFrames,
        rtAudioCallback, &audioState);
    if (err != RTAUDIO_NO_ERROR) {
        fprintf(stderr, "RtAudio::openStream failed: %s\n", audio.getErrorText().c_str());
        return false;
    }

    err = audio.startStream();
    if (err != RTAUDIO_NO_ERROR) {
        fprintf(stderr, "RtAudio::startStream failed: %s\n", audio.getErrorText().c_str());
        audio.closeStream();
        return false;
    }
    printf("Stream started (bufferFrames=%u)\n\n", bufferFrames);
    fflush(stdout);

    playPatches(target, ctxs, sleepMs);

    if (audio.isStreamRunning()) audio.stopStream();
    if (audio.isStreamOpen())    audio.closeStream();
    return true;
}

// =========================================================
//  テストスイートの1エントリを実行する
// =========================================================
enum class EntryResult { Ok, Failed, Skipped };

static std::vector<FileContext> loadPatches(const SuiteEntry& entry, Target& target) {
    std::vector<FileContext> ctxs(entry.patches.size());
    for (size_t i = 0; i < entry.patches.size(); ++i) {
        ctxs[i].path  = entry.patches[i];
        ctxs[i].valid = loadJson(entry.patches[i].c_str(), ctxs[i].root);
        if (ctxs[i].valid && ctxs[i].root.contains("chips") &&
            ctxs[i].root["chips"].is_object()) {
            std::vector<std::string> visited{ ctxs[i].path };
            resolveChipRefs(ctxs[i].root["chips"], ctxs[i].path, visited);
        }
        addChipsFromFile(target, ctxs[i]);
    }
    return ctxs;
}

static EntryResult runEngineEntry(const SuiteEntry& entry, const char* enginePath) {
    const uint32_t sampleRate = entry.sampleRate;
    const char* deviceName = entry.device.empty() ? nullptr : entry.device.c_str();

    FmEngineApi api;
    DllHandle   dllHandle = nullptr;
    printf("Loading engine: %s\n", enginePath);
    if (!loadFmEngineApi(enginePath, api, dllHandle)) return EntryResult::Failed;
    printf("Engine loaded.\n");
    if (!api.GetMemoryCount)
        printf("  FmEngine_GetMemoryCount is not exported: ROM files will not be loaded.\n");
    printf("\n");

    FmEngineHandle eng = api.Create(sampleRate);
    if (!eng) {
        fputs("FmEngine_Create failed\n", stderr);
        dllClose(dllHandle);
        return EntryResult::Failed;
    }
    printf("Sample rate: %u Hz\n\n", sampleRate);

    {
        const uint32_t n = api.Inquiry(eng);
        printf("Supported chips (%u):", n);
        for (uint32_t i = 0; i < n; ++i)
            printf(" %s", api.GetSupportedChip(eng, i));
        printf("\n\n");
    }

    // SetMemory に渡した ROM は、エンジンを破棄するまで生かしておく
    std::vector<std::vector<uint8_t>> romBuffers;
    bool ok;
    {
        FmEngineTarget target(api, eng, romBuffers);
        const auto ctxs = loadPatches(entry, target);
        if (!entry.outputWav.empty()) {
            printf("Rendering offline...\n");
            fflush(stdout);
            ok = renderToWav(target, ctxs, sampleRate, entry.outputWav);
        } else {
            ok = playThroughRtAudio(api, eng, target, ctxs, sampleRate, deviceName);
        }
    }
    api.Destroy(eng);
    dllClose(dllHandle);
    return ok ? EntryResult::Ok : EntryResult::Failed;
}

// 実チップのプラグインは書き込みを貯めてから送るので、最後の書き込みが届く前に
// HWPlugin_Close すると取りこぼすことがある
static const uint32_t kPluginDrainMs = 100;

static EntryResult runPluginEntry(const SuiteEntry& entry) {
    const bool offline = !entry.outputWav.empty();
    const char* profile = entry.profile.empty() ? nullptr : entry.profile.c_str();

    HWPluginApi api;
    DllHandle   dllHandle = nullptr;
    printf("Loading plugin: %s\n", entry.plugin.c_str());
    if (!loadHWPluginApi(entry.plugin.c_str(), api, dllHandle)) return EntryResult::Failed;
    printf("Plugin loaded: %s\n\n", api.GetName());

    if (offline && !api.InitOffline) {
        printf("[SKIP] output_wav needs HWPlugin_InitOffline, which this plugin does not export\n");
        dllClose(dllHandle);
        return EntryResult::Skipped;
    }

    const HWResult ir = offline ? api.InitOffline(profile, entry.sampleRate)
                                : api.Init(profile);
    if (ir != HW_OK) {
        fprintf(stderr, "%s failed (code=%d)\n",
                offline ? "HWPlugin_InitOffline" : "HWPlugin_Init", (int)ir);
        dllClose(dllHandle);
        return EntryResult::Failed;
    }
    if (offline)
        printf("Sample rate: %u Hz\n\n", entry.sampleRate);

    bool ok = true;
    {
        HWPluginTarget target(api, entry.open);
        const auto ctxs = loadPatches(entry, target);
        if (offline) {
            printf("Rendering offline...\n");
            fflush(stdout);
            ok = renderToWav(target, ctxs, entry.sampleRate, entry.outputWav);
        } else {
            // 音はプラグインが自分で出す。このツールは音声デバイスを開かない
            playPatches(target, ctxs, sleepMs);
            sleepMs(kPluginDrainMs);
        }
    }
    if (api.Shutdown) api.Shutdown();
    dllClose(dllHandle);
    return ok ? EntryResult::Ok : EntryResult::Failed;
}

static EntryResult runSuiteEntry(const SuiteEntry& entry, const char* defaultDll) {
    const bool usePlugin = !entry.plugin.empty();
    const char* enginePath = entry.engine.empty() ? defaultDll : entry.engine.c_str();

    printf("----------------------------------------\n");
    if (usePlugin) {
        printf("Plugin      : %s\n", entry.plugin.c_str());
        printf("Profile     : %s\n",
               entry.profile.empty() ? "(searched by the plugin)" : entry.profile.c_str());
    } else {
        printf("Engine      : %s\n", enginePath);
    }
    if (!usePlugin || !entry.outputWav.empty())
        printf("Sample rate : %u Hz\n", entry.sampleRate);
    if (!usePlugin)
        printf("Device      : %s\n", entry.device.empty() ? "(default)" : entry.device.c_str());
    if (!entry.outputWav.empty())
        printf("Output WAV  : %s\n", entry.outputWav.c_str());
    printf("Patches     :\n");
    for (const auto& p : entry.patches)
        printf("  %s\n", p.c_str());
    printf("----------------------------------------\n");
    fflush(stdout);

    return usePlugin ? runPluginEntry(entry) : runEngineEntry(entry, enginePath);
}

// =========================================================
//  main
// =========================================================
int main(int argc, char* argv[]) {
    std::vector<const char*> jsonFiles;
    uint32_t    sampleRate = 48000;
    const char* deviceName = nullptr;
    const char* enginePath = nullptr;

    for (int i = 1; i < argc; ++i) {
        if      (strcmp(argv[i], "-r") == 0 && i+1 < argc) sampleRate = (uint32_t)atoi(argv[++i]);
        else if (strcmp(argv[i], "-d") == 0 && i+1 < argc) deviceName = argv[++i];
        else if (strcmp(argv[i], "-e") == 0 && i+1 < argc) enginePath = argv[++i];
        else if (argv[i][0] != '-')                        jsonFiles.push_back(argv[i]);
    }
#ifdef _WIN32
    const char* defaultDll = "FmEngineApi.dll";
#elif defined(__APPLE__)
    const char* defaultDll = "libFmEngineApi.dylib";
#else
    const char* defaultDll = "libFmEngineApi.so";
#endif

    printf("FMEngineTest\n\n");

    if (jsonFiles.empty())
        jsonFiles.push_back("patches/all.json");

    // テストスイートのファイルはそのエントリを並べ、パッチのファイルは
    // まとめて先頭の 1 エントリにする
    std::vector<SuiteEntry> suiteEntries;
    std::vector<const char*> normalPatches;

    bool hasSuite = false;
    for (const char* f : jsonFiles) {
        json root;
        if (!loadJson(f, root)) continue;
        if (isTestSuiteJson(root)) {
            hasSuite = true;
            auto entries = parseTestSuite(root, enginePath, sampleRate, deviceName);
            suiteEntries.insert(suiteEntries.end(), entries.begin(), entries.end());
        } else {
            normalPatches.push_back(f);
        }
    }

    if (!normalPatches.empty()) {
        SuiteEntry e;
        e.engine     = enginePath ? enginePath : "";
        e.sampleRate = sampleRate;
        e.device     = deviceName ? deviceName : "";
        for (const char* p : normalPatches)
            e.patches.push_back(p);
        suiteEntries.insert(suiteEntries.begin(), std::move(e));
    }

    if (suiteEntries.empty()) {
        fputs("No valid test entries found.\n", stderr);
        return 1;
    }

    if (hasSuite) {
        printf("Test suite mode: %zu entries\n\n",  suiteEntries.size());
    }

    int failed = 0;
    int skipped = 0;
    for (size_t i = 0; i < suiteEntries.size(); ++i) {
        if (hasSuite)
            printf("\n=== Entry [%zu/%zu] ===\n", i + 1, suiteEntries.size());
        switch (runSuiteEntry(suiteEntries[i], defaultDll)) {
        case EntryResult::Ok:      break;
        case EntryResult::Failed:  ++failed;  break;
        case EntryResult::Skipped: ++skipped; break;
        }
    }

    printf("\nDone. (%zu entries, %d failed, %d skipped)\n",
           suiteEntries.size(), failed, skipped);
    return failed ? 1 : 0;
}
