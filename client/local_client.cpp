// Local platform library for a self-hosted server. Contains no game code or data.
//
//  1. Answers the platform API with a made-up local player: there is no account and nothing is sent anywhere.
//  2. Sends the connections the game opens to its retired servers to this PC instead (names, ports 80 and 443), also without internet.
//  3. Makes the game accept this PC's own certificates and skip the remote key service.
//  4. Asks the game to have the models of the match ready before they are needed.
//  5. Keeps the narrator of the menus quiet until the match begins.
//
// It only works with that game: in any other program it refuses to load (see ThisGame).
//
// Result codes of the platform API follow upc_r2 by ServerEmus (MIT, Copyright (c) 2025 Server emulators).
#define WIN32_LEAN_AND_MEAN
#define SECURITY_WIN32
#include <winsock2.h>
#include <ws2tcpip.h>
#include <windows.h>
#include <objbase.h>
#include <wincrypt.h>
#include <security.h>
#include <schannel.h>
#include <tlhelp32.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <ctype.h>

typedef void (*UPC_Callback)(int32_t result, void* userData);
struct Pending {
    UPC_Callback fn;
    int32_t result;
    void* userData;
};
static SRWLOCK g_lock = SRWLOCK_INIT;
static Pending g_queue[256];
static int g_n = 0;
static int32_t g_nextId = 1;
static int32_t Later(UPC_Callback cb, int32_t result, void* ud) {
    AcquireSRWLockExclusive(&g_lock);
    if (cb && g_n < 256) g_queue[g_n++] = {cb, result, ud};
    int32_t id = g_nextId++;
    ReleaseSRWLockExclusive(&g_lock);
    return id;
}
struct Presence {
    uint32_t status, _p1;
    const char* details;
    uint32_t titleId, _p2;
    const char* title;
    const char* mpId;
    int32_t joinable, _p3;
    uint64_t extra[8];
};
struct User {
    const char* id;
    const char* name;
    uint32_t rel, _p1;
    Presence* presence;
    uint64_t pad[16];
};
struct DummyList {
    uint32_t count;
    void** items;
};
typedef User DummyUser;
static const char* PlayerName() {
    static char n[64];
    DWORD k = GetEnvironmentVariableA("FR_NAME", n, sizeof n);
    return k && k < sizeof n ? n : "Player";
}
static Presence g_pres = {1, 0, "Online", 0, 0, "", "", 0, 0, {0}};
static User g_user = {"11111111-2222-3333-4444-555555555555", PlayerName(), 0, 0, &g_pres, {0}};
static DummyList g_empty = {0, nullptr};
static const char* g_ticket =
    "eyJhbGciOiJub25lIiwidHlwIjoiSldUIn0."
    "eyJzdWIiOiIxMTExMTExMS0yMjIyLTMzMzMtNDQ0NC01NTU1NTU1NTU1NTUiLCJzaWQiOiIyMjIyMjIyMi0zMzMzLTQ0NDQtNTU1NS02NjY2NjY2NjY2NjYiLCJleHAiOjE5OT"
    "k5OTk5OTl9.ZHVtbXlzaWduYXR1cmU";
static const char* g_appId = "83044e69-1111-2222-3333-444444444444";
static const char* g_lang = "en-US";
static const char* g_email = "localplayer@localhost";
static const char* g_productSig = "LOCAL_MOCK_SIGNATURE";
static int32_t g_nextFileHandle = 1;
enum : int32_t { UPC_Ok = 0, UPC_CommunicationError = -4, UPC_NotFound = -6, UPC_EOF = -7 };

static void Log(const char* t) {
    FILE* f = nullptr;
    fopen_s(&f, "local_client.log", "a");
    if (f) {
        fprintf(f, "%s\n", t);
        fclose(f);
    }
}
// Test switches: FR_SKIP holds the letters of the parts to leave out (see Arm and InstallHooks).
static bool On(char part) {
    static char s[32];
    static DWORD n = GetEnvironmentVariableA("FR_SKIP", s, sizeof s);
    return !(n && n < sizeof s && strchr(s, part));
}

// --- 2. network ---------------------------------------------------------------------------------
static bool InstallHook(void* target, void* detour, void** origOut) {
    if (!target) return false;
    BYTE* p = (BYTE*)target;
    size_t off = 0;
    while (off < 14) {
        BYTE* c = p + off;
        size_t len = 0;
        bool rex = (c[0] >= 0x40 && c[0] <= 0x4F);
        if (c[0] >= 0x50 && c[0] <= 0x57)
            len = 1;
        else if (rex && c[1] >= 0x50 && c[1] <= 0x57)
            len = 2;
        else if (rex && (c[1] == 0x89 || c[1] == 0x8B || c[1] == 0x8D) && (c[2] & 0xC0) == 0x40)
            len = ((c[2] & 7) == 4) ? 5 : 4;
        else if (rex && (c[1] == 0x89 || c[1] == 0x8B || c[1] == 0x8D) && (c[2] & 0xC0) == 0x80)
            len = ((c[2] & 7) == 4) ? 8 : 7;
        else if (c[0] == 0x48 && (c[1] == 0x83 || c[1] == 0x81) && (c[2] == 0xEC || c[2] == 0xC4))
            len = (c[1] == 0x83) ? 4 : 7;
        else if (rex && (c[1] == 0x8B || c[1] == 0x89 || c[1] == 0x33 || c[1] == 0x31 || c[1] == 0x85) && c[2] >= 0xC0)
            len = 3;
        else if (rex && c[1] == 0x8B && (c[2] & 0xC7) == 0x05)
            len = 7;
        else if ((c[0] == 0x8B || c[0] == 0x89 || c[0] == 0x33 || c[0] == 0x31) && c[1] >= 0xC0)
            len = 2;
        else if (c[0] == 0xC6 && c[1] == 0x44 && c[2] == 0x24)
            len = 5;
        else if (c[0] == 0x90)
            len = 1;
        else if (c[0] == 0x66 && c[1] == 0x90)
            len = 2;
        else if (c[0] == 0x0F && c[1] == 0x1F && c[2] == 0x40)
            len = 4;
        else if (c[0] == 0x0F && c[1] == 0x1F && c[2] == 0x44)
            len = 5;
        if (len == 0) return false;
        off += len;
    }
    BYTE* tramp = (BYTE*)VirtualAlloc(nullptr, 64, MEM_COMMIT | MEM_RESERVE, PAGE_EXECUTE_READWRITE);
    memcpy(tramp, p, off);
    tramp[off] = 0xFF;
    tramp[off + 1] = 0x25;
    *(uint32_t*)(tramp + off + 2) = 0;
    *(uint64_t*)(tramp + off + 6) = (uint64_t)(p + off);
    *origOut = tramp;

    DWORD old;
    VirtualProtect(p, off, PAGE_EXECUTE_READWRITE, &old);
    p[0] = 0xFF;
    p[1] = 0x25;
    *(uint32_t*)(p + 2) = 0;
    *(uint64_t*)(p + 6) = (uint64_t)detour;
    for (size_t i = 14; i < off; ++i) p[i] = 0x90;
    VirtualProtect(p, off, old, &old);
    FlushInstructionCache(GetCurrentProcess(), p, off);
    return true;
}

