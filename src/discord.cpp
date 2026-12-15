// Discord Rich Presence: what the player is doing (campaign / versus / menus, arena of the current battle) shown on
// their Discord profile. Talks to the local Discord client over its IPC pipe (\\.\pipe\discord-ipc-N, length-prefixed
// JSON frames) - no Discord SDK. Read only: nothing here touches game memory, so netplay lockstep is unaffected.
// Without a running Discord client (or under Wine) the pipe never opens and this does nothing.
//   [discord] Presence=0 turns it off.
// The game thread works out the activity each frame (port_discord_frame); a worker thread owns the pipe, connects /
// reconnects, and sends the activity when it changes.
#include "port.h"
#include "gladiusnet_api.h"
#include <stdio.h>
#include <string.h>
#include <time.h>

static const char *const APP_ID = "1581783165595418806";
// game states (state manager id, names from the XBE's table at 0x37E380)
enum {
    ST_SPLASH = 4, ST_MOVIE = 5, ST_CUTSCENE = 6, ST_WORLD = 7, ST_SCHOOL = 8, ST_SHOP = 9, ST_LEAGUE = 10,
    ST_FORMATION = 11, ST_BATTLE = 12, ST_AWARD = 13, ST_TOWNMENU = 17, ST_CHOOSEHERO = 18, ST_SCENIMATION = 19,
    ST_TOWN = 20, ST_MAINMENU = 21, ST_CREDITS = 22, ST_LOADGAME = 27, ST_SAVEGAME = 28, ST_REGIONCHANGE = 31,
};
static const int SUB_MENU_LIST = 1, SUB_VERSUS_JOIN = 5;   // main menu sub-states (0 = Press START; gladiusnet gn_dll.cpp)
static uint32_t *const g_cur_town = (uint32_t *)0x410D90;  // gCurTown (0xC8860): +0x20 BString name ("pirgosarena")

struct Activity {
    char details[96], state[96], small_key[16], small_text[32];
    long long start;                                    // unix seconds, 0 = none
};

static CRITICAL_SECTION g_lock;
static Activity g_want;                                 // under g_lock
static LONG g_seq;                                      // bumped when g_want changes
static bool g_on;
static char g_enc[MAX_PATH];                            // game thread: last encounter loaded

// arena / town folder (data\encounters\<region>\<arena>, gCurTown name) -> display name, region
static const struct { const char *dir, *name, *region; } k_arenas[] = {
    {"expansedunes", "Expanse Dunes", "expanse"}, {"expanseoasis", "Expanse Oasis", "expanse"},
    {"expanseroad", "Expanse Road", "expanse"}, {"expanseshore", "Expanse Shore", "expanse"},
    {"mysterioustablet", "Mysterious Tablet", "expanse"}, {"offeringplate", "Offering Plate", "expanse"},
    {"palaceibliis", "Palace Ibliis", "expanse"}, {"scorchedoasis", "Scorched Oasis", "expanse"},
    {"belfortarena", "Belfort Arena", "imperia"}, {"belfortgateimp", "Belfort Gate", "imperia"},
    {"bloodyhalo", "Bloody Halo", "imperia"}, {"calthaarena", "Caltha Arena", "imperia"},
    {"channellerstemple", "Channeller's Temple", "imperia"}, {"channelerstemple", "Channeller's Temple", "imperia"},
    {"exuroseye", "Exuros Eye", "imperia"}, {"halloftitans", "Hall of Titans", "imperia"},
    {"imperiafield", "Imperia Field", "imperia"}, {"imperiaorchard", "Imperia Orchard", "imperia"},
    {"imperiaroad", "Imperia Road", "imperia"}, {"imperiashore", "Imperia Shore", "imperia"},
    {"mongrelsmaw", "Mongrel's Maw", "imperia"}, {"pirgosarena", "Pirgos Arena", "imperia"},
    {"theatreantiquitis", "Theatre Antiquitis", "imperia"}, {"valensschool", "Valens' School", "imperia"},
    {"belfortgatenor", "Belfort Gate", "nordagh"}, {"cyclopsisland", "Cyclops Island", "nordagh"},
    {"darkgod", "Dark God", "nordagh"}, {"fjordfallen", "Fjord Fallen", "nordagh"},
    {"galdrcave", "Galdr Cave", "nordagh"}, {"mordaresden", "Mordare's Den", "nordagh"},
    {"nordaghcaveroad", "Nordagh Cave Road", "nordagh"}, {"nordaghfield", "Nordagh Field", "nordagh"},
    {"nordaghforest", "Nordagh Forest", "nordagh"}, {"nordaghroad", "Nordagh Road", "nordagh"},
    {"nordaghroadsnow", "Nordagh Snow Road", "nordagh"}, {"orinskeep", "Orin's Keep", "nordagh"},
    {"orinsthroneroom", "Orin's Throne Room", "nordagh"}, {"roanortemple", "Roanor Temple", "nordagh"},
    {"stadiumdreas", "Stadium Dreas", "nordagh"}, {"thefen", "The Fen", "nordagh"}, {"thepit", "The Pit", "nordagh"},
    {"altahrunruins", "Altahrun Ruins", "steppes"}, {"arenasuren", "Arena Suren", "steppes"},
    {"ononhaar", "Onon Haar", "steppes"}, {"steppescliff", "Steppes Cliff", "steppes"},
    {"steppeshills", "Steppes Hills", "steppes"}, {"steppesplains", "Steppes Plains", "steppes"},
    {"steppesroad", "Steppes Road", "steppes"}, {"wanderingsoul", "Wandering Soul", "steppes"},
};
static const char *const k_regions[][2] = {
    {"imperia", "Imperia"}, {"expanse", "Expanse"}, {"nordagh", "Nordagh"}, {"steppes", "Steppes"},
};

