// RAIDPool – Vorschaubilder im Windows-Explorer für Dateien auf dem RAIDPool-Server.
// Liegt die Datei auf einer Netzwerkfreigabe, fragt die Erweiterung die RAIDPool-App (Named Pipe); die App holt das
// fertige Vorschaubild vom Server – Windows muss die Datei nicht übers Netz lesen. Für alles andere (lokale Dateien,
// fremde Server, App nicht gestartet) wird der bisherige Windows-Vorschau-Anbieter des Dateityps verwendet.
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <shlobj.h>
#include <shlwapi.h>
#include <thumbcache.h>
#include <propsys.h>
#include <wincodec.h>
#include <string>
#include <vector>
#include <new>

#pragma comment(lib, "ole32.lib")
#pragma comment(lib, "shlwapi.lib")
#pragma comment(lib, "windowscodecs.lib")
#pragma comment(lib, "mpr.lib")
#pragma comment(lib, "advapi32.lib")
#pragma comment(lib, "uuid.lib")
#pragma comment(lib, "gdi32.lib")

// {7C1AE966-3B4D-4E2A-9F11-52414944504F}
static const CLSID CLSID_RpThumb = { 0x7c1ae966, 0x3b4d, 0x4e2a, { 0x9f, 0x11, 0x52, 0x41, 0x49, 0x44, 0x50, 0x4f } };

static HMODULE g_module = nullptr;
static LONG g_refs = 0;

// ------------------------------------------------------------------ Hilfen
static bool IsNetworkPath(const std::wstring& p)
{
    if (p.size() > 2 && p[0] == L'\\' && p[1] == L'\\') return true;
    if (p.size() > 2 && p[1] == L':')
    {
        wchar_t root[4] = { p[0], L':', L'\\', 0 };
        return GetDriveTypeW(root) == DRIVE_REMOTE;
    }
    return false;
}

static std::wstring ExtOf(const std::wstring& p)
{
    const wchar_t* e = PathFindExtensionW(p.c_str());
    std::wstring s = e ? e : L"";
    for (auto& c : s) c = (wchar_t)towlower(c);
    return s;
}

// Bisheriger Anbieter des Dateityps (beim Einrichten von der App gemerkt)
static bool OriginalClsid(const std::wstring& ext, CLSID* out)
{
    wchar_t buf[64] = {}; DWORD cb = sizeof(buf);
    std::wstring key = L"Software\\RAIDPool\\ThumbOrig";
    if (RegGetValueW(HKEY_CURRENT_USER, key.c_str(), ext.c_str(), RRF_RT_REG_SZ, nullptr, buf, &cb) != ERROR_SUCCESS) return false;
    if (FAILED(CLSIDFromString(buf, out))) return false;
    return !IsEqualCLSID(*out, CLSID_RpThumb);
}

// Anfrage an die RAIDPool-App: "Pfad\nGröße" → 4 Byte Länge + JPEG/PNG (Länge 0 = nicht vom Server)
static bool AskApp(const std::wstring& path, UINT cx, std::vector<BYTE>& img)
{
    const wchar_t* pipe = L"\\\\.\\pipe\\RAIDPool.Thumb.v1";
    if (!WaitNamedPipeW(pipe, 150)) return false;
    HANDLE h = CreateFileW(pipe, GENERIC_READ | GENERIC_WRITE, 0, nullptr, OPEN_EXISTING, 0, nullptr);
    if (h == INVALID_HANDLE_VALUE) return false;
    DWORD mode = PIPE_READMODE_BYTE; SetNamedPipeHandleState(h, &mode, nullptr, nullptr);
    std::wstring req = path + L"\n" + std::to_wstring(cx) + L"\n";
    int n = WideCharToMultiByte(CP_UTF8, 0, req.c_str(), (int)req.size(), nullptr, 0, nullptr, nullptr);
    std::string u(n, '\0');
    WideCharToMultiByte(CP_UTF8, 0, req.c_str(), (int)req.size(), &u[0], n, nullptr, nullptr);
    DWORD w = 0;
    bool ok = WriteFile(h, u.data(), (DWORD)u.size(), &w, nullptr) && w == u.size();
    UINT32 len = 0; DWORD r = 0;
    if (ok) ok = ReadFile(h, &len, 4, &r, nullptr) && r == 4 && len > 0 && len < 32 * 1024 * 1024;
    if (ok)
    {
        img.resize(len);
        DWORD got = 0;
        while (ok && got < len)
        {
            DWORD k = 0;
            ok = ReadFile(h, img.data() + got, len - got, &k, nullptr) && k > 0;
            got += k;
        }
    }
    CloseHandle(h);
    return ok;
}

