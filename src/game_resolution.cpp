// Game resolution ([video] Resolution = 640x480 | auto | WxH). The engine hard-codes 640x480; every site that holds
// it is rewritten at startup. 3D widens horizontally (Hor+); 2D maps -1..1 onto the whole frame.
#include "d3d.h"
#include <string.h>
#include <stdlib.h>
#include <math.h>
#include <intrin.h>

UINT g_game_res_w = 640, g_game_res_h = 480;
bool g_s2d_back_aspect;                                 // 2D back layer renders with sys_aspect 4/3 (d3d_render.cpp)

// 16-bit width (W) / height (H) immediates and fields
static const struct { DWORD addr; WORD retail; char what; const char *note; } INT_SITES[] = {
    {0x06DC7C, 480, 'H', "startup init"},           {0x06DC81, 640, 'W', "startup init"},
    {0x1BD0AA, 640, 'W', "SetScissors default"},    {0x1BD0AF, 480, 'H', "SetScissors default"},
    {0x1CD475, 640, 'W', "back-buffer rect"},       {0x1CD47D, 480, 'H', "back-buffer rect"},
    {0x1CE9A4, 640, 'W', "render init -> sys_SetScreenDimensions"},
    {0x1CE9A9, 480, 'H', "render init -> sys_SetScreenDimensions"},
    {0x1D632B, 640, 'W', "vertical-blank surface"}, {0x1D6332, 480, 'H', "vertical-blank surface"},
    {0x1D6C51, 480, 'H', "movie texture"},          {0x1D6C56, 640, 'W', "movie texture"},
    {0x1D6C9E, 480, 'H', "movie texture"},          {0x1D6CA3, 640, 'W', "movie texture"},
    {0x21B77B, 640, 'W', "video fallback"},         {0x21B785, 480, 'H', "video fallback"},
    {0x37FD38, 640, 'W', "g_ScreenWidth"},          {0x37FD3C, 480, 'H', "g_ScreenHeight"},
    {0x385820, 640, 'W', "mode table"}, {0x385824, 480, 'H', "mode table"},
    {0x38582C, 640, 'W', "mode table"}, {0x385830, 480, 'H', "mode table"},
    {0x385838, 640, 'W', "mode table"}, {0x38583C, 480, 'H', "mode table"},
    {0x385844, 640, 'W', "mode table"}, {0x385848, 480, 'H', "mode table"},
};
// D3D_SetViewportConstants(0, 0, 640.0f, 480.0f, ...) float pushes (end-of-frame full-screen viewport for the 2D layer):
// exactly the screen size, like gfx_SetViewport's own full-screen viewport - any other height shifts the 2D layer.
static const DWORD VP_HEIGHT_F = 0x1CD407, VP_WIDTH_F = 0x1CD40C;

// "auto" (desktop size) or "WxH" -> w, h.
static bool parse_res(const char *s, UINT *w, UINT *h)
{
    if (!_stricmp(s, "auto")) {
        *w = GetSystemMetrics(SM_CXSCREEN);
        *h = GetSystemMetrics(SM_CYSCREEN);
        return *w && *h;
    }
    const char *x = strchr(s, 'x');
    if (!x) x = strchr(s, 'X');
    if (!x) return false;
    *w = (UINT)atoi(s);
    *h = (UINT)atoi(x + 1);
    return *w >= 320 && *h >= 240 && *w <= 8192 && *h <= 8192;
}