// The domains come from the launcher (FR_HOSTS, separated by spaces). Without them, every name is taken for a retired one.
static bool Retired(const char* h) {
    static char hosts[512];
    static DWORD n = GetEnvironmentVariableA("FR_HOSTS", hosts, sizeof hosts);
    if (!h || !*h) return false;
    char b[256];
    size_t i = 0;
    for (; h[i] && i < 255; ++i) b[i] = (char)tolower((unsigned char)h[i]);
    b[i] = 0;
    if (!n || n >= sizeof hosts) return !isdigit((unsigned char)b[0]) && !strchr(b, ':') && strcmp(b, "localhost");
    if (strstr(b, "mixpanel.com")) return true;  // telemetry
    char d[512];
    memcpy(d, hosts, sizeof d);
    char* rest = nullptr;
    for (char* x = strtok_s(d, " ", &rest); x; x = strtok_s(nullptr, " ", &rest))
        if (strstr(b, x)) return true;
    return false;
}
static bool Retired(const wchar_t* h) {
    if (!h) return false;
    char b[256];
    size_t i = 0;
    for (; h[i] && i < 255; ++i) b[i] = (char)h[i];
    b[i] = 0;
    return Retired(b);
}
static decltype(&GetAddrInfoW) o_infoW;
static decltype(&getaddrinfo) o_info;
static decltype(&GetAddrInfoExW) o_infoEx;
static decltype(&connect) o_connect;
static decltype(&WSAConnect) o_wsaconnect;
static INT WSAAPI h_infoW(PCWSTR n, PCWSTR s, const ADDRINFOW* h, PADDRINFOW* r) { return o_infoW(Retired(n) ? L"127.0.0.1" : n, s, h, r); }
static INT WSAAPI h_info(PCSTR n, PCSTR s, const ADDRINFOA* h, PADDRINFOA* r) { return o_info(Retired(n) ? "127.0.0.1" : n, s, h, r); }
static INT WSAAPI h_infoEx(PCWSTR n, PCWSTR s, DWORD ns, LPGUID id, const ADDRINFOEXW* h, PADDRINFOEXW* r, timeval* t, LPOVERLAPPED ov,
                           LPLOOKUPSERVICE_COMPLETION_ROUTINE cb, LPHANDLE lh) {
    return o_infoEx(Retired(n) ? L"127.0.0.1" : n, s, ns, id, h, r, t, ov, cb, lh);
}
static const sockaddr* Local(const sockaddr* a, sockaddr_in* b) {
    if (!a || a->sa_family != AF_INET) return a;
    *b = *(const sockaddr_in*)a;
    u_short p = ntohs(b->sin_port);
    if (p != 443 && p != 80) return a;
    b->sin_addr.s_addr = htonl(INADDR_LOOPBACK);
    b->sin_port = htons(p == 443 ? 9443 : 8080);
    return (const sockaddr*)b;
}
static int WSAAPI h_connect(SOCKET s, const sockaddr* a, int n) {
    sockaddr_in b;
    return o_connect(s, Local(a, &b), n);
}
static int WSAAPI h_wsaconnect(SOCKET s, const sockaddr* a, int n, LPWSABUF c, LPWSABUF d, LPQOS q, LPQOS g) {
    sockaddr_in b;
    return o_wsaconnect(s, Local(a, &b), n, c, d, q, g);
}
// The game asks Windows whether there is a network, and without it gives up before asking for anything. All it needs is this PC: whoever asks
// from the game gets this answer instead, always the same. Of what Windows has there, only what the game uses is here.
static const DWORD CONNECTED = 0x40;  // IPv4, with internet
struct Answer {
    void** calls;
};
extern Answer g_network, g_points, g_point;
static HRESULT WINAPI Not() { return E_NOTIMPL; }
static ULONG WINAPI Counted() { return 1; }  // they last as long as the program
static HRESULT WINAPI NetworkAs(Answer*, const GUID* id, void** out) {
    static const GUID points = {0xB196B284, 0xBAB4, 0x101A, {0xB6, 0x9C, 0x00, 0xAA, 0x00, 0x34, 0x1D, 0x07}};  // IConnectionPointContainer
    *out = *id == points ? &g_points : &g_network;
    return S_OK;
}
static HRESULT WINAPI NetworkConnected(Answer*, short* out) { return *out = -1, S_OK; }
static HRESULT WINAPI NetworkState(Answer*, DWORD* out) { return *out = CONNECTED, S_OK; }
static HRESULT WINAPI FindPoint(Answer*, const GUID*, void** out) { return *out = &g_point, S_OK; }
static HRESULT WINAPI Advise(Answer*, void*, DWORD* cookie) { return *cookie = 1, S_OK; }  // it will never be told of a change
static HRESULT WINAPI Unadvise(Answer*, DWORD) { return S_OK; }
#define UNKNOWN (void*)NetworkAs, (void*)Counted, (void*)Counted
#define NOT (void*)Not
static void* g_networkCalls[] = {UNKNOWN, NOT, NOT, NOT, NOT, NOT, NOT, NOT, NOT, (void*)NetworkConnected, (void*)NetworkConnected, (void*)NetworkState, NOT, NOT};
static void* g_pointsCalls[] = {UNKNOWN, NOT, (void*)FindPoint};
static void* g_pointCalls[] = {UNKNOWN, NOT, NOT, (void*)Advise, (void*)Unadvise, NOT};
Answer g_network = {g_networkCalls}, g_points = {g_pointsCalls}, g_point = {g_pointCalls};
static decltype(&CoCreateInstance) o_create;
static HRESULT WINAPI h_create(REFCLSID what, IUnknown* outer, DWORD where, REFIID as, void** out) {
    static const GUID networks = {0xDCB00C01, 0x570F, 0x4A9B, {0x8D, 0x69, 0x19, 0x9F, 0xDB, 0xA5, 0x72, 0x3B}};  // NetworkListManager
    if (what == networks && out) {
        HMODULE from = nullptr;
        GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS | GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT,
                           (LPCWSTR)__builtin_return_address(0), &from);
        if (!from || from == GetModuleHandleA(nullptr)) {
            Log("the game asks for the network: there is one");
            *out = &g_network;
            return S_OK;
        }
    }
    return o_create(what, outer, where, as, out);
}
// The update manifest is asked for through Windows' own TLS (Schannel), which only trusts Windows' list of certificates. In this program
// that check is replaced by a stricter one: the certificate has to be the one made on this PC, whose path the launcher gives in
// SSL_CERT_FILE. Windows' list is not touched.
static BYTE g_own[8192];
static DWORD g_ownSize = 0;
static SRWLOCK g_credLock = SRWLOCK_INIT;
static CredHandle g_cred[64];
static unsigned g_nCred = 0;
static decltype(&AcquireCredentialsHandleA) o_credA;
static decltype(&AcquireCredentialsHandleW) o_credW;
static decltype(&InitializeSecurityContextA) o_ctxA;
static decltype(&InitializeSecurityContextW) o_ctxW;
static void ReadOwnCertificate() {
    wchar_t path[1024];
    DWORD n = GetEnvironmentVariableW(L"SSL_CERT_FILE", path, 1024);
    FILE* f = nullptr;
    if (!n || n >= 1024 || _wfopen_s(&f, path, L"rb") || !f) return;
    static char pem[8192];
    size_t k = fread(pem, 1, sizeof pem - 1, f);
    fclose(f);
    DWORD size = sizeof g_own;
    if (k && CryptStringToBinaryA(pem, (DWORD)k, CRYPT_STRING_BASE64HEADER, g_own, &size, nullptr, nullptr)) g_ownSize = size;
}
// The credentials with Windows' check turned off, or null when there is nothing to change (it is something else, or already checks by
// itself)
static void* Unchecked(bool schannel, ULONG use, void* data, BYTE* copy) {
    if (!schannel || !(use & SECPKG_CRED_OUTBOUND) || !g_ownSize) return nullptr;
    DWORD version = data ? *(DWORD*)data : SCHANNEL_CRED_VERSION;
    size_t size, flags;
    if (version == 4)
        size = 80, flags = 72;  // SCHANNEL_CRED
    else if (version == 5)
        size = 72, flags = 52;  // SCH_CREDENTIALS
    else
        return nullptr;
    memset(copy, 0, 80);
    if (data)
        memcpy(copy, data, size);
    else
        *(DWORD*)copy = version;
    DWORD* f = (DWORD*)(copy + flags);
    if (*f & SCH_CRED_MANUAL_CRED_VALIDATION) return nullptr;
    *f = (*f & ~(DWORD)SCH_CRED_AUTO_CRED_VALIDATION) | SCH_CRED_MANUAL_CRED_VALIDATION;
    return copy;
}
static void Remember(PCredHandle h) {
    AcquireSRWLockExclusive(&g_credLock);
    g_cred[g_nCred++ % 64] = *h;
    ReleaseSRWLockExclusive(&g_credLock);
}
static SECURITY_STATUS SEC_ENTRY h_credA(LPSTR who, LPSTR package, ULONG use, void* id, void* data, SEC_GET_KEY_FN fn, void* arg,
                                         PCredHandle h, PTimeStamp t) {
    alignas(8) BYTE copy[80];
    bool schannel = package && (!_stricmp(package, UNISP_NAME_A) || !_stricmp(package, SCHANNEL_NAME_A));
    void* changed = Unchecked(schannel, use, data, copy);
    SECURITY_STATUS r = o_credA(who, package, use, id, changed ? changed : data, fn, arg, h, t);
    if (changed && r == SEC_E_OK) Remember(h);
    return r;
}
static SECURITY_STATUS SEC_ENTRY h_credW(LPWSTR who, LPWSTR package, ULONG use, void* id, void* data, SEC_GET_KEY_FN fn, void* arg,
                                         PCredHandle h, PTimeStamp t) {
    alignas(8) BYTE copy[80];
    bool schannel = package && (!_wcsicmp(package, UNISP_NAME_W) || !_wcsicmp(package, SCHANNEL_NAME_W));
    void* changed = Unchecked(schannel, use, data, copy);
    SECURITY_STATUS r = o_credW(who, package, use, id, changed ? changed : data, fn, arg, h, t);
    if (changed && r == SEC_E_OK) Remember(h);
    return r;
}
static SECURITY_STATUS CheckOwn(PCredHandle cred, PCtxtHandle context, SECURITY_STATUS r) {
    if (r != SEC_E_OK || !cred || !context) return r;
    bool ours = false;
    AcquireSRWLockShared(&g_credLock);
    for (unsigned i = 0; i < g_nCred && i < 64; ++i) ours |= g_cred[i].dwLower == cred->dwLower && g_cred[i].dwUpper == cred->dwUpper;
    ReleaseSRWLockShared(&g_credLock);
    if (!ours) return r;
    PCCERT_CONTEXT c = nullptr;
    if (QueryContextAttributesA(context, SECPKG_ATTR_REMOTE_CERT_CONTEXT, &c) != SEC_E_OK || !c) return SEC_E_UNTRUSTED_ROOT;
    bool own = c->cbCertEncoded == g_ownSize && !memcmp(c->pbCertEncoded, g_own, g_ownSize);
    CertFreeCertificateContext(c);
    static LONG once = 0;
    if (own && !InterlockedExchange(&once, 1)) Log("own certificate accepted");
    return own ? SEC_E_OK : SEC_E_UNTRUSTED_ROOT;
}
static SECURITY_STATUS SEC_ENTRY h_ctxA(PCredHandle cred, PCtxtHandle now, SEC_CHAR* host, ULONG req, ULONG r1, ULONG rep,
                                        PSecBufferDesc in, ULONG r2, PCtxtHandle next, PSecBufferDesc out, ULONG* attr, PTimeStamp t) {
    return CheckOwn(cred, next ? next : now, o_ctxA(cred, now, host, req, r1, rep, in, r2, next, out, attr, t));
}
static SECURITY_STATUS SEC_ENTRY h_ctxW(PCredHandle cred, PCtxtHandle now, SEC_WCHAR* host, ULONG req, ULONG r1, ULONG rep,
                                        PSecBufferDesc in, ULONG r2, PCtxtHandle next, PSecBufferDesc out, ULONG* attr, PTimeStamp t) {
    return CheckOwn(cred, next ? next : now, o_ctxW(cred, now, host, req, r1, rep, in, r2, next, out, attr, t));
}

