// Engine-program draws: the engine's own shaders (translated to HLSL), vertex attribute formats, shader constants,
// immediate mode (push SET_BEGIN_END / INLINE_ARRAY), indexed and UP draws, and texture stages.
#include "d3d.h"
#include "container.h"
#include "d3d_prof.h"
#include <intrin.h>
#include "shader_translate.h"
#include <d3dcompiler.h>
#include <d3d11_1.h>
#include <array>
#include <algorithm>
#include <map>
#include <set>
#include <string>
#include <math.h>
#include <unordered_map>
#include <vector>

extern DWORD g_cur_vs, g_cur_ps;                       // d3d_shader.cpp
extern const BYTE *g_cur_vaf;
void d3d_expand_primitive(DWORD type, UINT count, std::vector<UINT> &idx, D3D11_PRIMITIVE_TOPOLOGY *topo);

// ------------------------------------------------------------------------------------------------ state
static float g_vsc[192][4];                            // vertex shader constants (hardware slots 0..191)
static float g_attr_const[16][4];                      // constant value of attributes that are not streamed
static DWORD g_vsc_gen = 1;                             // bumped on every g_vsc / g_attr_const write (draw_program)
static float g_psc[8][4];                              // pixel shader constants
static DWORD g_const_load;                             // SET_TRANSFORM_CONSTANT_LOAD pointer
struct Stage {
    DWORD data, format, size;
};
static Stage g_stage[4];
struct Stream {
    XResource *vb;
    UINT stride;
};
static Stream g_streams[16];
static struct ProgramStateBlocks {                      // savestates keep the device state (d3d_render.cpp)
    ProgramStateBlocks()
    {
        port_state_block(g_vsc, sizeof g_vsc);
        port_state_block(g_attr_const, sizeof g_attr_const);
        port_state_block(g_psc, sizeof g_psc);
        port_state_block(&g_const_load, sizeof g_const_load);
        port_state_block(g_stage, sizeof g_stage);
        port_state_block(g_streams, sizeof g_streams);
    }
} g_program_state_blocks;
static bool g_in_begin;
static DWORD g_begin_prim;
static std::vector<DWORD> g_inline;

void d3d_stage_set(int stage, DWORD data, DWORD format, DWORD size)
{
    g_stage[stage] = {data, format, size};
}

static void attr_defaults()
{
    static bool done;
    if (done)
        return;
    done = true;
    for (int i = 0; i < 16; i++)
        g_attr_const[i][0] = g_attr_const[i][1] = g_attr_const[i][2] = 0, g_attr_const[i][3] = 1;
    g_attr_const[3][0] = g_attr_const[3][1] = g_attr_const[3][2] = 1;   // diffuse: white
    g_vsc_gen++;
}

// ------------------------------------------------------------------------------------------------ VAF helpers
struct VafSlot {
    DWORD stream, offset, format, tess;
};
static const VafSlot *vaf_slots(const BYTE *vaf) { return (const VafSlot *)vaf; }

static UINT attr_bytes(DWORD fmt)
{
    int type = fmt & 15, size = (fmt >> 4) & 15;
    if (fmt == 0x02 || !size) return 0;
    switch (type) {
    case 2: return 4 * size;
    case 0: case 4: case 6: return 4;
    case 1: case 5: return (2 * size + 3) & ~3u;
    }
    return 4 * size;
}

static UINT fetch_bytes(DWORD fmt)                     // bytes the input layout reads (attr_dxgi's format)
{
    int type = fmt & 15, size = (fmt >> 4) & 15;
    switch (type) {
    case 2: return 4 * size;
    case 0: case 4: case 6: return 4;
    case 1: return size == 1 ? 2 : size == 2 ? 4 : 8;
    case 5: return size <= 2 ? 4 : 8;
    }
    return 16;
}

static DXGI_FORMAT attr_dxgi(DWORD fmt)
{
    int type = fmt & 15, size = (fmt >> 4) & 15;
    switch (type) {
    case 2: return size == 1 ? DXGI_FORMAT_R32_FLOAT : size == 2 ? DXGI_FORMAT_R32G32_FLOAT
                 : size == 3 ? DXGI_FORMAT_R32G32B32_FLOAT : DXGI_FORMAT_R32G32B32A32_FLOAT;
    case 0: return DXGI_FORMAT_B8G8R8A8_UNORM;         // D3DCOLOR
    case 4: return DXGI_FORMAT_R8G8B8A8_UNORM;
    case 6: return DXGI_FORMAT_R32_UINT;               // packed normal, decoded in the shader
    case 1: return size == 1 ? DXGI_FORMAT_R16_SNORM : size == 2 ? DXGI_FORMAT_R16G16_SNORM : DXGI_FORMAT_R16G16B16A16_SNORM;
    case 5: return size <= 2 ? DXGI_FORMAT_R16G16_SINT : DXGI_FORMAT_R16G16B16A16_SINT;
    }
    return DXGI_FORMAT_R32G32B32A32_FLOAT;
}

// ------------------------------------------------------------------------------------------------ pipeline cache
struct VsKey {
    DWORD id, formats[16];
    bool operator<(const VsKey &o) const { return memcmp(this, &o, sizeof *this) < 0; }
};
struct VsEntry {
    ID3D11VertexShader *vs;
    ID3DBlob *code;
};
struct LayoutKey {
    VsKey vs;
    DWORD stream[16], offset[16];
    bool operator<(const LayoutKey &o) const { return memcmp(this, &o, sizeof *this) < 0; }
};
static std::map<VsKey, VsEntry> g_vs_cache;
static std::map<LayoutKey, ID3D11InputLayout *> g_layout_cache;
static std::map<DWORD, ID3D11PixelShader *> g_ps_cache;
static std::map<unsigned long long, ID3D11PixelShader *> g_ps_lit_cache;   // (ps id << 32 | vs id): per-pixel lighting
static std::map<DWORD, VsLighting> g_vs_lighting;     // vs id -> its recognised lighting (ok = false: none)
bool g_light_log;                                       // dev: log lit draws' material + lights (d3d_core.cpp capture)
bool g_tint_test = true;                                // dev: [debug] TintTest applied (key 2 toggles, d3d_core.cpp)
bool g_fog_test_off;                                    // dev: key 1 turns the game's fog off (d3d_core.cpp)
static ID3D11Buffer *g_cb_vs, *g_cb_ps;

static const VsLighting &vs_lighting(DWORD id)
{
    auto it = g_vs_lighting.find(id);
    if (it != g_vs_lighting.end())
        return it->second;
    VsLighting &l = g_vs_lighting[id];
    const XgShader *sh = xg_shader(id);
    if (sh && analyze_lighting(sh->source, &l)) {
        if (l.ok)
            port_log("shader: vs #%u lighting recognised: %d lights%s%s\n", id, l.nlights,
                     l.color0 ? ", x colour" : "", l.env ? ", sphere map" : "");
        else
            port_log("shader: vs #%u baked lighting recognised (sun relight with a normal stream)\n", id);
    }
    return l;
}
static ID3D11SamplerState *g_samplers[4];

// Sampler per stage from the deferred texture states the engine writes directly (D3D_g_DeferredTextureState 0x2C51D0
// [stage][32]: 0-2 ADDRESSU/V/W, 3 MAG, 4 MIN, 5 MIPFILTER, 8 MAXANISOTROPY).
static std::map<unsigned long long, ID3D11SamplerState *> g_sampler_cache;

static D3D11_TEXTURE_ADDRESS_MODE xb_address(DWORD a)
{
    switch (a) {
    case 2: return D3D11_TEXTURE_ADDRESS_MIRROR;
    case 3: case 5: return D3D11_TEXTURE_ADDRESS_CLAMP;      // CLAMP / CLAMPTOEDGE
    case 4: return D3D11_TEXTURE_ADDRESS_BORDER;
    }
    return D3D11_TEXTURE_ADDRESS_WRAP;
}

static ID3D11SamplerState *stage_sampler(int stage)
{
    const DWORD *ts = (const DWORD *)0x2C51D0 + stage * 32;
    DWORD au = ts[0] & 7, av = ts[1] & 7, aw = ts[2] & 7, mag = ts[3] & 7, mn = ts[4] & 7, mip = ts[5] & 3;
    unsigned long long key = au | av << 3 | aw << 6 | mag << 9 | mn << 12 | mip << 15;
    static unsigned long long last_key[4] = {~0ull, ~0ull, ~0ull, ~0ull};
    static ID3D11SamplerState *last[4];
    if (key == last_key[stage] && last[stage])
        return last[stage];
    ID3D11SamplerState *&ss = g_sampler_cache[key];
    last_key[stage] = key;
    if (ss)
        return last[stage] = ss;
    last[stage] = nullptr;                              // created below; looked up again next time
    if (ss)
        return ss;
    D3D11_SAMPLER_DESC sd = {};
    bool lmag = mag >= 2, lmin = mn >= 2, lmip = mip >= 2;
    if (mag == 3 || mn == 3) {
        sd.Filter = D3D11_FILTER_ANISOTROPIC;
        sd.MaxAnisotropy = 8;
    } else {
        sd.Filter = (D3D11_FILTER)((lmin ? 0x10 : 0) | (lmag ? 0x4 : 0) | (lmip ? 0x1 : 0));
    }
    sd.AddressU = xb_address(au);
    sd.AddressV = xb_address(av);
    sd.AddressW = xb_address(aw);
    sd.MaxLOD = mip ? D3D11_FLOAT32_MAX : 0;                // MIPFILTER NONE: base level only
    sd.ComparisonFunc = D3D11_COMPARISON_NEVER;
    g_d3d.dev->CreateSamplerState(&sd, &ss);
    return ss;
}

static void dump_failed(const char *what, DWORD id, const std::string &hlsl, ID3DBlob *err)
{
    port_log("%s #%u translation failed to compile: %s\n", what, id, err ? (const char *)err->GetBufferPointer() : "?");
}

// Compiled shaders persist in build\shadercache (one .cso per HLSL text + profile), so first-use compiles don't stutter
// mid-frame. Every compile is logged with its timings and whether the cache had it.
static bool compile_cached(const std::string &hlsl, const char *target, ID3DBlob **code, ID3DBlob **err, bool *hit)
{
    unsigned long long h = 0xCBF29CE484222325ull;
    for (unsigned char c : hlsl) h = (h ^ c) * 0x100000001B3ull;
    for (const char *t = target; *t; t++) h = (h ^ (unsigned char)*t) * 0x100000001B3ull;
    char path[MAX_PATH];
    GetModuleFileNameA(nullptr, path, MAX_PATH);
    char *slash = strrchr(path, 0x5C);
    strcpy(slash + 1, "shadercache");
    CreateDirectoryA(path, nullptr);
    _snprintf(slash + 1, 64, "shadercache\\%s_%016llx.cso", target, h);
    *hit = false;
    if (FILE *f = fopen(path, "rb")) {
        fseek(f, 0, SEEK_END);
        long n = ftell(f);
        fseek(f, 0, SEEK_SET);
        if (n > 0 && SUCCEEDED(D3DCreateBlob((SIZE_T)n, code)) && fread((*code)->GetBufferPointer(), 1, n, f) == (size_t)n) {
            fclose(f);
            *hit = true;
            return true;
        }
        fclose(f);
        if (*code) (*code)->Release(), *code = nullptr;
    }
    if (FAILED(D3DCompile(hlsl.data(), hlsl.size(), target, nullptr, nullptr, "main", target, 0, 0, code, err)))
        return false;
    char tmp[MAX_PATH];                                 // write + rename: a second instance never reads half a file
    _snprintf(tmp, MAX_PATH, "%s.%u.tmp", path, GetCurrentProcessId());
    if (FILE *f = fopen(tmp, "wb")) {
        fwrite((*code)->GetBufferPointer(), 1, (*code)->GetBufferSize(), f);
        fclose(f);
        if (!MoveFileExA(tmp, path, MOVEFILE_REPLACE_EXISTING))
            DeleteFileA(tmp);
    }
    return true;
}

// [debug] DumpShaders=1: build\shaders\<vs|ps>_<source hash>.txt = engine source + our HLSL, written on first use
static void dump_shader(const char *kind, DWORD id, const std::string &src, const std::string &hlsl)
{
    static int on = -1;
    if (on < 0) {
        char ini[MAX_PATH];
        GetModuleFileNameA(nullptr, ini, MAX_PATH);
        strcpy(strrchr(ini, 0x5C) + 1, port_ini_name());
        on = GetPrivateProfileIntA("debug", "DumpShaders", 0, ini);
    }
    if (!on)
        return;
    DWORD h = 0x811C9DC5;
    for (unsigned char ch : src) h = (h ^ ch) * 0x01000193;
    char path[MAX_PATH];
    GetModuleFileNameA(nullptr, path, MAX_PATH);
    char *slash = strrchr(path, 0x5C);
    strcpy(slash + 1, "shaders");
    CreateDirectoryA(path, nullptr);
    _snprintf(slash + 1, 64, "shaders\\%s_%08x.txt", kind, h);
    if (FILE *f = fopen(path, "wb")) {
        fprintf(f, "// %s #%u first used frame %u\n// ---- engine source\n%s\n// ---- HLSL\n%s", kind, id, g_d3d.frame,
                src.c_str(), hlsl.c_str());
        fclose(f);
    }
}

