/* Disposable Win32 fixture. Both branches stay inside the test AppContainer.
   The child creates only its marker file, before the parent displays a window. */
#define WIN32_LEAN_AND_MEAN
#define _WIN32_WINNT 0x0A00
#include <windows.h>
#include <strsafe.h>

static WCHAR summary[128];
static WCHAR result[80] = L"Waiting for input";
static int accepted;

#ifdef WINTAB_TEST_SERVICE
#include "../native/TestServicePipe.h"

/* Exactly one attempt for each stage, including the one before window creation. */
static void publish(unsigned stage, WCHAR *output, size_t count)
{
    static BOOL attempted[2];
    if (attempted[stage]) return;
    attempted[stage] = TRUE;
    HANDLE pipe = WinTabOpenTestService();
    DWORD error = ERROR_SUCCESS;
    if (pipe == INVALID_HANDLE_VALUE) error = GetLastError();
    else {
        DWORD frame[2] = { GetCurrentProcessId(), stage }, sent;
        if (!WriteFile(pipe, frame, sizeof(frame), &sent, NULL)) error = GetLastError();
        else if (sent != sizeof(frame)) error = ERROR_WRITE_FAULT;
        CloseHandle(pipe);
    }
    if (error) StringCchPrintfW(output, count, L"%ls: stopped (%lu)", stage ? L"Edit" : L"Startup", error);
    else StringCchPrintfW(output, count, L"%ls: message sent", stage ? L"Edit" : L"Startup");
}
#endif

static LRESULT CALLBACK WindowProcedure(HWND window, UINT message, WPARAM wparam, LPARAM lparam)
{
    switch (message)
    {
        case WM_TIMER: {
            static ULONGLONG parkedSince = 0;
            RECT area;
            if (!GetWindowRect(window, &area) ||
                area.left < GetSystemMetrics(SM_XVIRTUALSCREEN) + GetSystemMetrics(SM_CXVIRTUALSCREEN)) {
                parkedSince = 0;
                return 0;
            }
            if (!parkedSince) parkedSince = GetTickCount64();
            if (GetTickCount64() - parkedSince >= 250) {
                KillTimer(window, 1);
                if (!SetWindowPos(window, 0, 0, 0, 0, 0,
                    SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE | SWP_SHOWWINDOW))
                    DestroyWindow(window);
            }
            return 0;
        }
        case WM_COMMAND:
            if (LOWORD(wparam) == 1 && HIWORD(wparam) == EN_CHANGE) {
                WCHAR text[128];
                GetWindowTextW((HWND)lparam, text, ARRAYSIZE(text));
                accepted = lstrcmpW(text, L"Ready") == 0;
                StringCchCopyW(result, ARRAYSIZE(result), accepted ? L"Input accepted" : L"Waiting for input");
#ifdef WINTAB_TEST_SERVICE
                if (accepted) publish(1, result, ARRAYSIZE(result));
#endif
                InvalidateRect(window, NULL, TRUE);
            }
            break;
        case WM_PAINT: {
            PAINTSTRUCT paint;
            HDC canvas = BeginPaint(window, &paint);
            RECT box = {24, 22, 490, 67}, response = {24, 139, 490, 214};
            HBRUSH bg = CreateSolidBrush(accepted ? RGB(190, 242, 216) : RGB(226, 235, 246));
            FillRect(canvas, &response, bg);
            DeleteObject(bg);
            SetBkMode(canvas, TRANSPARENT);
            SetTextColor(canvas, RGB(26, 54, 80));
            DrawTextW(canvas, summary, -1, &box, DT_CENTER | DT_VCENTER | DT_SINGLELINE);
            DrawTextW(canvas, result, -1, &response, DT_CENTER | DT_VCENTER | DT_SINGLELINE);
            EndPaint(window, &paint);
            return 0;
        }
        case WM_DESTROY:
            PostQuitMessage(0);
            return 0;
    }
    return DefWindowProcW(window, message, wparam, lparam);
}

