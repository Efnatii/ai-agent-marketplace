using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;

public static partial class TestDesktop
{
    private const uint ComboGetSelection = 0x0147;
    private const uint ComboSetSelection = 0x014E;
    private const uint ComboFindExact = 0x0158;
    private const uint CommandMessage = 0x0111;
    private const int ComboSelectionChanged = 1;
    private const int ComboOwnerDraw = 0x0030;
    private const int ComboHasStrings = 0x0200;
    private const uint ComboMessageTimeoutMs = 400;

    [DllImport("user32.dll")] private static extern int GetDlgCtrlID(IntPtr hwnd);
    [DllImport("user32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    private static extern IntPtr SendMessageTimeout(IntPtr hwnd, uint message, UIntPtr argument, IntPtr data,
        uint flags, uint timeout, out UIntPtr result);

    private static IntPtr FindNativeCombo(IntPtr window, int pid, int id)
    {
        var matches = new List<IntPtr>();
        EnumChildWindows(window, delegate (IntPtr child, IntPtr context) {
            if (GetAncestor(child, 1) == window && GetDlgCtrlID(child) == id)
                matches.Add(child);
            return true;
        }, IntPtr.Zero);
        if (matches.Count != 1)
            throw new InvalidOperationException("The ID must identify exactly one direct test-window control.");
        var control = matches[0];
        var name = new StringBuilder(32);
        var style = GetWindowLong(control, WindowStyleIndex);
        if (Owner(control) != pid || !IsWindowVisible(control) || !IsWindowEnabled(control) ||
            !IsWindowUnicode(control) || GetClassName(control, name, name.Capacity) == 0 ||
            !String.Equals(name.ToString(), "ComboBox", StringComparison.OrdinalIgnoreCase) ||
            ((style & ComboOwnerDraw) != 0 && (style & ComboHasStrings) == 0))
            throw new InvalidOperationException("The control must be an enabled, visible Unicode Win32 ComboBox with string items.");
        return control;
    }

    private static int SendComboMessage(IntPtr control, uint message, UIntPtr argument, IntPtr data)
    {
        UIntPtr result;
        if (SendMessageTimeout(control, message, argument, data, BlockReentryAbortIfHungErrorOnExit,
            ComboMessageTimeoutMs, out result) == IntPtr.Zero)
            throw new Win32Exception(Marshal.GetLastWin32Error(),
                "The combo box message timed out or failed. Check the application before retrying.");
        return unchecked((int)result.ToUInt64());
    }

    private static int FindComboItem(IntPtr control, string text, UIntPtr after)
    {
        UIntPtr result;
        if (SendMessageTimeout(control, ComboFindExact, after, text, BlockReentryAbortIfHungErrorOnExit,
            ComboMessageTimeoutMs, out result) == IntPtr.Zero)
            throw new Win32Exception(Marshal.GetLastWin32Error(), "The combo box did not return a matching item.");
        return unchecked((int)result.ToUInt64());
    }

    public static object SelectNativeComboItem(Guid active, Guid desktop, int pid, long started, long handle,
        Guid jobId, int id, string item, string actionHold, Action verifyReview)
    {
        if (id <= 0 || id > UInt16.MaxValue || String.IsNullOrEmpty(item) || item.Length > 512 || item.Contains("\0"))
            throw new ArgumentException("Supply a 16-bit control ID and an item label of up to 512 UTF-16 code units.");
        var foreground = GetForegroundWindow();
        var window = CheckOwnedActionWindow(active, desktop, pid, started, handle, jobId, foreground);
        var control = FindNativeCombo(window, pid, id);
        var start = new UIntPtr(UIntPtr.Size == 8 ? UInt64.MaxValue : UInt32.MaxValue);
        Action verifyTarget = delegate {
            CheckOwnedActionWindow(active, desktop, pid, started, handle, jobId, foreground);
            if (FindNativeCombo(window, pid, id) != control)
                throw new InvalidOperationException("The combo box changed during the request.");
            verifyReview();
            if (File.Exists(actionHold))
                throw new InvalidOperationException("The combo box action was paused. Check the selection before retrying.");
        };
        verifyTarget();
        int index = FindComboItem(control, item, start);
        if (index < 0)
            throw new InvalidOperationException("The combo box does not contain the requested item.");
        verifyTarget();
        int other = FindComboItem(control, item, (UIntPtr)index);
        if (other >= 0 && other != index)
            throw new InvalidOperationException("The combo box contains multiple items with the requested label.");
        verifyTarget();
        if (SendComboMessage(control, ComboSetSelection, (UIntPtr)index, IntPtr.Zero) != index)
            throw new InvalidOperationException("The combo box rejected the selection.");
        verifyTarget();
        if (SendComboMessage(control, ComboGetSelection, UIntPtr.Zero, IntPtr.Zero) != index ||
            FindComboItem(control, item, start) != index)
            throw new InvalidOperationException("The selected item changed before the parent notification.");
        verifyTarget();
        SendComboMessage(window, CommandMessage, (UIntPtr)((ComboSelectionChanged << 16) | id), control);
        verifyTarget();
        if (SendComboMessage(control, ComboGetSelection, UIntPtr.Zero, IntPtr.Zero) != index ||
            FindComboItem(control, item, start) != index)
            throw new InvalidOperationException("The application changed the selection after receiving the notification.");
        return new { ControlId = id, Hwnd = control.ToInt64(), SelectedIndex = index, Notified = true };
    }
}
