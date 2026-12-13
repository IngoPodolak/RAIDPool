// RAIDPool im Windows-Explorer (wie OneDrive) – Cloud-Files-Anbieter.
// Legt einen Sync-Ordner an (Platzhalter für alle Dateien auf dem Server), lädt Inhalte beim Öffnen nach und meldet
// Änderungen im Ordner an die RAIDPool-App. Die eigentliche Verbindung zum Server macht die App
// (Pipe „RAIDPool.Sync.v1“) – daheim, unterwegs, über Home Assistant.
//
// Aufruf: RAIDPoolSync.exe <Sync-Ordner> <RAIDPool.exe>        (läuft, bis die App die Pipe schließt)
//         RAIDPoolSync.exe --unregister <Sync-Ordner>

#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <winternl.h>   // NTSTATUS – muss vor cfapi.h stehen
#include <cfapi.h>
#include <sddl.h>
#include <shellapi.h>
#include <string>
#include <vector>
#include <map>
#include <set>
#include <mutex>
#include <thread>
#include <chrono>
#include <winrt/Windows.Foundation.h>
#include <winrt/Windows.Storage.h>
#include <winrt/Windows.Storage.Provider.h>
#include <winrt/Windows.Foundation.Collections.h>
#include <winrt/Windows.Security.Cryptography.h>

#pragma comment(lib, "cldapi.lib")
#pragma comment(lib, "advapi32.lib")
#pragma comment(lib, "windowsapp.lib")
#pragma comment(lib, "ole32.lib")
#pragma comment(lib, "shell32.lib")
#define OPSZ(f) (ULONG)(FIELD_OFFSET(CF_OPERATION_PARAMETERS, f) + sizeof(((CF_OPERATION_PARAMETERS*)0)->f))

#ifndef STATUS_UNSUCCESSFUL
#define STATUS_UNSUCCESSFUL ((NTSTATUS)0xC0000001L)
#endif
#ifndef STATUS_SUCCESS
#define STATUS_SUCCESS ((NTSTATUS)0x00000000L)
#endif

using namespace winrt;
using namespace winrt::Windows::Storage;
using namespace winrt::Windows::Storage::Provider;

static std::wstring g_root;          // C:\Users\x\RAIDPool
static std::wstring g_rootNorm;      // \Users\x\RAIDPool (ohne Laufwerk, wie NormalizedPath)
static std::wstring g_exe;
static CF_CONNECTION_KEY g_key{};
static std::mutex g_lk;
static std::set<std::wstring> g_populated;   // Ordner, deren Inhalt schon angelegt ist (für den Abgleich)
static std::set<std::wstring> g_selfWrites;   // eigene Änderungen nicht zurückmelden

// ---------- Hilfen ----------
static std::string U8(const std::wstring& w)
{
    if (w.empty()) return {};
    int n = WideCharToMultiByte(CP_UTF8, 0, w.c_str(), (int)w.size(), nullptr, 0, nullptr, nullptr);
    std::string s(n, 0);
    WideCharToMultiByte(CP_UTF8, 0, w.c_str(), (int)w.size(), &s[0], n, nullptr, nullptr);
    return s;
}
static std::wstring W(const std::string& s)
{
    if (s.empty()) return {};
    int n = MultiByteToWideChar(CP_UTF8, 0, s.c_str(), (int)s.size(), nullptr, 0);
    std::wstring w(n, 0);
    MultiByteToWideChar(CP_UTF8, 0, s.c_str(), (int)s.size(), &w[0], n);
    return w;
}
static std::wstring Lower(std::wstring s) { for (auto& c : s) c = towlower(c); return s; }

// NormalizedPath / voller Pfad → Pfad relativ zum Sync-Ordner („Pool\Ordner\Datei“)
static std::wstring RelOf(const std::wstring& p)
{
    std::wstring a = p;
    if (a.size() >= 2 && a[1] == L':') a = a.substr(2);
    std::wstring r = g_rootNorm;
    if (Lower(a).rfind(Lower(r), 0) != 0) return L"\x01";   // außerhalb
    a = a.substr(r.size());
    while (!a.empty() && a[0] == L'\\') a = a.substr(1);
    return a;
}