// Why the program closes, for local_client.log: the errors on the way and who asks for the end, as offsets inside the program.
static void LogStack(const char* what, DWORD64 code) {
    static LONG n = 0;
    if (InterlockedIncrement(&n) > 24) return;
    BYTE* base = (BYTE*)GetModuleHandleA(nullptr);
    void* at[24];
    int k = CaptureStackBackTrace(1, 24, at, nullptr);
    char m[640];
    int p = _snprintf_s(m, sizeof m, _TRUNCATE, "%s %llx thread %lu:", what, code, GetCurrentThreadId());
    for (int i = 0; i < k && p > 0 && p < (int)sizeof m - 32; ++i) {
        HMODULE h = nullptr;
        GetModuleHandleExA(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS | GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT, (LPCSTR)at[i], &h);
        char file[MAX_PATH] = "?";
        if (h && (BYTE*)h != base) GetModuleFileNameA(h, file, sizeof file);
        const char* name = strrchr(file, '\\');
        name = name ? name + 1 : file;
        p += _snprintf_s(m + p, sizeof m - p, _TRUNCATE, " %.24s+%llx", (BYTE*)h == base ? "" : name, (DWORD64)((BYTE*)at[i] - (BYTE*)h));
    }
    Log(m);
}
static decltype(&TerminateProcess) o_terminate;
static BOOL WINAPI h_terminate(HANDLE h, UINT code) {
    if (h == GetCurrentProcess() || GetProcessId(h) == GetCurrentProcessId()) LogStack("closed with code", code);
    return o_terminate(h, code);
}
// Only for the game this project is about, in its last version, known by the date and the size its program carries. Any other program that
// loads this library is refused: Windows takes it out again and none of what is here ever runs.
static bool ThisGame() {
    BYTE* base = (BYTE*)GetModuleHandleA(nullptr);
    auto* nt = (IMAGE_NT_HEADERS64*)(base + ((IMAGE_DOS_HEADER*)base)->e_lfanew);
    return nt->FileHeader.TimeDateStamp == 0x6758cfce && nt->OptionalHeader.SizeOfImage == 0xe43b000;
}
// an ordinary end: the thread that asks for it goes through here
extern "C" BOOL WINAPI DllMain(HINSTANCE, DWORD reason, LPVOID) {
    static bool game = false;
    if (reason == DLL_PROCESS_ATTACH) return game = ThisGame();
    if (reason == DLL_PROCESS_DETACH && game) LogStack("ended", 0);
    return TRUE;
}
static void InstallHooks() {
    static LONG once = 0;
    if (InterlockedExchange(&once, 1)) return;
    HMODULE w = LoadLibraryA("ws2_32.dll");
    int k = 0;
    k += InstallHook((void*)GetProcAddress(w, "GetAddrInfoW"), (void*)h_infoW, (void**)&o_infoW);
    k += InstallHook((void*)GetProcAddress(w, "getaddrinfo"), (void*)h_info, (void**)&o_info);
    k += InstallHook((void*)GetProcAddress(w, "GetAddrInfoExW"), (void*)h_infoEx, (void**)&o_infoEx);
    k += InstallHook((void*)GetProcAddress(w, "connect"), (void*)h_connect, (void**)&o_connect);
    k += InstallHook((void*)GetProcAddress(w, "WSAConnect"), (void*)h_wsaconnect, (void**)&o_wsaconnect);
    k += InstallHook((void*)GetProcAddress(LoadLibraryA("combase.dll"), "CoCreateInstance"), (void*)h_create, (void**)&o_create);
    ReadOwnCertificate();
    HMODULE s = LoadLibraryA("sspicli.dll");
    int c = 0;
    c += InstallHook((void*)GetProcAddress(s, "AcquireCredentialsHandleA"), (void*)h_credA, (void**)&o_credA);
    c += InstallHook((void*)GetProcAddress(s, "AcquireCredentialsHandleW"), (void*)h_credW, (void**)&o_credW);
    c += InstallHook((void*)GetProcAddress(s, "InitializeSecurityContextA"), (void*)h_ctxA, (void**)&o_ctxA);
    c += InstallHook((void*)GetProcAddress(s, "InitializeSecurityContextW"), (void*)h_ctxW, (void**)&o_ctxW);
    int e = 0;
    e += InstallHook((void*)GetProcAddress(GetModuleHandleA("kernelbase.dll"), "TerminateProcess"), (void*)h_terminate,
                     (void**)&o_terminate);
    char m[160];
    _snprintf_s(m, sizeof m, _TRUNCATE, "network hooks %d of 6, certificate hooks %d of 4 (own certificate %s), end hook %d of 1", k, c,
                g_ownSize ? "read" : "missing", e);
    Log(m);
}

