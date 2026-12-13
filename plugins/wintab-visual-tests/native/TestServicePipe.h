/* Optional client for cooperative Win32 test builds. This header requires
   Windows Vista or newer. Never fall back to a normal queue after a refusal.
   The caller owns the returned handle. Write using that handle, not the name. */
#ifndef WINTAB_TEST_SERVICE_PIPE_H
#define WINTAB_TEST_SERVICE_PIPE_H
#include <windows.h>

static HANDLE WinTabOpenTestService(void)
{
    static const WCHAR prefix[] = L"\\\\.\\pipe\\WinTabVisualTests.Service.";
    WCHAR name[128], digits[16];
    DWORD i, actual = 0, expected = 0;
    DWORD n = GetEnvironmentVariableW(L"WINTAB_VISUAL_SERVICE_PIPE", name, ARRAYSIZE(name));
    if (n != ARRAYSIZE(prefix) - 1 + 32 || n >= ARRAYSIZE(name)) goto invalid;
    for (i = 0; i < ARRAYSIZE(prefix) - 1; ++i) if (name[i] != prefix[i]) goto invalid;
    for (; i < n; ++i)
        if (!(name[i] >= L'0' && name[i] <= L'9') && !(name[i] >= L'a' && name[i] <= L'f')) goto invalid;
    n = GetEnvironmentVariableW(L"WINTAB_VISUAL_SERVICE_PID", digits, ARRAYSIZE(digits));
    if (!n || n > 10 || digits[0] == L'0') goto invalid;
    for (i = 0; i < n; ++i) {
        DWORD d = digits[i] - L'0';
        if (d > 9 || expected > (MAXDWORD - d) / 10) goto invalid;
        expected = 10 * expected + d;
    }
    {
        HANDLE pipe = CreateFileW(name, FILE_WRITE_DATA | SYNCHRONIZE, 0, NULL,
            OPEN_EXISTING, SECURITY_SQOS_PRESENT | SECURITY_IDENTIFICATION, NULL);
        if (pipe == INVALID_HANDLE_VALUE) return pipe;
        if (GetNamedPipeServerProcessId(pipe, &actual) && actual == expected) return pipe;
        CloseHandle(pipe);
    }
invalid:
    SetLastError(ERROR_INVALID_OWNER);
    return INVALID_HANDLE_VALUE;
}
#endif