// 2D menu particles: FX_Render2d (0x851D0) renders through s2dCamera (0x3D3050). The 2D UI is authored 4:3 and
// stretched, so these particles get a 4:3 projection and sys_aspect (0x4C96CC) reads 4/3 while they render.
typedef void(__fastcall *CameraFn)(void *cam, void *edx);
typedef void(__fastcall *CameraActivateFn)(void *cam, void *edx, int force);
typedef void(__cdecl *ProjectionFn)(float l, float r, float b, float t, float n, float f, void *out);
static void *const S2D_CAMERA = (void *)0x3D3050;
// Every Camera_BuildViewFrustum call goes through here; s2dCamera's projection is then rebuilt at 4:3.
// Preview cameras (+0x286 own viewport, +0x287 width-fixed: the school / shop character views) take their vertical
// extent from the viewport's height / width - a tall UI box at 640x480, a much squarer one once the UI is stretched
// over a wide screen, which zoomed the character in. Their vertical extent is set back to what the 640x480 box gives,
// and the horizontal one widened to the box's real shape (no distortion).
static const DWORD BUILD_FRUSTUM_CALLS[] = {0x1AB538, 0x1ABD9E, 0x1AC73B, 0x1AC8DB};
// Effects drawn through a preview camera (the shop's equip burst) are projected by the particle code onto the whole
// screen with the camera's horizontal scale, which sits in the 4:3 UI stretched across a wide screen. With the widened
// box they came out narrower than the UI by the stretch. While effects render (d3d_render.cpp), the camera is rebuilt
// with the Xbox's 640x480 box shape (horizontal extent = vertical / the box's H/W), then restored.
static bool g_preview_xbox;
static void __fastcall build_frustum(void *cam, void *edx);
void port_preview_fx_shape(void *cam, bool xbox)
{
    g_preview_xbox = xbox;
    ((CameraFn)0x1ABD90)(cam, nullptr);                 // view frustum + view-projection (cam+0x180) rebuilt
    g_preview_xbox = false;
}
static void __fastcall build_frustum(void *cam, void *edx)
{
    ((CameraFn)0x1AB030)(cam, edx);                     // Camera_BuildViewFrustum
    BYTE *c = (BYTE *)cam;
    if (cam != S2D_CAMERA && c[0x286] && c[0x287]) {
        const int *rc = (const int *)(c + 0x25C);       // x, y, w, h in screen pixels
        if (rc[2] <= 0 || rc[3] <= 0)
            return;
        float n = *(float *)(c + 0x274), far_ = *(float *)(c + 0x278);
        float t = tanf(*(float *)(c + 0xA0) * 0.5f) * n;
        float r = (rc[3] * 480.0f / g_game_res_h) / (rc[2] * 640.0f / g_game_res_w);   // the box's H/W at 640x480
        float hh = r >= 0.75f ? r * t : 0.75f * t, hw = g_preview_xbox ? hh / r : hh * rc[2] / rc[3];
        *(float *)(c + 0x26C) = g_preview_xbox ? r : (float)rc[3] / rc[2];
        *(float *)(c + 0x27C) = hw;
        *(float *)(c + 0x280) = hh;
        ((ProjectionFn)0x1BC5A0)(-hw, hw, -hh, hh, n, far_, c + 0xF0);
        return;
    }
    if (cam != S2D_CAMERA)
        return;
    float n = *(float *)(c + 0x274), far_ = *(float *)(c + 0x278);
    float hw = tanf(*(float *)(c + 0xA0) * 0.5f) * n, hh = hw * 0.75f;
    *(float *)(c + 0x26C) = 0.75f;                      // H/W
    *(float *)(c + 0x27C) = hw;
    *(float *)(c + 0x280) = hh;
    ((ProjectionFn)0x1BC5A0)(-hw, hw, -hh, hh, n, far_, c + 0xF0);
}

// FX_Render2d's Camera_Activate(s2dCamera): force a full update every time (a netplay sync may overwrite it).
bool d3d_trace_frame();
static void __fastcall s2d_activate(void *cam, void *edx, int force)
{
    if (d3d_trace_frame())
        port_log("order: ---- 2D camera activate\n");
    ((BYTE *)cam)[0x258] = 0;
    ((CameraActivateFn)0x1AC960)(cam, edx, force);      // Camera_Activate
}

// FX::Fire2d (0x86F00) places 2D emitters using the screen H/W at 0x4C96D0; point its operand at a constant 0.75 so
// emitters stay on the 4:3 UI.
static const float k_fire2d_hw = 0.75f;
static const DWORD FIRE2D_HW_OPERAND = 0x087089;