// --- 3. certificates and session ----------------------------------------------------------------
// Four execution breakpoints (Dr0-Dr3) handled in-process; the program's code is never written.
//  G web services: peer check answers "no"      D session: a local one ("localhost")
//  P keys: made on this PC, no remote service   E match server: certificate check off
static const uintptr_t AT[4] = {0x4268c10, 0xe2ae65, 0x441617, 0x45aa70};
static const char PART[5] = "GDPE";
static BYTE g_session[0x400];
static BYTE* g_base;
static bool Read(const void* from, void* to, SIZE_T n) {
    SIZE_T k = 0;
    return ReadProcessMemory(GetCurrentProcess(), from, to, n, &k) && k == n;
}
static void Used(int i) {
    static LONG n[4];
    if (InterlockedIncrement(&n[i]) == 1) {
        char m[16] = "  used";
        m[0] = PART[i];
        Log(m);
    }
}
// The game gives a name to what happens to it, and one of them is that it leaves a match: why, the message it was reading (a number of the
// game) and what was wrong with it. That goes to local_client.log, which stays on this PC.
static void Clean(char* text) {
    for (; *text; ++text)
        if (*text < 32 || *text > 126) *text = '?';
}
// Its error screens go through the same place: the code that the player sees, and what the game says about it only to itself
static void LogError(const CONTEXT* c) {
    char code[16] = "", why[160] = "";
    Read((void*)(c->Rsp + 0x68), code, sizeof code);  // a short text goes here; a long one, somewhere else
    if (code[15]) code[0] = 0;
    for (int n = sizeof why - 1; c->Rdi && n > 8 && !Read((void*)c->Rdi, why, n); n /= 2) why[0] = 0;
    Clean(code);
    Clean(why);
    SYSTEMTIME t;
    GetLocalTime(&t);
    char m[256];
    _snprintf_s(m, sizeof m, _TRUNCATE, "%02d:%02d:%02d.%03d the game shows the error %s: %s", t.wHour, t.wMinute, t.wSecond, t.wMilliseconds,
                *code ? code : "?", why);
    Log(m);
    LogStack("  asked by", 0);
}
static void LogEnd(const CONTEXT* c, const char* name) {
    if (strstr(name, "OnCriticalError.01")) return LogError(c);
    bool cut = strstr(name, "networkconnection.disconnect.01") != nullptr;
    if (!cut && !strstr(name, "disconnect_from_game_server.01")) return;
    char why[96] = "", detail[160] = "";
    if (cut) {
        // the text may be at the end of what can be read: then, less of it
        for (int n = sizeof why - 1; n > 8 && !Read((void*)c->R15, why, n); n /= 2) why[0] = 0;
        for (int n = sizeof detail - 1; n > 8 && !Read((void*)c->Rsi, detail, n); n /= 2) detail[0] = 0;
        Clean(why);
        Clean(detail);
    }
    SYSTEMTIME t;
    GetLocalTime(&t);
    char m[360];
    if (cut)
        _snprintf_s(m, sizeof m, _TRUNCATE, "%02d:%02d:%02d.%03d the game cuts the match: %s, message %u, %s", t.wHour, t.wMinute, t.wSecond,
                    t.wMilliseconds, why, (unsigned)(c->R12 & 0xFFFF), detail);
    else
        _snprintf_s(m, sizeof m, _TRUNCATE, "%02d:%02d:%02d.%03d the game leaves the match, kind %u", t.wHour, t.wMinute, t.wSecond, t.wMilliseconds,
                    (unsigned)c->R15);
    Log(m);
    LogStack("  asked by", 0);
}
static LONG CALLBACK OnBreak(PEXCEPTION_POINTERS e) {
    DWORD code = e->ExceptionRecord->ExceptionCode;
    if (code == EXCEPTION_ACCESS_VIOLATION || code == EXCEPTION_ILLEGAL_INSTRUCTION) {
        static DWORD64 last = 0;
        DWORD64 at = (DWORD64)e->ExceptionRecord->ExceptionAddress;
        if (at != last) {
            last = at;
            LogStack("error", code);
        }
    }
    if (code != EXCEPTION_SINGLE_STEP) return EXCEPTION_CONTINUE_SEARCH;
    CONTEXT* c = e->ContextRecord;
    int i = 0;
    while (i < 4 && c->Rip != (DWORD64)(g_base + AT[i])) ++i;
    if (i == 4) return EXCEPTION_CONTINUE_SEARCH;
    c->Dr6 = 0;
    if (i == 0) {
        c->Rip = *(DWORD64*)c->Rsp;
        c->Rsp += 8;
        c->Rax = 0;
    } else if (i == 1) {
        c->Rdi = (DWORD64)g_session;
        c->Rip += 7;
    } else if (i == 2) {
        c->Rax &= ~(DWORD64)0xFF;
        c->Rip = (DWORD64)(g_base + 0x44163e);
    } else {
        static const char NAME[] = "priv_get_game_server_certificate_authority.06";
        char b[96];
        BYTE v = 0;
        bool hit = false;
        // the name ends at NAME; reading a fixed length may run past it, which is harmless inside the program's data
        if (Read((void*)c->Rdx, b, sizeof b)) {
            b[95] = 0;
            LogEnd(c, b);
            hit = strstr(b, NAME) && Read((void*)(c->R13 + 0x2a8), &v, 1) && v == 1;
        }
        if (hit) *(BYTE*)(c->R13 + 0x2a8) = 0;
        if (!hit) {
            c->EFlags |= 0x10000;
            return EXCEPTION_CONTINUE_EXECUTION;
        }
        c->Rsp += 8;
        c->Rsi = 0;
        c->Rip = (DWORD64)(g_base + 0x1e7a1d8);
    }
    Used(i);
    return EXCEPTION_CONTINUE_EXECUTION;
}
// The program is packed until it has opened: this place of its code is recognised by its fingerprint (FNV-1a)
static bool Unpacked() {
    BYTE b[5];
    if (!Read(g_base + AT[0], b, sizeof b)) return false;
    DWORD mark = 2166136261u;
    for (BYTE x : b) mark = (mark ^ x) * 16777619u;
    return mark == 0x59f3ca96u;
}
static void Arm() {  // threads not seen before
    static DWORD done[4096];
    static int nd = 0;
    if (!Unpacked()) return;
    DWORD64 on = 0;
    for (int i = 0; i < 4; ++i)
        if (On(PART[i])) on |= (DWORD64)1 << (2 * i);
    HANDLE snap = CreateToolhelp32Snapshot(TH32CS_SNAPTHREAD, 0);
    if (snap == INVALID_HANDLE_VALUE) return;
    THREADENTRY32 t;
    t.dwSize = sizeof t;
    if (Thread32First(snap, &t)) do {
            if (t.th32OwnerProcessID != GetCurrentProcessId() || t.th32ThreadID == GetCurrentThreadId()) continue;
            bool seen = false;
            for (int i = 0; i < nd && i < 4096; ++i)
                if (done[i] == t.th32ThreadID) {
                    seen = true;
                    break;
                }
            if (seen) continue;
            HANDLE h = OpenThread(THREAD_SUSPEND_RESUME | THREAD_GET_CONTEXT | THREAD_SET_CONTEXT, FALSE, t.th32ThreadID);
            if (!h) continue;
            CONTEXT c;
            memset(&c, 0, sizeof c);
            c.ContextFlags = CONTEXT_DEBUG_REGISTERS;
            bool ok = false;
            SuspendThread(h);  // no heap or locks until ResumeThread: the stopped thread may own them
            if (GetThreadContext(h, &c)) {
                c.Dr0 = (DWORD64)(g_base + AT[0]);
                c.Dr1 = (DWORD64)(g_base + AT[1]);
                c.Dr2 = (DWORD64)(g_base + AT[2]);
                c.Dr3 = (DWORD64)(g_base + AT[3]);
                c.Dr7 = (c.Dr7 & ~(DWORD64)0xFFFF00FF) | on;
                c.Dr6 = 0;
                ok = SetThreadContext(h, &c) != 0;
            }
            ResumeThread(h);
            CloseHandle(h);
            if (ok) done[nd++ % 4096] = t.th32ThreadID;
        } while (Thread32Next(snap, &t));
    CloseHandle(snap);
}
static void Narrator();
static DWORD WINAPI Watch(LPVOID) {
    for (;;) {
        Arm();
        Narrator();
        Sleep(150);
    }
}
static void Start() {
    static LONG once = 0;
    if (InterlockedExchange(&once, 1)) return;
    g_base = (BYTE*)GetModuleHandleA(nullptr);
    g_session[0x2bc] = 1;
    memcpy(g_session + 0x2d0, "localhost", 10);
    AddVectoredExceptionHandler(1, OnBreak);
    CreateThread(nullptr, 0, Watch, nullptr, 0, nullptr);
}