// ---------- Pipe zur App: Anfrage-Zeile, Antwort = int64 Länge (-1 = Fehler) + Daten ----------
static bool Ask(const std::wstring& line, std::vector<char>& out, DWORD timeoutMs = 60000)
{
    out.clear();
    HANDLE h = INVALID_HANDLE_VALUE;
    for (int i = 0; i < 50; i++)
    {
        h = CreateFileW(L"\\\\.\\pipe\\RAIDPool.Sync.v1", GENERIC_READ | GENERIC_WRITE, 0, nullptr, OPEN_EXISTING, 0, nullptr);
        if (h != INVALID_HANDLE_VALUE) break;
        if (GetLastError() != ERROR_PIPE_BUSY) return false;
        WaitNamedPipeW(L"\\\\.\\pipe\\RAIDPool.Sync.v1", 2000);
    }
    if (h == INVALID_HANDLE_VALUE) return false;
    std::string req = U8(line) + "\n";
    DWORD n = 0;
    bool ok = WriteFile(h, req.data(), (DWORD)req.size(), &n, nullptr) != 0;
    long long len = -1;
    if (ok)
    {
        char* p = (char*)&len; DWORD got = 0, want = 8;
        while (want > 0 && ReadFile(h, p + got, want, &n, nullptr) && n > 0) { got += n; want -= n; }
        ok = want == 0 && len >= 0;
    }
    if (ok && len > 0)
    {
        out.resize((size_t)len);
        size_t got = 0;
        while (got < (size_t)len && ReadFile(h, out.data() + got, (DWORD)min((size_t)len - got, (size_t)(1 << 20)), &n, nullptr) && n > 0) got += n;
        ok = got == (size_t)len;
    }
    CloseHandle(h);
    return ok;
}

struct Entry { bool dir; long long size; long long mtime; std::wstring name; std::wstring copies; };

static bool List(const std::wstring& rel, std::vector<Entry>& items)
{
    std::vector<char> buf;
    if (!Ask(L"L\t" + rel, buf)) return false;
    std::string s(buf.begin(), buf.end());
    size_t pos = 0;
    while (pos < s.size())
    {
        size_t e = s.find('\n', pos); if (e == std::string::npos) e = s.size();
        std::string ln = s.substr(pos, e - pos); pos = e + 1;
        if (ln.empty()) continue;
        size_t a = ln.find('\t'), b = ln.find('\t', a + 1), c = ln.find('\t', b + 1);
        if (a == std::string::npos || b == std::string::npos || c == std::string::npos) continue;
        Entry x;
        x.dir = ln[0] == 'D';
        x.size = _atoi64(ln.substr(a + 1, b - a - 1).c_str());
        x.mtime = _atoi64(ln.substr(b + 1, c - b - 1).c_str());
        size_t d2 = ln.find('\t', c + 1);
        x.name = W(ln.substr(c + 1, d2 == std::string::npos ? std::string::npos : d2 - c - 1));
        if (d2 != std::string::npos) x.copies = W(ln.substr(d2 + 1));
        items.push_back(x);
    }
    return true;
}

static LARGE_INTEGER FileTimeOf(long long unix)
{
    LARGE_INTEGER t; t.QuadPart = (unix + 11644473600LL) * 10000000LL; return t;
}

static void FillPlaceholder(CF_PLACEHOLDER_CREATE_INFO& p, const Entry& x, const std::wstring& rel, std::vector<std::wstring>& keep)
{
    keep.push_back(x.name);
    keep.push_back(rel.empty() ? x.name : rel + L"\\" + x.name);
    const std::wstring& id = keep.back();
    p = {};
    p.RelativeFileName = keep[keep.size() - 2].c_str();
    p.FsMetadata.BasicInfo.CreationTime = p.FsMetadata.BasicInfo.LastWriteTime = p.FsMetadata.BasicInfo.LastAccessTime = p.FsMetadata.BasicInfo.ChangeTime = FileTimeOf(x.mtime);
    p.FsMetadata.BasicInfo.FileAttributes = x.dir ? FILE_ATTRIBUTE_DIRECTORY : FILE_ATTRIBUTE_NORMAL;
    p.FsMetadata.FileSize.QuadPart = x.dir ? 0 : x.size;
    p.FileIdentity = id.c_str();
    p.FileIdentityLength = (DWORD)((id.size() + 1) * sizeof(wchar_t));
    p.Flags = CF_PLACEHOLDER_CREATE_FLAG_MARK_IN_SYNC;
}

// ---------- Status-Symbol „Kopien“ (Duplizierung) in der Explorer-Spalte „Status“ ----------
static std::map<std::wstring, std::wstring> g_copiesSet;
static std::wstring AppDir() { return g_exe.substr(0, g_exe.find_last_of(L'\\')); }