static const char *region_name(const char *key)
{
    for (auto &r : k_regions)
        if (key && !strcmp(r[0], key)) return r[1];
    return nullptr;
}

struct Place {
    char name[64];                                      // "Pirgos Arena", "" = unknown
    char key[16];                                       // region asset key ("imperia"), "" = unknown
    const char *region;                                 // "Imperia", null = unknown
};

// folder name (any case) -> display name + region
static void place_from_dir(const char *dir, const char *region_hint, Place &pl)
{
    char low[64];
    int i = 0;
    for (; dir[i] && i < 63; i++) low[i] = dir[i] >= 'A' && dir[i] <= 'Z' ? dir[i] + 32 : dir[i];
    low[i] = 0;
    pl.name[0] = pl.key[0] = 0;
    pl.region = nullptr;
    const char *reg = region_hint;
    for (auto &a : k_arenas)
        if (!strcmp(a.dir, low)) {
            _snprintf(pl.name, sizeof pl.name, "%s", a.name);
            reg = a.region;
        }
    if (!pl.name[0] && low[0])                          // not in the table (custom arena): the folder, capitalised
        _snprintf(pl.name, sizeof pl.name, "%c%s", low[0] >= 'a' && low[0] <= 'z' ? low[0] - 32 : low[0], low + 1);
    if (region_name(reg)) {
        _snprintf(pl.key, sizeof pl.key, "%s", reg);
        pl.region = region_name(reg);
    }
}

// Encounter path, e.g. "d:\data\encounters\Expanse\mysterioustablet\editortest.enc" or "imperia\pirgosarena\X.enc":
// the folder after the region is the arena, the file name is the battle.
static void parse_enc(const char *enc, Place &pl, char *battle, int bn)
{
    char low[MAX_PATH];
    int i = 0;
    for (; enc[i] && i < MAX_PATH - 1; i++)
        low[i] = enc[i] >= 'A' && enc[i] <= 'Z' ? enc[i] + 32 : enc[i] == '/' ? 0x5C : enc[i];
    low[i] = 0;
    pl.name[0] = pl.key[0] = 0;
    pl.region = nullptr;
    battle[0] = 0;
    if (!low[0]) return;
    const char *region = nullptr, *p = nullptr;
    for (auto &r : k_regions) {
        char pat[24];
        _snprintf(pat, sizeof pat, "%s\\", r[0]);
        const char *q = strstr(low, pat);
        if (q && (q == low || q[-1] == 0x5C)) region = r[0], p = q + strlen(pat);
    }
    if (p) {
        const char *e = strchr(p, 0x5C);
        if (e && e - p < 64) {
            char dir[64];
            _snprintf(dir, sizeof dir, "%.*s", (int)(e - p), p);
            place_from_dir(dir, region, pl);
        }
    }
    // battle: the file name, CamelCase split ("PirgosClassicBattle2" -> "Pirgos Classic Battle 2")
    const char *f = enc;
    for (const char *q = enc; *q; q++)
        if (*q == 0x5C || *q == '/') f = q + 1;
    int o = 0;
    for (int k = 0; f[k] && f[k] != '.' && o < bn - 2; k++) {
        char c = f[k], prev = k ? f[k - 1] : 0;
        bool up = c >= 'A' && c <= 'Z', dig = c >= '0' && c <= '9';
        bool plow = prev >= 'a' && prev <= 'z', pdig = prev >= '0' && prev <= '9';
        if (c == '_') {
            c = ' ';
        } else if (k && ((up && (plow || pdig)) || (dig && !pdig && prev != '_'))) {
            battle[o++] = ' ';
        }
        if (o == 0 && c >= 'a' && c <= 'z') c -= 32;
        battle[o++] = c;
    }
    battle[o] = 0;
}