static double ms_since(LARGE_INTEGER t0)
{
    LARGE_INTEGER t1, f;
    QueryPerformanceCounter(&t1);
    QueryPerformanceFrequency(&f);
    return (t1.QuadPart - t0.QuadPart) * 1000.0 / f.QuadPart;
}

static VsEntry *get_vs(const VsKey &k)
{
    auto it = g_vs_cache.find(k);
    if (it != g_vs_cache.end())
        return it->second.vs ? &it->second : nullptr;
    VsEntry &e = g_vs_cache[k];
    ProfScope pz(PZ_COMPILE);
    prof_count(PC_COMPILES);
    const XgShader *sh = xg_shader(k.id);
    if (!sh)
        return nullptr;
    LARGE_INTEGER t0;
    QueryPerformanceCounter(&t0);
    std::vector<std::string> warn;
    std::string hlsl = translate_vs(sh->source, k.formats, &warn, &vs_lighting(k.id));
    double tr = ms_since(t0);
    dump_shader("vs", k.id, sh->source, hlsl);
    ID3DBlob *err = nullptr;
    bool hit;
    if (!compile_cached(hlsl, "vs_4_0", &e.code, &err, &hit)) {
        dump_failed("vertex shader", k.id, hlsl, err);
        return nullptr;
    }
    g_d3d.dev->CreateVertexShader(e.code->GetBufferPointer(), e.code->GetBufferSize(), nullptr, &e.vs);
    port_log("shader: vs #%u frame %u translate %.1f ms, %s %.1f ms (%u bytes HLSL)\n", k.id, g_d3d.frame, tr,
             hit ? "cache hit" : "COMPILE", ms_since(t0) - tr, (UINT)hlsl.size());
    return &e;
}

static ID3D11PixelShader *get_ps(DWORD id)
{
    auto it = g_ps_cache.find(id);
    if (it != g_ps_cache.end())
        return it->second;
    ID3D11PixelShader *&ps = g_ps_cache[id];
    ProfScope pz(PZ_COMPILE);
    prof_count(PC_COMPILES);
    const XgShader *sh = xg_shader(id);
    if (!sh)
        return nullptr;
    LARGE_INTEGER t0;
    QueryPerformanceCounter(&t0);
    std::vector<std::string> warn;
    std::string hlsl = translate_ps(sh->source, &warn);
    double tr = ms_since(t0);
    dump_shader("ps", id, sh->source, hlsl);
    ID3DBlob *code = nullptr, *err = nullptr;
    bool hit;
    if (!compile_cached(hlsl, "ps_4_0", &code, &err, &hit)) {
        dump_failed("pixel shader", id, hlsl, err);
        return nullptr;
    }
    g_d3d.dev->CreatePixelShader(code->GetBufferPointer(), code->GetBufferSize(), nullptr, &ps);
    code->Release();
    port_log("shader: ps #%u frame %u translate %.1f ms, %s %.1f ms (%u bytes HLSL)\n", id, g_d3d.frame, tr,
             hit ? "cache hit" : "COMPILE", ms_since(t0) - tr, (UINT)hlsl.size());
    return ps;
}

// Pixel shader evaluating vertex shader vs_id's lighting per pixel.
static ID3D11PixelShader *get_ps_lit(DWORD id, DWORD vs_id)
{
    unsigned long long key = (unsigned long long)id << 32 | vs_id;
    auto it = g_ps_lit_cache.find(key);
    if (it != g_ps_lit_cache.end())
        return it->second;
    ID3D11PixelShader *&ps = g_ps_lit_cache[key];
    ProfScope pz(PZ_COMPILE);
    const XgShader *sh = xg_shader(id);
    if (!sh)
        return nullptr;
    std::vector<std::string> warn;
    std::string hlsl = translate_ps(sh->source, &warn, &vs_lighting(vs_id));
    dump_shader("psl", id, sh->source, hlsl);
    ID3DBlob *code = nullptr, *err = nullptr;
    bool hit;
    if (!compile_cached(hlsl, "ps_4_0", &code, &err, &hit)) {
        dump_failed("per-pixel lighting pixel shader", id, hlsl, err);
        return nullptr;
    }
    g_d3d.dev->CreatePixelShader(code->GetBufferPointer(), code->GetBufferSize(), nullptr, &ps);
    code->Release();
    port_log("shader: ps #%u lit for vs #%u (%s)\n", id, vs_id, hit ? "cache hit" : "COMPILE");
    return ps;
}

static ID3D11InputLayout *get_layout(const LayoutKey &k, VsEntry *vs)
{
    auto it = g_layout_cache.find(k);
    if (it != g_layout_cache.end())
        return it->second;
    ProfScope pz(PZ_COMPILE);
    D3D11_INPUT_ELEMENT_DESC el[16];
    UINT n = 0;
    for (int s = 0; s < 16; s++) {
        DWORD f = k.vs.formats[s];
        if ((f & 0xFF) == 0x02 || !f)
            continue;
        el[n++] = {"V", (UINT)s, attr_dxgi(f), k.stream[s], k.offset[s], D3D11_INPUT_PER_VERTEX_DATA, 0};
    }
    ID3D11InputLayout *&l = g_layout_cache[k];
    HRESULT hr = g_d3d.dev->CreateInputLayout(el, n, vs->code->GetBufferPointer(), vs->code->GetBufferSize(), &l);
    if (FAILED(hr))
        port_log("input layout for shader #%u failed %08X\n", k.vs.id, hr);
    return l;
}

// Constant buffer upload, only when the contents differ from what the buffer holds.
static void cb_put(ID3D11Buffer *b, float *shadow, bool *valid, const float *data, UINT bytes)
{
    if (*valid && !memcmp(shadow, data, bytes))
        return;
    D3D11_MAPPED_SUBRESOURCE m;
    prof_count(PC_CB_UPLOADS);
    if (SUCCEEDED(g_d3d.ctx->Map(b, 0, D3D11_MAP_WRITE_DISCARD, 0, &m))) {
        memcpy(m.pData, data, bytes);
        g_d3d.ctx->Unmap(b, 0);
        memcpy(shadow, data, bytes);
        *valid = true;
    }
}

// Transient data (UP / inline vertices, expanded indices) goes into a NO_OVERWRITE ring buffer; only a wrap discards.
// One Map per draw writes all its pieces, so a wrap never discards a piece of the same draw.
struct Ring {
    ID3D11Buffer *buf;
    UINT cap, pos, bind;
};
static Ring g_vring = {nullptr, 0, 0, D3D11_BIND_VERTEX_BUFFER}, g_iring = {nullptr, 0, 0, D3D11_BIND_INDEX_BUFFER};

static BYTE *ring_map(Ring &r, UINT bytes, UINT *offset)
{
    if (!r.buf || bytes > r.cap) {
        if (r.buf)
            r.buf->Release();
        r.buf = nullptr;
        r.cap = bytes < (4u << 20) ? 4u << 20 : bytes * 2;
        r.pos = r.cap;                                  // first Map discards
        D3D11_BUFFER_DESC bd = {};
        bd.ByteWidth = r.cap;
        bd.Usage = D3D11_USAGE_DYNAMIC;
        bd.BindFlags = r.bind;
        bd.CPUAccessFlags = D3D11_CPU_ACCESS_WRITE;
        if (FAILED(g_d3d.dev->CreateBuffer(&bd, nullptr, &r.buf)))
            return nullptr;
    }
    D3D11_MAP mode = D3D11_MAP_WRITE_NO_OVERWRITE;
    if (r.pos + bytes > r.cap)
        r.pos = 0, mode = D3D11_MAP_WRITE_DISCARD;
    D3D11_MAPPED_SUBRESOURCE m;
    if (FAILED(g_d3d.ctx->Map(r.buf, 0, mode, 0, &m)))
        return nullptr;
    *offset = r.pos;
    r.pos += (bytes + 15) & ~15u;
    return (BYTE *)m.pData + *offset;
}

// Vertex stream cache: each source address keeps a GPU copy in 64 KB chunks, hashed at most once per frame and
// re-uploaded only when the bytes changed. Chunks are verified over the buffer's full known extent; a Lock only drops
// the "verified this frame" mark.
static const UINT VB_CHUNK = 64 * 1024;
struct VbChunk {
    DWORD frame, len, hash_a, hash_b;
};
struct VbEntry {
    ID3D11Buffer *buf;
    UINT cap, extent;                                   // GPU buffer size; largest range any draw has used
    std::vector<VbChunk> chunks;
    UINT version;                                       // bumped whenever bytes were (re)uploaded (scene_bounds)
};
static std::unordered_map<DWORD, VbEntry> g_vb_cache;

// Repacked (padded-stride) copies of vertex streams, by source address (draw_program). A copy is rebuilt only when its
// source bytes changed - hashed at most once per frame, like the chunks above; the same Lock / state-load marks drop it.
// (Rebuilding it on every draw made shadows' widened culling cost ~8 ms of CPU a frame.)
struct Padded {
    std::vector<BYTE> v;                                // the copy: grows only (its address is the GPU cache key)
    UINT stride, need, count;                           // source stride, padded stride, vertices it holds
    DWORD frame, ha, hb;                                // frame verified (0xFFFFFFFF: re-check), source hash
};
static std::unordered_map<DWORD, Padded> g_padded;

void d3d_vb_invalidate_all()
{
    D3DLock lock;
    for (auto &kv : g_vb_cache)                         // game memory replaced: re-verify (and re-upload) all
        for (VbChunk &k : kv.second.chunks)
            k.frame = 0xFFFFFFFF, k.len = 0;
    for (auto &kv : g_padded)
        kv.second.frame = 0xFFFFFFFF, kv.second.count = 0;
}

// Netplay state sync rewrote these [lo, hi) ranges (sorted, disjoint): their chunks are re-verified on next use
// (hashed, uploaded only if the bytes changed) - no blanket re-upload of every stream.
void d3d_vb_invalidate_ranges(const std::vector<std::pair<DWORD, DWORD>> &r)
{
    if (r.empty())
        return;
    D3DLock lock;
    for (auto &kv : g_padded)                           // re-hashed on next use (rebuilt only if the bytes changed)
        kv.second.frame = 0xFFFFFFFF;
    for (auto &kv : g_vb_cache) {
        DWORD base = kv.first;
        for (size_t c = 0; c < kv.second.chunks.size(); c++) {
            DWORD lo = base + (DWORD)c * VB_CHUNK, hi = lo + VB_CHUNK;
            auto it = std::upper_bound(r.begin(), r.end(), std::make_pair(hi, (DWORD)0));
            if (it != r.begin() && (--it)->second > lo)
                kv.second.chunks[c].frame = 0xFFFFFFFF;
        }
    }
}

// The game locked a vertex buffer for writing: drop its chunks' verified state.
void d3d_vb_invalidate(DWORD data)
{
    auto it = g_vb_cache.find(data);
    if (it != g_vb_cache.end())                         // re-hash before the next use; upload only if bytes changed
        for (VbChunk &k : it->second.chunks)
            k.frame = 0xFFFFFFFF;
    auto pd = g_padded.find(data);
    if (pd != g_padded.end())
        pd->second.frame = 0xFFFFFFFF;
}

static void chunk_hash(const BYTE *p, UINT len, DWORD *ha, DWORD *hb)
{
    DWORD a = 0x811C9DC5 ^ len, b = 0x9747B28C;
    const DWORD *d = (const DWORD *)p;
    UINT n = len / 8;
    for (UINT i = 0; i < n; i++) {
        a = (a ^ d[i * 2]) * 0x9E3779B1;
        b = (b ^ d[i * 2 + 1]) * 0x85EBCA77;
    }
    for (UINT i = n * 8; i < len; i++)
        a = (a ^ p[i]) * 0x01000193;
    *ha = a;
    *hb = b;
}

static ID3D11Buffer *cached_stream(const BYTE *src, UINT bytes)
{
    VbEntry &e = g_vb_cache[(DWORD)src];
    if (!e.buf || e.cap < bytes) {                      // (re)create: everything must be uploaded again
        if (e.buf)
            e.buf->Release();
        e.cap = bytes < 4096 ? 4096 : (bytes + bytes / 2 + 4095) & ~4095u;
        D3D11_BUFFER_DESC bd = {};
        bd.ByteWidth = e.cap;
        bd.Usage = D3D11_USAGE_DEFAULT;
        bd.BindFlags = D3D11_BIND_VERTEX_BUFFER;
        e.buf = nullptr;
        g_d3d.dev->CreateBuffer(&bd, nullptr, &e.buf);
        e.chunks.assign((e.cap + VB_CHUNK - 1) / VB_CHUNK, VbChunk{0xFFFFFFFF, 0, 0, 0});
        e.version++;
    }
    if (!e.buf)
        return nullptr;
    if (bytes > e.extent)
        e.extent = bytes;
    for (UINT c = 0, off = 0; off < bytes; c++, off += VB_CHUNK) {
        UINT len = e.extent - off < VB_CHUNK ? e.extent - off : VB_CHUNK;   // the chunk as far as the buffer is known
        VbChunk &k = e.chunks[c];
        if (k.frame == g_d3d.frame && k.len == len)
            continue;                                   // verified this frame
        DWORD ha, hb;
        {
            ProfScope pz(PZ_VBHASH);
            prof_count(PC_VB_HASHED, len);
            chunk_hash(src + off, len, &ha, &hb);
        }
        if (k.len != len || k.hash_a != ha || k.hash_b != hb) {
            ProfScope pz(PZ_VBUPLOAD);
            prof_count(PC_VB_UPLOADED, len);
            if (k.len && k.len != len)
                prof_count(PC_VB_LEN_UPLOADS);
            D3D11_BOX box = {off, 0, 0, off + len, 1, 1};
            g_d3d.ctx->UpdateSubresource(e.buf, 0, &box, src + off, 0, 0);
            k.len = len, k.hash_a = ha, k.hash_b = hb;
            e.version++;
        }
        k.frame = g_d3d.frame;
    }
    return e.buf;
}