static void SetCopies(const std::wstring& full, const std::wstring& copies, bool dir)
{
    {
        std::lock_guard<std::mutex> g(g_lk);
        auto it = g_copiesSet.find(Lower(full));
        if (it != g_copiesSet.end() && it->second == copies) return;
        g_copiesSet[Lower(full)] = copies;
    }
    int lo = _wtoi(copies.c_str());
    if (lo <= 0) return;
    std::wstring text = copies.find(L'\x2013') != std::wstring::npos || copies.find(L'-') != std::wstring::npos
        ? copies + L" Kopien (je nach Datei)"
        : lo == 1 ? L"Nur 1 Kopie – nicht dupliziert" : std::to_wstring(lo) + L" Kopien auf verschiedenen Platten";
    std::wstring icon = AppDir() + L"\\copies" + std::to_wstring(lo >= 3 ? 3 : lo) + L".ico";
    try
    {
        StorageProviderItemProperty p;
        p.Id(1);
        p.Value(text);
        p.IconResource(icon);
        if (dir) StorageProviderItemProperties::SetAsync(StorageFolder::GetFolderFromPathAsync(full).get(), { p }).get();
        else StorageProviderItemProperties::SetAsync(StorageFile::GetFileFromPathAsync(full).get(), { p }).get();
    }
    catch (...) {}
}

static void SetCopiesAll(std::wstring dirFull, std::vector<Entry> items)
{
    std::thread([dirFull, items]
    {
        winrt::init_apartment(winrt::apartment_type::multi_threaded);
        for (auto& x : items) if (!x.copies.empty()) SetCopies(dirFull + L"\\" + x.name, x.copies, x.dir);
    }).detach();
}

// ---------- Rückmeldungen des Systems ----------
static void CALLBACK OnFetchPlaceholders(const CF_CALLBACK_INFO* info, const CF_CALLBACK_PARAMETERS*)
{
    std::wstring rel = RelOf(info->NormalizedPath);
    std::vector<Entry> items;
    bool ok = rel != L"\x01" && List(rel, items);
    // Platzhalter nur für Einträge, die es hier noch nicht gibt
    std::vector<std::wstring> keep; keep.reserve(items.size() * 2 + 2);
    std::vector<CF_PLACEHOLDER_CREATE_INFO> ph;
    std::wstring dirFull = g_root + (rel.empty() ? L"" : L"\\" + rel);
    for (auto& x : items)
    {
        if (GetFileAttributesW((dirFull + L"\\" + x.name).c_str()) != INVALID_FILE_ATTRIBUTES) continue;
        CF_PLACEHOLDER_CREATE_INFO p; FillPlaceholder(p, x, rel, keep); ph.push_back(p);
    }
    CF_OPERATION_INFO op = { sizeof(op) };
    op.Type = CF_OPERATION_TYPE_TRANSFER_PLACEHOLDERS;
    op.ConnectionKey = info->ConnectionKey;
    op.TransferKey = info->TransferKey;
    op.RequestKey = info->RequestKey;
    CF_OPERATION_PARAMETERS pr = {};
    pr.ParamSize = OPSZ(TransferPlaceholders);
    pr.TransferPlaceholders.Flags = CF_OPERATION_TRANSFER_PLACEHOLDERS_FLAG_DISABLE_ON_DEMAND_POPULATION;
    pr.TransferPlaceholders.CompletionStatus = ok ? STATUS_SUCCESS : STATUS_UNSUCCESSFUL;
    pr.TransferPlaceholders.PlaceholderTotalCount.QuadPart = (LONGLONG)ph.size();
    pr.TransferPlaceholders.PlaceholderArray = ph.empty() ? nullptr : ph.data();
    pr.TransferPlaceholders.PlaceholderCount = (DWORD)ph.size();
    CfExecute(&op, &pr);
    if (ok) { { std::lock_guard<std::mutex> g(g_lk); g_populated.insert(rel); } SetCopiesAll(dirFull, items); }
}

static void CALLBACK OnFetchData(const CF_CALLBACK_INFO* info, const CF_CALLBACK_PARAMETERS* params)
{
    std::wstring rel = RelOf(info->NormalizedPath);
    long long off = params->FetchData.RequiredFileOffset.QuadPart;
    long long end = off + params->FetchData.RequiredLength.QuadPart;
    long long size = info->FileSize.QuadPart;
    if (end > size) end = size;
    const long long CHUNK = 4LL << 20;   // 4 MB, auf 4 KB ausgerichtet
    std::vector<char> buf;
    while (off < end)
    {
        long long len = min(CHUNK, end - off);
        if (off + len < size) len = (len / 4096) * 4096; if (len <= 0) len = min(CHUNK, size - off);
        bool ok = rel != L"\x01" && Ask(L"R\t" + rel + L"\t" + std::to_wstring(off) + L"\t" + std::to_wstring(len), buf) && (long long)buf.size() == len;
        CF_OPERATION_INFO op = { sizeof(op) };
        op.Type = CF_OPERATION_TYPE_TRANSFER_DATA;
        op.ConnectionKey = info->ConnectionKey;
        op.TransferKey = info->TransferKey;
        op.RequestKey = info->RequestKey;
        CF_OPERATION_PARAMETERS pr = {};
        pr.ParamSize = OPSZ(TransferData);
        pr.TransferData.CompletionStatus = ok ? STATUS_SUCCESS : STATUS_UNSUCCESSFUL;
        pr.TransferData.Buffer = ok ? buf.data() : nullptr;
        pr.TransferData.Offset.QuadPart = off;
        pr.TransferData.Length.QuadPart = ok ? len : (end - off);
        if (FAILED(CfExecute(&op, &pr)) || !ok) return;
        off += len;
    }
}