static bool cur_town(Place &pl)                         // the town the campaign is in (gCurTown)
{
    pl.name[0] = pl.key[0] = 0;
    pl.region = nullptr;
    char dir[64] = {};
    __try {
        uint32_t town = *g_cur_town;
        if (!town) return false;
        uint32_t bs = *(uint32_t *)(town + 0x20);
        if (!bs) return false;
        const char *s = (const char *)(bs + 0xC);
        for (int i = 0; i < 63 && s[i]; i++) {
            if (s[i] < 32 || s[i] > 126) return false;
            dir[i] = s[i];
        }
    } __except (1) {
        return false;
    }
    if (!dir[0]) return false;
    place_from_dir(dir, nullptr, pl);
    return true;
}

// League battles: the league office's records (parsed from towns\leagues\<town>_leagues.tok by 0x9EA50) carry the
// names the league screens show, as lookuptext ids.
//   office   *0x3D4210 (gTheLeagueOffice): +0x10 league list
//   league   node: +0 next, +8 encounter list, +0x10 data (+4 u16 LEAGUE text id: "Pirgos Comminus")
//   encounter node: +0 next, +0x10 data (+4 u16 ENCOUNTER text id: "Tirocinium", +8 BString ENCFILE)
// 0x9B670 (fastcall, ECX = encounter node) loads the node's ENCFILE through the call at 0x9B68B.
static const DWORD LOOKUP_TEXT = 0xA04D0;               // cdecl const char *(int id), "" style strings when unknown
static uint32_t *const g_league_office = (uint32_t *)0x3D4210;
static char g_battle_name[64], g_league_name[64];       // game thread: display names of the last league battle loaded
static volatile uint32_t g_enc_node;                    // set by enc_load_league for the load it is about to make

static void text_of(int id, char *out, int n)
{
    out[0] = 0;
    if (id <= 0) return;
    const char *s = ((const char *(__cdecl *)(int))LOOKUP_TEXT)(id);
    if (s && (uint32_t)s != 0x346F40 && (uint32_t)s != 0x346F48)   // LookupText's "not found" strings
        _snprintf(out, n, "%s", s);
}

static const char *file_part(const char *path)
{
    const char *f = path;
    for (const char *q = path; *q; q++)
        if (*q == 0x5C || *q == '/') f = q + 1;
    return f;
}

// Names of the league battle for this encounter load: the node 0x9B670 passed (when it came from there), else the
// office record whose ENCFILE has the same file name.
static void league_names(uint32_t enc_node, const char *enc)
{
    g_battle_name[0] = g_league_name[0] = 0;
    const char *want = file_part(enc);
    __try {
        uint32_t office = *g_league_office;
        if (!office) return;
        int guard = 0;
        for (uint32_t ln = *(uint32_t *)(office + 0x10); ln && guard < 256; ln = *(uint32_t *)ln, guard++)
            for (uint32_t en = *(uint32_t *)(ln + 8); en && guard < 4096; en = *(uint32_t *)en, guard++) {
                uint32_t ed = *(uint32_t *)(en + 0x10);
                if (!ed) continue;
                bool hit = en == enc_node;
                uint32_t bs = *(uint32_t *)(ed + 8);
                if (!hit && bs && want[0]) hit = !_stricmp(file_part((const char *)(bs + 0xC)), want);
                if (!hit) continue;
                text_of(*(uint16_t *)(ed + 4), g_battle_name, sizeof g_battle_name);
                uint32_t ld = *(uint32_t *)(ln + 0x10);
                if (ld) text_of(*(uint16_t *)(ld + 4), g_league_name, sizeof g_league_name);
                return;
            }
    } __except (1) {
        g_battle_name[0] = g_league_name[0] = 0;
    }
}

