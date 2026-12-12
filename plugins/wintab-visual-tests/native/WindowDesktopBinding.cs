namespace WinTab
{
    using System;
    using System.Runtime.InteropServices;

    internal static class WindowDesktopBinding
    {
        private const uint RootOwner = 3;
        private const uint CloakedAttribute = 14;
        private const uint CloakedByShell = 2;

        [DllImport("user32.dll")] private static extern IntPtr GetAncestor(IntPtr hwnd, uint flag);
        [DllImport("user32.dll")] private static extern uint GetWindowThreadProcessId(IntPtr hwnd, out int pid);
        [DllImport("user32.dll")] private static extern bool IsWindowVisible(IntPtr hwnd);
        [DllImport("dwmapi.dll")]
        private static extern int DwmGetWindowAttribute(IntPtr hwnd, uint attribute, out uint value, uint size);

        private static bool IsVisibleWindowOf(IntPtr hwnd, int pid)
        {
            int owner;
            return GetWindowThreadProcessId(hwnd, out owner) != 0 && owner == pid && IsWindowVisible(hwnd);
        }

        internal static bool Matches(IntPtr hwnd, int pid, Guid reported, Guid expected,
            Func<IntPtr, Guid> desktopId, Func<IntPtr, bool> onCurrentDesktop, out IntPtr rootOwner)
        {
            rootOwner = IntPtr.Zero;
            if (expected == Guid.Empty || !IsVisibleWindowOf(hwnd, pid))
                return false;
            if (reported == expected)
                return !onCurrentDesktop(hwnd);
            if (reported != Guid.Empty)
                return false;

            // Some owned top-level windows have no separate Shell view or desktop ID.
            var root = GetAncestor(hwnd, RootOwner);
            if (root == IntPtr.Zero || root == hwnd || !IsVisibleWindowOf(root, pid) ||
                desktopId(root) != expected || onCurrentDesktop(root))
                return false;
            uint cloak;
            if (DwmGetWindowAttribute(hwnd, CloakedAttribute, out cloak, sizeof(uint)) < 0 ||
                (cloak & CloakedByShell) == 0 || GetAncestor(hwnd, RootOwner) != root ||
                !IsVisibleWindowOf(hwnd, pid) || !IsVisibleWindowOf(root, pid))
                return false;
            rootOwner = root;
            return true;
        }
    }
}