static void CALLBACK OnCancelFetch(const CF_CALLBACK_INFO*, const CF_CALLBACK_PARAMETERS*) {}

static void CALLBACK OnDelete(const CF_CALLBACK_INFO* info, const CF_CALLBACK_PARAMETERS* params)
{
    std::wstring rel = RelOf(info->NormalizedPath);
    bool ok = true;
    // nur echte Löschungen an den Server melden (nicht das Aufräumen beim Abmelden)
    bool self = false;
    { std::lock_guard<std::mutex> g(g_lk); self = g_selfWrites.erase(Lower(rel)) > 0; }
    if (!self && rel != L"\x01" && !rel.empty() && rel.find(L'\\') != std::wstring::npos)
    {
        std::vector<char> b; ok = Ask(L"X\t" + rel, b);
    }
    CF_OPERATION_INFO op = { sizeof(op) };
    op.Type = CF_OPERATION_TYPE_ACK_DELETE;
    op.ConnectionKey = info->ConnectionKey;
    op.TransferKey = info->TransferKey;
    op.RequestKey = info->RequestKey;
    CF_OPERATION_PARAMETERS pr = {};
    pr.ParamSize = OPSZ(AckDelete);
    pr.AckDelete.CompletionStatus = ok ? STATUS_SUCCESS : STATUS_UNSUCCESSFUL;
    CfExecute(&op, &pr);
}

static void CALLBACK OnRename(const CF_CALLBACK_INFO* info, const CF_CALLBACK_PARAMETERS* params)
{
    std::wstring from = RelOf(info->NormalizedPath), to = RelOf(params->Rename.TargetPath);
    bool ok = true;
    if (from != L"\x01" && from.find(L'\\') != std::wstring::npos)
    {
        std::vector<char> b;
        if (to == L"\x01") ok = Ask(L"X\t" + from, b);                       // aus dem Ordner hinaus = löschen
        else if (to.find(L'\\') != std::wstring::npos) ok = Ask(L"M\t" + from + L"\t" + to, b);
        else ok = false;                                                      // Pool-Ebene bleibt fest
    }
    CF_OPERATION_INFO op = { sizeof(op) };
    op.Type = CF_OPERATION_TYPE_ACK_RENAME;
    op.ConnectionKey = info->ConnectionKey;
    op.TransferKey = info->TransferKey;
    op.RequestKey = info->RequestKey;
    CF_OPERATION_PARAMETERS pr = {};
    pr.ParamSize = OPSZ(AckRename);
    pr.AckRename.CompletionStatus = ok ? STATUS_SUCCESS : STATUS_UNSUCCESSFUL;
    CfExecute(&op, &pr);
}

// ---------- Platzhalter-Zustand ----------
static bool PlaceholderInfo(const std::wstring& full, CF_IN_SYNC_STATE& insync, bool& isPh)
{
    isPh = false;
    HANDLE h = CreateFileW(full.c_str(), FILE_READ_ATTRIBUTES, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE, nullptr, OPEN_EXISTING, FILE_FLAG_BACKUP_SEMANTICS, nullptr);
    if (h == INVALID_HANDLE_VALUE) return false;
    std::vector<BYTE> b(sizeof(CF_PLACEHOLDER_BASIC_INFO) + 4096);
    DWORD got = 0;
    HRESULT hr = CfGetPlaceholderInfo(h, CF_PLACEHOLDER_INFO_BASIC, b.data(), (DWORD)b.size(), &got);
    CloseHandle(h);
    if (FAILED(hr)) return true;
    isPh = true;
    insync = ((CF_PLACEHOLDER_BASIC_INFO*)b.data())->InSyncState;
    return true;
}