// Shadows widen the engine's culling (d3d_shadow.cpp cull_planes) so scenery just off-screen casts into view; those
// extra draws (2.5x the scene's) only belong in the shadow map - drawn in the scene pass too they cost the GPU more than
// the shadows themselves. A static mesh's bounds (its indexed float positions, computed once its vertex buffer has
// stopped changing) are tested against the real view: wholly outside (WVP c80..83, 25% margin) -> no scene draw.
struct SceneBounds {
    float mn[3], mx[3];
    UINT version, stride, n, first, last;
    DWORD since;                                        // frame the vertex data was last seen changing
    bool ok;
};
static std::unordered_map<unsigned long long, SceneBounds> g_scene_bounds;
static UINT g_scene_skipped;                            // draws left out this frame (logged now and then)

enum { SB_OUT, SB_NOVB, SB_CHANGED, SB_WAIT, SB_BAD, SB_IN };   // outside_view results (SB_OUT: no scene draw)

static int outside_view(const float *vsc, const BYTE *pos, UINT stride, const std::vector<UINT> &idx,
                        ID3D11Buffer *ib, const BYTE *vb_key)
{
    auto vb = g_vb_cache.find((DWORD)vb_key);
    if (vb == g_vb_cache.end())
        return SB_NOVB;
    if (g_scene_bounds.size() > 200000)
        g_scene_bounds.clear();
    SceneBounds &b = g_scene_bounds[(unsigned long long)(DWORD)ib << 32 | (DWORD)pos];
    if (b.version != vb->second.version || b.stride != stride || b.n != idx.size() || b.first != idx.front() ||
        b.last != idx.back()) {                         // new, or its vertices changed: wait until they hold still
        b.version = vb->second.version, b.stride = stride, b.n = (UINT)idx.size();
        b.first = idx.front(), b.last = idx.back(), b.since = g_d3d.frame, b.ok = false;
        return SB_CHANGED;
    }
    if (!b.ok) {
        if (b.since == g_d3d.frame)
            return SB_WAIT;
        for (int k = 0; k < 3; k++)
            b.mn[k] = 1e30f, b.mx[k] = -1e30f;
        for (UINT i : idx) {
            const float *p = (const float *)(pos + (size_t)stride * i);
            for (int k = 0; k < 3; k++)
                b.mn[k] = p[k] < b.mn[k] ? p[k] : b.mn[k], b.mx[k] = p[k] > b.mx[k] ? p[k] : b.mx[k];
        }
        for (int k = 0; k < 3; k++)
            if (!(b.mn[k] <= b.mx[k]) || fabsf(b.mn[k]) > 1e7f || fabsf(b.mx[k]) > 1e7f)
                return SB_BAD;                          // NaN / garbage: always draw (b.ok stays false)
        b.ok = true;
    }
    const float *r0 = vsc + (80 + 96) * 4, *r1 = r0 + 4, *r2 = r0 + 8, *r3 = r0 + 12;   // clip = x r0 + y r1 + z r2 + r3
    const float m = 1.25f;
    int out = 0x1F;                                     // bit per plane: every corner outside it so far
    for (int c = 0; c < 8 && out; c++) {
        float x = c & 1 ? b.mx[0] : b.mn[0], y = c & 2 ? b.mx[1] : b.mn[1], z = c & 4 ? b.mx[2] : b.mn[2];
        float cx = x * r0[0] + y * r1[0] + z * r2[0] + r3[0];
        float cy = x * r0[1] + y * r1[1] + z * r2[1] + r3[1];
        float cw = x * r0[3] + y * r1[3] + z * r2[3] + r3[3];
        int o = (cx > m * cw ? 1 : 0) | (cx < -m * cw ? 2 : 0) | (cy > m * cw ? 4 : 0) | (cy < -m * cw ? 8 : 0) |
                (cw <= 0 ? 16 : 0);
        out &= o;
    }
    return out ? SB_OUT : SB_IN;
}

static void init_program_objects()
{
    if (g_cb_vs)
        return;
    attr_defaults();
    D3D11_BUFFER_DESC bd = {};
    bd.Usage = D3D11_USAGE_DYNAMIC;                       // written with Map(DISCARD) by cb_put, when changed
    bd.CPUAccessFlags = D3D11_CPU_ACCESS_WRITE;
    bd.BindFlags = D3D11_BIND_CONSTANT_BUFFER;
    bd.ByteWidth = (192 + 16 + 3) * 16;                   // c[192], attr_const[16], rt_size, material, motion
    g_d3d.dev->CreateBuffer(&bd, nullptr, &g_cb_vs);
    bd.ByteWidth = (8 + 1 + 1 + 4 + 1 + 1 + 1 + 5 + 1 + 3 + 1 + 8 + 1) * 16;  // ... fx params, fx lights, material
    g_d3d.dev->CreateBuffer(&bd, nullptr, &g_cb_ps);
    D3D11_SAMPLER_DESC sd = {};
    sd.Filter = D3D11_FILTER_MIN_MAG_MIP_LINEAR;
    sd.AddressU = sd.AddressV = sd.AddressW = D3D11_TEXTURE_ADDRESS_WRAP;
    sd.MaxLOD = D3D11_FLOAT32_MAX;
    for (int i = 0; i < 4; i++)
        g_d3d.dev->CreateSamplerState(&sd, &g_samplers[i]);
}

// ------------------------------------------------------------------------------------------------ materials
// Surface effects by texture asset name ([video] Materials = strength, 0 = off): 1 water, 2 lava (glows above white),
// 3 glowing props (flicker), 4 foliage cards (sway), 5 cloth (wider sway). Glowing ones skip the sun shadow.
static int material_of_key(const std::string &k)
{
    if (k.empty())
        return 0;
    auto has = [&](const char *s) { return k.find(s) != std::string::npos; };
    auto starts = [&](const char *s) { return k.compare(0, strlen(s), s) == 0; };
    int m = 0;
    bool gear = has("affinity") || has("titan") || has("beast") || has("armor") || has("skin") || has("helm") ||
                has("crown") || has("shield") || has("staff");
    bool ui = starts("hud") || starts("icon") || starts("ui_") || starts("a_") || starts("sky") || starts("font");
    bool cc = k.size() > 3 && !k.compare(k.size() - 3, 3, ".cc");
    if (ui || gear)
        m = 0;
    else if (has("water") || has("river") || has("ocean"))
        m = 1;
    else if (has("lava") || has("magma"))
        m = 2;
    else if (has("brazier") || has("lantern") || has("torch") || has("candle") || has("nugget_glow"))
        m = 3;
    else if (has("banner") || has("flag"))
        m = 5;
    else if (cc && (has("leaf") || has("leaves") || has("bush") || has("palm") || has("fern") || has("plant") ||
                    has("flower") || has("ivy") || has("vine") || has("tree") || has("grass") || has("reed")))
        m = 4;
    static const char *names[] = {"", "water", "lava", "glow", "foliage", "cloth"};
    if (m)
        port_log("material: '%s' -> %s\n", k.c_str(), names[m]);
    return m;
}

// Per-draw texture facts by (Data, Format): asset name, material, shadow role. Cached because tex_key() locks the HD
// loader; re-derived when the name registry changes (g_tex_names_gen).
extern volatile LONG g_tex_names_gen;                   // tex_replace.cpp
struct TexInfo {
    LONG gen;
    int material;
    bool blob_shadow;                                   // the engine's blob shadow ("shadow"): not drawn with real shadows
    bool no_cast;                                       // sky / sun: never casts
    bool water_sheet;                                   // water or a shore fade (shore5: blue fading out over the sand)
    bool logged;                                        // [diagnostic] "shadow caster" line written
    const char *name;                                   // interned ("" = unknown)
};
static const TexInfo &tex_info(DWORD data, DWORD format)
{
    static std::unordered_map<unsigned long long, TexInfo> cache;
    static std::set<std::string> names;                 // interned names (node addresses stay valid)
    TexInfo &t = cache[(unsigned long long)data << 32 | format];
    LONG gen = g_tex_names_gen;
    if (t.gen != gen) {
        std::string k = tex_key(data, format);
        bool logged = t.name && k == t.name && t.logged;
        t.gen = gen;
        t.name = names.insert(k).first->c_str();
        t.material = material_of_key(k);
        t.blob_shadow = k == "shadow";
        t.no_cast = !k.compare(0, 3, "sky") || !k.compare(0, 4, "sun_");
        {
            std::string l = k;
            for (char &ch : l)
                ch = (char)tolower((unsigned char)ch);
            t.water_sheet = l.find("water") != std::string::npos || l.find("ocean") != std::string::npos ||
                            l.find("river") != std::string::npos || l.find("shore") != std::string::npos;
        }
        t.logged = logged;
    }
    return t;
}

// ------------------------------------------------------------------------------------------------ effect lights
// Effect lights: additive particle draws (fire, sparks, glows) become light sources at their centroid, coloured by
// vertex and texture colour, weighted by brightness x size. The four strongest of a frame light the next frame's lit
// characters and relit surfaces ([video] FxLights = intensity, 0 = off).
struct FxLight {
    float pos[3], col[3], w;
};
static std::vector<FxLight> g_fx_frame;
static FxLight g_fx_active[4];
static int g_fx_count;
static DWORD g_fx_frame_no = 0xFFFFFFFF;
static std::map<DWORD, std::array<float, 3>> g_tex_avg;

void port_screenshot(const char *path);   // d3d_core.cpp

static void fx_roll()
{
    if (g_fx_frame_no == g_d3d.frame)
        return;
    g_fx_frame_no = g_d3d.frame;
    std::sort(g_fx_frame.begin(), g_fx_frame.end(), [](const FxLight &a, const FxLight &b) { return a.w > b.w; });
    g_fx_count = (int)(g_fx_frame.size() < 4 ? g_fx_frame.size() : 4);
    for (int k = 0; k < g_fx_count; k++)
        g_fx_active[k] = g_fx_frame[k];
    static DWORD logged;
    static int shots = -1;                              // [debug] FxLightShots=N: screenshot strong effect lights
    if (shots < 0)
    {
        char ini[MAX_PATH];
        GetModuleFileNameA(nullptr, ini, MAX_PATH);
        strcpy(strrchr(ini, 0x5C) + 1, port_ini_name());
        shots = GetPrivateProfileIntA("debug", "FxLightShots", 0, ini);
    }
    static DWORD shot_at;
    if (shots > 0 && g_fx_count && g_fx_active[0].w > 6 && g_d3d.frame - shot_at > 90) {
        char path[MAX_PATH];
        GetModuleFileNameA(nullptr, path, MAX_PATH);
        _snprintf(strrchr(path, 0x5C) + 1, 64, "shot_fx_%u.bmp", g_d3d.frame);
        port_screenshot(path);
        shot_at = g_d3d.frame, shots--;
    }
    if (g_fx_count && g_d3d.frame - logged >= 1800 && (logged = g_d3d.frame, true))
        port_log("fxlights: %d of %u, top (%.1f %.1f %.1f) col (%.2f %.2f %.2f) w %.2f\n", g_fx_count,
                 (unsigned)g_fx_frame.size(), g_fx_active[0].pos[0], g_fx_active[0].pos[1], g_fx_active[0].pos[2],
                 g_fx_active[0].col[0], g_fx_active[0].col[1], g_fx_active[0].col[2], g_fx_active[0].w);
    g_fx_frame.clear();
}

static std::array<float, 3> tex_average(DWORD data, DWORD format, DWORD size)
{
    if (!data || size)                                  // linear: skip (white)
        return {1, 1, 1};
    auto it = g_tex_avg.find(data ^ format);
    if (it != g_tex_avg.end())
        return it->second;
    UINT w = 1u << ((format >> 20) & 0xF), h = 1u << ((format >> 24) & 0xF);
    float s[3] = {}, n = 0;
    for (UINT y = 0; y < 4; y++)
        for (UINT x = 0; x < 4; x++) {
            DWORD c = d3d_texel(data, format, (x * 2 + 1) * w / 8, (y * 2 + 1) * h / 8);
            float a = (c >> 24) / 255.0f;
            s[0] += ((c >> 16) & 255) / 255.0f * a, s[1] += ((c >> 8) & 255) / 255.0f * a, s[2] += (c & 255) / 255.0f * a;
            n += 1;
        }
    std::array<float, 3> r = {s[0] / n, s[1] / n, s[2] / n};
    g_tex_avg[data ^ format] = r;
    return r;
}