// Bild (JPEG/PNG) → 32-Bit-HBITMAP, längste Seite = cx
static HRESULT Decode(const std::vector<BYTE>& data, UINT cx, HBITMAP* out)
{
    IWICImagingFactory* f = nullptr;
    HRESULT hr = CoCreateInstance(CLSID_WICImagingFactory, nullptr, CLSCTX_INPROC_SERVER, IID_PPV_ARGS(&f));
    if (FAILED(hr)) return hr;
    IWICStream* st = nullptr; IWICBitmapDecoder* dec = nullptr; IWICBitmapFrameDecode* fr = nullptr;
    IWICBitmapScaler* sc = nullptr; IWICFormatConverter* cv = nullptr;
    hr = f->CreateStream(&st);
    if (SUCCEEDED(hr)) hr = st->InitializeFromMemory((BYTE*)data.data(), (DWORD)data.size());
    if (SUCCEEDED(hr)) hr = f->CreateDecoderFromStream(st, nullptr, WICDecodeMetadataCacheOnDemand, &dec);
    if (SUCCEEDED(hr)) hr = dec->GetFrame(0, &fr);
    UINT w = 0, h = 0;
    if (SUCCEEDED(hr)) hr = fr->GetSize(&w, &h);
    if (SUCCEEDED(hr) && (w == 0 || h == 0)) hr = E_FAIL;
    UINT tw = w, th = h;
    if (SUCCEEDED(hr) && (w > cx || h > cx))
    {
        if (w >= h) { tw = cx; th = max(1u, (UINT)((double)h * cx / w)); }
        else { th = cx; tw = max(1u, (UINT)((double)w * cx / h)); }
    }
    if (SUCCEEDED(hr)) hr = f->CreateBitmapScaler(&sc);
    if (SUCCEEDED(hr)) hr = sc->Initialize(fr, tw, th, WICBitmapInterpolationModeFant);
    if (SUCCEEDED(hr)) hr = f->CreateFormatConverter(&cv);
    if (SUCCEEDED(hr)) hr = cv->Initialize(sc, GUID_WICPixelFormat32bppBGRA, WICBitmapDitherTypeNone, nullptr, 0, WICBitmapPaletteTypeCustom);
    if (SUCCEEDED(hr))
    {
        BITMAPINFO bi = {};
        bi.bmiHeader.biSize = sizeof(bi.bmiHeader);
        bi.bmiHeader.biWidth = (LONG)tw;
        bi.bmiHeader.biHeight = -(LONG)th;
        bi.bmiHeader.biPlanes = 1;
        bi.bmiHeader.biBitCount = 32;
        bi.bmiHeader.biCompression = BI_RGB;
        void* bits = nullptr;
        HBITMAP bmp = CreateDIBSection(nullptr, &bi, DIB_RGB_COLORS, &bits, nullptr, 0);
        if (!bmp) hr = E_OUTOFMEMORY;
        else
        {
            hr = cv->CopyPixels(nullptr, tw * 4, tw * 4 * th, (BYTE*)bits);
            if (SUCCEEDED(hr)) *out = bmp; else DeleteObject(bmp);
        }
    }
    if (cv) cv->Release(); if (sc) sc->Release(); if (fr) fr->Release(); if (dec) dec->Release(); if (st) st->Release(); f->Release();
    return hr;
}

// ------------------------------------------------------------------ Anbieter
class RpThumb : public IInitializeWithItem, public IThumbnailProvider
{
    LONG m_ref = 1;
    IShellItem* m_item = nullptr;
    std::wstring m_path;
public:
    RpThumb() { InterlockedIncrement(&g_refs); }
    ~RpThumb() { if (m_item) m_item->Release(); InterlockedDecrement(&g_refs); }

    IFACEMETHODIMP QueryInterface(REFIID riid, void** ppv)
    {
        if (!ppv) return E_POINTER;
        if (riid == IID_IUnknown || riid == IID_IInitializeWithItem) *ppv = static_cast<IInitializeWithItem*>(this);
        else if (riid == IID_IThumbnailProvider) *ppv = static_cast<IThumbnailProvider*>(this);
        else { *ppv = nullptr; return E_NOINTERFACE; }
        AddRef();
        return S_OK;
    }
    IFACEMETHODIMP_(ULONG) AddRef() { return InterlockedIncrement(&m_ref); }
    IFACEMETHODIMP_(ULONG) Release() { LONG r = InterlockedDecrement(&m_ref); if (!r) delete this; return r; }

    IFACEMETHODIMP Initialize(IShellItem* psi, DWORD)
    {
        if (!psi) return E_INVALIDARG;
        if (m_item) m_item->Release();
        m_item = psi; m_item->AddRef();
        PWSTR p = nullptr;
        if (SUCCEEDED(psi->GetDisplayName(SIGDN_FILESYSPATH, &p)) && p) { m_path = p; CoTaskMemFree(p); }
        return S_OK;
    }