static void MarkInSync(const std::wstring& full, const std::wstring& rel, bool convert)
{
    HANDLE h = CreateFileW(full.c_str(), FILE_READ_ATTRIBUTES | FILE_WRITE_ATTRIBUTES | (convert ? FILE_WRITE_DATA : 0), FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE, nullptr, OPEN_EXISTING, FILE_FLAG_BACKUP_SEMANTICS, nullptr);
    if (h == INVALID_HANDLE_VALUE) return;
    if (convert)
        CfConvertToPlaceholder(h, rel.c_str(), (DWORD)((rel.size() + 1) * sizeof(wchar_t)), CF_CONVERT_FLAG_MARK_IN_SYNC, nullptr, nullptr);
    else
        CfSetInSyncState(h, CF_IN_SYNC_STATE_IN_SYNC, CF_SET_IN_SYNC_FLAG_NONE, nullptr);
    CloseHandle(h);
}

// Neue oder geänderte Dateien/Ordner im Sync-Ordner → auf den Server
static void Push(const std::wstring& rel)
{
    if (rel.empty() || rel == L"\x01" || rel.find(L'\\') == std::wstring::npos) return;   // Pool-Ebene nicht
    std::wstring full = g_root + L"\\" + rel;
    DWORD a = GetFileAttributesW(full.c_str());
    if (a == INVALID_FILE_ATTRIBUTES) return;
    std::wstring name = rel.substr(rel.find_last_of(L'\\') + 1);
    if (name.rfind(L"~$", 0) == 0 || name.size() > 4 && name.substr(name.size() - 4) == L".tmp") return;
    CF_IN_SYNC_STATE st = CF_IN_SYNC_STATE_IN_SYNC; bool isPh = false;
    if (!PlaceholderInfo(full, st, isPh)) return;
    if (isPh && st == CF_IN_SYNC_STATE_IN_SYNC) return;
    std::vector<char> b;
    bool dir = (a & FILE_ATTRIBUTE_DIRECTORY) != 0;
    if (!Ask(std::wstring(dir ? L"K\t" : L"U\t") + rel, b, 3600000)) return;
    MarkInSync(full, rel, !isPh);
    if (dir && !isPh)
    {   // neuer Ordner mit Inhalt: alles darin ebenfalls hochladen
        WIN32_FIND_DATAW fd; HANDLE f = FindFirstFileW((full + L"\\*").c_str(), &fd);
        if (f != INVALID_HANDLE_VALUE)
        {
            do { std::wstring n = fd.cFileName; if (n != L"." && n != L"..") Push(rel + L"\\" + n); } while (FindNextFileW(f, &fd));
            FindClose(f);
        }
        std::lock_guard<std::mutex> g(g_lk); g_populated.insert(rel);
    }
}

static void Watcher()
{
    HANDLE d = CreateFileW(g_root.c_str(), FILE_LIST_DIRECTORY, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE, nullptr, OPEN_EXISTING, FILE_FLAG_BACKUP_SEMANTICS, nullptr);
    if (d == INVALID_HANDLE_VALUE) return;
    std::map<std::wstring, ULONGLONG> pending;
    std::vector<BYTE> buf(64 * 1024);
    OVERLAPPED ov = {}; ov.hEvent = CreateEventW(nullptr, TRUE, FALSE, nullptr);
    for (;;)
    {
        ResetEvent(ov.hEvent);
        DWORD n = 0;
        if (!ReadDirectoryChangesW(d, buf.data(), (DWORD)buf.size(), TRUE, FILE_NOTIFY_CHANGE_FILE_NAME | FILE_NOTIFY_CHANGE_DIR_NAME | FILE_NOTIFY_CHANGE_LAST_WRITE | FILE_NOTIFY_CHANGE_SIZE, nullptr, &ov, nullptr)) break;
        DWORD w = WaitForSingleObject(ov.hEvent, 1000);
        if (w == WAIT_OBJECT_0 && GetOverlappedResult(d, &ov, &n, FALSE) && n > 0)
        {
            auto* p = (FILE_NOTIFY_INFORMATION*)buf.data();
            for (;;)
            {
                std::wstring rel(p->FileName, p->FileNameLength / sizeof(wchar_t));
                if (p->Action == FILE_ACTION_ADDED || p->Action == FILE_ACTION_MODIFIED || p->Action == FILE_ACTION_RENAMED_NEW_NAME)
                    pending[rel] = GetTickCount64();
                if (!p->NextEntryOffset) break;
                p = (FILE_NOTIFY_INFORMATION*)((BYTE*)p + p->NextEntryOffset);
            }
        }
        else if (w != WAIT_TIMEOUT) { CancelIo(d); }
        // 3 s Ruhe abwarten (Programme speichern oft in mehreren Schritten)
        ULONGLONG now = GetTickCount64();
        for (auto it = pending.begin(); it != pending.end();)
        {
            if (now - it->second < 3000) { ++it; continue; }
            std::wstring rel = it->first; it = pending.erase(it);
            std::thread([rel] { Push(rel); }).detach();
        }
    }
    CloseHandle(d);
}