static void fx_light_collect(const BYTE *const streams[16], const UINT strides[16], UINT vertex_count,
                             const VafSlot *slots, const LayoutKey &lk, const float *vsc)
{
    fx_roll();
    DWORD pf = lk.vs.formats[0];
    if ((pf & 15) != 2 || ((pf >> 4) & 15) < 3 || !streams[slots[0].stream] || !vertex_count)
        return;                                         // position: float3+ in v0
    int ci = (lk.vs.formats[3] & 0xFF) == 0x40 ? 3 : (lk.vs.formats[2] & 0xFF) == 0x40 ? 2 : -1;   // D3DCOLOR
    UINT n = vertex_count < 512 ? vertex_count : 512;
    float c[3] = {}, col[3] = {};
    for (UINT v = 0; v < n; v++) {
        const float *p = (const float *)(streams[slots[0].stream] + strides[slots[0].stream] * v + slots[0].offset);
        c[0] += p[0], c[1] += p[1], c[2] += p[2];
        if (ci >= 0) {
            DWORD d = *(const DWORD *)(streams[slots[ci].stream] + strides[slots[ci].stream] * v + slots[ci].offset);
            float a = (d >> 24) / 255.0f;
            col[0] += ((d >> 16) & 255) / 255.0f * a, col[1] += ((d >> 8) & 255) / 255.0f * a, col[2] += (d & 255) / 255.0f * a;
        }
    }
    for (int k = 0; k < 3; k++)
        c[k] /= n, col[k] = ci >= 0 ? col[k] / n : 1;
    auto t = tex_average(g_stage[0].data, g_stage[0].format, g_stage[0].size);
    for (int k = 0; k < 3; k++)
        col[k] *= t[k];
    float lum = col[0] * 0.3f + col[1] * 0.59f + col[2] * 0.11f;
    if (lum < 0.005f)
        return;
    float mx = col[0] > col[1] ? col[0] : col[1];       // hue only (brightness goes into the weight)
    mx = mx > col[2] ? mx : col[2];
    for (int k = 0; k < 3; k++)
        col[k] /= mx;
    float A[16], M[16];
    for (int i = 0; i < 4; i++)
        for (int j = 0; j < 4; j++)
            A[j * 4 + i] = vsc[(80 + 96 + i) * 4 + j];
    if (!d3d_object_to_view(A, M))
        return;
    float vp[4];                                        // homogeneous: screen-space draws feed clip coordinates
    for (int r = 0; r < 4; r++)
        vp[r] = M[r * 4] * c[0] + M[r * 4 + 1] * c[1] + M[r * 4 + 2] * c[2] + M[r * 4 + 3];
    if (fabsf(vp[3]) < 1e-6f)
        return;
    for (int r = 0; r < 3; r++)
        vp[r] /= vp[3];
    if (vp[2] > -0.5f)                                  // behind / at the camera (engine view: -z forward)
        return;
    float w = lum * sqrtf((float)n / 4);
    for (FxLight &l : g_fx_frame) {                     // merge with a light close by
        float dx = l.pos[0] - vp[0], dy = l.pos[1] - vp[1], dz = l.pos[2] - vp[2];
        if (dx * dx + dy * dy + dz * dz < 2.25f) {
            float tw = l.w + w;
            for (int k = 0; k < 3; k++)
                l.pos[k] = (l.pos[k] * l.w + vp[k] * w) / tw, l.col[k] = (l.col[k] * l.w + col[k] * w) / tw;
            l.w = tw;
            return;
        }
    }
    if (g_fx_frame.size() < 64)
        g_fx_frame.push_back({{vp[0], vp[1], vp[2]}, {col[0], col[1], col[2]}, w});
}

// fx params slot (x = bump height): y = light count, z = intensity, then the lights
static void fx_lights_put(float *p)
{
    fx_roll();
    p[1] = (float)g_fx_count;
    p[2] = g_d3d.fx_lights;
    for (int k = 0; k < g_fx_count; k++) {
        const FxLight &l = g_fx_active[k];
        float s = l.w > 4 ? 1.0f : 0.4f + l.w * 0.15f;   // brighter / bigger effects reach further
        p[4 + k * 8 + 0] = l.pos[0], p[4 + k * 8 + 1] = l.pos[1], p[4 + k * 8 + 2] = l.pos[2];
        p[4 + k * 8 + 3] = 1.5f + 1.5f * s;              // radius (game units; a gladiator is about 2)
        p[4 + k * 8 + 4] = l.col[0] * s, p[4 + k * 8 + 5] = l.col[1] * s, p[4 + k * 8 + 6] = l.col[2] * s;
    }
}

// ------------------------------------------------------------------------------------------------ motion vectors
// TAA motion vectors: each program draw's vertex shader also runs its position on the same draw's constants of last
// frame (b2), and the pixel shader writes the difference (render target 3). A draw is matched to last frame's by its
// identity (program, vertex streams, index list) and its order among identical draws (two units of one class share
// a model). Every distinct constant block of a frame goes into one buffer, uploaded once at the next frame's first
// draw; a matched draw binds its old block there by offset (D3D11.1). Unmatched draws: TAA uses the camera instead.
static ID3D11DeviceContext1 *g_ctx1;
static int g_mv_offsets = -1;                           // constant buffer offsets supported (-1 = not checked)
static std::vector<float> g_mv_blocks;                  // this frame's distinct blocks, 192 float4 each
static std::unordered_map<unsigned long long, UINT> g_mv_cur, g_mv_prev;   // draw identity -> block
static std::unordered_map<unsigned long long, UINT> g_mv_seen;             // draws of an identity so far this frame
static ID3D11Buffer *g_mv_buf;                          // last frame's blocks
static UINT g_mv_buf_blocks;
static DWORD g_mv_frame = 0xFFFFFFFF, g_mv_gen;
static UINT g_mv_last = 0xFFFFFFFF;                     // block of the current constants (0xFFFFFFFF = none yet)
enum { MV_BLOCK = 192 };                                // float4s per block (a multiple of 16: offset binding)

static bool mv_supported()
{
    if (g_mv_offsets < 0) {
        D3D11_FEATURE_DATA_D3D11_OPTIONS o = {};
        g_mv_offsets = SUCCEEDED(g_d3d.dev->CheckFeatureSupport(D3D11_FEATURE_D3D11_OPTIONS, &o, sizeof o)) &&
                       o.ConstantBufferOffsetting &&
                       SUCCEEDED(g_d3d.ctx->QueryInterface(__uuidof(ID3D11DeviceContext1), (void **)&g_ctx1));
        port_log("taa: motion vectors %s\n", g_mv_offsets ? "on" : "off (no constant buffer offsets)");
    }
    return g_mv_offsets > 0;
}

// first draw of a frame: last frame's blocks to the GPU, its identities become the ones to match
static void mv_new_frame()
{
    g_mv_frame = g_d3d.frame;
    g_mv_prev.swap(g_mv_cur);
    g_mv_cur.clear();
    g_mv_seen.clear();
    g_mv_last = 0xFFFFFFFF;
    UINT n = (UINT)(g_mv_blocks.size() / (MV_BLOCK * 4));
    if (n) {
        if (!g_mv_buf || g_mv_buf_blocks < n) {
            if (g_mv_buf)
                g_mv_buf->Release();
            g_mv_buf = nullptr;
            g_mv_buf_blocks = n + n / 2 + 64;
            D3D11_BUFFER_DESC bd = {};
            bd.ByteWidth = g_mv_buf_blocks * MV_BLOCK * 16;
            bd.Usage = D3D11_USAGE_DYNAMIC;
            bd.BindFlags = D3D11_BIND_CONSTANT_BUFFER;
            bd.CPUAccessFlags = D3D11_CPU_ACCESS_WRITE;
            if (FAILED(g_d3d.dev->CreateBuffer(&bd, nullptr, &g_mv_buf)))
                g_mv_buf = nullptr, g_mv_buf_blocks = 0;
        }
        D3D11_MAPPED_SUBRESOURCE m;
        if (g_mv_buf && SUCCEEDED(g_d3d.ctx->Map(g_mv_buf, 0, D3D11_MAP_WRITE_DISCARD, 0, &m))) {
            memcpy(m.pData, g_mv_blocks.data(), g_mv_blocks.size() * 4);
            g_d3d.ctx->Unmap(g_mv_buf, 0);
        } else {
            g_mv_prev.clear();
        }
    } else {
        g_mv_prev.clear();
    }
    g_mv_blocks.clear();
}

// This draw's last-frame constants: the offset of its block in g_mv_buf (float4s), or -1 when unknown.
static long long mv_match(const BYTE *const streams[16], const UINT strides[16], UINT vertex_count,
                          const std::vector<UINT> &indices, ID3D11Buffer *static_ib, const float *vsc)
{
    if (g_vsc_gen != g_mv_gen || g_mv_last == 0xFFFFFFFF) {     // new constants: a new block
        g_mv_gen = g_vsc_gen;
        g_mv_last = (UINT)(g_mv_blocks.size() / (MV_BLOCK * 4));
        g_mv_blocks.insert(g_mv_blocks.end(), vsc, vsc + MV_BLOCK * 4);
    }
    unsigned long long h = 0xCBF29CE484222325ULL;
    auto mix = [&](unsigned long long v) { h = (h ^ v) * 0x100000001B3ULL; };
    mix(g_cur_vs);
    for (int s = 0; s < 16; s++)
        mix((unsigned long long)(uintptr_t)streams[s] ^ ((unsigned long long)strides[s] << 40));
    mix(vertex_count);
    mix(indices.size());
    mix((uintptr_t)static_ib);
    mix(indices.front());
    mix(indices.back());
    h ^= (unsigned long long)g_mv_seen[h]++ * 0x9E3779B97F4A7C15ULL;   // order among identical draws
    g_mv_cur[h] = g_mv_last;
    auto it = g_mv_prev.find(h);
    return it == g_mv_prev.end() || !g_mv_buf ? -1 : (long long)it->second * MV_BLOCK;
}

