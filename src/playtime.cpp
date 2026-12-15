// Play-time tracker: how long this player has played, kept in playtime.ini in the save folder (next to U\), one
// section per player name ([net] name, the computer name by default - the same name netplay shows). Buckets:
//   Menus        towns, world map, school, shops, main menu, cutscenes - everything that is not a battle
//   Campaign     campaign battles                   LocalVersus  local versus battles
//   Online       online versus (the whole session, lobby included)    Editor  the level editor
// plus Total, Sessions and First / Last (unix seconds). The window title shows Total (port_playtime_title).
// Counted in real time (not the game clock, which savestate loads move), a frame gap over 2 s (system sleep, a
// debugger, a long load hitch) counts as 2 s. The file is written every 30 s and when the game is closed; it is
// local and editable, so it is a personal record, not a leaderboard source (that has to come from the relay).
#include "port.h"
#include "gladiusnet_api.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

int port_play_mode();                                   // discord.cpp: 0 none, 1 campaign, 2 local versus

enum { B_MENUS, B_CAMPAIGN, B_LOCAL, B_ONLINE, B_EDITOR, B_COUNT };
static const char *const k_keys[B_COUNT] = {"Menus", "Campaign", "LocalVersus", "Online", "Editor"};
static const int ST_BATTLE = 12;

static CRITICAL_SECTION g_lock;
static char g_path[MAX_PATH], g_section[48];
static long long g_secs[B_COUNT];                       // under g_lock: totals in seconds (file + this run)
static long long g_first, g_sessions;
static double g_ms[B_COUNT];                            // game thread: this run's time not yet whole seconds
static volatile LONG g_total;                           // seconds, for the title
static bool g_ready;

static long long ini_ll(const char *key, long long def)
{
    char v[32];
    GetPrivateProfileStringA(g_section, key, "", v, sizeof v, g_path);
    return v[0] ? _atoi64(v) : def;
}

static void ini_put(const char *key, long long v)
{
    char s[32];
    _snprintf(s, sizeof s, "%lld", v);
    WritePrivateProfileStringA(g_section, key, s, g_path);
}

static void load()
{
    char ini[MAX_PATH], name[17];
    GetModuleFileNameA(nullptr, ini, MAX_PATH);
    strcpy(strrchr(ini, 0x5C) + 1, port_ini_name());
    DWORD nl = sizeof name;                             // net.cpp's default: the computer name
    if (!GetComputerNameA(name, &nl)) strcpy(name, "Player");
    char def[17];
    strcpy(def, name);
    GetPrivateProfileStringA("net", "name", def, name, 16, ini);
    name[16] = 0;
    for (char *c = name; *c; c++)                       // keep the section header parseable
        if (*c == '[' || *c == ']' || *c == '\r' || *c == '\n') *c = '_';
    _snprintf(g_section, sizeof g_section, "player %s", name);

    _snprintf(g_path, MAX_PATH, "%s", port_u_dir());    // <SaveDir>\U -> <SaveDir>\playtime.ini
    if (char *s = strrchr(g_path, 0x5C)) *s = 0;
    strncat(g_path, "\\playtime.ini", MAX_PATH - strlen(g_path) - 1);

    for (int b = 0; b < B_COUNT; b++) g_secs[b] = ini_ll(k_keys[b], 0);
    g_sessions = ini_ll("Sessions", 0) + 1;
    g_first = ini_ll("First", (long long)time(nullptr));
    WritePrivateProfileStringA("playtime", "Version", "1", g_path);
    ini_put("Sessions", g_sessions);
    ini_put("First", g_first);
    long long t = 0;
    for (int b = 0; b < B_COUNT; b++) t += g_secs[b];
    g_total = (LONG)t;
    port_log("playtime: %s in %s - %lld s over %lld sessions\n", g_section, g_path, t, g_sessions);
}

void port_playtime_flush()                              // every 30 s, and on exit (d3d_core / menu_quit)
{
    if (!g_ready) return;
    char sec[512];                                      // the whole section in one write (key=value\0...\0\0)
    int n = 0;
    EnterCriticalSection(&g_lock);
    long long t = 0;
    for (int b = 0; b < B_COUNT; b++) {
        n += _snprintf(sec + n, sizeof sec - n, "%s=%lld", k_keys[b], g_secs[b]) + 1;
        t += g_secs[b];
    }
    n += _snprintf(sec + n, sizeof sec - n, "Total=%lld", t) + 1;
    n += _snprintf(sec + n, sizeof sec - n, "Sessions=%lld", g_sessions) + 1;
    n += _snprintf(sec + n, sizeof sec - n, "First=%lld", g_first) + 1;
    n += _snprintf(sec + n, sizeof sec - n, "Last=%lld", (long long)time(nullptr)) + 1;
    sec[n] = 0;
    WritePrivateProfileSectionA(g_section, sec, g_path);
    LeaveCriticalSection(&g_lock);
}

void port_playtime_frame(int state_id)                  // gn_hooks.cpp pad_poll_hook, every frame
{
    static LARGE_INTEGER freq, last;
    static ULONGLONG last_flush;
    LARGE_INTEGER now;
    QueryPerformanceCounter(&now);
    if (!g_ready) {
        InitializeCriticalSection(&g_lock);
        QueryPerformanceFrequency(&freq);
        load();
        last = now;
        last_flush = GetTickCount64();
        g_ready = true;
        return;
    }
    double ms = (now.QuadPart - last.QuadPart) * 1000.0 / freq.QuadPart;
    last = now;
    if (ms > 2000) ms = 2000;
    if (ms < 0) ms = 0;

    int b = port_is_editor() ? B_EDITOR : gn_net_running() ? B_ONLINE : B_MENUS;
    if (b == B_MENUS && state_id == ST_BATTLE) {
        int mode = port_play_mode();
        b = mode == 2 ? B_LOCAL : mode == 1 ? B_CAMPAIGN : B_MENUS;
    }
    g_ms[b] += ms;
    if (g_ms[b] >= 1000) {
        int whole = (int)(g_ms[b] / 1000);
        g_ms[b] -= whole * 1000.0;
        EnterCriticalSection(&g_lock);
        g_secs[b] += whole;
        LeaveCriticalSection(&g_lock);
        InterlockedExchangeAdd(&g_total, whole);
    }
    if (GetTickCount64() - last_flush >= 30000) {
        last_flush = GetTickCount64();
        port_playtime_flush();
    }
}

const char *port_playtime_title()                       // d3d_core.cpp: "played 12h 05m" (NULL until known)
{
    static char s[32];
    if (!g_ready) return nullptr;
    LONG t = g_total;
    _snprintf(s, sizeof s, "played %ldh %02ldm", t / 3600, t / 60 % 60);
    return s;
}