// Einen Ordner mit dem Server abgleichen: neue Einträge als Platzhalter ergänzen, auf dem Server gelöschte (unveränderte) entfernen
static bool RefreshDir(const std::wstring& rel)
{
            std::vector<Entry> items;
            if (!List(rel, items)) return false;   // keine Verbindung oder Ordner weg: später
            std::wstring dirFull = g_root + (rel.empty() ? L"" : L"\\" + rel);
            if (GetFileAttributesW(dirFull.c_str()) == INVALID_FILE_ATTRIBUTES) { std::lock_guard<std::mutex> g(g_lk); g_populated.erase(rel); return true; }
            std::set<std::wstring> names;
            std::vector<std::wstring> keep; keep.reserve(items.size() * 2 + 2);
            std::vector<CF_PLACEHOLDER_CREATE_INFO> ph;
            for (auto& x : items)
            {
                names.insert(Lower(x.name));
                std::wstring full = dirFull + L"\\" + x.name;
                if (GetFileAttributesW(full.c_str()) != INVALID_FILE_ATTRIBUTES) continue;
                CF_PLACEHOLDER_CREATE_INFO p; FillPlaceholder(p, x, rel, keep); ph.push_back(p);
            }
            if (!ph.empty()) { DWORD done = 0; CfCreatePlaceholders(dirFull.c_str(), ph.data(), (DWORD)ph.size(), CF_CREATE_FLAG_NONE, &done); }
            SetCopiesAll(dirFull, items);
            if (rel.empty()) return true;   // Pool-Ebene nicht anfassen
            WIN32_FIND_DATAW fd; HANDLE f = FindFirstFileW((dirFull + L"\\*").c_str(), &fd);
            if (f == INVALID_HANDLE_VALUE) return true;
            std::vector<std::wstring> gone;
            do
            {
                std::wstring n = fd.cFileName;
                if (n == L"." || n == L".." || names.count(Lower(n))) continue;
                CF_IN_SYNC_STATE st; bool isPh = false;
                if (PlaceholderInfo(dirFull + L"\\" + n, st, isPh) && isPh && st == CF_IN_SYNC_STATE_IN_SYNC && !(fd.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY)) gone.push_back(n);
            } while (FindNextFileW(f, &fd));
            FindClose(f);
            for (auto& n : gone)
            {
                { std::lock_guard<std::mutex> g(g_lk); g_selfWrites.insert(Lower(rel + L"\\" + n)); }
                DeleteFileW((dirFull + L"\\" + n).c_str());
            }   // Meldung an den Server unterdrückt: rel ist dort schon weg
    return true;
}

// Ordner, die schon auf dem PC angelegt sind (auch aus früheren Sitzungen), regelmäßig abgleichen.
// Ohne das bekämen nach einem Neustart bereits geöffnete Ordner nie wieder neue Einträge vom Server.
static void SeedPopulated(const std::wstring& rel, int depth)
{
    if (depth > 12) return;
    std::wstring dirFull = g_root + (rel.empty() ? L"" : L"\\" + rel);
    WIN32_FIND_DATAW fd; HANDLE f = FindFirstFileExW((dirFull + L"\\*").c_str(), FindExInfoBasic, &fd, FindExSearchLimitToDirectories, nullptr, 0);
    if (f == INVALID_HANDLE_VALUE) return;
    std::vector<std::wstring> subs; bool any = false;
    do
    {
        std::wstring n = fd.cFileName;
        if (n == L"." || n == L"..") continue;
        any = true;
        // nur Ordner, deren Inhalt schon angelegt ist – sonst würde das Auflisten den ganzen Server herunterholen
        if ((fd.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) && !(CfGetPlaceholderStateFromFindData(&fd) & CF_PLACEHOLDER_STATE_PARTIAL))
            subs.push_back(rel.empty() ? n : rel + L"\\" + n);
    } while (FindNextFileW(f, &fd));
    FindClose(f);
    if (any) { std::lock_guard<std::mutex> g(g_lk); g_populated.insert(rel); }
    for (auto& s2 : subs) SeedPopulated(s2, depth + 1);
}

// Alle 5 Minuten: alle angelegten Ordner abgleichen
static void Refresher()
{
    std::this_thread::sleep_for(std::chrono::seconds(20));
    SeedPopulated(L"", 0);
    for (;;)
    {
        std::vector<std::wstring> dirs;
        { std::lock_guard<std::mutex> g(g_lk); dirs.assign(g_populated.begin(), g_populated.end()); }
        for (auto& rel : dirs) RefreshDir(rel);   // ein fehlschlagender Ordner hält die anderen nicht mehr auf
        std::this_thread::sleep_for(std::chrono::minutes(5));
    }
}

