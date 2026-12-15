// Savestate support on this DLL's side. The memory work is gladiusnet.dll's (savestate.cpp / statesync.cpp); here:
//   - the window's Save State / Load State menus (8 slots each, opened by hovering the menu bar) and the request they
//     hand to gladiusnet's frame hook (port_savestate_take), plus a short result message in the title bar;
//   - when savestates are not allowed (level editor, record / replay harness);
//   - port_on_state_load: caches in this DLL that describe the moment before a load are dropped after one.
#include "port.h"
#include "container.h"
#include <stdio.h>
#include <string.h>

void path_in_dir(char *out, const char *name);          // gn_core.cpp
bool gn_det_active();                                   // gn_core.cpp: record / replay running

static const int SLOTS = 8;
enum { ID_SAVE = 0x5100, ID_LOAD = 0x5200 };

// ---- requests from the menu (window thread) to the frame hook (game thread) ----
static volatile LONG g_req;                             // op << 8 | slot, 0 = none

int port_savestate_take(int *slot)
{
    LONG r = InterlockedExchange(&g_req, 0);
    if (!r) return 0;
    *slot = r & 0xFF;
    return r >> 8;
}

static char g_status[96];
static DWORD g_status_at;

void port_savestate_done(int op, int slot, bool ok)
{
    _snprintf(g_status, sizeof g_status, "%s slot %d%s", op == 1 ? "Saved" : "Loaded", slot, ok ? "" : " FAILED");
    g_status[sizeof g_status - 1] = 0;
    g_status_at = GetTickCount();
}

const char *port_savestate_status()                     // d3d_core.cpp title: the last result, for 4 s
{
    return g_status[0] && GetTickCount() - g_status_at < 4000 ? g_status : nullptr;
}

bool port_savestate_blocked(char *why, int whyLen)
{
    const char *r = port_is_editor() ? "not in the level editor" : gn_det_active() ? "not while recording or replaying" : nullptr;
    if (r) _snprintf(why, whyLen, "%s", r);
    return r != nullptr;
}

// ---- after a load ----
void d3d_program_on_state_load();
void d3d_shader_on_state_load(bool same_process);
void d3d_shadow_on_state_load();
void d3d_taa_on_state_load();
void port_dog_fixes_on_state_load();
void port_menu_quit_on_state_load();
void port_discord_encounter(const char *enc);
void port_save_rescan();

void port_on_state_load(bool same_process)
{
    d3d_program_on_state_load();
    d3d_shader_on_state_load(same_process);
    d3d_shadow_on_state_load();
    d3d_taa_on_state_load();
    port_dog_fixes_on_state_load();
    port_menu_quit_on_state_load();
    port_discord_encounter("");                         // presence: the loaded moment's names come with its next battle
    port_save_rescan();                                 // the save screens list what is on disk now
}

// ---- the menus ----
static void slot_path(char *out, int slot)
{
    char name[64];
    _snprintf(name, sizeof name, "savestates\\slot%d.gss", slot);
    path_in_dir(out, name);
}

static void slot_label(int slot, char *out, int n)
{
    char path[MAX_PATH];
    slot_path(path, slot);
    WIN32_FILE_ATTRIBUTE_DATA fa;
    SYSTEMTIME st;
    FILETIME local;
    if (GetFileAttributesExA(path, GetFileExInfoStandard, &fa) && FileTimeToLocalFileTime(&fa.ftLastWriteTime, &local) &&
        FileTimeToSystemTime(&local, &st))
        _snprintf(out, n, "Slot %d\t%04u-%02u-%02u %02u:%02u", slot, st.wYear, st.wMonth, st.wDay, st.wHour, st.wMinute);
    else
        _snprintf(out, n, "Slot %d\t(empty)", slot);
    out[n - 1] = 0;
}

// The labels follow the game name in the window title ("Gladius | Save State v  Load State v | played ..."); hovering one drops its slot
// list down from that spot (a popup menu at the label's position under the caption).
static HMENU g_save, g_load;
static const wchar_t *const k_labels[2] = {L"Save State \x25BE", L"Load State \x25BE"};
static const wchar_t *const k_gap = L"    ";
static const wchar_t *const k_lead = L"Gladius    |    ";   // the title text in front of the labels

const wchar_t *port_savestate_title_prefix()            // d3d_core.cpp: in front of the title (NULL in the editor)
{
    static wchar_t prefix[64];
    if (port_is_editor()) return nullptr;
    if (!prefix[0]) _snwprintf(prefix, 63, L"%s%s%s%s%s|%s", k_lead, k_labels[0], k_gap, k_labels[1], k_gap, k_gap);
    return prefix;
}