typedef void(__cdecl *FxRenderFn)(int arg);
bool d3d_trace_frame();
// fx_Render with sys_aspect at 4/3.
static void __cdecl s2d_fx_render(int arg)
{
    if (d3d_trace_frame())
        port_log("order: ---- 2D fx_render\n");
    float *sys_aspect = (float *)0x4C96CC, saved = *sys_aspect;
    *sys_aspect = 4.0f / 3.0f;
    ((FxRenderFn)0x1AF8E0)(arg);
    *sys_aspect = saved;
}

// Movies: MoviePlay builds a 640x480 quad (0x1D5D40); scale its four vertices to the frame afterwards.
typedef void(__fastcall *MovieQuadFn)(void *self, void *edx, void *verts, int w, int h);
static void __fastcall movie_quad(void *self, void *edx, void *verts, int w, int h)
{
    ((MovieQuadFn)0x1D5D40)(self, edx, verts, w, h);
    float sx = g_game_res_w / 640.0f, sy = g_game_res_h / 480.0f;
    for (int i = 0; i < 4; i++) {
        float *v = (float *)((BYTE *)self + 0xEC + i * 0x18);
        v[0] = (v[0] + 0.5f) * sx - 0.5f;
        v[1] = (v[1] + 0.5f) * sy - 0.5f;
    }
}

// Repoint the E8 call at `site` (expected to call expect_target) to fn.
static bool redirect_call(DWORD site, DWORD expect_target, void *fn, const char *what)
{
    BYTE *p = (BYTE *)site;
    if (p[0] != 0xE8 || site + 5 + *(int32_t *)(p + 1) != expect_target) {
        port_log("video: %s - unexpected call at %06X, not hooked\n", what, site);
        return false;
    }
    *(int32_t *)(p + 1) = (int32_t)((DWORD)fn - (site + 5));
    return true;
}

// Camera viewport: full-screen cameras (+0x286 = 0) keep their pixel viewport at +0x25C. After a netplay state sync
// it holds the host's screen size, so reset it to this machine's screen before every apply (0x1ABFE0).
typedef void(__fastcall *CameraApplyFn)(void *cam, void *edx, int arg);
static void __fastcall camera_apply(BYTE *cam, void *edx, int arg)
{
    if (!cam[0x286]) {
        int *r = (int *)(cam + 0x25C);
        int w = *(const int *)0x37FD38, h = *(const int *)0x37FD3C;  // g_ScreenWidth / Height (machine-local)
        if (w > 0 && h > 0 && (r[0] || r[1] || r[2] != w || r[3] != h)) {
            static int logged;
            if (logged++ < 10)
                port_log("video: camera %p viewport %d,%d %dx%d -> this screen %dx%d\n", cam, r[0], r[1], r[2], r[3], w, h);
            r[0] = 0, r[1] = 0, r[2] = w, r[3] = h;
        }
    }
    ((CameraApplyFn)0x1ABFE0)(cam, edx, arg);
}

// Route Camera_Activate's tail jump (0x1AC974) through camera_apply.
static void install_camera_apply()
{
    BYTE *p = (BYTE *)0x1AC974;
    if (p[0] != 0xE9 || 0x1AC974 + 5 + *(int32_t *)(p + 1) != 0x1ABFE0) {
        port_log("video: camera apply jump at 1AC974 unexpected - viewport fix not installed\n");
        return;
    }
    *(int32_t *)(p + 1) = (int32_t)((DWORD)camera_apply - (0x1AC974 + 5));
}

// [diagnostic] gfx_SetViewport (0x1BCA50, cdecl x, y, w, h in screen pixels, y from the bottom): each distinct
// sub-screen viewport (the 3D character previews of the school / shop screens) is logged once.
static void __cdecl note_viewport(const int *a)
{
    static int seen[16][4], n;
    int w = *(const int *)0x37FD38, h = *(const int *)0x37FD3C;
    if (w <= 0 || h <= 0 || (a[0] == 0 && a[1] == 0 && a[2] == w && a[3] == h))
        return;
    if (n >= 16)
        return;
    for (int i = 0; i < n; i++)
        if (!memcmp(seen[i], a, sizeof seen[i]))
            return;
    memcpy(seen[n++], a, sizeof seen[0]);
    port_log("video: viewport %d,%d %dx%d on a %dx%d screen\n", a[0], a[1], a[2], a[3], w, h);
}