// Auftrag der App: diesen Ordner sofort abgleichen (z. B. „offline verfügbar machen“ für eine Datei, die neu auf dem Server ist)
static void Control()
{
    for (;;)
    {
        HANDLE p = CreateNamedPipeW(L"\\\\.\\pipe\\RAIDPool.SyncCtl.v1", PIPE_ACCESS_DUPLEX, PIPE_TYPE_BYTE | PIPE_WAIT, PIPE_UNLIMITED_INSTANCES, 4096, 4096, 0, nullptr);
        if (p == INVALID_HANDLE_VALUE) { std::this_thread::sleep_for(std::chrono::seconds(2)); continue; }
        if (!ConnectNamedPipe(p, nullptr) && GetLastError() != ERROR_PIPE_CONNECTED) { CloseHandle(p); continue; }
        std::string ln; char c; DWORD n;
        while (ReadFile(p, &c, 1, &n, nullptr) && n == 1 && c != '\n') ln += c;
        std::wstring rel = W(ln);
        while (!rel.empty() && rel.back() == L'\\') rel.pop_back();
        while (!rel.empty() && rel.front() == L'\\') rel.erase(0, 1);
        char ok = RefreshDir(rel) ? '1' : '0';
        if (ok == '1') { std::lock_guard<std::mutex> g(g_lk); g_populated.insert(rel); }
        WriteFile(p, &ok, 1, &n, nullptr); FlushFileBuffers(p);
        DisconnectNamedPipe(p); CloseHandle(p);
    }
}

// Zustand für die App (sie zeigt Fehler an und ergänzt bei Bedarf den Explorer-Eintrag selbst)
static void Status(const std::wstring& st)
{
    wchar_t la[MAX_PATH] = {};
    if (!GetEnvironmentVariableW(L"LOCALAPPDATA", la, MAX_PATH)) return;
    std::wstring dir = std::wstring(la) + L"\\RAIDPool";
    CreateDirectoryW(dir.c_str(), nullptr);
    HANDLE h = CreateFileW((dir + L"\\sync-status.txt").c_str(), GENERIC_WRITE, FILE_SHARE_READ, nullptr, CREATE_ALWAYS, 0, nullptr);
    if (h == INVALID_HANDLE_VALUE) return;
    std::string u = U8(st); DWORD n; WriteFile(h, u.data(), (DWORD)u.size(), &n, nullptr); CloseHandle(h);
}

// ---------- Anmelden beim System ----------
static std::wstring UserSid()
{
    HANDLE t; if (!OpenProcessToken(GetCurrentProcess(), TOKEN_QUERY, &t)) return L"user";
    DWORD n = 0; GetTokenInformation(t, TokenUser, nullptr, 0, &n);
    std::vector<BYTE> b(n);
    std::wstring r = L"user";
    if (GetTokenInformation(t, TokenUser, b.data(), n, &n))
    {
        LPWSTR s = nullptr;
        if (ConvertSidToStringSidW(((TOKEN_USER*)b.data())->User.Sid, &s)) { r = s; LocalFree(s); }
    }
    CloseHandle(t);
    return r;
}

static std::wstring SyncRootId() { return L"RAIDPool!" + UserSid() + L"!Server"; }