    IFACEMETHODIMP GetThumbnail(UINT cx, HBITMAP* phbmp, WTS_ALPHATYPE* pdwAlpha)
    {
        if (!phbmp || !pdwAlpha) return E_POINTER;
        *phbmp = nullptr;
        if (!m_path.empty() && IsNetworkPath(m_path))
        {
            std::vector<BYTE> img;
            if (AskApp(m_path, cx, img) && SUCCEEDED(Decode(img, cx, phbmp)))
            {
                *pdwAlpha = WTSAT_ARGB;
                return S_OK;
            }
        }
        return Delegate(cx, phbmp, pdwAlpha);
    }

private:
    // Bisherigen Windows-Anbieter verwenden
    HRESULT Delegate(UINT cx, HBITMAP* phbmp, WTS_ALPHATYPE* pdwAlpha)
    {
        CLSID orig;
        if (!m_item || !OriginalClsid(ExtOf(m_path), &orig)) return E_FAIL;
        IThumbnailProvider* tp = nullptr;
        HRESULT hr = CoCreateInstance(orig, nullptr, CLSCTX_INPROC_SERVER | CLSCTX_LOCAL_SERVER, IID_PPV_ARGS(&tp));
        if (FAILED(hr)) return hr;
        bool init = false;
        IInitializeWithItem* ii = nullptr;
        if (SUCCEEDED(tp->QueryInterface(IID_PPV_ARGS(&ii))))
        {
            init = SUCCEEDED(ii->Initialize(m_item, STGM_READ)); ii->Release();
        }
        if (!init)
        {
            IInitializeWithStream* is = nullptr;
            if (SUCCEEDED(tp->QueryInterface(IID_PPV_ARGS(&is))))
            {
                IStream* s = nullptr;
                if (SUCCEEDED(m_item->BindToHandler(nullptr, BHID_Stream, IID_PPV_ARGS(&s))))
                {
                    init = SUCCEEDED(is->Initialize(s, STGM_READ)); s->Release();
                }
                is->Release();
            }
        }
        if (!init && !m_path.empty())
        {
            IInitializeWithFile* iff = nullptr;
            if (SUCCEEDED(tp->QueryInterface(IID_PPV_ARGS(&iff))))
            {
                init = SUCCEEDED(iff->Initialize(m_path.c_str(), STGM_READ)); iff->Release();
            }
        }
        hr = init ? tp->GetThumbnail(cx, phbmp, pdwAlpha) : E_FAIL;
        tp->Release();
        return hr;
    }
};

class Factory : public IClassFactory
{
    LONG m_ref = 1;
public:
    IFACEMETHODIMP QueryInterface(REFIID riid, void** ppv)
    {
        if (!ppv) return E_POINTER;
        if (riid == IID_IUnknown || riid == IID_IClassFactory) { *ppv = static_cast<IClassFactory*>(this); AddRef(); return S_OK; }
        *ppv = nullptr; return E_NOINTERFACE;
    }
    IFACEMETHODIMP_(ULONG) AddRef() { return InterlockedIncrement(&m_ref); }
    IFACEMETHODIMP_(ULONG) Release() { LONG r = InterlockedDecrement(&m_ref); if (!r) delete this; return r; }
    IFACEMETHODIMP CreateInstance(IUnknown* outer, REFIID riid, void** ppv)
    {
        if (outer) return CLASS_E_NOAGGREGATION;
        RpThumb* t = new (std::nothrow) RpThumb();
        if (!t) return E_OUTOFMEMORY;
        HRESULT hr = t->QueryInterface(riid, ppv);
        t->Release();
        return hr;
    }
    IFACEMETHODIMP LockServer(BOOL lock) { if (lock) InterlockedIncrement(&g_refs); else InterlockedDecrement(&g_refs); return S_OK; }
};

// ------------------------------------------------------------------ DLL
BOOL APIENTRY DllMain(HMODULE h, DWORD reason, LPVOID)
{
    if (reason == DLL_PROCESS_ATTACH) { g_module = h; DisableThreadLibraryCalls(h); }
    return TRUE;
}

STDAPI DllGetClassObject(REFCLSID clsid, REFIID riid, void** ppv)
{
    if (!IsEqualCLSID(clsid, CLSID_RpThumb)) return CLASS_E_CLASSNOTAVAILABLE;
    Factory* f = new (std::nothrow) Factory();
    if (!f) return E_OUTOFMEMORY;
    HRESULT hr = f->QueryInterface(riid, ppv);
    f->Release();
    return hr;
}

STDAPI DllCanUnloadNow() { return g_refs == 0 ? S_OK : S_FALSE; }