static __declspec(naked) void set_viewport_hook()
{
    __asm {
        pushad
        lea eax, [esp + 36]                             // the caller's arguments (above pushad + return address)
        push eax
        call note_viewport
        add esp, 4
        popad
        mov eax, dword ptr ds:[0x37FFF4]                // displaced first instruction
        push 0x1BCA55
        ret
    }
}

static void install_viewport_log()
{
    static const BYTE expect[5] = {0xA1, 0xF4, 0xFF, 0x37, 0x00};   // mov eax, [0x37FFF4]
    BYTE *p = (BYTE *)0x1BCA50;
    if (memcmp(p, expect, 5)) {
        port_log("video: gfx_SetViewport at 1BCA50 unexpected - viewport log off\n");
        return;
    }
    p[0] = 0xE9;
    *(int32_t *)(p + 1) = (int32_t)((DWORD)set_viewport_hook - (0x1BCA50 + 5));
}

// gfx_SetViewport (0x1BCA50) and gfx_SetScissor (0x1BD090) skip the D3D call when the rect equals the last one,
// remembered in .data (0x37FFF4.., 0x37FFE4..). A netplay state sync copies the host's .data, so after one the
// remembered rect can differ from what this machine's D3D has - a menu's full-screen scissor reset is then skipped
// and the next frames' background stays clipped to the last panel. Always pass the rect on.
static void install_rect_cache_bypass()
{
    BYTE *vp = (BYTE *)0x1BCA68, *sc = (BYTE *)0x1BD0BD;
    static const BYTE vp_expect[2] = {0x75, 0x18};                          // jne 0x1BCA82 (rect differs)
    static const BYTE sc_expect[6] = {0x3B, 0x05, 0xE4, 0xFF, 0x37, 0x00};  // cmp eax, [0x37FFE4]
    if (memcmp(vp, vp_expect, 2) || memcmp(sc, sc_expect, 6)) {
        port_log("video: viewport / scissor wrappers unexpected - rect cache left on\n");
        return;
    }
    vp[0] = 0xEB;                                       // jmp 0x1BCA82
    static const BYTE sc_jmp[6] = {0xEB, 0x1E, 0x90, 0x90, 0x90, 0x90};     // jmp 0x1BD0DD
    memcpy(sc, sc_jmp, 6);
}

// Camera view-projection (cam+0x180, built in 0x1ABD90; Camera_Project 0x1AC290 and the battle HUD - unit markers
// 0x8C830, health bars - place things with it): the projection's x / y scales are multiplied by the screen scale
// sys_SetScreenDimensions (0x1CCD30) keeps at 0x4C96E4 / 0x4C96E0 - (W/H) * 3/4 across on a wide screen. The camera
// projection is already widened here (Hor+), so that applied the width twice and every marker sat W/H / (4/3) times
// too far from the centre. Build the matrix from the camera projection as is (both scales 1, as at 640x480).
static const float k_one = 1.0f;
static void install_view_projection_scale()
{
    struct { DWORD at; const char *code; DWORD old; } ops[] = {
        {0x1ABF54, "\xF3\x0F\x10\x05", 0x4C96E4},     // movss xmm0, [screen scale x]
        {0x1ABF62, "\xF3\x0F\x10\x0D", 0x4C96E0},     // movss xmm1, [screen scale y]
    };
    for (auto &o : ops)
        if (memcmp((BYTE *)o.at, o.code, 4) || *(DWORD *)(o.at + 4) != o.old) {
            port_log("video: camera view-projection code at %06X unexpected - HUD markers keep the screen scale\n", o.at);
            return;
        }
    for (auto &o : ops)
        *(const float **)(o.at + 4) = &k_one;
}