static bool Register()
{
    try
    {
        StorageProviderSyncRootInfo info;
        info.Id(SyncRootId());
        info.Path(StorageFolder::GetFolderFromPathAsync(g_root).get());
        info.DisplayNameResource(L"RAIDPool");
        info.IconResource(g_exe + L",0");
        info.HydrationPolicy(StorageProviderHydrationPolicy::Progressive);
        info.HydrationPolicyModifier(StorageProviderHydrationPolicyModifier::AutoDehydrationAllowed);
        info.PopulationPolicy(StorageProviderPopulationPolicy::Full);
        info.InSyncPolicy(StorageProviderInSyncPolicy::FileLastWriteTime | StorageProviderInSyncPolicy::DirectoryLastWriteTime);
        info.HardlinkPolicy(StorageProviderHardlinkPolicy::None);
        info.ShowSiblingsAsGroup(false);
        info.Version(L"1.0");
        StorageProviderItemPropertyDefinition copiesDef;
        copiesDef.Id(1);
        copiesDef.DisplayNameResource(L"Kopien");
        info.StorageProviderItemPropertyDefinitions().Append(copiesDef);
        info.Context(winrt::Windows::Security::Cryptography::CryptographicBuffer::ConvertStringToBinary(SyncRootId(), winrt::Windows::Security::Cryptography::BinaryStringEncoding::Utf8));
        StorageProviderSyncRootManager::Register(info);
        Status(L"winrt");
        return true;
    }
    catch (winrt::hresult_error const& e) { Status(L"winrt-failed " + std::to_wstring((unsigned)(int32_t)e.code()) + L" " + std::wstring(e.message().c_str())); }
    catch (...) { Status(L"winrt-failed"); }
    // Rückfall ohne Explorer-Eintrag: nur Cloud-Files
    CF_SYNC_REGISTRATION reg = { sizeof(reg) };
    reg.ProviderName = L"RAIDPool";
    reg.ProviderVersion = L"1.0";
    reg.ProviderId = { 0x7c1ae966, 0x3b4d, 0x4e2a, { 0x9f, 0x11, 0x52, 0x41, 0x49, 0x44, 0x50, 0x53 } };
    CF_SYNC_POLICIES pol = { sizeof(pol) };
    pol.Hydration.Primary = CF_HYDRATION_POLICY_PROGRESSIVE;
    pol.Population.Primary = CF_POPULATION_POLICY_FULL;
    pol.InSync = CF_INSYNC_POLICY_TRACK_FILE_LAST_WRITE_TIME | CF_INSYNC_POLICY_TRACK_DIRECTORY_LAST_WRITE_TIME;
    pol.HardLink = CF_HARDLINK_POLICY_NONE;
    HRESULT hr = CfRegisterSyncRoot(g_root.c_str(), &reg, &pol, CF_REGISTER_FLAG_UPDATE);
    if (SUCCEEDED(hr)) { Status(L"cf"); return true; }
    Status(L"error register " + std::to_wstring((unsigned)hr));
    return false;
}

int WINAPI wWinMain(HINSTANCE, HINSTANCE, LPWSTR, int)
{
    int argc = 0; LPWSTR* argv = CommandLineToArgvW(GetCommandLineW(), &argc);
    winrt::init_apartment(winrt::apartment_type::multi_threaded);
    if (argc >= 2 && std::wstring(argv[1]) == L"--unregister-all")
    {   // beim Deinstallieren: Ordner aus dem Explorer abmelden (Dateien darin bleiben liegen)
        try
        {
            auto info = StorageProviderSyncRootManager::GetSyncRootInformationForId(SyncRootId());
            std::wstring p = info.Path().Path().c_str();
            StorageProviderSyncRootManager::Unregister(SyncRootId());
            CfUnregisterSyncRoot(p.c_str());
        }
        catch (...) {}
        return 0;
    }
    if (argc >= 3 && std::wstring(argv[1]) == L"--unregister")
    {
        g_root = argv[2];
        try { StorageProviderSyncRootManager::Unregister(SyncRootId()); } catch (...) {}
        CfUnregisterSyncRoot(g_root.c_str());
        return 0;
    }
    if (argc < 3) return 1;
    g_root = argv[1]; g_exe = argv[2];
    while (!g_root.empty() && g_root.back() == L'\\') g_root.pop_back();
    CreateDirectoryW(g_root.c_str(), nullptr);
    g_rootNorm = g_root.size() >= 2 && g_root[1] == L':' ? g_root.substr(2) : g_root;
    if (!Register()) return 2;

    CF_CALLBACK_REGISTRATION table[] = {
        { CF_CALLBACK_TYPE_FETCH_PLACEHOLDERS, OnFetchPlaceholders },
        { CF_CALLBACK_TYPE_FETCH_DATA, OnFetchData },
        { CF_CALLBACK_TYPE_CANCEL_FETCH_DATA, OnCancelFetch },
        { CF_CALLBACK_TYPE_NOTIFY_DELETE, OnDelete },
        { CF_CALLBACK_TYPE_NOTIFY_RENAME, OnRename },
        CF_CALLBACK_REGISTRATION_END
    };
    HRESULT hc = CfConnectSyncRoot(g_root.c_str(), table, nullptr, CF_CONNECT_FLAG_REQUIRE_PROCESS_INFO | CF_CONNECT_FLAG_REQUIRE_FULL_FILE_PATH, &g_key);
    if (FAILED(hc)) { Status(L"error connect " + std::to_wstring((unsigned)hc)); return 3; }
    { std::lock_guard<std::mutex> g(g_lk); g_populated.insert(L""); }
    std::thread(Watcher).detach();
    std::thread(Refresher).detach();
    std::thread(Control).detach();
    // läuft, solange die App läuft (die App beendet uns beim Beenden bzw. Ausschalten)
    std::vector<char> b;
    for (;;)
    {
        Sleep(15000);
        if (!Ask(L"P\t", b, 5000))
        {   // App weg? Noch einmal kurz warten, dann aufhören
            Sleep(30000);
            if (!Ask(L"P\t", b, 5000)) break;
        }
    }
    CfDisconnectSyncRoot(g_key);
    return 0;
}