// --- 4. models ----------------------------------------------------------------------------------
// Each mode has a list of models that the game gets ready while the match loads and keeps until it ends. The names of launcher/preload.py
// (one per line, in the file of FR_MODELS) are added to the list of every mode, in memory asked for from the game itself, which is who
// gives it back in the end. If anything is not where it should be, nothing is changed.
struct Text {
    char* at;
    uint32_t room;
    BYTE _p[3], outside;  // 1 = the letters are where `at` says; 0 = they fit in these 16 bytes
};
struct List {
    Text* at;
    uint32_t n, room;
};
static_assert(sizeof(Text) == 16 && sizeof(List) == 16, "layout of the game");
static const uintptr_t SEED_A = 0x73b1738, SEED_B = 0x73b1740, TAKE = 0x349e180, GIVE_BACK = 0x349e1a0;
static const uint32_t MOST_MODELS = 400, MOST_MODES = 512;
static uint64_t Word(uint64_t at) {
    uint64_t v = 0;
    return at && Read((void*)at, &v, 8) ? v : 0;
}
// The main object of the game, which it keeps scrambled (same steps as the game at 0x1ad8890)
static uint64_t Client() {
    uint64_t o = Word((uint64_t)g_base + SEED_A) - Word((uint64_t)g_base + SEED_B), s[8];
    o = (o >> 9 | o << 55) + 0x6e0;
    if (!Read((void*)o, s, sizeof s)) return 0;
    const BYTE* kind = (const BYTE*)s;
    int n = kind[0x28] & 3;
    uint64_t v = s[6];
    for (int i = (n ? n : 1) - 1; i >= 0; --i) {
        int k = kind[(i + 1) * 16 - 7] & 3;
        if (k == 0) v = v - s[(i + 1) * 2] + 0xbd61f535807348f0;
        if (k == 1) v = (v - s[(i + 1) * 2]) ^ 0x4850b782369ea882;
    }
    return v;
}
// Whether there is nothing left to do
static bool AddModels(char* names, uint32_t count) {
    uint64_t c = Client(), hidden[2];
    if (!c || !Read((void*)(c + 0x5d0), hidden, sizeof hidden)) return false;
    uint64_t modes = Word(Word((hidden[0] ^ hidden[1] ^ 0x7abe9754c3a072e7) + 0x1a8) + 0x250);
    List table;
    if (!modes || !Read((void*)(modes + 0x6a0), &table, sizeof table)) return false;
    uint32_t n = table.n & 0x7fffffff;
    if (!n || n > MOST_MODES) return false;  // not read yet
    auto take = (void* (*)(size_t))(g_base + TAKE);
    auto give_back = (void (*)(void*))(g_base + GIVE_BACK);
    int done = 0;
    for (uint32_t i = 0; i < n; ++i) {
        uint64_t mode = Word((uint64_t)table.at + i * 24 + 16);
        List now;
        if (!mode || !Read((void*)(mode + 0x200), &now, sizeof now)) continue;
        if (now.n > 64 || now.room > 1024 || now.n > now.room || !now.at != !now.room) continue;  // it does not look like the list
        Text* more = (Text*)take((now.n + count) * sizeof(Text));
        if (!more) continue;
        if (now.n) memcpy(more, now.at, now.n * sizeof(Text));
        char* name = names;
        uint32_t k = now.n;
        for (uint32_t j = 0; j < count; ++j, name += strlen(name) + 1) {
            uint32_t size = (uint32_t)strlen(name) + 1;
            Text t = {(char*)take(size), size, {0, 0, 0}, 1};
            if (!t.at) break;
            memcpy(t.at, name, size);
            more[k++] = t;
        }
        *(List*)(mode + 0x200) = {more, k, now.n + count};
        if (now.at) give_back(now.at);
        ++done;
    }
    char m[96];
    _snprintf_s(m, sizeof m, _TRUNCATE, "models ahead of time: %u in %d of %u modes", count, done, n);
    Log(m);
    return true;
}
// Called in every turn of the game, from its own thread
static void Models() {
    static bool over = !On('M');
    static DWORD next = 0;
    static char names[65536];
    static uint32_t count = 0;
    if (over || (int)(GetTickCount() - next) < 0) return;
    next = GetTickCount() + 500;
    if (!count) {
        wchar_t path[1024];
        DWORD n = GetEnvironmentVariableW(L"FR_MODELS", path, 1024);
        FILE* f = nullptr;
        over = true;
        if (!n || n >= 1024 || _wfopen_s(&f, path, L"rb") || !f) return;
        size_t size = fread(names, 1, sizeof names - 1, f);
        fclose(f);
        size_t to = 0;
        for (size_t i = 0; i < size && count < MOST_MODELS; ++i) {
            if (names[i] != '\n') {
                if (names[i] < 32 || names[i] > 126) return;  // it is not our file
                names[to++] = names[i];
            } else if (to && names[to - 1]) {
                names[to++] = 0;
                ++count;
            }
        }
        if (!count) return;
        over = false;
    }
    if (Unpacked()) over = AddModels(names, count);
}