// Cutscene letterbox bars and screen fades: LetterBox's draw (0x183C20, called once a frame from sys_Update 0x1CD41C)
// pushes three clip-space quads straight to the GPU (0x1C25F0): top bar (-1,-1)-(1,h-1), bottom bar (-1,1-h)-(1,1)
// and the fade fill (-1,-1)-(1,1). Drawn before the TAA resolve, they took the 3D sub-pixel jitter: the bars' inner
// edges shimmered and the outer edges came off the screen edge, uncovering column 0 / row 0 on alternate frames
// (and column 0 of the bottom bar on every frame). The TAA image is now resolved first, so the bars are drawn as
// 2D, and every +-1.0 screen-edge coordinate becomes +-1.02 (clipped away), so no offset can uncover an edge.
static __declspec(naked) void letterbox_draw()
{
    __asm {
        pushad
        call d3d_taa_before_final                       // resolve the 3D image now (no-op without TAA / 3D)
        popad
        push 0x183C20
        ret
    }
}

static void install_letterbox_fix()
{
    static const DWORD sites[] = {0x183D6F, 0x183D74, 0x183D79, 0x183D94, 0x183D99, 0x183DA4,
                                  0x183DF7, 0x183DFC, 0x183E01, 0x183E06};
    const DWORD one = 0x3F800000, minus_one = 0xBF800000;
    for (DWORD s : sites) {
        DWORD v = *(const DWORD *)(s + 1);
        if (*(const BYTE *)s != 0x68 || (v != one && v != minus_one)) {
            port_log("video: letterbox draw at %06X unexpected - bar edges not widened\n", s);
            return;
        }
    }
    const float wide = 1.02f;
    for (DWORD s : sites) {
        float f = *(const DWORD *)(s + 1) == one ? wide : -wide;
        memcpy((BYTE *)s + 1, &f, 4);
    }
    redirect_call(0x1CD41C, 0x183C20, (void *)letterbox_draw, "letterbox TAA resolve");
}

// Credits (draw 0xFA860): config\gladius.crd places each line in 640x480 pixels and the draw scales them by
// 2 / sys screen size (0x4C96EC width, 0x4C96E8 height) while the text scale is fixed - at a bigger resolution the lines
// close up and overlap. Its three reads (CVTSI2SS xmm, [disp32]) take the retail 640 / 480 instead.
static void install_credits_fix()
{
    static const int k_w = 640, k_h = 480;
    static const struct { DWORD at, from; const int *to; } reads[] = {
        {0xFA87E, 0x4C96EC, &k_w}, {0xFA892, 0x4C96E8, &k_h}, {0xFA9A9, 0x4C96EC, &k_w}};
    for (auto &r : reads)
        if (memcmp((const void *)r.at, "\xF3\x0F\x2A", 3) || *(const DWORD *)(r.at + 4) != r.from) {
            port_log("video: credits draw at %06X unexpected - line spacing left at screen size\n", r.at);
            return;
        }
    for (auto &r : reads)
        *(const int **)(r.at + 4) = r.to;
}

// Offsets authored in 640x480 pixels but divided by the real screen size (same CVTSI2SS xmm, [disp32] reads as the
// credits): at a bigger resolution they shrink to a pixel or less while the text around them scales up.
//   0x6F270 / 0x6F284    menu / HUD text drop shadow (2 / W, 4 / H): hugged the glyphs, text looked flat
//   0x1C157D / 0x1C158C  floating world text (damage numbers) outline (2 / W, 2 / H): a hairline (its viewport reads
//                        0x1C155F / 0x1C1564 just before need the real size and are left alone)
//   0x19327D / 0x193294  LOADING text bevel (+-1.5 / W, +-1.5 / H): the three-colour emboss disappeared
//   0x163B43 / 0x163B67  swing-meter test banner (H * 0.5, W * 0.1 as a 640x448 position): drawn off-screen
static void install_ui_offset_fix()
{
    static const int k_w = 640, k_h = 480;
    static const struct { DWORD at, from; const int *to; } reads[] = {
        {0x6F270, 0x4C96EC, &k_w},  {0x6F284, 0x4C96E8, &k_h},  {0x1C157D, 0x4C96EC, &k_w}, {0x1C158C, 0x4C96E8, &k_h},
        {0x19327D, 0x4C96EC, &k_w}, {0x193294, 0x4C96E8, &k_h}, {0x163B43, 0x4C96E8, &k_h}, {0x163B67, 0x4C96EC, &k_w}};
    for (auto &r : reads)
        if (memcmp((const void *)r.at, "\xF3\x0F\x2A", 3) || *(const DWORD *)(r.at + 4) != r.from) {
            port_log("video: UI offset read at %06X unexpected - offsets left at screen size\n", r.at);
            return;
        }
    for (auto &r : reads)
        *(const int **)(r.at + 4) = r.to;
}