static void enc_note(const char *enc)
{
    __try {
        if (enc) _snprintf(g_enc, sizeof g_enc, "%s", enc);
    } __except (1) {
        g_enc[0] = 0;
    }
    uint32_t node = g_enc_node;
    g_enc_node = 0;
    league_names(node, g_enc);
    port_log("discord: encounter %s -> \"%s\" / \"%s\"\n", g_enc, g_battle_name, g_league_name);
}

void port_discord_encounter(const char *enc)            // battle_restart.cpp: the pre-battle (editor) encounter load
{
    enc_note(enc);
}

// The other two encounter loads (0x9B670 league battles, 0xC8780 queued encounters) come through here.
static const DWORD ENC_LOAD = 0x69B20;                  // cdecl (const char *enc, int, int) -> 0 ok
static int __cdecl enc_load(const char *enc, int a, int b)
{
    enc_note(enc);
    return ((int(__cdecl *)(const char *, int, int))ENC_LOAD)(enc, a, b);
}

static __declspec(naked) void enc_load_league()         // the 0x9B68B call: note the encounter node (ECX) first
{
    __asm {
        mov g_enc_node, ecx
        jmp enc_load
    }
}

void port_discord_install()                             // port_main.cpp, before the game runs
{
    static const struct { DWORD site; void *fn; } sites[] = {{0x9B68B, (void *)enc_load_league}, {0xC882D, (void *)enc_load}};
    for (auto &s : sites) {
        BYTE *p = (BYTE *)s.site;
        if (p[0] != 0xE8 || s.site + 5 + *(int32_t *)(p + 1) != ENC_LOAD) {
            port_log("discord: encounter load call unexpected at %06X - no arena names from there\n", s.site);
            continue;
        }
        *(int32_t *)(p + 1) = (int32_t)((DWORD)s.fn - (s.site + 5));
    }
}

// ---- pipe worker ----

static HANDLE g_pipe = INVALID_HANDLE_VALUE;

static bool pipe_write(int op, const char *json)
{
    DWORD len = (DWORD)strlen(json), w;
    char buf[2048];
    if (len + 8 > sizeof buf) return false;
    memcpy(buf, &op, 4);
    memcpy(buf + 4, &len, 4);
    memcpy(buf + 8, json, len);
    return WriteFile(g_pipe, buf, len + 8, &w, nullptr) && w == len + 8;
}

static void pipe_drain()                                // replies are not needed; keep the pipe from filling
{
    DWORD avail = 0;
    char buf[4096];
    while (PeekNamedPipe(g_pipe, nullptr, 0, nullptr, &avail, nullptr) && avail) {
        DWORD r;
        if (!ReadFile(g_pipe, buf, avail < sizeof buf - 1 ? avail : sizeof buf - 1, &r, nullptr) || !r) break;
        buf[r] = 0;
        if (r > 8 && strstr(buf + 8, "\"evt\":\"ERROR\"")) port_log("discord: %s\n", buf + 8);
    }
}

static void pipe_close()
{
    if (g_pipe != INVALID_HANDLE_VALUE) CloseHandle(g_pipe);
    g_pipe = INVALID_HANDLE_VALUE;
}

static bool pipe_open()
{
    for (int i = 0; i < 10; i++) {
        char name[64];
        _snprintf(name, sizeof name, "\\\\.\\pipe\\discord-ipc-%d", i);
        g_pipe = CreateFileA(name, GENERIC_READ | GENERIC_WRITE, 0, nullptr, OPEN_EXISTING, 0, nullptr);
        if (g_pipe != INVALID_HANDLE_VALUE) break;
    }
    if (g_pipe == INVALID_HANDLE_VALUE) return false;
    char hs[128];
    _snprintf(hs, sizeof hs, "{\"v\":1,\"client_id\":\"%s\"}", APP_ID);
    if (!pipe_write(0, hs)) { pipe_close(); return false; }
    // READY (or an error frame and a close): wait up to 2 s for it
    for (int t = 0; t < 40; t++) {
        DWORD avail = 0;
        if (!PeekNamedPipe(g_pipe, nullptr, 0, nullptr, &avail, nullptr)) { pipe_close(); return false; }
        if (avail >= 8) {
            char buf[4096];
            DWORD r = 0;
            ReadFile(g_pipe, buf, avail < sizeof buf - 1 ? avail : sizeof buf - 1, &r, nullptr);
            buf[r] = 0;
            int op;
            memcpy(&op, buf, 4);
            if (op != 1 || !strstr(buf + 8, "READY")) {
                port_log("discord: handshake refused: %s\n", r > 8 ? buf + 8 : "?");
                pipe_close();
                return false;
            }
            port_log("discord: connected\n");
            return true;
        }
        Sleep(50);
    }
    pipe_close();
    return false;
}

