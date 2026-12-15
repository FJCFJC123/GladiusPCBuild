// Dog scripts at 60 steps a second, whatever the display refresh.
//
// The scripts were written for the Xbox's one script step per 60 Hz frame: loops count frames (`delay += 1`, league
// idle `60 * 180`) and scale steps with `k * gb.mTimeDelta`, which truncates to a whole number when k is an int
// (scene04v_battle.scb: `angle -= 90 * gb.mTimeDelta` is 1 a step at 60 Hz, 0 above 90 Hz -> the Valens spin stalls).
// The port runs one game frame per display refresh, so every script stepped 2-4x as often.
//
// A script steps when C++ calls ScriptableObject::MultitaskExecute (0x186E40) on it, or when Dog::Script::Update
// (0x1C6EE0) resumes it (every script whose run flag +0x1C8 is set). The per-frame callers below are redirected
// through a gate that lets them through 60 times a second; on other frames they return without running the script,
// with the DogVal a yielded script returns ({0x4002, Script+0x1B4}; no caller reads it). One-shot calls (OnInit loops,
// death scripts, moods) are not touched. Input: scripts read only the pressed-this-frame mask (sInputSys+0x20), so
// presses on skipped frames are held and shown to the next step. gb.mTimeDelta (0x393D04) is the step's time.
// Netplay pins the frame time to 1/60, so there every frame is a step.
//
// [debug] ScriptTick=0 turns the gate off (retail behaviour: one step per frame). ScriptTickLog=1 logs steps/frames.
#include "port.h"
#include <stdint.h>
#include <string.h>