// --- 5. narrator --------------------------------------------------------------------------------
// The game reads its menus aloud with the voice of Windows, and until told otherwise it does. companion/watcher.py closes the setup screen of
// every start as soon as it opens, but by then the game had asked for its texts and they went on over the loading. Until the match begins it
// reads an empty text instead; from then on, whatever the player has chosen in the options of the game.
struct Voice {
    void** calls;
};
typedef HRESULT(WINAPI* Speak)(Voice*, const wchar_t*, DWORD, ULONG*);
static const CLSID SP_VOICE = {0x96749377, 0x3391, 0x11d2, {0x9e, 0xe3, 0x00, 0xc0, 0x4f, 0x79, 0x73, 0x96}};
static const IID I_SP_VOICE = {0x6c44df74, 0x72b9, 0x4992, {0xa1, 0xec, 0xef, 0x99, 0x6e, 0x04, 0x22, 0xd4}};
static Speak g_speak = nullptr;
static bool Begun() {
    static bool yes = false;
    uint32_t marks = 0;
    if (!yes) yes = Read((void*)Word(Word(Client() + 0x550) + 0x48), &marks, 4) && marks & 0x20000;  // the same one that ends the watcher
    return yes;
}
static HRESULT WINAPI h_speak(Voice* v, const wchar_t* text, DWORD how, ULONG* number) {
    return g_speak(v, text && !Begun() ? L"" : text, how, number);
}
// Once the game has loaded the voice of Windows: every voice of a program shares its table of calls, so one of our own shows where it is
static void Narrator() {
    static bool over = !On('N');
    if (over || !GetModuleHandleA("sapi.dll")) return;
    over = true;
    HMODULE o = LoadLibraryA("ole32.dll");
    auto enter = (HRESULT(WINAPI*)(void*, DWORD))GetProcAddress(o, "CoInitializeEx");
    auto create = (HRESULT(WINAPI*)(REFCLSID, void*, DWORD, REFIID, void**))GetProcAddress(o, "CoCreateInstance");
    auto leave = (void(WINAPI*)())GetProcAddress(o, "CoUninitialize");
    if (!enter || !create || !leave || FAILED(enter(nullptr, 0))) return;
    Voice* v = nullptr;
    DWORD old;
    if (SUCCEEDED(create(SP_VOICE, nullptr, 1, I_SP_VOICE, (void**)&v)) && v) {
        void** speak = v->calls + 20;
        if (VirtualProtect(speak, sizeof *speak, PAGE_READWRITE, &old)) {
            g_speak = (Speak)*speak;
            InterlockedExchangePointer(speak, (void*)h_speak);
            VirtualProtect(speak, sizeof *speak, old, &old);
            Log("narrator quiet until the match begins");
        }
        ((ULONG(WINAPI*)(Voice*))v->calls[2])(v);
    }
    leave();
}

// --- 1. platform API ----------------------------------------------------------------------------
#define STUB_FREE(fn) \
    int32_t fn(void* c, void* p) { return 0; }
#define STUB_LIST(fn)                                                 \
    int32_t fn(void* c, DummyList** out, UPC_Callback cb, void* ud) { \
        if (out) *out = &g_empty;                                     \
        return Later(cb, 0, ud);                                      \
    }