static void json_str(char *out, int n, const char *s)   // quoted JSON string; game text is Latin-1 -> UTF-8
{
    int o = 0;
    out[o++] = '"';
    for (; *s && o < n - 4; s++) {
        unsigned char c = (unsigned char)*s;
        if (c == '"' || c == 0x5C) out[o++] = 0x5C, out[o++] = (char)c;
        else if (c >= 0x80) out[o++] = (char)(0xC0 | c >> 6), out[o++] = (char)(0x80 | (c & 0x3F));
        else if (c >= 32) out[o++] = (char)c;
    }
    out[o++] = '"';
    out[o] = 0;
}

static bool send_activity(const Activity &a, int nonce)
{
    char d[160], s[200], sk[48], st[80], act[1024];
    json_str(d, sizeof d, a.details);
    json_str(s, sizeof s, a.state);
    json_str(sk, sizeof sk, a.small_key);
    json_str(st, sizeof st, a.small_text);
    int n = _snprintf(act, sizeof act, "{\"details\":%s", d);
    if (a.state[0]) n += _snprintf(act + n, sizeof act - n, ",\"state\":%s", s);
    if (a.start) n += _snprintf(act + n, sizeof act - n, ",\"timestamps\":{\"start\":%lld}", a.start);
    n += _snprintf(act + n, sizeof act - n, ",\"assets\":{\"large_image\":\"logo\",\"large_text\":\"Gladius\"");
    if (a.small_key[0]) n += _snprintf(act + n, sizeof act - n, ",\"small_image\":%s,\"small_text\":%s", sk, st);
    _snprintf(act + n, sizeof act - n, "}}");
    char msg[1536];
    _snprintf(msg, sizeof msg, "{\"cmd\":\"SET_ACTIVITY\",\"args\":{\"pid\":%lu,\"activity\":%s},\"nonce\":\"%d\"}",
              GetCurrentProcessId(), act, nonce);
    return pipe_write(1, msg);
}

static DWORD WINAPI worker(LPVOID)
{
    LONG sent = -1;
    DWORD last_send = 0, last_try = 0;
    int nonce = 0;
    bool tried = false;
    for (;;) {
        Sleep(250);
        if (g_pipe == INVALID_HANDLE_VALUE) {
            if (tried && GetTickCount() - last_try < 20000) continue;   // Discord not running: retry every 20 s
            tried = true;
            last_try = GetTickCount();
            if (!pipe_open()) continue;
            sent = -1;
        }
        pipe_drain();
        LONG seq = g_seq;
        if (seq == sent || GetTickCount() - last_send < 4000) continue;   // Discord takes ~5 updates / 20 s
        Activity a;
        EnterCriticalSection(&g_lock);
        a = g_want;
        LeaveCriticalSection(&g_lock);
        if (!send_activity(a, ++nonce)) {
            port_log("discord: pipe closed\n");
            pipe_close();
            continue;
        }
        sent = seq;
        last_send = GetTickCount();
    }
}

// ---- game thread ----

enum Mode { MODE_NONE, MODE_CAMPAIGN, MODE_LOCAL_VERSUS };
static Mode mode;                                       // what the screens so far say this is (kept with Presence=0)

int port_play_mode() { return mode; }                   // playtime.cpp: which battles a battle counts as