namespace {

struct DogVal { uint32_t type, value; };

// time_Update (0x18EC20) state and the script globals copy
volatile float &time_RealDelta = *(float *)0x49C214;
volatile float &time_speed = *(float *)0x37FA90;
volatile int32_t &time_OverrideEnabled = *(int32_t *)0x49C2B4;
volatile float &time_DeltaOverride = *(float *)0x49C2B0;
volatile float &gb_mTimeDelta = *(float *)0x393D04;        // Globals member read by scripts as gb.mTimeDelta
uint32_t *const input_pressed = (uint32_t *)(0x3AD658 + 0x20);   // sInputSys pressed-this-frame mask, 4 pads

const float STEP = 1.0f / 60.0f, MAX_DELTA = 0.2f;          // 0.2 = time_Update's clamp (0x33BB90)

uint32_t g_frame, g_decided = ~0u;                          // present count; frame the tick decision was made for
bool g_tick;                                                // this frame is a script step
float g_acc;                                                // real time owed to the 60 Hz step clock
float g_step_dt = STEP;                                     // gb.mTimeDelta for steps
uint32_t g_latched[4];                                      // presses seen on frames without a step
uint32_t g_shown[4];                                        // input_pressed before the latch was ORed in
int g_depth;                                                // gated calls in progress (latch applied once)
bool g_log;
uint32_t g_log_frames, g_log_steps, g_log_t0;

void decide()
{
    if (g_decided == g_frame) return;
    bool was_tick = g_tick;
    g_decided = g_frame;
    float dt = time_RealDelta;
    if (!(dt >= 0.0f) || dt > 1.0f) dt = STEP;              // first frame / long stall: count it as one step
    if (was_tick) memset(g_latched, 0, sizeof g_latched);
    g_acc += dt;
    g_tick = g_acc >= STEP * 0.75f;                         // jitter at 60 Hz must not drop a step
    if (g_tick) {
        g_acc -= STEP;
        if (g_acc > STEP) g_acc = STEP;                     // below 60 fps: one step a frame, no catch-up burst
        float step_real = dt > STEP ? dt : STEP;            // what the Xbox's frame time would have been
        float d = (time_OverrideEnabled ? time_DeltaOverride : step_real) * time_speed;
        g_step_dt = d > MAX_DELTA ? MAX_DELTA : d;
        gb_mTimeDelta = g_step_dt;                          // scripts stepped in GameControl::Handle read it now
        g_log_steps++;
    } else {
        if (g_acc < -STEP) g_acc = -STEP;
        for (int i = 0; i < 4; i++) g_latched[i] |= input_pressed[i];
    }
    if (g_log) {
        g_log_frames++;
        DWORD now = GetTickCount();
        if (!g_log_t0) g_log_t0 = now;
        if (now - g_log_t0 >= 5000) {
            port_log("dog: script tick %u steps / %u frames in %.1f s (%.1f steps/s, step dt %.4f)\n", g_log_steps,
                     g_log_frames, (now - g_log_t0) / 1000.0, g_log_steps * 1000.0 / (now - g_log_t0), g_step_dt);
            g_log_t0 = now, g_log_frames = g_log_steps = 0;
        }
    }
}

void latch_on()
{
    if (g_depth++) return;
    for (int i = 0; i < 4; i++) {
        g_shown[i] = input_pressed[i];
        input_pressed[i] |= g_latched[i];
    }
}

void latch_off()
{
    if (--g_depth) return;
    for (int i = 0; i < 4; i++) input_pressed[i] = g_shown[i];
}

// ScriptableObject::MultitaskExecute / BlockingExecute: cdecl (this, DogVal *ret, const char *fn, functor, argc, ...).
// The gated callers pass no script arguments; three spare dwords are forwarded anyway.
typedef DogVal *(__cdecl *ExecFn)(void *obj, DogVal *ret, const char *fn, void *cb, uint32_t argc, uint32_t a0,
                                  uint32_t a1, uint32_t a2);
const ExecFn MultitaskExecute = (ExecFn)0x186E40, BlockingExecute = (ExecFn)0x186EF0;

DogVal *__cdecl gated_multitask(void *obj, DogVal *ret, const char *fn, void *cb, uint32_t argc, uint32_t a0,
                                uint32_t a1, uint32_t a2)
{
    decide();
    if (!g_tick) {
        const BYTE *script = *(BYTE *const *)((BYTE *)obj + 8);
        ret->type = script ? 0x4002 : 0x1000;               // "still running" (Script_DoRun) / "no script"
        ret->value = script ? *(const uint32_t *)(script + 0x1B4) : 0;
        return ret;
    }
    latch_on();
    DogVal *r = MultitaskExecute(obj, ret, fn, cb, argc, a0, a1, a2);
    latch_off();
    return r;
}

// GameControl::Handle's per-frame gameflow function (Xbox runs it with BlockingExecute at 0x20F52)
DogVal *__cdecl gated_blocking(void *obj, DogVal *ret, const char *fn, void *cb, uint32_t argc, uint32_t a0,
                               uint32_t a1, uint32_t a2)
{
    decide();
    if (!g_tick) {
        ret->type = ret->value = 0;                         // what a finished, value-less function returns
        return ret;
    }
    latch_on();
    DogVal *r = BlockingExecute(obj, ret, fn, cb, argc, a0, a1, a2);
    latch_off();
    return r;
}

// Dog::Script::Update(float) from the main loop (0x6E3BE): resumes forked and auto-resumed scripts
void __cdecl gated_script_update(float t)
{
    decide();
    if (!g_tick) return;
    latch_on();
    ((void(__cdecl *)(float))0x1C6EE0)(t);
    latch_off();
}

// Globals::Update (0x28C20 from 0x6E17A) copies the frame's time_delta into gb.mTimeDelta; scripts get the step's
void __cdecl globals_update()
{
    decide();
    ((void(__cdecl *)())0x28C20)();
    gb_mTimeDelta = g_step_dt;
}

bool is_call(uint32_t at, uint32_t target)
{
    BYTE *p = (BYTE *)at;
    if (p[0] != 0xE8 || at + 5 + *(int32_t *)(p + 1) != target) {
        port_log("dog: unexpected call at %06X - script tick not installed\n", at);
        return false;
    }
    return true;
}

void patch(uint32_t at, void *fn)
{
    DWORD old;
    VirtualProtect((void *)at, 5, PAGE_EXECUTE_READWRITE, &old);
    *(int32_t *)(at + 1) = (int32_t)((uint32_t)fn - (at + 5));
    VirtualProtect((void *)at, 5, old, &old);
    FlushInstructionCache(GetCurrentProcess(), (void *)at, 5);
}

// Per-frame script callers (call sites of ScriptableObject::MultitaskExecute). Protius names in brackets.
const uint32_t k_multitask_sites[] = {
    0x020F0B,   // GameControl::Handle: GameFlowQuests OnUpdate
    0x03CDD1,   // ScriptedCutScene::Update
    0x04DC02,   // WorldProp::Update (per prop)
    0x0EF60E,   // WorldEntity::Update (per entity)
    0x0F081E,   // WorldDude::Update (hero)
    0x0F98B9,   // WorldMap::Update
    0x159264,   // SchoolState::HandleState
    0x160EED,   // ShopState::HandleState
    0x14185A,   // LeagueState::HandleState (league office)
    0x116CEC,   // state 0xB (Xbox only, pre-battle formation; league office)
    0x1046A8,   // TownState::HandleState
    0x0571D7,   // Battle::CallScriptFunction: OnExecBattleCameraIntro
    0x05726F,   // Battle::CallScriptFunction: OnExecBattle
    0x080A72,   // KeroIssueOrders: unit OnExecOverride (Xbox only)
    0x07C106,   // KeroAICallScript: AI unit orders
    0x0D4C59,   // UnitListDrawMeshes: per-unit draw script (never set in retail)
};

}  // namespace