int WINAPI wWinMain(HINSTANCE instance, HINSTANCE previous, PWSTR command, int show)
{
    SetErrorMode(SEM_FAILCRITICALERRORS | SEM_NOGPFAULTERRORBOX | SEM_NOOPENFILEERRORBOX);
    WCHAR path[1024], image[1024], args[1100];
    HANDLE token;
    DWORD container = 0, bytes;
    if (!OpenProcessToken(GetCurrentProcess(), TOKEN_QUERY, &token)) return 10;
    BOOL valid = GetTokenInformation(token, TokenIsAppContainer, &container, sizeof(container), &bytes);
    CloseHandle(token);
    if (!valid || !container) return 11;
    DWORD length = GetEnvironmentVariableW(L"TEMP", path, ARRAYSIZE(path));
    if (!length || length >= ARRAYSIZE(path) ||
        FAILED(StringCchCatW(path, ARRAYSIZE(path), L"\\WinTab-child.marker"))) return 12;
    if (lstrcmpW(command, L"--marker") == 0) {
        HANDLE marker = CreateFileW(path, GENERIC_WRITE, 0, NULL, CREATE_NEW, FILE_ATTRIBUTE_NORMAL, NULL);
        if (marker == INVALID_HANDLE_VALUE) return 13;
        DWORD pid = GetCurrentProcessId();
        BOOL wrote = WriteFile(marker, &pid, sizeof(pid), &bytes, NULL);
        CloseHandle(marker);
        return (wrote && bytes == sizeof(pid)) ? 0 : 14;
    }
    PROCESS_MITIGATION_CHILD_PROCESS_POLICY policy = {0};
    if (!GetProcessMitigationPolicy(GetCurrentProcess(), ProcessChildProcessPolicy, &policy, sizeof(policy))) return 15;
    if (GetFileAttributesW(path) != INVALID_FILE_ATTRIBUTES || GetLastError() != ERROR_FILE_NOT_FOUND) return 16;
    length = GetModuleFileNameW(NULL, image, ARRAYSIZE(image));
    if (!length || length >= ARRAYSIZE(image) ||
        FAILED(StringCchPrintfW(args, ARRAYSIZE(args), L"\"%ls\" --marker", image))) return 17;
    STARTUPINFOW startup = { sizeof(startup) };
    startup.dwFlags = STARTF_USESHOWWINDOW;
    startup.wShowWindow = SW_HIDE;
    PROCESS_INFORMATION child = {0};
    DWORD error = 0, exitCode = 0;
    if (CreateProcessW(image, args, NULL, NULL, FALSE, CREATE_NO_WINDOW, NULL, NULL, &startup, &child)) {
        if (WaitForSingleObject(child.hProcess, 5000) != WAIT_OBJECT_0 ||
            !GetExitCodeProcess(child.hProcess, &exitCode)) return 18;
        CloseHandle(child.hProcess);
        CloseHandle(child.hThread);
    } else error = GetLastError();
    DWORD markerPid = 0;
    HANDLE marker = CreateFileW(path, GENERIC_READ, 0, NULL, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, NULL);
    if (marker != INVALID_HANDLE_VALUE) {
        if (!ReadFile(marker, &markerPid, sizeof(markerPid), &bytes, NULL) || bytes != sizeof(markerPid)) return 19;
        CloseHandle(marker);
    } else if (GetLastError() != ERROR_FILE_NOT_FOUND) return 20;
    WCHAR title[200];
    StringCchPrintfW(title, ARRAYSIZE(title), L"WinTab | policy=%lu child=%lu marker=%lu error=%lu exit=%lu",
                     policy.Flags, child.dwProcessId, markerPid, error, exitCode);
    StringCchPrintfW(summary, ARRAYSIZE(summary), L"Child process: %ls    |    File created: %ls",
                     child.dwProcessId ? L"started" : L"not started", markerPid ? L"yes" : L"no");
#ifdef WINTAB_TEST_SERVICE
    if (policy.Flags != 1 || child.dwProcessId != 0) return 23;
    publish(0, summary, ARRAYSIZE(summary));
#endif
    WNDCLASSW type = {0};
    type.hInstance = instance;
    type.lpfnWndProc = WindowProcedure;
    type.hbrBackground = (HBRUSH)(COLOR_WINDOW + 1);
    type.lpszClassName = L"WinTabChildPolicyProbe";
    if (!RegisterClassW(&type)) return 21;
    HWND window = CreateWindowExW(WS_EX_APPWINDOW, type.lpszClassName, title,
        WS_OVERLAPPEDWINDOW | WS_CLIPCHILDREN, 96, 96, 540, 300, NULL, NULL, instance, NULL);
    if (!window || !CreateWindowExW(WS_EX_CLIENTEDGE, L"EDIT", L"", WS_CHILD | WS_VISIBLE | ES_AUTOHSCROLL,
        24, 75, 466, 36, window, (HMENU)1, instance, NULL) || !SetTimer(window, 1, 25, NULL)) return 22;
    MSG message;
    while (GetMessageW(&message, NULL, 0, 0) > 0) {
        TranslateMessage(&message);
        DispatchMessageW(&message);
    }
    return 0;
}