void port_discord_frame(int state_id, int sub)         // gn_hooks.cpp pad_poll_hook, every frame
{
    static int inited, last_state = -2;
    switch (state_id) {                                 // screens only the campaign has
    case ST_WORLD: case ST_SCHOOL: case ST_SHOP: case ST_LEAGUE: case ST_TOWNMENU: case ST_CHOOSEHERO: case ST_TOWN:
    case ST_REGIONCHANGE:
        mode = MODE_CAMPAIGN;
    }
    if (state_id == ST_MAINMENU && sub == SUB_VERSUS_JOIN) mode = MODE_LOCAL_VERSUS;
    if (state_id == ST_MAINMENU && sub >= 0 && sub <= SUB_MENU_LIST) mode = MODE_NONE;   // back at the menu list
    static long long session_start, battle_start;
    if (!inited) {
        inited = 1;
        char ini[MAX_PATH];
        GetModuleFileNameA(nullptr, ini, MAX_PATH);
        strcpy(strrchr(ini, 0x5C) + 1, port_ini_name());
        g_on = GetPrivateProfileIntA("discord", "Presence", 1, ini) != 0;
        if (!g_on) return;
        InitializeCriticalSection(&g_lock);
        session_start = (long long)time(nullptr);
        CloseHandle(CreateThread(nullptr, 0, worker, nullptr, 0, nullptr));
    }
    if (!g_on) return;
    if (state_id != last_state) {
        port_log("discord: state %d -> %d\n", last_state, state_id);
        if (state_id == ST_BATTLE) battle_start = (long long)time(nullptr);
        last_state = state_id;
    }
    bool online = gn_net_running();

    Activity a = {};
    a.start = session_start;
    const char *what = port_is_editor() ? "Level Editor" : online ? "Online Versus"
                     : mode == MODE_LOCAL_VERSUS ? "Local Versus" : mode == MODE_CAMPAIGN ? "Campaign" : nullptr;
    Place pl;
    char battle[64];
    if (state_id == ST_FORMATION || state_id == ST_BATTLE || state_id == ST_AWARD) {
        parse_enc(g_enc, pl, battle, sizeof battle);
        if (g_battle_name[0]) _snprintf(battle, sizeof battle, "%s", g_battle_name);   // league battle: its real name
        // "Campaign: In Bloody Halo" / "Preparing for Battle of the People 1"
        if (pl.name[0]) _snprintf(a.details, sizeof a.details, "%s: In %s", what ? what : "Battle", pl.name);
        else _snprintf(a.details, sizeof a.details, "%s", what ? what : "Battle");
        const char *verb = state_id == ST_FORMATION ? "Preparing for" : state_id == ST_BATTLE ? "Fighting" : "Won";
        if (battle[0]) _snprintf(a.state, sizeof a.state, "%s %s", verb, battle);
        if (state_id == ST_BATTLE) a.start = battle_start;
    } else if (state_id == ST_MAINMENU || state_id == ST_SPLASH || state_id < 0) {
        pl = Place{};
        _snprintf(a.details, sizeof a.details, "%s", what ? what : "Main Menu");
        if (mode == MODE_LOCAL_VERSUS) _snprintf(a.state, sizeof a.state, "Choosing teams");
    } else {
        _snprintf(a.details, sizeof a.details, "%s", what ? what : "In the menus");
        bool town = mode == MODE_CAMPAIGN && cur_town(pl);
        const char *at = nullptr;
        switch (state_id) {
        case ST_WORLD: at = "World map"; break;
        case ST_REGIONCHANGE: at = "Travelling"; break;
        case ST_TOWN: case ST_TOWNMENU: at = "In town"; break;
        case ST_LEAGUE: at = "League office"; break;
        case ST_SHOP: at = "Shopping"; break;
        case ST_SCHOOL: at = "Managing the school"; break;
        case ST_CHOOSEHERO: at = "Choosing a hero"; town = false; break;
        case ST_CUTSCENE: case ST_SCENIMATION: case ST_MOVIE: at = "Watching a cutscene"; break;
        case ST_LOADGAME: at = "Loading a game"; town = false; break;
        case ST_SAVEGAME: at = "Saving"; break;
        case ST_CREDITS: at = "Credits"; town = false; break;
        }
        if (state_id == ST_WORLD && town && pl.region)  // the map: the region, not the last town
            _snprintf(a.state, sizeof a.state, "World map, %s", pl.region);
        else if (at && town && pl.name[0])
            _snprintf(a.state, sizeof a.state, "%s, %s", at, pl.name);
        else if (at)
            _snprintf(a.state, sizeof a.state, "%s", at);
        if (!town) pl = Place{};
    }
    _snprintf(a.small_key, sizeof a.small_key, "%s", pl.key);
    _snprintf(a.small_text, sizeof a.small_text, "%s", pl.region ? pl.region : "");
    EnterCriticalSection(&g_lock);
    if (memcmp(&a, &g_want, sizeof a)) {
        g_want = a;
        InterlockedIncrement(&g_seq);
    }
    LeaveCriticalSection(&g_lock);
}