// ------------------------------------------------------------------------------------------------ draw
// One program draw. streams: raw data pointers / strides; indices: element order (already primitive-expanded).
static void draw_program(const BYTE *const streams[16], const UINT strides[16], UINT vertex_count,
                         const std::vector<UINT> &indices, D3D11_PRIMITIVE_TOPOLOGY topo, bool cached = false,
                         ID3D11Buffer *static_ib = nullptr)
{
    if (!d3d_ready() || !g_cur_vaf || g_cur_vs == 0xFFFFFFFF || indices.empty())
        return;
    ProfScope pz_program(PZ_PROGRAM);
    init_program_objects();
    const VafSlot *slots = vaf_slots(g_cur_vaf);
    LayoutKey lk = {};
    lk.vs.id = g_cur_vs;
    for (int s = 0; s < 16; s++) {
        lk.vs.formats[s] = slots[s].format & 0xFF;
        if (!attr_bytes(lk.vs.formats[s]) || !streams[slots[s].stream])
            lk.vs.formats[s] = 0x02;                    // not streamed: constant attribute
        lk.stream[s] = slots[s].stream;
        lk.offset[s] = slots[s].offset;
    }
    VsEntry *vs;
    ID3D11PixelShader *ps;
    bool relight = false;
    ID3D11InputLayout *layout = nullptr;
    // same programs + layout as the previous draw (runs of scenery): reuse its lookups
    static LayoutKey last_lk;
    static DWORD last_ps = 0xFFFFFFFE;
    static float last_flags[2];
    static VsEntry *last_vs;
    static ID3D11PixelShader *last_psh;
    static ID3D11InputLayout *last_layout;
    static bool last_relight;
    float flags[2] = {(float)g_d3d.pixel_lighting, g_d3d.sun_relight};
    if (last_ps == g_cur_ps && !memcmp(flags, last_flags, sizeof flags) && !memcmp(&lk, &last_lk, sizeof lk)) {
        vs = last_vs, ps = last_psh, layout = last_layout, relight = last_relight;
    } else {
        ProfScope pz(PZ_LOOKUP);
        vs = get_vs(lk.vs);
        ps = g_cur_ps != 0xFFFFFFFF ? get_ps(g_cur_ps) : nullptr;
        const VsLighting &vl = vs_lighting(g_cur_vs);
        int vn = vl.relight ? atoi(vl.vnormal.c_str() + 1) : -1;
        relight = ps && g_d3d.pixel_lighting && g_d3d.sun_relight > 0 && vn >= 0 && vn < 16 &&
                  lk.vs.formats[vn] != 0x02;            // baked surface with a normal stream: sun term
        if (relight)
            if (ID3D11PixelShader *pl = get_ps_lit(g_cur_ps, g_cur_vs))
                ps = pl;
        if (ps && g_d3d.pixel_lighting && vl.ok)        // [video] Lighting=pixel (F8)
            if (ID3D11PixelShader *pl = get_ps_lit(g_cur_ps, g_cur_vs))
                ps = pl;
        if (vs && ps)
            layout = get_layout(lk, vs);
        last_lk = lk, last_ps = g_cur_ps, memcpy(last_flags, flags, sizeof flags);
        last_vs = vs, last_psh = ps, last_layout = layout, last_relight = relight;
    }
    if (!vs || !ps || !layout)
        return;
    ID3D11DeviceContext *ctx = g_d3d.ctx;

    // vertex streams
    ID3D11Buffer *bufs[16] = {};
    UINT strd[16] = {}, offs[16] = {};
    bool used[16] = {};                                 // streams other draws left bound may be stale/freed
    for (int a = 0; a < 16; a++)
        if (lk.vs.formats[a] != 0x02)
            used[slots[a].stream & 15] = true;
    // A stream whose stride isn't a multiple of 4, or whose last attribute's fetch reaches past it (the bone index
    // stream: 1-3 shorts, 2 / 6 bytes a vertex, fetched as R16G16 / R16G16B16A16) is repacked to a padded stride:
    // older AMD cards (Radeon HD 5000 / 6000) misread unaligned fetches - skinned characters came out as spikes.
    const BYTE *src[16];
    UINT sstride[16];
    for (int s = 0; s < 16; s++)
        src[s] = streams[s], sstride[s] = strides[s];
    for (int s = 0; s < 16; s++) {
        if (!used[s] || !streams[s] || !strides[s])
            continue;
        UINT need = strides[s];
        for (int a = 0; a < 16; a++)
            if (lk.vs.formats[a] != 0x02 && (slots[a].stream & 15) == (DWORD)s) {
                UINT end = slots[a].offset + fetch_bytes(lk.vs.formats[a]);
                need = end > need ? end : need;
            }
        need = (need + 3) & ~3u;
        static int repack = -1;                         // [debug] RepackStreams=0: off (A/B of the cost)
        if (repack < 0) {
            char ini[MAX_PATH];
            GetModuleFileNameA(nullptr, ini, MAX_PATH);
            strcpy(strrchr(ini, 0x5C) + 1, port_ini_name());
            repack = GetPrivateProfileIntA("debug", "RepackStreams", 1, ini);
            port_log("vertex streams: repacking %s (RepackStreams)\n", repack ? "on" : "OFF");
        }
        if (need == strides[s] || !repack)
            continue;
        static std::set<DWORD> logged;
        if (logged.insert(strides[s] << 16 | need).second)
            port_log("vertex stream: stride %u repacked to %u (aligned fetches)\n", strides[s], need);
        // one copy per source address, kept as the GPU cache key: it only grows, since cached_stream hashes up to the
        // largest size seen at an address; when it moves, its old address leaves the cache (a later copy could get it)
        Padded &pd = g_padded[(DWORD)streams[s]];
        std::vector<BYTE> &v = pd.v;
        bool same_shape = pd.stride == strides[s] && pd.need == need;
        // Vertex buffer memory: the copy covers the largest range any draw used (the parts of a character index
        // different ranges of one buffer), checked at most once a frame and rebuilt only when the source bytes
        // changed (cached_stream hashes sources the same way). UP data: copied for every draw.
        UINT cnt = cached && same_shape && pd.count > vertex_count ? pd.count : vertex_count;
        if (!(cached && same_shape && pd.frame == g_d3d.frame && pd.count >= vertex_count)) {
            DWORD ha = 0, hb = 0;
            if (cached) {
                ProfScope pz(PZ_VBHASH);
                chunk_hash(streams[s], strides[s] * cnt, &ha, &hb);
            }
            size_t n = (size_t)need * cnt;
            if (!(cached && same_shape && pd.count == cnt && pd.ha == ha && pd.hb == hb && v.size() >= n)) {
                if (v.size() < n) {
                    if (!v.empty()) {
                        auto it = g_vb_cache.find((DWORD)v.data());
                        if (it != g_vb_cache.end()) {
                            if (it->second.buf)
                                it->second.buf->Release();
                            g_vb_cache.erase(it);
                        }
                    }
                    std::vector<BYTE>(n + n / 2).swap(v);
                }
                memset(v.data(), 0, n);
                for (UINT i = 0; i < cnt; i++)
                    memcpy(&v[(size_t)i * need], streams[s] + (size_t)i * strides[s], strides[s]);
#if !PORT_RELEASE
                static DWORD rb_frame, rb_logged, rb_n, rb_bytes;   // [diagnostic] rebuilds per frame, every 10 s
                if (rb_frame != g_d3d.frame) {
                    if (g_d3d.frame - rb_logged >= 600 && rb_n) {
                        rb_logged = g_d3d.frame;
                        port_log("vertex streams: %u repacked copies rebuilt in frame %u (%u KB)\n", rb_n, rb_frame,
                                 rb_bytes >> 10);
                    }
                    rb_frame = g_d3d.frame, rb_n = rb_bytes = 0;
                }
                rb_n++, rb_bytes += (DWORD)n;
#endif
            }
            pd.stride = strides[s], pd.need = need, pd.ha = ha, pd.hb = hb;
            pd.count = cached ? cnt : 0;
            pd.frame = cached ? g_d3d.frame : 0xFFFFFFFF;
        }
        src[s] = v.data(), sstride[s] = need;
    }
    UINT transient = 0;                                 // transient (UP / inline) bytes, all in one ring Map
    for (int s = 0; s < 16; s++) {
        if (!used[s] || !src[s] || !sstride[s])
            continue;
        UINT bytes = sstride[s] * vertex_count;
        if (cached)                                     // vertex buffer memory: GPU copy cached by address
            bufs[s] = cached_stream(src[s], bytes);
        else
            transient += (bytes + 15) & ~15u;
        strd[s] = sstride[s];
    }
    ProfScope pz_trans(PZ_TRANSIENT);
    prof_count(PC_TRANSIENT, transient + (UINT)indices.size() * 4);
    if (transient) {
        UINT base;
        BYTE *dst = ring_map(g_vring, transient, &base);
        if (!dst)
            return;
        for (int s = 0, at = 0; s < 16; s++) {
            if (!used[s] || !src[s] || !sstride[s])
                continue;
            UINT bytes = sstride[s] * vertex_count;
            memcpy(dst + at, src[s], bytes);
            bufs[s] = g_vring.buf;
            offs[s] = base + at;
            at += (bytes + 15) & ~15u;
        }
        ctx->Unmap(g_vring.buf, 0);
    }
    UINT ioff = 0;
    if (!static_ib) {                                   // transient index list -> the ring
        BYTE *idst = ring_map(g_iring, (UINT)indices.size() * 4, &ioff);
        if (!idst)
            return;
        memcpy(idst, indices.data(), indices.size() * 4);
        ctx->Unmap(g_iring.buf, 0);
    }
    pz_trans.stop();
    ProfScope pz_const(PZ_CONST);

    // constants
    static float vsc[(192 + 16 + 3) * 4], vsc_bound[(192 + 16 + 3) * 4];
    static bool vsc_valid;
    static DWORD vsc_gen;
    // the constant block is copied only when the game wrote constants since the last draw; otherwise only the port's
    // own rows (c92 camera, 208 screen / jitter, 209 material) can differ
    bool vsc_fresh = vsc_gen != g_vsc_gen;
    if (vsc_fresh) {
        vsc_gen = g_vsc_gen;
        memcpy(vsc, g_vsc, sizeof g_vsc);
        memcpy(vsc + 192 * 4, g_attr_const, sizeof g_attr_const);
    } else {
        memcpy(&vsc[(92 + 96) * 4], g_vsc[92 + 96], 16);  // c92: a lit draw may have replaced it
    }
    // shader screen space: the Xbox space the engine's programs write positions in (back buffer x the game's supersample
    // factors), not the scene target
    vsc[208 * 4 + 0] = (float)(g_d3d.width * g_d3d.game_ss_x);
    vsc[208 * 4 + 1] = (float)(g_d3d.height * g_d3d.game_ss_y);
    d3d_taa_jitter(&vsc[208 * 4 + 2]);                  // TAA: this frame's sub-pixel offset (d3d_taa.cpp)
    TexInfo *ti = g_stage[0].data ? (TexInfo *)&tex_info(g_stage[0].data, g_stage[0].format) : nullptr;
    int mat = g_d3d.materials > 0 && ti ? ti->material : 0;
    DWORD pf0 = g_cur_vaf ? vaf_slots(g_cur_vaf)[0].format : 0;
#if !PORT_RELEASE
    // [diagnostic] equip burst sprites, every frame, no trace (no stall): extent in clip space, first colour, sprites
    if (g_d3d.in_fx && ti && (!strcmp(ti->name, "blob1") || !strcmp(ti->name, "a_forcpwr6") ||
                              !strcmp(ti->name, "a_blurredstar")) && (pf0 & 0xFF) == 0x32 && vertex_count) {
        static int logs;
        if (logs < 6000) {
            logs++;
            const VafSlot *sl = vaf_slots(g_cur_vaf);
            float x0 = 1e9f, x1 = -1e9f, y0 = 1e9f, y1 = -1e9f;
            DWORD col = 0;
            for (UINT v = 0; v < vertex_count; v++) {
                const float *P = (const float *)(streams[sl[0].stream & 15] + strides[sl[0].stream & 15] * v + sl[0].offset);
                x0 = min(x0, P[0]), x1 = max(x1, P[0]), y0 = min(y0, P[1]), y1 = max(y1, P[1]);
            }
            for (int s = 1; s < 16; s++)
                if ((sl[s].format & 0xFF) == 0x40) {
                    col = *(const DWORD *)(streams[sl[s].stream & 15] + sl[s].offset);
                    break;
                }
            port_log("burst: frame %u %-13s sprites %u x %.2f..%.2f y %.2f..%.2f colour %08X RealDelta %.4f\n",
                     g_d3d.frame, ti->name, vertex_count / 4, x0, x1, y0, y1, col, *(volatile float *)0x49C214);
        }
    }
#endif
    if (mat >= 4 && ((pf0 & 15) != 2 || ((pf0 >> 4) & 15) < 3))
        mat = 0;                                        // sway needs a float position in v0
    static float frame_sec;                             // one time value per frame (constant dedupe)
    static DWORD sec_frame = 0xFFFFFFFF;
    if (sec_frame != g_d3d.frame)
        sec_frame = g_d3d.frame, frame_sec = (float)(GetTickCount64() % 600000) / 1000.0f;
    float msec = mat ? frame_sec : 0;
    vsc[209 * 4 + 0] = (float)mat, vsc[209 * 4 + 1] = msec;
    vsc[209 * 4 + 2] = mat == 4 ? 0.03f * g_d3d.materials : mat == 5 ? 0.05f * g_d3d.materials : 0;
    // per-pixel lighting: the camera in this draw's vertex space -> c92: C = WVP^-1 * (0, 0, 1, 0)
    ID3D11ShaderResourceView *shadow_srv = nullptr;    // lit draws: last frame's shadow map at t5 / s5
    ID3D11SamplerState *shadow_cmp = nullptr;
    float shadow_rows[16], shadow_texel = 0, shadow_strength = 0;
    bool shadow_px = false;
    if (g_d3d.pixel_lighting && vs_lighting(g_cur_vs).ok) {
        ProfScope pz(PZ_LIGHT);
        float A[16], Ai[16];
        for (int i = 0; i < 4; i++)                     // WVP constants are rows of the row-vector matrix
            for (int j = 0; j < 4; j++)
                A[j * 4 + i] = vsc[(80 + 96 + i) * 4 + j];
        if (d3d_invert4(A, Ai) && fabsf(Ai[14]) > 1e-9f) {
            float *c92 = &vsc[(92 + 96) * 4];
            c92[0] = Ai[2] / Ai[14], c92[1] = Ai[6] / Ai[14], c92[2] = Ai[10] / Ai[14], c92[3] = 1;
        }
        shadow_px = d3d_shadow_lookup(A, shadow_rows, &shadow_srv, &shadow_cmp, &shadow_texel, &shadow_strength);
    }
    // motion vectors (TAA): last frame's constants of this draw, row 210 = known
    if (g_mv_frame != g_d3d.frame)
        mv_new_frame();
    long long mv_first = -1;
    if (g_d3d.anti_alias == 2 && g_d3d.gmv_rtv && mv_supported())
        mv_first = mv_match(streams, strides, vertex_count, indices, static_ib, vsc);
    vsc[210 * 4 + 0] = mv_first >= 0 ? 1.0f : 0.0f;
#if !PORT_RELEASE
    {   // [debug] TintTest=<texture name part>:r,g,b - material ambient + diffuse of matching lit draws (key 2 toggles)
        static char part[128];
        static float rgb[3];
        static int on = -1;
        if (on < 0) {
            char ini[MAX_PATH], val[192];
            GetModuleFileNameA(nullptr, ini, MAX_PATH);
            strcpy(strrchr(ini, 0x5C) + 1, port_ini_name());
            GetPrivateProfileStringA("debug", "TintTest", "", val, sizeof val, ini);
            char *colon = strchr(val, ':');
            on = colon && sscanf(colon + 1, "%f,%f,%f", &rgb[0], &rgb[1], &rgb[2]) == 3;
            if (on) {
                *colon = 0;
                strncpy(part, val, sizeof part - 1);
                port_log("debug: tint test '%s' -> %.2f %.2f %.2f (key 2 toggles)\n", part, rgb[0], rgb[1], rgb[2]);
            }
        }
        const VsLighting &vl = vs_lighting(g_cur_vs);
        if (on && g_tint_test && ti && vl.ok && strstr(ti->name, part)) {
            for (int r : {vl.amb, vl.diff})
                memcpy(&vsc[(r + 96) * 4], rgb, sizeof rgb);
            vsc_valid = false;                          // upload this draw's block
            vsc_gen = g_vsc_gen - 1;                    // the next draw copies the game's constants again
        }
    }
#endif
    if (vsc_fresh || !vsc_valid || memcmp(&vsc[(92 + 96) * 4], &vsc_bound[(92 + 96) * 4], 16) ||
        memcmp(&vsc[208 * 4], &vsc_bound[208 * 4], 3 * 16))
        cb_put(g_cb_vs, vsc_bound, &vsc_valid, vsc, sizeof vsc);
    float psc[36 * 4] = {};
    static float psc_bound[36 * 4];
    static bool psc_valid;
    memcpy(psc, g_psc, sizeof g_psc);
    DWORD fc = d3d_nv(0x2A8);                          // NV097_SET_FOG_COLOR
    psc[8 * 4 + 0] = ((fc) & 255) / 255.f, psc[8 * 4 + 1] = ((fc >> 8) & 255) / 255.f;
    psc[8 * 4 + 2] = ((fc >> 16) & 255) / 255.f;
    psc[9 * 4 + 0] = d3d_nv(0x300) ? 1.0f : 0.0f;      // alpha test enable / ref / func
    psc[9 * 4 + 1] = (d3d_nv(0x340) & 0xFF) / 255.0f;
    psc[9 * 4 + 2] = (float)(d3d_nv(0x33C) & 7);
    const DWORD *rs = (const DWORD *)0x2C53D0;          // D3D_g_RenderState: deferred fog states 0x5C..0x60
#if !PORT_RELEASE
    if (rs[0x5C]) {   // [diagnostic] the NV2A fog setup the Xbox D3D wrote: mode (0x2601 linear, 0x804 linear abs, 0x800/1
        static DWORD last[6];                          // exp/exp2, 0x802/3 abs), gen mode, enable, params (bias, scale, -)
        DWORD now[6] = {d3d_nv(0x29C), d3d_nv(0x2A0), d3d_nv(0x2A4), d3d_nv(0x9C0), d3d_nv(0x9C4), d3d_nv(0x9C8)};
        static int logs;
        if (memcmp(now, last, sizeof now) && logs < 40) {
            logs++;
            memcpy(last, now, sizeof now);
            float p[3];
            memcpy(p, &now[3], sizeof p);
            port_log("fog nv: mode %04X gen %X enable %u params %.5f %.5f %.5f | rs table mode %u start %.1f end %.1f\n",
                     now[0], now[1], now[2], p[0], p[1], p[2], rs[0x5D], *(const float *)&rs[0x5E],
                     *(const float *)&rs[0x5F]);
        }
    }
    if (rs[0x5C] && !g_fog_test_off) {                  // key 1 (dev): fog off, for A/B
#else
    if (rs[0x5C]) {                                     // FOGENABLE: mode (0 vertex, 1 exp, 2 exp2, 3 linear) + 1
#endif
        psc[14 * 4 + 0] = (float)(rs[0x5D] + 1);
        memcpy(&psc[14 * 4 + 1], &rs[0x5E], 4);         // FOGSTART
        memcpy(&psc[14 * 4 + 2], &rs[0x5F], 4);         // FOGEND
        memcpy(&psc[14 * 4 + 3], &rs[0x60], 4);         // FOGDENSITY
    }
    // soft particles: blended, depth-tested, non-writing 3D draws fade against the G-buffer depth
    // (x = on, y = 1 / range, z = 1 fade alpha / 2 fade colour)
    bool soft = g_d3d.soft_particles && g_d3d.in_fx && g_d3d.gbuf_srv && d3d_nv(0x304) && d3d_nv(0x30C) && !d3d_nv(0x35C);
    if (soft) {
        DWORD sf = d3d_nv(0x344);
        psc[15 * 4 + 0] = 1;
        psc[15 * 4 + 1] = 1.0f / g_d3d.soft_range;
        psc[15 * 4 + 2] = sf == 0x302 || sf == 0x308 ? 1.0f : 2.0f;
        static unsigned soft_draws;
        if (soft_draws++ % 5000 == 0)
            port_log("soft particles: draw %u (frame %u, blend %X/%X)\n", soft_draws, g_d3d.frame, sf, d3d_nv(0x348));
    }
    psc[35 * 4 + 0] = (float)mat, psc[35 * 4 + 1] = msec, psc[35 * 4 + 2] = mat ? g_d3d.materials : 0;
    // Lighting=vertex: lit draws (characters) keep the game's shader; mark them like the per-pixel variants so the
    // screen-space sun shadow skips them (normals rebuilt from depth turn low-poly faces into dark facets)
    psc[35 * 4 + 3] = !g_d3d.pixel_lighting && vs_lighting(g_cur_vs).ok ? 1.0f : 0.0f;
    psc[16 * 4 + 0] = g_d3d.specular;                   // per-pixel extras (only read by the lit variants)
    psc[16 * 4 + 1] = g_d3d.spec_power > 1 ? g_d3d.spec_power : 1;
    psc[16 * 4 + 2] = g_d3d.rim;
    psc[16 * 4 + 3] = g_d3d.specular > 0 || g_d3d.rim > 0 ? 1.0f : 0.0f;
    ProfScope pz_light(PZ_LIGHT);
    if (relight) {                                      // sun in this mesh's own space
        float A[16], d[3];
        for (int i = 0; i < 4; i++)
            for (int j = 0; j < 4; j++)
                A[j * 4 + i] = vsc[(80 + 96 + i) * 4 + j];
        if (d3d_sun_in_object(A, d))
            psc[22 * 4 + 0] = d[0], psc[22 * 4 + 1] = d[1], psc[22 * 4 + 2] = d[2], psc[22 * 4 + 3] = g_d3d.sun_relight;
    }
    if (relight || g_d3d.pixel_lighting && vs_lighting(g_cur_vs).ok) {   // normals -> view space for the G-buffer
        float A[16], M[16];
        for (int i = 0; i < 4; i++)
            for (int j = 0; j < 4; j++)
                A[j * 4 + i] = vsc[(80 + 96 + i) * 4 + j];
        if (d3d_object_to_view(A, M))
            for (int r = 0; r < 3; r++)
                memcpy(&psc[(23 + r) * 4], &M[r * 4], 16);      // rotation + translation
        psc[26 * 4 + 0] = g_d3d.bump;
        fx_lights_put(&psc[26 * 4]);                    // count, intensity + the lights
    }
    pz_light.stop();
    if (shadow_px) {
        memcpy(&psc[17 * 4], shadow_rows, sizeof shadow_rows);
        psc[21 * 4 + 0] = 1, psc[21 * 4 + 1] = shadow_strength, psc[21 * 4 + 2] = shadow_texel;
    }
    pz_const.stop();                                    // texture lookups have their own zone
    ID3D11ShaderResourceView *srv[4] = {};
    for (int t = 0; t < 4; t++) {
        psc[(10 + t) * 4 + 0] = psc[(10 + t) * 4 + 1] = 1;
        Stage &st = g_stage[t];
        if (!st.data)
            continue;
        srv[t] = d3d_texture_srv(st.data, st.format, st.size);
        if (st.size) {                                  // linear textures: texel coordinates
            psc[(10 + t) * 4 + 0] = 1.0f / ((st.size & 0xFFF) + 1);
            psc[(10 + t) * 4 + 1] = 1.0f / (((st.size >> 12) & 0xFFF) + 1);
        }
    }
    {
        ProfScope pz(PZ_CONST);
        cb_put(g_cb_ps, psc_bound, &psc_valid, psc, sizeof psc);
    }

    if (d3d_tracing())
        d3d_trace("  draw vs %u ps %u verts %u idx %u | blend %u %X/%X atest %u func %X ref %X | zt %u zw %u cull %u | "
                  "t0 %08X fmt %08X t1 %08X fmt %08X",
                  g_cur_vs, g_cur_ps, vertex_count, (UINT)indices.size(), d3d_nv(0x304), d3d_nv(0x344), d3d_nv(0x348),
                  d3d_nv(0x300), d3d_nv(0x33C), d3d_nv(0x340), d3d_nv(0x30C), d3d_nv(0x35C), d3d_nv(0x308),
                  g_stage[0].data, g_stage[0].format, g_stage[1].data, g_stage[1].format);
    if (d3d_tracing()) {
        const DWORD *ts = (const DWORD *)0x2C51D0;     // D3D_g_DeferredTextureState[stage][32]
        d3d_trace("    tss0 %X %X %X | %X %X %X | %X %X %X %X %X %X | %X %X %X %X %X %X %X %X %X %X", ts[0], ts[1], ts[2],
                  ts[3], ts[4], ts[5], ts[6], ts[7], ts[8], ts[9], ts[10], ts[11], ts[12], ts[13], ts[14], ts[15],
                  ts[16], ts[17], ts[18], ts[19], ts[20], ts[21]);
    }
    if (d3d_tracing() && d3d_nv(0x304))                 // [debug] blended draws: texture name
        d3d_trace("    t0 name '%s'", tex_key(g_stage[0].data, g_stage[0].format).c_str());
    if (d3d_tracing() && d3d_nv(0x304) && d3d_nv(0x348) == 1) {   // [debug] transform inputs of additive draws
        auto row = [](int r) {
            d3d_trace("    c%-3d %g %g %g %g", r, g_vsc[r][0], g_vsc[r][1], g_vsc[r][2], g_vsc[r][3]);
        };
        for (int r : {0, 1, 2, 176, 177, 178, 179, 185, 190, 191})
            row(r);
        UINT i0 = indices[0];
        for (int s = 0; s < 16; s++) {
            DWORD f = lk.vs.formats[s];
            if (f == 0x02)
                continue;
            const BYTE *p = streams[slots[s].stream] + strides[slots[s].stream] * i0 + slots[s].offset;
            d3d_trace("    vtx %u v%d fmt %02X stride %u: %08X %08X %08X", i0, s, f, strides[slots[s].stream],
                      ((const DWORD *)p)[0], ((const DWORD *)p)[1], ((const DWORD *)p)[2]);
        }
    }
    static DWORD skip[8] = {1};                         // [debug] SkipTex=addr,...: leave out draws using them
    if (skip[0] == 1) {
        skip[0] = 0;
        char ini[MAX_PATH], val[128];
        GetModuleFileNameA(nullptr, ini, MAX_PATH);
        strcpy(strrchr(ini, 0x5C) + 1, port_ini_name());
        GetPrivateProfileStringA("debug", "SkipTex", "", val, sizeof val, ini);
        int n = 0;
        for (char *t = strtok(val, ", "); t && n < 8; t = strtok(nullptr, ", "))
            skip[n++] = strtoul(t, nullptr, 16);
    }
    for (int k = 0; k < 8 && skip[k]; k++)
        if (g_stage[0].data == skip[k])
            return;
    // real sun shadows replace the engine's blob shadows; sky / sun never cast
    if (ti && ti->blob_shadow && d3d_shadows_on())
        return;
#if !PORT_RELEASE
    if (g_light_log)                                    // [diagnostic] F12 capture frame: every program draw in order
        port_log("drawlist: '%s' vs #%u blend %d (%X/%X) zwrite %d ztest %d mat %d verts %u in_fx %d\n",
                 ti ? ti->name : "(none)", g_cur_vs, (int)(d3d_nv(0x304) != 0), d3d_nv(0x344), d3d_nv(0x348),
                 (int)(d3d_nv(0x35C) != 0), (int)(d3d_nv(0x30C) != 0), ti ? ti->material : -1, vertex_count,
                 (int)g_d3d.in_fx);
#endif
    bool scene_skip = false;                            // outside the real view, here only for the shadow map
    if (cached && static_ib && !g_d3d.in_fx && d3d_nv(0x30C) && d3d_shadow_cull_widened() &&
        (lk.vs.formats[0] & 15) == 2 && (lk.vs.formats[0] >> 4) >= 3 && !(lk.vs.formats[8] && lk.vs.formats[8] != 0x02)) {
        int ps = slots[0].stream & 15;
        scene_skip = streams[ps] &&
                     outside_view(vsc, streams[ps] + slots[0].offset, strides[ps], indices, static_ib, src[ps]) == SB_OUT;
    }
#if !PORT_RELEASE
    {
        static DWORD frame, logged;                     // [diagnostic] how many, every 30 s
        if (frame != g_d3d.frame) {
            if (g_d3d.frame - logged >= 1800 && g_scene_skipped) {
                logged = g_d3d.frame;
                port_log("shadows: %u off-screen casters kept out of the scene pass (frame %u)\n", g_scene_skipped, frame);
            }
            frame = g_d3d.frame, g_scene_skipped = 0;
        }
        g_scene_skipped += scene_skip;
    }
#endif
    g_d3d.water_draw = ti && ti->water_sheet && !g_d3d.in_fx;
    d3d_begin_draw(false, soft);
    g_d3d.water_draw = false;
    ID3D11SamplerState *samplers[4];
    {
        ProfScope pz(PZ_STATE);
        for (int t = 0; t < 4; t++)
            samplers[t] = stage_sampler(t);
    }
    ProfScope pz_submit(PZ_SUBMIT);
    prof_gpu_segment(d3d_nv(0x304) != 0);
    ctx->IASetInputLayout(layout);
    ctx->IASetVertexBuffers(0, 16, bufs, strd, offs);
    ctx->IASetIndexBuffer(static_ib ? static_ib : g_iring.buf, DXGI_FORMAT_R32_UINT, 0);
    ctx->IASetPrimitiveTopology(topo);
    ctx->VSSetShader(vs->vs, nullptr, 0);
    ctx->VSSetConstantBuffers(0, 1, &g_cb_vs);
    static long long mv_bound = -2;                     // b2: last frame's block (any buffer when unknown)
    if (mv_first != mv_bound || mv_first < 0) {
        if (mv_first >= 0) {
            UINT first = (UINT)mv_first, num = MV_BLOCK;
            g_ctx1->VSSetConstantBuffers1(2, 1, &g_mv_buf, &first, &num);
        } else {
            ctx->VSSetConstantBuffers(2, 1, &g_cb_vs);
        }
        mv_bound = mv_first;
    }
    ctx->PSSetShader(ps, nullptr, 0);
    ID3D11Buffer *pcb[2] = {g_cb_vs, g_cb_ps};          // b0: vertex constants (per-pixel lighting)
    ctx->PSSetConstantBuffers(0, 2, pcb);
    ctx->PSSetShaderResources(0, 4, srv);
    ctx->PSSetSamplers(0, 4, samplers);
    if (shadow_px) {
        ctx->PSSetShaderResources(5, 1, &shadow_srv);
        ctx->PSSetSamplers(5, 1, &shadow_cmp);
    }
#if !PORT_RELEASE
    if (d3d_tracing() && g_d3d.in_fx && d3d_nv(0x304)) {   // [debug] scene target before the frame's first one
        static DWORD pre_frame;
        if (pre_frame != g_d3d.frame) {
            pre_frame = g_d3d.frame;
            char p[MAX_PATH];
            sprintf(p, "capture/fxdraw_%u_pre.bmp", g_d3d.frame);
            d3d_dump_scene(p);
        }
    }
#endif
    if (!scene_skip) {
        ctx->DrawIndexed((UINT)indices.size(), ioff / 4, 0);
        g_d3d.draws++;
    }
#if !PORT_RELEASE
    if (d3d_tracing() && g_d3d.in_fx && d3d_nv(0x304)) {   // [debug] scene target after each blended FX draw
        static DWORD dump_frame, dump_n;
        if (dump_frame != g_d3d.frame)
            dump_frame = g_d3d.frame, dump_n = 0;
        if (dump_n < 16) {
            char p[MAX_PATH];
            sprintf(p, "capture/fxdraw_%u_%02u.bmp", g_d3d.frame, dump_n++);
            d3d_dump_scene(p);
            d3d_trace("    scene after this draw -> %s", p);
            sprintf(p, "capture/fxtex_%u_%02u.dds", g_d3d.frame, dump_n - 1);
            d3d_dump_srv(srv[0], p);
            D3D11_VIEWPORT vp[2] = {};
            UINT nvp = 2;
            ctx->RSGetViewports(&nvp, vp);
            D3D11_RECT sr[2] = {};
            UINT nsr = 2;
            ctx->RSGetScissorRects(&nsr, sr);
            ID3D11RasterizerState *rs = nullptr;
            ctx->RSGetState(&rs);
            D3D11_RASTERIZER_DESC rdd = {};
            if (rs) rs->GetDesc(&rdd), rs->Release();
            d3d_trace("    bound: %u viewport %.0f,%.0f %.0fx%.0f z %.2f-%.2f | scissor %d (%u: %d,%d-%d,%d) cull %d "
                      "depthclip %d | scene %ux%u",
                      nvp, vp[0].TopLeftX, vp[0].TopLeftY, vp[0].Width, vp[0].Height, vp[0].MinDepth, vp[0].MaxDepth,
                      rdd.ScissorEnable, nsr, sr[0].left, sr[0].top, sr[0].right, sr[0].bottom, rdd.CullMode,
                      rdd.DepthClipEnable, g_d3d.scene_width, g_d3d.scene_height);
        }
    }
    if (g_light_log && ti && (lk.vs.formats[0] & 15) == 2 && streams[slots[0].stream & 15]) {
        // capture frame, every float-position draw: the engine's fog value -(v0 . c78) vs the true depth (clip w of
        // v0 through the WVP c80-83 - exact for unskinned meshes)
        static std::set<std::string> seen_fog;
        if (seen_fog.insert(std::to_string(g_d3d.frame) + ti->name).second) {
            auto c = [&](int r) { return &vsc[(r + 96) * 4]; };
            double fs = 0, ws = 0;
            UINT nv = vertex_count < 256 ? vertex_count : 256;
            for (UINT v = 0; v < nv; v++) {
                const float *P = (const float *)(streams[slots[0].stream & 15] + strides[slots[0].stream & 15] * v +
                                                 slots[0].offset);
                fs += -(P[0] * c(78)[0] + P[1] * c(78)[1] + P[2] * c(78)[2] + c(78)[3]);
                ws += P[0] * c(80)[3] + P[1] * c(81)[3] + P[2] * c(82)[3] + c(83)[3];
            }
            if (nv)
                port_log("fogcheck: '%s' vs #%u game fog %.1f, true depth %.1f, fog %s (%.0f..%.0f)\n", ti->name, g_cur_vs,
                         fs / nv, ws / nv, psc[14 * 4 + 0] > 0 ? "on" : "off", psc[14 * 4 + 1], psc[14 * 4 + 2]);
            // shadow ground snap: how characters are drawn - skinned (bone index stream v8) or rigid, the object origin
            // in view (worldview c76-78 .w) and the first bone's translation (c-96..-94 .w), lit or not
            bool skin = (lk.vs.formats[8] & 0xFF) != 0x02 && lk.vs.formats[8];
            port_log("drawinfo: '%s' vs #%u %s%s origin view %.2f %.2f %.2f bone0 t %.2f %.2f %.2f, %u verts\n", ti->name,
                     g_cur_vs, skin ? "SKINNED" : "rigid", vs_lighting(g_cur_vs).ok ? " lit" : "", c(76)[3], c(77)[3],
                     c(78)[3], vsc[0 * 4 + 3], vsc[1 * 4 + 3], vsc[2 * 4 + 3], vertex_count);
        }
    }
    if (g_light_log && ti) {                            // F12 / 3 capture frame: the game's lighting inputs per lit draw
        const VsLighting &vl = vs_lighting(g_cur_vs);
        static std::set<std::string> seen;
        if (vl.ok && seen.insert(std::to_string(g_d3d.frame) + ti->name).second) {
            auto c = [&](int r) { return &vsc[(r + 96) * 4]; };
            char buf[768];
            int a = (int)floorf(c(vl.first)[3] + 0.5f), n;
            n = sprintf(buf, "light: '%s' vs #%u amb %.2f %.2f %.2f diff %.2f %.2f %.2f emis %.2f %.2f %.2f | ambient light "
                        "%.2f %.2f %.2f", ti->name, g_cur_vs, c(vl.amb)[0], c(vl.amb)[1], c(vl.amb)[2], c(vl.diff)[0],
                        c(vl.diff)[1], c(vl.diff)[2], c(vl.emis)[0], c(vl.emis)[1], c(vl.emis)[2], c(a)[0], c(a)[1],
                        c(a)[2]);
            for (int l = 0; l < vl.nlights && a >= -96 && a < 95; l++) {
                a = (int)floorf(c(a)[3] + 0.5f);
                if (a < -96 || a >= 95)
                    break;
                n += sprintf(buf + n, " | L%d %.2f %.2f %.2f dir %.2f %.2f %.2f", l, c(a)[0], c(a)[1], c(a)[2],
                             c(a + 1)[0], c(a + 1)[1], c(a + 1)[2]);
            }
            port_log("%s\n", buf);
            // the mesh: normal stream (v1) format + decoded lengths, bone weights (v9) sum, scale of the bones used
            auto attr = [&](int s, UINT v) { return streams[slots[s].stream & 15] + strides[slots[s].stream & 15] * v +
                                                    slots[s].offset; };
            DWORD nf = lk.vs.formats[1], wf = lk.vs.formats[9], bf = lk.vs.formats[8];
            double nsum = 0, nmin = 1e9, nmax = 0, wsum = 0, smin = 1e9, smax = 0;
            UINT cnt = 0, nv = vertex_count < 512 ? vertex_count : 512;
            for (UINT v = 0; v < nv && streams[slots[1].stream & 15]; v++) {
                float N[3] = {};
                const BYTE *p = attr(1, v);
                if ((nf & 15) == 2)
                    memcpy(N, p, 12);
                else if ((nf & 15) == 1)
                    for (int k = 0; k < 3; k++) N[k] = ((const short *)p)[k] / 32767.0f;
                else if ((nf & 15) == 6) {
                    DWORD u = *(const DWORD *)p;
                    N[0] = (float)((int)(u << 21) >> 21) / 1023, N[1] = (float)((int)((u >> 11) << 21) >> 21) / 1023;
                    N[2] = (float)((int)((u >> 22) << 22) >> 22) / 511;
                } else
                    break;
                double len = sqrt(N[0] * N[0] + N[1] * N[1] + N[2] * N[2]);
                nsum += len, nmin = len < nmin ? len : nmin, nmax = len > nmax ? len : nmax, cnt++;
                if ((wf & 15) == 2 && streams[slots[9].stream & 15]) {
                    const float *w = (const float *)attr(9, v);
                    int ws = (wf >> 4) & 15;
                    for (int k = 0; k < ws; k++) wsum += w[k];
                }
                if ((bf & 15) == 2 && streams[slots[8].stream & 15]) {   // bone index (Xbox register numbers)
                    int b = (int)((const float *)attr(8, v))[0];
                    if (b >= 0 && b + 2 < 192)
                        for (int r = 0; r < 3; r++) {
                            const float *row = &vsc[(b + r) * 4];
                            double s = sqrt(row[0] * row[0] + row[1] * row[1] + row[2] * row[2]);
                            smin = s < smin ? s : smin, smax = s > smax ? s : smax;
                        }
                }
            }
            // fog: the shaders' oFog = -(unskinned position . worldview row 2) vs the fog range
            double fsum = 0;
            UINT fcnt = 0;
            if ((lk.vs.formats[0] & 15) == 2 && streams[slots[0].stream & 15])
                for (UINT v = 0; v < nv; v++, fcnt++) {
                    const float *P = (const float *)attr(0, v), *r2 = c(vl.wv + 2);
                    fsum += -(P[0] * r2[0] + P[1] * r2[1] + P[2] * r2[2] + r2[3]);
                }
            port_log("fog: '%s' mode %.0f start %.1f end %.1f density %.4f | mesh fog distance avg %.1f (wv row2 w %.1f)\n",
                     ti->name, psc[14 * 4 + 0], psc[14 * 4 + 1], psc[14 * 4 + 2], psc[14 * 4 + 3],
                     fcnt ? fsum / fcnt : -1.0, c(vl.wv + 2)[3]);
            if (cnt)
                port_log("mesh: '%s' normal fmt %02X len avg %.3f min %.3f max %.3f | weights fmt %02X sum avg %.3f | "
                         "bone fmt %02X row scale %.3f..%.3f (%u verts)\n", ti->name, nf, nsum / cnt, nmin, nmax, wf,
                         wsum / cnt, bf, smin < 1e8 ? smin : 0, smax, cnt);
            else
                port_log("mesh: '%s' normal fmt %02X not decoded\n", ti->name, nf);
        }
    }
#endif
    if (g_d3d.in_fx && g_d3d.fx_lights > 0 && d3d_nv(0x304) && d3d_nv(0x348) == 1)   // additive effect: a light
        fx_light_collect(streams, strides, vertex_count, slots, lk, vsc);
    pz_submit.stop();
    if (d3d_shadows_on()) {
        ProfScope pz(PZ_SHREC);
        const VsLighting &lit = vs_lighting(g_cur_vs);
        if (lit.ok)
            d3d_shadow_light(vsc, lit.first, lit.nlights, lit.wv);
        bool opaque = !d3d_nv(0x304) && d3d_nv(0x35C) && d3d_nv(0x30C);
        if (cached && opaque && !(ti && ti->no_cast)) {
            if (ti && !ti->logged) {                    // [diagnostic] caster textures, first time each
                ti->logged = true;
                port_log("shadow caster: '%s' vs #%u, %u indices, view z %.2f\n", ti->name, g_cur_vs,
                         (UINT)indices.size(), vsc[(76 + 96 + 2) * 4 + 3]);
            }
            d3d_shadow_record(vs->vs, layout, bufs, strd, offs, topo, indices, vsc,
                              psc[9 * 4 + 0] > 0 ? srv[0] : nullptr, psc[9 * 4 + 1], ti ? ti->name : "",
                              lit.ok ? ((lk.vs.formats[8] & 0xFF) != 0x02 && lk.vs.formats[8] ? 2 : 1) : 0,
                              static_ib, vsc_gen);
        }
    }
}

static void draw_immediate()
{
    if (!g_cur_vaf || g_inline.empty())
        return;
    const VafSlot *slots = vaf_slots(g_cur_vaf);
    // inline array layout: enabled attributes packed in slot order (dword aligned)
    static BYTE fake_vaf[256];
    memcpy(fake_vaf, g_cur_vaf, 256);
    VafSlot *fs = (VafSlot *)fake_vaf;
    UINT stride = 0;
    for (int s = 0; s < 16; s++) {
        UINT b = attr_bytes(slots[s].format & 0xFF);
        fs[s].stream = 0;
        fs[s].offset = stride;
        stride += b;
    }
    if (!stride)
        return;
    UINT count = (UINT)(g_inline.size() * 4 / stride);
    static std::vector<UINT> idx;                       // reused (D3D entry points run under the D3D lock)
    D3D11_PRIMITIVE_TOPOLOGY topo;
    prof_count(PC_DRAW_INLINE);
    {
        ProfScope pz(PZ_INDEX);
        d3d_expand_primitive(g_begin_prim, count, idx, &topo);
        prof_count(PC_INDICES, idx.size());
    }
    const BYTE *streams[16] = {(const BYTE *)g_inline.data()};
    UINT strides[16] = {stride};
    const BYTE *saved = g_cur_vaf;
    g_cur_vaf = fake_vaf;
    draw_program(streams, strides, count, idx, topo);
    g_cur_vaf = saved;
}

// Push-buffer methods relevant to program draws (called for every decoded method).
void d3d_program_method(DWORD method, const DWORD *data, DWORD count)
{
    if (method == 0x17FC) {                            // SET_BEGIN_END
        if (data[0]) {
            g_in_begin = true;
            g_begin_prim = data[0];
            g_inline.clear();
        } else if (g_in_begin) {
            g_in_begin = false;
            draw_immediate();
        }
    } else if (method == 0x1818) {                     // INLINE_ARRAY
        g_inline.insert(g_inline.end(), data, data + count);
    } else if (method == 0x1EA4) {                     // SET_TRANSFORM_CONSTANT_LOAD
        g_const_load = data[0];
    } else if (method >= 0x0B80 && method < 0x0C00) {  // SET_TRANSFORM_CONSTANT window
        DWORD first = (method - 0x0B80) / 4;
        for (DWORD k = 0; k < count; k++) {
            DWORD pos = first + k, slot = g_const_load + pos / 4;
            if (slot < 192)
                memcpy(&g_vsc[slot][pos % 4], &data[k], 4);
            g_vsc_gen++;
            if ((slot == 189 || slot == 191) && pos % 4 == 3) {   // 2D screen mapping c93 / c95, via push
                static int n;
                if (n++ < 40)
                    port_log("2d map (push): c%u = %g %g %g %g\n", slot - 96, g_vsc[slot][0], g_vsc[slot][1],
                             g_vsc[slot][2], g_vsc[slot][3]);
            }
        }
        g_const_load += (first + count) / 4;
    } else if (method >= 0x1940 && method < 0x1980) {  // SET_VERTEX_DATA4UB(slot)
        attr_defaults();
        DWORD slot = (method - 0x1940) / 4, v = data[0];
        for (int c = 0; c < 4; c++)
            g_attr_const[slot][c] = ((v >> (8 * c)) & 255) / 255.0f;
        g_vsc_gen++;
    } else if (method >= 0x1A00 && method < 0x1B00) {  // SET_VERTEX_DATA4F(slot)
        attr_defaults();
        DWORD slot = (method - 0x1A00) / 16, comp = (method - 0x1A00) / 4 % 4;
        for (DWORD k = 0; k < count && comp + k < 4; k++)
            memcpy(&g_attr_const[slot][comp + k], &data[k], 4);
        g_vsc_gen++;
    } else if (method >= 0x1880 && method < 0x1900) {  // SET_VERTEX_DATA2F(slot)
        attr_defaults();
        DWORD slot = (method - 0x1880) / 8;
        memcpy(&g_attr_const[slot][0], data, 4 * (count < 2 ? count : 2));
        g_attr_const[slot][2] = 0, g_attr_const[slot][3] = 1;
        g_vsc_gen++;
    } else if (method >= 0x1B00 && method < 0x1C00) {  // texture stage methods
        int stage = (method - 0x1B00) / 0x40;
        DWORD reg = (method - 0x1B00) % 0x40;
        for (DWORD k = 0; k < count; k++, reg += 4) {
            if (reg == 0x00) g_stage[stage].data = data[k];
            else if (reg == 0x04) g_stage[stage].format = data[k];
            else if (reg == 0x1C) {                     // IMAGE_RECT: width << 16 | height (linear)
                DWORD w = data[k] >> 16, h = data[k] & 0xFFFF;
                g_stage[stage].size = w && h ? (w - 1) | ((h - 1) << 12) | (((w * 4 + 63) / 64 - 1) << 24) : 0;
            }
        }
    }
}

// Indexed draws: the game's 16-bit index lists expanded to 32-bit triangle lists once and kept on the GPU, keyed by
// (address, count, primitive) and checked by a hash each draw. The shadow pass draws from these too.
struct IbEntry {
    ID3D11Buffer *ib;
    std::vector<UINT> idx;                              // the expanded list (CPU copy: shadow caster identity)
    DWORD prim, hash, frame;
    UINT count, maxv;
    D3D11_PRIMITIVE_TOPOLOGY topo;
};
static std::unordered_map<unsigned long long, IbEntry> g_ib_cache;

static DWORD index_hash(const WORD *p, UINT count)
{
    DWORD h = 0x811C9DC5 ^ count;
    const DWORD *d = (const DWORD *)p;
    for (UINT i = 0, n = count / 2; i < n; i++)
        h = (h ^ d[i]) * 0x01000193;
    if (count & 1)
        h = (h ^ p[count - 1]) * 0x01000193;
    return h;
}

static IbEntry *index_list(DWORD prim, UINT count, const WORD *indices)
{
    IbEntry &e = g_ib_cache[(unsigned long long)(uintptr_t)indices << 32 | count];
    DWORD h = index_hash(indices, count);
    if (!e.ib || e.hash != h || e.prim != prim || e.count != count) {
        if (e.ib)
            e.ib->Release();
        e.ib = nullptr;
        d3d_expand_primitive(prim, count, e.idx, &e.topo);
        e.maxv = 0;
        for (auto &o : e.idx) {
            o = indices[o];
            e.maxv = o > e.maxv ? o : e.maxv;
        }
        e.prim = prim, e.count = count, e.hash = h;
        prof_count(PC_INDICES, e.idx.size());
        if (e.idx.empty())
            return nullptr;
        D3D11_BUFFER_DESC bd = {};
        bd.ByteWidth = (UINT)e.idx.size() * 4;
        bd.Usage = D3D11_USAGE_IMMUTABLE;
        bd.BindFlags = D3D11_BIND_INDEX_BUFFER;
        D3D11_SUBRESOURCE_DATA sd = {e.idx.data(), 0, 0};
        if (FAILED(g_d3d.dev->CreateBuffer(&bd, &sd, &e.ib)))
            return nullptr;
    }
    e.frame = g_d3d.frame;
    static DWORD sweep;                                 // drop lists unused for ~10 s (streamed / freed meshes)
    if (g_d3d.frame - sweep >= 600) {
        sweep = g_d3d.frame;
        for (auto it = g_ib_cache.begin(); it != g_ib_cache.end();)
            if (&it->second != &e && g_d3d.frame - it->second.frame > 600) {
                if (it->second.ib)
                    it->second.ib->Release();
                it = g_ib_cache.erase(it);
            } else
                ++it;
    }
    return e.ib ? &e : nullptr;
}

// ------------------------------------------------------------------------------------------------ entry points
extern "C" {

void __fastcall d3d_D3DDevice_SetVertexShaderConstant1Fast(DWORD reg, const float *data)
{
    D3DLock lock;
    d3d_drain();
    if (reg < 192)
        memcpy(g_vsc[reg], data, 16);
    g_vsc_gen++;
    if (reg == 189 || reg == 191) {                    // 2D screen mapping c93 / c95 (screenspace UI shader)
        static int n;
        if (n++ < 40)
            port_log("2d map: c%u = %g %g %g %g from %p\n", reg - 96, data[0], data[1], data[2], data[3],
                     _ReturnAddress());
    }
}

// reg = hardware slot (D3D register + 96), dwords = 4 * constant count (the original streams that many floats)
void __fastcall d3d_D3DDevice_SetVertexShaderConstantNotInlineFast(DWORD reg, const float *data, DWORD dwords)
{
    D3DLock lock;
    d3d_drain();
    for (DWORD i = 0; i < dwords / 4 && reg + i < 192; i++) {
        memcpy(g_vsc[reg + i], data + 4 * i, 16);
        g_vsc_gen++;
        if (reg + i == 189 || reg + i == 191) {        // 2D screen mapping c93 / c95 (screenspace UI shader)
            static int n;
            const float *v = data + 4 * i;
            if (n++ < 40)
                port_log("2d map: c%u = %g %g %g %g from %p (block of %u)\n", reg + i - 96, v[0], v[1], v[2], v[3],
                         _ReturnAddress(), dwords / 4);
        }
    }
}

void __stdcall d3d_D3DDevice_SetPixelShaderConstant(DWORD reg, const float *data, DWORD count)
{
    D3DLock lock;
    d3d_drain();
    for (DWORD i = 0; i < count && reg + i < 8; i++)
        memcpy(g_psc[reg + i], data + 4 * i, 16);
}

void __fastcall d3d_D3DDevice_SwitchTexture(DWORD method, DWORD data, DWORD format)
{
    D3DLock lock;
    d3d_drain();
    int stage = ((method & 0x1FFC) - 0x1B00) / 0x40;
    if (stage >= 0 && stage < 4) {
        g_stage[stage].data = data;
        g_stage[stage].format = format;
        g_stage[stage].size = 0;
    }
    d3d_trace("SwitchTexture(stage %d, %08X, %08X)", stage, data, format);
}

void __stdcall d3d_D3DDevice_SetStreamSource(DWORD stream, XResource *vb, UINT stride)
{
    D3DLock lock;
    d3d_drain();
    if (stream < 16)
        g_streams[stream] = {vb, stride};
}

void __stdcall d3d_D3DDevice_DrawIndexedVertices(DWORD prim, UINT count, const WORD *indices)
{
    D3DLock lock;
    d3d_drain();
    d3d_trace("DrawIndexedVertices(prim %u, %u indices, vs %d ps %d) from %p", prim, count, (int)g_cur_vs,
              (int)g_cur_ps, _ReturnAddress());
    if (!indices || !count)
        return;
    prof_count(PC_DRAW_INDEXED);
    IbEntry *ie;
    {
        ProfScope pz(PZ_INDEX);
        ie = index_list(prim, count, indices);
    }
    if (!ie)
        return;
    const BYTE *streams[16] = {};
    UINT strides[16] = {};
    for (int s = 0; s < 16; s++)
        if (g_streams[s].vb) {
            streams[s] = (const BYTE *)g_streams[s].vb->Data;
            strides[s] = g_streams[s].stride;
        }
    draw_program(streams, strides, ie->maxv + 1, ie->idx, ie->topo, true, ie->ib);
}

}

// UP draw while an engine program is selected (stream 0 = caller memory)
bool d3d_program_draw_up(DWORD prim, UINT count, const BYTE *data, UINT stride)
{
    if (g_cur_vs == 0xFFFFFFFF || !g_cur_vaf)
        return false;
    static std::vector<UINT> idx;                       // reused (D3D entry points run under the D3D lock)
    D3D11_PRIMITIVE_TOPOLOGY topo;
    prof_count(PC_DRAW_UP);
    {
        ProfScope pz(PZ_INDEX);
        d3d_expand_primitive(prim, count, idx, &topo);
        prof_count(PC_INDICES, idx.size());
    }
    const BYTE *streams[16] = {data};
    UINT strides[16] = {stride};
    draw_program(streams, strides, count, idx, topo);
    return true;
}

// Savestate load (savestate_host.cpp): constants came back with the state, so the cached constant blocks are stale
void d3d_program_on_state_load()
{
    g_vsc_gen++;
    g_tex_avg.clear();
    g_mv_prev.clear();
    g_mv_cur.clear();
    g_mv_last = 0xFFFFFFFF;
}
