using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Text;

public static class NativeAcceptanceDesktop
{
    [ComImport, InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    [Guid("6D5140C1-7436-11CE-8034-00AA006009FA")]
    private interface IWindowsServices
    {
        [return: MarshalAs(UnmanagedType.IUnknown)]
        object QueryService(ref Guid service, ref Guid contract);
    }

    [ComImport, InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    [Guid("3F07F4BE-B107-441A-AF0F-39D82529072C")]
    private interface ITaskViewDesktop
    {
        bool IsViewVisible(IntPtr view);
        Guid Id();
    }

    // The creation call belongs to the Task View service ABI for this Windows branch.
    // Only Count, Current and Add are invoked. The intervening entries preserve their ABI slots.
    [ComImport, InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    [Guid("53F5CA0B-158F-4124-900C-057158060B27")]
    private interface ITaskView
    {
        int Count();
        void MoveView(IntPtr view, ITaskViewDesktop desktop);
        bool CanMoveView(IntPtr view);
        ITaskViewDesktop Current();
        void List(out IntPtr objects);
        [PreserveSig] int Neighbour(ITaskViewDesktop desktop, int direction, out ITaskViewDesktop sibling);
        void Activate(ITaskViewDesktop desktop);
        void ActivateWithForeground(ITaskViewDesktop desktop);
        ITaskViewDesktop Add();
        void MoveDesktop(ITaskViewDesktop desktop, int index);
        void RemoveDesktop(ITaskViewDesktop desktop, ITaskViewDesktop fallback);
        ITaskViewDesktop Find(ref Guid id);
    }

    [ComImport, InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    [Guid("A5CD92FF-29BE-454C-8D04-D82879FB3F1B")]
    private interface IWindowDesktop
    {
        bool IsCurrent(IntPtr window);
        Guid Read(IntPtr window);
        void Move(IntPtr window, ref Guid desktopId);
    }

    [ComImport, InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    [Guid("1841C6D7-4F9D-42C0-AF41-8747538F10E5")]
    private interface ITaskViewWindows
    {
        int All(out IntPtr views);
        int ZOrder(out IntPtr views);
        int ForApplication(string id, out IntPtr views);
        [PreserveSig] int ForWindow(IntPtr window, out IntPtr view);
    }

    [DllImport("user32.dll")]
    private static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")]
    private static extern uint GetWindowThreadProcessId(IntPtr window, out uint pid);
    [DllImport("user32.dll")]
    private static extern bool EnumWindows(EnumWindowsCallback callback, IntPtr context);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    private static extern int GetClassName(IntPtr window, StringBuilder name, int maximum);
    [DllImport("user32.dll")]
    private static extern IntPtr GetWindow(IntPtr window, uint command);

    [DllImport("user32.dll")]
    private static extern bool IsWindowVisible(IntPtr window);
    [DllImport("user32.dll")]
    private static extern bool IsIconic(IntPtr window);
    [DllImport("user32.dll", SetLastError = true)]
    private static extern bool ShowWindowAsync(IntPtr window, int command);
    [DllImport("user32.dll", SetLastError = true)]
    private static extern bool GetWindowRect(IntPtr window, out WindowRect rectangle);
    [DllImport("user32.dll", SetLastError = true)]
    private static extern bool SetWindowPos(IntPtr window, IntPtr insertAfter, int x, int y, int width, int height, uint flags);
    private delegate bool EnumWindowsCallback(IntPtr window, IntPtr context);

    [StructLayout(LayoutKind.Sequential)]
    private struct WindowRect
    {
        public int Left;
        public int Top;
        public int Right;
        public int Bottom;
    }

    public sealed class DesktopState
    {
        public int CountBefore;
        public int CountAfter;
        public Guid CurrentBefore;
        public Guid CurrentAfter;
        public Guid Created;
        public bool SameForegroundWindow;
    }

    public sealed class WindowState
    {
        public uint Pid;
        public long Hwnd;
        public Guid WindowDesktop;
        public Guid ActiveDesktop;
        public bool SameForegroundWindow;
    }

    private static IWindowsServices Services()
    {
        var clsid = new Guid("C2F03A33-21F5-47FA-B4BB-156362A2F239");
        return (IWindowsServices)Activator.CreateInstance(Type.GetTypeFromCLSID(clsid));
    }

    private static ITaskView TaskView(IWindowsServices shell)
    {
        var service = new Guid("C5E0CDCA-7B6E-41B2-9FC4-D93975CC467B");
        var contract = typeof(ITaskView).GUID;
        return (ITaskView)shell.QueryService(ref service, ref contract);
    }

    public static long Foreground()
    {
        return GetForegroundWindow().ToInt64();
    }

    public static uint WindowOwner(long hwnd)
    {
        uint processId;
        GetWindowThreadProcessId(new IntPtr(hwnd), out processId);
        return processId;
    }

    public static DesktopState ReadOrCreate(Guid expectedActive, int expectedCount, bool create)
    {
        var taskView = TaskView(Services());
        var foreground = GetForegroundWindow();
        var proof = new DesktopState
        {
            CountBefore = taskView.Count(),
            CurrentBefore = taskView.Current().Id()
        };
        if (proof.CountBefore != expectedCount || proof.CurrentBefore != expectedActive)
            throw new InvalidOperationException("Task View changed since the registry check");
        if (create)
            proof.Created = taskView.Add().Id();
        proof.CurrentAfter = taskView.Current().Id();
        proof.CountAfter = taskView.Count();
        proof.SameForegroundWindow = foreground == GetForegroundWindow();
        return proof;
    }

    public static long[] WindowsOf(uint pid)
    {
        var windows = new List<long>();
        EnumWindows(delegate (IntPtr window, IntPtr context) {
            uint owner;
            GetWindowThreadProcessId(window, out owner);
            if (owner == pid && IsWindowVisible(window) && GetWindow(window, 4) == IntPtr.Zero)
            {
                var name = new StringBuilder(160);
                GetClassName(window, name, name.Capacity);
                if (name.ToString() == "Chrome_WidgetWin_1")
                    windows.Add(window.ToInt64());
            }
            return true;
        }, IntPtr.Zero);
        return windows.ToArray();
    }

    public static WindowState MoveTestWindow(long hwnd, uint pid, Guid expectedActive, Guid testDesktop)
    {
        var window = new IntPtr(hwnd);
        uint owner;
        GetWindowThreadProcessId(window, out owner);
        if (owner != pid || !Array.Exists(WindowsOf(pid), candidate => candidate == hwnd) || expectedActive == testDesktop)
            throw new InvalidOperationException("The selected window does not belong to the isolated test instance");
        var foreground = GetForegroundWindow();
        if (foreground == window)
            throw new InvalidOperationException("The test window has foreground focus");
        var shell = Services();
        var taskView = TaskView(shell);
        if (taskView.Current().Id() != expectedActive)
            throw new InvalidOperationException("The active desktop changed");
        var desktop = taskView.Find(ref testDesktop);
        var manager = (IWindowDesktop)Activator.CreateInstance(
            Type.GetTypeFromCLSID(new Guid("AA509086-5CA9-4C25-8F95-589D3C07B48A")));
        if (manager.Read(window) != testDesktop)
        {
            var service = typeof(ITaskViewWindows).GUID;
            var views = (ITaskViewWindows)shell.QueryService(ref service, ref service);
            IntPtr view;
            Marshal.ThrowExceptionForHR(views.ForWindow(window, out view));
            try { taskView.MoveView(view, desktop); }
            finally { Marshal.Release(view); }
        }
        return new WindowState
        {
            Pid = owner,
            Hwnd = hwnd,
            WindowDesktop = manager.Read(window),
            ActiveDesktop = taskView.Current().Id(),
            SameForegroundWindow = foreground == GetForegroundWindow()
        };
    }

    public static WindowState ReadTestWindow(long hwnd, uint pid, Guid expectedActive, Guid testDesktop)
    {
        var foreground = GetForegroundWindow();
        if (WindowOwner(hwnd) != pid || expectedActive == testDesktop)
            throw new InvalidOperationException("The selected window does not belong to the isolated test instance");
        var taskView = TaskView(Services());
        if (taskView.Current().Id() != expectedActive)
            throw new InvalidOperationException("The active desktop changed during observation");
        var manager = (IWindowDesktop)Activator.CreateInstance(
            Type.GetTypeFromCLSID(new Guid("AA509086-5CA9-4C25-8F95-589D3C07B48A")));
        var windowDesktop = manager.Read(new IntPtr(hwnd));
        if (windowDesktop != testDesktop)
            throw new InvalidOperationException("The test window left the isolated desktop");
        if (taskView.Current().Id() != expectedActive)
            throw new InvalidOperationException("The active desktop changed during observation");
        var currentForeground = GetForegroundWindow();
        if (WindowOwner(foreground.ToInt64()) == pid || WindowOwner(currentForeground.ToInt64()) == pid)
            throw new InvalidOperationException("The test instance gained foreground focus");
        return new WindowState
        {
            Pid = pid,
            Hwnd = hwnd,
            WindowDesktop = windowDesktop,
            ActiveDesktop = expectedActive,
            SameForegroundWindow = foreground == currentForeground
        };
    }

    public static int ResizeTestWindow(long hwnd, uint pid, Guid expectedActive, Guid testDesktop, int width)
    {
        var window = new IntPtr(hwnd);
        var foreground = GetForegroundWindow();
        uint owner;
        GetWindowThreadProcessId(window, out owner);
        var taskView = TaskView(Services());
        var manager = (IWindowDesktop)Activator.CreateInstance(
            Type.GetTypeFromCLSID(new Guid("AA509086-5CA9-4C25-8F95-589D3C07B48A")));
        if (owner != pid || !Array.Exists(WindowsOf(pid), candidate => candidate == hwnd) ||
            foreground == window || expectedActive == testDesktop || taskView.Current().Id() != expectedActive ||
            manager.Read(window) != testDesktop)
            throw new InvalidOperationException("The selected window does not belong to the inactive test desktop");
        WindowRect before;
        if (!GetWindowRect(window, out before))
            throw new System.ComponentModel.Win32Exception(Marshal.GetLastWin32Error());
        const uint noMove = 0x0002, noZOrder = 0x0004, noActivate = 0x0010, noOwnerZOrder = 0x0200;
        if (!SetWindowPos(window, IntPtr.Zero, 0, 0, width, before.Bottom - before.Top,
                noMove | noZOrder | noActivate | noOwnerZOrder))
            throw new System.ComponentModel.Win32Exception(Marshal.GetLastWin32Error());
        WindowRect after;
        if (!GetWindowRect(window, out after) || GetForegroundWindow() != foreground ||
            taskView.Current().Id() != expectedActive || manager.Read(window) != testDesktop)
            throw new InvalidOperationException("Focus or desktop changed while resizing the test window");
        return after.Right - after.Left;
    }

    public static bool SetTestWindowMinimized(long hwnd, uint pid, Guid expectedActive, Guid testDesktop, bool minimize)
    {
        var window = new IntPtr(hwnd);
        var foreground = GetForegroundWindow();
        if (!ReadTestWindow(hwnd, pid, expectedActive, testDesktop).SameForegroundWindow)
            throw new InvalidOperationException("Foreground changed before the isolated window action");
        const int showMinimizedWithoutActivation = 7, showWithoutActivation = 4;
        if (!ShowWindowAsync(window, minimize ? showMinimizedWithoutActivation : showWithoutActivation))
            throw new System.ComponentModel.Win32Exception(Marshal.GetLastWin32Error());
        for (int attempt = 0; attempt < 30 && IsIconic(window) != minimize; attempt++)
            System.Threading.Thread.Sleep(50);
        var after = ReadTestWindow(hwnd, pid, expectedActive, testDesktop);
        if (!after.SameForegroundWindow || foreground != GetForegroundWindow() || IsIconic(window) != minimize)
            throw new InvalidOperationException("The isolated window state or foreground did not match the requested action");
        return IsIconic(window);
    }
}
