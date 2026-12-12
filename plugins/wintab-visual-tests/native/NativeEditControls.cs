using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.Runtime.InteropServices;
using System.Text;

public static partial class TestDesktop
{
    private const int WindowStyleIndex = -16;
    private const int EditPassword = 0x0020;
    private const int EditReadOnly = 0x0800;
    private const uint SetWindowTextMessage = 0x000C;
    private const uint GetWindowTextMessage = 0x000D;
    private const uint BlockReentryAbortIfHungErrorOnExit = 0x0023;
    private const uint EditMessageTimeoutMs = 300;
    private const int MaximumEditTextLength = 4096;

    [DllImport("user32.dll")] private static extern bool EnumChildWindows(IntPtr parent, EnumCallback callback, IntPtr context);
    [DllImport("user32.dll")] private static extern bool IsWindowEnabled(IntPtr hwnd);
    [DllImport("user32.dll")] private static extern bool IsWindowUnicode(IntPtr hwnd);
    [DllImport("user32.dll", EntryPoint = "GetWindowLongW")] private static extern int GetWindowLong(IntPtr hwnd, int index);
    [DllImport("user32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    private static extern IntPtr SendMessageTimeout(IntPtr hwnd, uint message, UIntPtr wparam, string text,
        uint flags, uint timeout, out UIntPtr result);
    [DllImport("user32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    private static extern IntPtr SendMessageTimeout(IntPtr hwnd, uint message, UIntPtr wparam, StringBuilder text,
        uint flags, uint timeout, out UIntPtr result);

    private static bool IsWritableNativeEdit(IntPtr window, IntPtr control, int pid)
    {
        if (control == window || GetAncestor(control, 2) != window || Owner(control) != pid ||
            !IsWindowVisible(control) || !IsWindowEnabled(control) || !IsWindowUnicode(control))
            return false;
        var type = new StringBuilder(32);
        return GetClassName(control, type, type.Capacity) != 0 &&
            String.Equals(type.ToString(), "Edit", StringComparison.OrdinalIgnoreCase) &&
            (GetWindowLong(control, WindowStyleIndex) & (EditPassword | EditReadOnly)) == 0;
    }

    public static object ListNativeEdits(Guid active, Guid desktop, int pid, long started, long handle, int limit)
    {
        var window = CheckWindow(active, desktop, pid, started, handle);
        var results = new List<object>();
        bool truncated = false;
        EnumChildWindows(window, delegate (IntPtr control, IntPtr context) {
            WindowRect bounds;
            if (!IsWritableNativeEdit(window, control, pid) || !GetWindowRect(control, out bounds))
                return true;
            if (results.Count == limit)
            {
                truncated = true;
                return false;
            }
            results.Add(new {
                Hwnd = control.ToInt64(), Left = bounds.Left, Top = bounds.Top,
                Right = bounds.Right, Bottom = bounds.Bottom
            });
            return true;
        }, IntPtr.Zero);
        CheckWindow(active, desktop, pid, started, handle);
        return new { Controls = results, Truncated = truncated };
    }

    private static void CheckNativeEdit(Guid active, Guid desktop, int pid, long started, long handle,
        IntPtr control, IntPtr foreground)
    {
        var window = CheckWindow(active, desktop, pid, started, handle);
        if (!IsWritableNativeEdit(window, control, pid))
            throw new InvalidOperationException("The handle is not a writable Win32 Edit in this test window.");
        if (GetForegroundWindow() != foreground)
            throw new InvalidOperationException("Foreground changed during the native edit operation.");
    }

    public static object ReplaceNativeEditText(Guid active, Guid desktop, int pid, long started, long handle,
        long controlHandle, string text)
    {
        if (text == null || text.Length > MaximumEditTextLength || text.Contains("\0"))
            throw new ArgumentException("Native edit text must contain at most 4096 UTF-16 code units and no NUL.");
        var control = new IntPtr(controlHandle);
        var foreground = GetForegroundWindow();
        CheckNativeEdit(active, desktop, pid, started, handle, control, foreground);
        UIntPtr result;
        if (SendMessageTimeout(control, SetWindowTextMessage, UIntPtr.Zero, text,
            BlockReentryAbortIfHungErrorOnExit, EditMessageTimeoutMs, out result) == IntPtr.Zero)
            throw new Win32Exception(Marshal.GetLastWin32Error(),
                "The edit response timed out or failed. Inspect the window before issuing another action.");
        if (result == UIntPtr.Zero)
            throw new InvalidOperationException("The control rejected the requested text.");
        CheckNativeEdit(active, desktop, pid, started, handle, control, foreground);
        var readback = new StringBuilder(text.Length + 2);
        if (SendMessageTimeout(control, GetWindowTextMessage, (UIntPtr)readback.Capacity, readback,
            BlockReentryAbortIfHungErrorOnExit, EditMessageTimeoutMs, out result) == IntPtr.Zero)
            throw new Win32Exception(Marshal.GetLastWin32Error(), "The text was sent but readback failed.");
        CheckNativeEdit(active, desktop, pid, started, handle, control, foreground);
        if (!String.Equals(readback.ToString(), text, StringComparison.Ordinal))
            throw new InvalidOperationException("The edit returned different text. Inspect the window before issuing another action.");
        return new { Hwnd = controlHandle, Length = text.Length, Verified = true, ForegroundPreserved = true };
    }
}