// Talk boxes (0xBF060, thiscall box, float *x, float *y in 640x448 UI units): the position goes to screen pixels, the
// safe-area clamp 0x1EB440 (fractions of the screen size), and with the letterbox up a clamp to y 67.2 .. 380.8 - the
// bars' edges in 480 lines - then back. At 1080 lines those limits are the top third of the frame, so boxes near the
// bottom were pushed up under the top bar (cut off). The call runs with the screen size held at 640x480: the result is
// a UI position, so it comes out as on the Xbox at any resolution.
typedef void(__fastcall *TalkBoxPlaceFn)(void *box, void *edx, float *x, float *y);
static void __fastcall talkbox_place(void *box, void *edx, float *x, float *y)
{
    int *w = (int *)0x4C96EC, *h = (int *)0x4C96E8, sw = *w, sh = *h;
    *w = 640, *h = 480;
    ((TalkBoxPlaceFn)0xBF060)(box, edx, x, y);
    *w = sw, *h = sh;
}
static void install_talkbox_fix()
{
    for (DWORD site : {0x29409u, 0xC2669u, 0xBF300u, 0xBF310u, 0xBF202u})
        redirect_call(site, 0xBF060, (void *)talkbox_place, "talk box placement");
}

#if !PORT_RELEASE
// [diagnostic] emitter fires: FX's name lookup (0x867F0, cdecl name) is the first call of every FX::Fire* variant;
// its spawn (0x86D80, thiscall pos, matrix) follows. Log name, variant (lookup's return address) and position.
static const char *g_fx_name;
static DWORD g_fx_site;
static int g_fx_logs;
typedef int(__cdecl *FxLookupFn)(const char *name);
static int __cdecl fx_lookup_log(const char *name)
{
    g_fx_name = name;
    g_fx_site = (DWORD)_ReturnAddress() - 5;
    static char last_name[64];
    static DWORD last_site;
    const char *nm = name ? name : "";
    if ((strncmp(nm, last_name, 63) || g_fx_site != last_site) && g_fx_logs < 400) {   // every lookup, repeats folded
        g_fx_logs++;
        strncpy(last_name, nm, 63), last_site = g_fx_site;
        port_log("fx lookup: '%s' at %06X\n", name ? name : "", g_fx_site);
    }
    return ((FxLookupFn)0x867F0)(name);
}
typedef int(__fastcall *FxSpawnFn)(void *h, void *edx, const float *pos, const void *m);
static int __fastcall fx_spawn_log(void *h, void *edx, const float *pos, const void *m)
{
    if (g_fx_logs < 400) {
        g_fx_logs++;
        const char *v = g_fx_site == 0x86F30 ? "Fire2d" : g_fx_site == 0x871A0 ? "FireOnActor" :
                        g_fx_site == 0x8734E ? "FireAtPos" : g_fx_site == 0x874AE ? "FireAtMatrix" : "?";
        port_log("fx fire: '%s' %s (lookup %06X) pos %.2f %.2f %.2f matrix %p\n", g_fx_name ? g_fx_name : "",
                 v, g_fx_site, pos ? pos[0] : 0, pos ? pos[1] : 0, pos ? pos[2] : 0, m);
    }
    return ((FxSpawnFn)0x86D80)(h, edx, pos, m);
}
typedef int(__fastcall *FxSpawnMatFn)(void *h, void *edx, const float *m);
static const float *g_fx_mat;
static DWORD g_fx_seq_start;
static int g_fx_seq_n;
void port_screenshot(const char *path);                  // d3d_core.cpp
void d3d_trace_at(DWORD frame, DWORD count);                         // d3d_core.cpp
static int g_fx_mat_frames;
static int __fastcall fx_spawn_mat_log(void *h, void *edx, const float *m)   // FX::FireOnMatrix's spawn (0x86DE0)
{
    if (g_fx_logs < 400 && m) {
        g_fx_logs++;
        port_log("fx fire: '%s' FireOnMatrix rows %.2f %.2f %.2f %.2f | %.2f %.2f %.2f %.2f | %.2f %.2f %.2f %.2f | "
                 "%.2f %.2f %.2f %.2f\n", g_fx_name ? g_fx_name : "", m[0], m[1], m[2], m[3], m[4], m[5], m[6], m[7],
                 m[8], m[9], m[10], m[11], m[12], m[13], m[14], m[15]);
    }
    g_fx_mat = m, g_fx_mat_frames = 90;
    if (g_fx_name && !strncmp(g_fx_name, "equip ", 6) && g_fx_seq_n < 4) {   // frame-by-frame record (0: off) of the burst
        g_fx_seq_n++;
        g_fx_seq_start = g_d3d.frame;
        port_log("fx fire: recording frames %u.. (equip burst %d)\n", g_d3d.frame + 1, g_fx_seq_n);
    }
    return ((FxSpawnMatFn)0x86DE0)(h, edx, m);
}
// [diagnostic] the last FireOnMatrix matrix, its translation logged for 90 frames after the fire (called per frame)
void port_fx_mat_watch()
{
    static DWORD seq_last;                              // burst record: trace + screenshot frames 1..10 after the fire
    DWORD k = g_d3d.frame - g_fx_seq_start;
    if (g_fx_seq_start && k >= 2 && k <= 4 && g_d3d.frame != seq_last && false) {   // off: the trace stalls the burst
        seq_last = g_d3d.frame;
        char path[MAX_PATH];
        GetModuleFileNameA(nullptr, path, MAX_PATH);
        _snprintf(strrchr(path, 0x5C) + 1, 64, "capture/fxseq_%d_%02u.bmp", g_fx_seq_n, k);
        port_screenshot(path);
        port_log("fx seq: equip %d frame +%u = frame %u\n", g_fx_seq_n, k, g_d3d.frame);
    }
    if (g_fx_mat_frames <= 0 || !g_fx_mat)
        return;
    g_fx_mat_frames--;
    if (g_fx_mat_frames >= 70)                          // the frame times right after the fire (clamped at 0.2 s)
        port_log("fx matrix: frame %d after the fire, RealDelta %.4f\n", 89 - g_fx_mat_frames,
                 *(volatile float *)0x49C214);
    const float *m = g_fx_mat;
    static float last[16];
    __try {                                             // the matrix may belong to a freed model
        if (!memcmp(last, m, sizeof last))
            return;
    } __except (1) {
        port_log("fx matrix %p unreadable\n", m);
        g_fx_mat_frames = 0;
        return;
    }
    {
        memcpy(last, m, sizeof last);
        port_log("fx matrix %p (%d frames left): %.2f %.2f %.2f %.2f | %.2f %.2f %.2f %.2f | %.2f %.2f %.2f %.2f | "
                 "%.2f %.2f %.2f %.2f\n", m, g_fx_mat_frames, m[0], m[1], m[2], m[3], m[4], m[5], m[6], m[7], m[8],
                 m[9], m[10], m[11], m[12], m[13], m[14], m[15]);
    }
}
static void install_fx_fire_log()
{
    redirect_call(0x87706, 0x86DE0, (void *)fx_spawn_mat_log, "fx fire log (matrix spawn)");   // FX::FireOnMatrix
    static const DWORD lookups[] = {0x882EF, 0x881DD, 0x87A20, 0x871A0, 0x86EAE, 0x86F30, 0x8798E, 0x87FBD,
                                    0x8734E, 0x86EDE, 0x874AE, 0x8760E};
    for (DWORD s : lookups)
        redirect_call(s, 0x867F0, (void *)fx_lookup_log, "fx fire log (lookup)");
    for (DWORD s : {0x872A2u, 0x870D2u, 0x87448u})
        redirect_call(s, 0x86D80, (void *)fx_spawn_log, "fx fire log (spawn)");
}
#endif