// Called once a frame from d3d_present: the next tick decision belongs to a new frame. With ScriptTickLog=1 it also
// times scripted camera spins (battle.SetCameraFreeSpin sets byte 0x39D855). The scene04v spin includes Valens'
// support skill (the battle script only steps in some battle phases): ~5.2 s at 60 fps; it must match at any rate.
void port_dog_frame()
{
    g_frame++;
    if (!g_log) return;
    static bool spinning;
    static DWORD spin_ms, spin_steps, spin_frames;
    static uint32_t steps_total;
    steps_total += g_tick && g_decided == g_frame - 1;      // the frame just presented was a step
    bool on = *(volatile uint8_t *)0x39D855 != 0;
    if (on && !spinning) {
        spin_ms = port_test_ms(), spin_steps = steps_total, spin_frames = g_frame;
        port_log("dog: camera free spin started at %.2f s\n", spin_ms / 1000.0);
    } else if (!on && spinning) {
        port_log("dog: camera free spin %.2f s, %u script steps, %u frames\n",
                 (port_test_ms() - spin_ms) / 1000.0, steps_total - spin_steps, g_frame - spin_frames);
    } else if (on) {                                        // a stalled spin (ScriptTick=0 at high refresh) still reports
        static DWORD last_report;
        DWORD now = port_test_ms();
        if (now - spin_ms >= 10000 && now - last_report >= 10000) {
            last_report = now;
            port_log("dog: camera free spin still running after %.0f s (spin frames %u in %.1f s)\n",
                     (now - spin_ms) / 1000.0, g_frame - spin_frames, (now - spin_ms) / 1000.0);
        }
    }
    spinning = on;
}

void port_dog_fixes_init(const char *ini)
{
    g_log = GetPrivateProfileIntA("debug", "ScriptTickLog", 0, ini) != 0;   // spin timing also with the tick off
    if (!GetPrivateProfileIntA("debug", "ScriptTick", 1, ini)) {
        port_log("dog: 60 Hz script tick off (ScriptTick=0) - scripts step once per frame\n");
        return;
    }
    bool ok = is_call(0x20F52, 0x186EF0) && is_call(0x6E3BE, 0x1C6EE0) && is_call(0x6E17A, 0x28C20);
    for (uint32_t at : k_multitask_sites) ok = ok && is_call(at, 0x186E40);
    if (!ok) return;                                        // all or nothing: a partial gate would split steps
    for (uint32_t at : k_multitask_sites) patch(at, (void *)gated_multitask);
    patch(0x20F52, (void *)gated_blocking);
    patch(0x6E3BE, (void *)gated_script_update);
    patch(0x6E17A, (void *)globals_update);
    port_log("dog: scripts step at 60 Hz (%u per-frame callers + Dog::Script::Update gated)\n",
             (unsigned)(sizeof k_multitask_sites / sizeof k_multitask_sites[0]) + 1);
}

void port_dog_fixes_on_state_load()                      // savestate load: no step debt or held presses carry over
{
    g_acc = 0;
    memset(g_latched, 0, sizeof g_latched);
}