static void fill(HMENU m, int id0, bool load)
{
    while (GetMenuItemCount(m) > 0) DeleteMenu(m, 0, MF_BYPOSITION);
    for (int s = 1; s <= SLOTS; s++) {
        char label[96];
        slot_label(s, label, sizeof label);
        bool empty = strstr(label, "(empty)") != nullptr;
        AppendMenuA(m, MF_STRING | (load && empty ? MF_GRAYED : 0), id0 + s, label);
    }
}

// Screen x ranges of the two labels in the caption: the text starts after the window icon, in the caption font.
static bool label_ranges(HWND h, int x[2][2], int *bottom)
{
    RECT wr;
    if (!GetWindowRect(h, &wr)) return false;
    NONCLIENTMETRICSW ncm = {sizeof ncm};
    if (!SystemParametersInfoW(SPI_GETNONCLIENTMETRICS, sizeof ncm, &ncm, 0)) return false;
    HFONT font = CreateFontIndirectW(&ncm.lfCaptionFont);
    HDC dc = GetDC(h);
    HGDIOBJ old = SelectObject(dc, font);
    int frame = GetSystemMetrics(SM_CXSIZEFRAME) + GetSystemMetrics(SM_CXPADDEDBORDER);
    int at = wr.left + frame + GetSystemMetrics(SM_CXSMICON) + 8;
    SIZE sz, gap, lead;
    GetTextExtentPoint32W(dc, k_gap, (int)wcslen(k_gap), &gap);
    GetTextExtentPoint32W(dc, k_lead, (int)wcslen(k_lead), &lead);
    at += lead.cx;
    for (int i = 0; i < 2; i++) {
        GetTextExtentPoint32W(dc, k_labels[i], (int)wcslen(k_labels[i]), &sz);
        x[i][0] = at - 4, x[i][1] = at + sz.cx + 4;
        at += sz.cx + gap.cx;
    }
    SelectObject(dc, old);
    ReleaseDC(h, dc);
    DeleteObject(font);
    *bottom = wr.top + GetSystemMetrics(SM_CYSIZEFRAME) + GetSystemMetrics(SM_CXPADDEDBORDER) + GetSystemMetrics(SM_CYCAPTION);
    return true;
}

static bool g_open, g_armed = true;

static void open_list(HWND h, int which, int x, int y)
{
    if (!g_save) g_save = CreatePopupMenu(), g_load = CreatePopupMenu();
    HMENU m = which ? g_load : g_save;
    fill(m, which ? ID_LOAD : ID_SAVE, which != 0);
    g_open = true;
    SetForegroundWindow(h);
    int id = TrackPopupMenu(m, TPM_RETURNCMD | TPM_LEFTALIGN | TPM_TOPALIGN | TPM_NONOTIFY, x, y, 0, h, nullptr);
    g_open = false, g_armed = false;                    // re-open only after the cursor leaves the label once
    if (id) InterlockedExchange(&g_req, (which ? 2 : 1) << 8 | (id & 0xFF));
}

// d3d_core.cpp wndproc: true = handled
bool port_savestate_wndproc(HWND h, UINT msg, WPARAM wp, LPARAM lp, LRESULT *res)
{
    if (port_is_editor()) return false;
    if (msg == WM_NCMOUSEMOVE || msg == WM_NCLBUTTONDOWN) {
        int x[2][2], bottom, px = (short)LOWORD(lp);
        int which = -1;
        if ((wp == HTCAPTION || wp == HTSYSMENU) && label_ranges(h, x, &bottom))
            for (int i = 0; i < 2; i++)
                if (px >= x[i][0] && px < x[i][1]) which = i;
        if (which < 0) {
            g_armed = true;
            return false;
        }
        if (!g_open && (g_armed || msg == WM_NCLBUTTONDOWN)) {
            g_armed = false;
            open_list(h, which, x[which][0], bottom);
        }
        if (msg == WM_NCLBUTTONDOWN) {                  // a click on a label opens the list, it doesn't drag the window
            *res = 0;
            return true;
        }
        TRACKMOUSEEVENT t = {sizeof t, TME_LEAVE | TME_NONCLIENT, h, 0};
        TrackMouseEvent(&t);
        return false;
    }
    if (msg == WM_NCMOUSELEAVE || msg == WM_MOUSEMOVE) g_armed = true;
    return false;
}