extern "C" {
int32_t UPC_Init(uint32_t v, int32_t p) {
    DeleteFileA("local_client.log");
    InstallHooks();
    Start();
    return 0;
}
void UPC_Uninit() {}
int32_t UPC_Update(void* c) {
    static Pending now[256];
    AcquireSRWLockExclusive(&g_lock);
    int n = g_n;
    g_n = 0;
    memcpy(now, g_queue, n * sizeof(Pending));
    ReleaseSRWLockExclusive(&g_lock);
    for (int i = 0; i < n; ++i) now[i].fn(now[i].result, now[i].userData);
    Models();
    return 0;
}
int32_t UPC_EventNextPoll(void* c, void** out) {
    if (out) *out = nullptr;
    return -1;
}
int32_t UPC_EventRegisterHandler(void* c, uint32_t type, void* handler, void* opt) { return UPC_Ok; }
void* UPC_ContextCreate(uint32_t v, void* s) { return (void*)0x13370001; }
int32_t UPC_ContextFree(void* c) { return 0; }
int32_t UPC_Cancel(void* c, int32_t h) { return 0; }
int32_t UPC_ApplicationIdGet(void* c, const char** out) {
    if (out) *out = g_appId;
    return 0;
}
int32_t UPC_InstallLanguageGet_Extended(void* c, const char** out) {
    if (out) *out = g_lang;
    return 0;
}
int32_t UPC_InstallChunkListGet(void* c, DummyList** out) {
    if (out) *out = &g_empty;
    return 0;
}
int32_t UPC_InstallChunksPresenceCheck(void* c, void* ids, uint32_t n) { return 0; }
int32_t UPC_InstallChunksOrderUpdate(void* c, void* order, uint32_t n) { return 0; }
int32_t UPC_InstallChunksOrderUpdate_Extended(void* c, void* order, uint32_t n, void* extra) { return 0; }
const char* UPC_TicketGet(void* c) { return g_ticket; }
int32_t UPC_BlacklistHas(void* c, const char* id, bool* out) {
    if (out) *out = false;
    return 0;
}
int32_t UPC_RichPresenceSet(void* c, uint32_t id, void* t) { return 0; }
STUB_FREE(UPC_UserFree)
STUB_FREE(UPC_ProductListFree)
STUB_FREE(UPC_FriendListFree)
STUB_FREE(UPC_InstallChunkListFree)
STUB_FREE(UPC_AchievementListFree)
STUB_FREE(UPC_AvatarFree)
STUB_FREE(UPC_StoreProductListFree)
int32_t UPC_UserGet(void* c, const char* id, DummyUser** out, UPC_Callback cb, void* ud) {
    if (out) *out = &g_user;
    return Later(cb, 0, ud);
}
int32_t UPC_ProductListGet(void* c, const char* id, uint32_t f, DummyList** out, UPC_Callback cb, void* ud) {
    if (out) *out = &g_empty;
    return Later(cb, 0, ud);
}
int32_t UPC_FriendListGet(void* c, uint32_t f, DummyList** out, UPC_Callback cb, void* ud) {
    if (out) *out = &g_empty;
    return Later(cb, 0, ud);
}
int32_t UPC_FriendRemove(void* c, const char* id, UPC_Callback cb, void* ud) { return Later(cb, 0, ud); }
int32_t UPC_AchievementListGet(void* c, const char* id, uint32_t f, DummyList** out, UPC_Callback cb, void* ud) {
    if (out) *out = &g_empty;
    return Later(cb, 0, ud);
}
int32_t UPC_AchievementUnlock(void* c, uint32_t id, UPC_Callback cb, void* ud) { return Later(cb, 0, ud); }
int32_t UPC_AvatarGet(void* c, const char* id, uint32_t sz, void* buf, UPC_Callback cb, void* ud) { return Later(cb, 0, ud); }
STUB_LIST(UPC_StoreProductListGet)
int32_t UPC_StoreCheckout(void* c, uint32_t id, UPC_Callback cb, void* ud) { return Later(cb, 0, ud); }
int32_t UPC_OverlayShow(void* c, uint32_t sec, UPC_Callback cb, void* ud) { return Later(cb, 0, ud); }
int32_t UPC_OverlayMicroAppShow(void* c, const char* app, const char* p, UPC_Callback cb, void* ud) { return Later(cb, 0, ud); }
STUB_FREE(UPC_AchievementImageFree)
STUB_FREE(UPC_MultiplayerSessionFree)
STUB_FREE(UPC_OverlayFriendSelectionFree)
STUB_FREE(UPC_ProductConsumeSignatureFree)
STUB_FREE(UPC_StorageFileListFree)
int32_t UPC_AchievementImageGet(void* c, uint32_t id, void* outImageRGBA, UPC_Callback cb, void* ud) {
    return Later(cb, UPC_CommunicationError, ud);
}
int32_t UPC_BlacklistAdd(void* c, const char* userId, UPC_Callback cb, void* ud) { return Later(cb, UPC_Ok, ud); }
int32_t UPC_BlacklistHas_Extended(void* c, const char* userId, bool* out) {
    if (out) *out = false;
    return UPC_Ok;
}
int32_t UPC_FriendAdd(void* c, const char* searchUtf8, UPC_Callback cb, void* ud) { return Later(cb, UPC_Ok, ud); }
int32_t UPC_FriendCheck(void* c, const char* userId) { return UPC_Ok; }
int32_t UPC_FriendCheck_Extended(void* c, const char* userId, bool* out) {
    if (out) *out = false;
    return UPC_Ok;
}
int32_t UPC_CPUScoreGet(void* c, int32_t* outScore) {
    if (outScore) *outScore = 0x1000;
    return UPC_Ok;
}
int32_t UPC_GPUScoreGet(void* c, int32_t* outScore, float* outConfidence) {
    if (outScore) *outScore = 0x1000;
    if (outConfidence) *outConfidence = 1.0f;
    return UPC_Ok;
}
const char* UPC_EmailGet(void* c) { return g_email; }
int32_t UPC_EmailGet_Extended(void* c, const char** out) {
    if (out) *out = g_email;
    return UPC_Ok;
}
const char* UPC_IdGet(void* c) { return g_user.id; }
int32_t UPC_IdGet_Extended(void* c, const char** out) {
    if (out) *out = g_user.id;
    return UPC_Ok;
}
const char* UPC_NameGet(void* c) { return g_user.name; }
int32_t UPC_NameGet_Extended(void* c, const char** out) {
    if (out) *out = g_user.name;
    return UPC_Ok;
}
const char* UPC_InstallLanguageGet(void* c) { return g_lang; }
int32_t UPC_TicketGet_Extended(void* c, const char** out) {
    if (out) *out = g_ticket;
    return UPC_Ok;
}
const char* UPC_ErrorToString(int32_t error) { return error ? "Error" : "Ok"; }
int32_t UPC_LaunchApp(void* c, uint32_t productId, void* mustBeZero) { return UPC_Ok; }
int32_t UPC_EventNextPeek(void* c, void** outEvent) {
    if (outEvent) *outEvent = nullptr;
    return UPC_NotFound;
}
int32_t UPC_EventUnregisterHandler(void* c, uint32_t type) { return UPC_Ok; }
int32_t UPC_MultiplayerInvite(void* c, const char* userId, UPC_Callback cb, void* ud) { return Later(cb, UPC_Ok, ud); }
int32_t UPC_MultiplayerInviteAnswer(void* c, const char* senderId, int32_t accepted, UPC_Callback cb, void* ud) {
    return Later(cb, UPC_Ok, ud);
}
int32_t UPC_MultiplayerSessionClear(void* c) { return UPC_Ok; }
int32_t UPC_MultiplayerSessionClear_Extended(void* c, void* unk1, void* unk2) { return UPC_Ok; }
int32_t UPC_MultiplayerSessionSet(void* c, void* session) { return UPC_Ok; }
int32_t UPC_MultiplayerSessionSet_Extended(void* c, void* session, void* unk1, void* unk2) { return UPC_Ok; }
int32_t UPC_MultiplayerSessionGet(void* c, void** outSession) {
    if (outSession) *outSession = nullptr;
    return UPC_NotFound;
}
int32_t UPC_ShowBrowserUrl(void* c, const char* url) { return UPC_Ok; }
int32_t UPC_OverlayBrowserUrlShow(void* c, const char* url, UPC_Callback cb, void* ud) { return Later(cb, UPC_Ok, ud); }
int32_t UPC_OverlayFriendInvitationShow(void* c, const char* idsUtf8, uint32_t len) { return UPC_Ok; }
int32_t UPC_OverlayFriendInvitationShow_Extended(void* c, const char* idsUtf8, uint32_t len, void* unk1, void* unk2) { return UPC_Ok; }
int32_t UPC_OverlayFriendSelectionShow(void* c, const char* idsUtf8, uint32_t len, DummyList** out, UPC_Callback cb, void* ud) {
    if (out) *out = &g_empty;
    return Later(cb, UPC_Ok, ud);
}
int32_t UPC_OverlayNotificationShow(void* c, uint32_t id) { return UPC_Ok; }
int32_t UPC_OverlayNotificationShow_Extended(void* c, uint32_t id, void* unk1, void* unk2) { return UPC_Ok; }
int32_t UPC_ProductConsume(void* c, uint32_t productId, uint32_t qty, const char* txIdUtf8, const char* sigUtf8,
                           const char** outRespSigUtf8, UPC_Callback cb, void* ud) {
    if (outRespSigUtf8) *outRespSigUtf8 = g_productSig;
    return Later(cb, UPC_Ok, ud);
}
int32_t UPC_RichPresenceSet_Extended(void* c, uint32_t id, void* optTokenList, void* unk1, void* unk2) { return UPC_Ok; }
int32_t UPC_StoreIsEnabled(void* c) { return 0; }
int32_t UPC_StoreIsEnabled_Extended(void* c, bool* outEnabled) {
    if (outEnabled) *outEnabled = false;
    return UPC_Ok;
}
int32_t UPC_StoreLanguageSet(void* c, const char* langCountryCode) { return UPC_Ok; }
int32_t UPC_StorePartnerGet(void* c) { return 0; }
int32_t UPC_StorePartnerGet_Extended(void* c, uint32_t* outPartner) {
    if (outPartner) *outPartner = 0;
    return UPC_Ok;
}
int32_t UPC_StoreProductDetailsShow(void* c, uint32_t id) { return UPC_Ok; }
int32_t UPC_StoreProductsShow(void* c, void* tagsList) { return UPC_Ok; }
int32_t UPC_StorageFileListGet(void* c, DummyList** out) {
    if (out) *out = &g_empty;
    return UPC_Ok;
}
int32_t UPC_StorageFileOpen(void* c, const char* fileNameUtf8, uint32_t flags, int32_t* outHandle) {
    if (outHandle) *outHandle = g_nextFileHandle++;
    return UPC_Ok;
}
int32_t UPC_StorageFileRead(void* c, int32_t handle, int32_t bytesToRead, uint32_t offset, void* outData, int32_t* outBytesRead,
                            UPC_Callback cb, void* ud) {
    if (outBytesRead) *outBytesRead = 0;
    return Later(cb, UPC_EOF, ud);
}
int32_t UPC_StorageFileWrite(void* c, int32_t handle, const void* data, int32_t size, UPC_Callback cb, void* ud) {
    return Later(cb, UPC_Ok, ud);
}
int32_t UPC_StorageFileClose(void* c, int32_t handle) { return UPC_Ok; }
int32_t UPC_StorageFileDelete(void* c, const char* fileNameUtf8) { return UPC_Ok; }
int32_t UPC_StreamingCurrentUserCountryFree(void* c, const char* country) { return UPC_CommunicationError; }
int32_t UPC_StreamingCurrentUserCountryGet(void* c, const char** out, UPC_Callback cb, void* ud) {
    return Later(cb, UPC_CommunicationError, ud);
}
int32_t UPC_StreamingDeviceTypeGet(void* c, uint32_t* out, UPC_Callback cb, void* ud) { return Later(cb, UPC_CommunicationError, ud); }
int32_t UPC_StreamingInputGamepadTypeGet(void* c, uint32_t* out, UPC_Callback cb, void* ud) {
    return Later(cb, UPC_CommunicationError, ud);
}
int32_t UPC_StreamingInputTypeGet(void* c, uint32_t* out, UPC_Callback cb, void* ud) { return Later(cb, UPC_CommunicationError, ud); }
int32_t UPC_StreamingNetworkDelayForInputGet(void* c, uint32_t* outMs, UPC_Callback cb, void* ud) {
    return Later(cb, UPC_CommunicationError, ud);
}
int32_t UPC_StreamingNetworkDelayForVideoGet(void* c, uint32_t* outMs, UPC_Callback cb, void* ud) {
    return Later(cb, UPC_CommunicationError, ud);
}
int32_t UPC_StreamingNetworkDelayRoundtripGet(void* c, uint32_t* outMs, UPC_Callback cb, void* ud) {
    return Later(cb, UPC_CommunicationError, ud);
}
int32_t UPC_StreamingResolutionGet(void* c, void** outResolution, UPC_Callback cb, void* ud) {
    return Later(cb, UPC_CommunicationError, ud);
}
int32_t UPC_StreamingResolutionFree(void* c, void* resolution) { return UPC_CommunicationError; }
int32_t UPC_StreamingTypeGet(void* c, uint32_t* outType) {
    if (outType) *outType = 0;
    return UPC_Ok;
}
int32_t UPC_UserPlayedWithAdd(void* c, const char* idsUtf8List, uint32_t listLen) { return UPC_Ok; }
int32_t UPC_UserPlayedWithAdd_Extended(void* c, const char* idsUtf8List, uint32_t listLen, void* unk1, void* unk2) { return UPC_Ok; }
}