// Apply [video] Resolution / UiMode / UiAspect and install the 2D, particle and movie hooks.
void port_game_resolution(const char *ini)
{
    install_camera_apply();                             // also at 640x480: a netplay host may run another size
    install_viewport_log();
    install_rect_cache_bypass();
    install_view_projection_scale();
    install_letterbox_fix();
    install_credits_fix();
    install_talkbox_fix();
    install_ui_offset_fix();
#if !PORT_RELEASE
    install_fx_fire_log();
#endif
    char val[32];
    GetPrivateProfileStringA("video", "Resolution", "640x480", val, sizeof val, ini);
    UINT w, h;
    if (!parse_res(val, &w, &h)) {
        port_log("video: Resolution '%s' not understood - 640x480\n", val);
        return;
    }
    if (w == 640 && h == 480)
        return;
    int bad = 0;
    for (const auto &s : INT_SITES)
        if (*(const WORD *)s.addr != s.retail || *(const WORD *)(s.addr + 2) != 0) {
            port_log("video: resolution site %06X (%s) has unexpected bytes %08X - resolution NOT changed\n", s.addr,
                     s.note, *(const DWORD *)s.addr);
            bad++;
        }
    if (*(const float *)VP_HEIGHT_F != 480.0f || *(const float *)VP_WIDTH_F != 640.0f) {
        port_log("video: viewport-constant floats at %06X / %06X unexpected - resolution NOT changed\n", VP_HEIGHT_F,
                 VP_WIDTH_F);
        bad++;
    }
    if (bad)
        return;
    // UiMode = fill (2D stretched over the frame) | center (pillarbox at UiAspect).
    char mode[16], asp[16];
    GetPrivateProfileStringA("video", "UiMode", "fill", mode, sizeof mode, ini);
    GetPrivateProfileStringA("video", "UiAspect", "4:3", asp, sizeof asp, ini);
    float ratio = !strcmp(asp, "16:9") ? 16.0f / 9 : !strcmp(asp, "21:9") ? 21.0f / 9 : 4.0f / 3;
    if (!_stricmp(mode, "center")) {
        UINT cw = (UINT)(h * ratio + 0.5f);
        if (cw < w) w = cw;
    }
    for (const auto &s : INT_SITES)
        *(WORD *)s.addr = (WORD)(s.what == 'W' ? w : h);
    *(float *)VP_WIDTH_F = (float)w;
    *(float *)VP_HEIGHT_F = (float)h;
    g_game_res_w = w;
    g_game_res_h = h;
    bool fx = redirect_call(0x851DE, 0x1AC960, (void *)s2d_activate, "2D menu particles (FX_Render2d)");
    for (DWORD site : BUILD_FRUSTUM_CALLS)
        fx = fx && redirect_call(site, 0x1AB030, (void *)build_frustum, "2D menu particles (frustum)");
    fx = fx && redirect_call(0x851EF, 0x1AF8E0, (void *)s2d_fx_render, "2D menu particles (fx_Render)");
    // The second 2D layer (0x85160, a render callback: Fire2d emitters fired without the 'front' flag, e.g. the 'menu'
    // shimmer) draws through s2dCamera as well; it rendered with the wide sys_aspect.
    fx = fx && redirect_call(0x85198, 0x1AC960, (void *)s2d_activate, "2D menu particles, back layer (activate)");
    g_s2d_back_aspect = fx;                             // its fx_Render call is d3d_render.cpp's (fx_render_back)
    if (fx && *(const DWORD *)FIRE2D_HW_OPERAND == 0x4C96D0)
        *(const float **)FIRE2D_HW_OPERAND = &k_fire2d_hw;
    else if (fx)
        port_log("video: FX::Fire2d H/W operand at %06X unexpected - 2D emitters not remapped\n", FIRE2D_HW_OPERAND);
    redirect_call(0x1D61E2, 0x1D5D40, (void *)movie_quad, "movie quad");
    redirect_call(0x1D668E, 0x1D5D40, (void *)movie_quad, "movie quad");
    port_log("video: game resolution %ux%u (%d sites + viewport constants; was 640x480), UiMode %s%s\n", w, h,
             (int)(sizeof INT_SITES / sizeof INT_SITES[0]), mode, fx ? ", 2D particles at 4:3" : "");
}
