using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Imaging;
using System.IO;
using System.IO.Pipes;
using System.Linq;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;
using System.Threading;
using System.Windows.Automation;
using Microsoft.Win32;
using Microsoft.Win32.SafeHandles;

public static partial class TestDesktop
{
    [ComImport, InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    [Guid("6D5140C1-7436-11CE-8034-00AA006009FA")]
    private interface IShellServices
    {
        [return: MarshalAs(UnmanagedType.IUnknown)]
        object QueryService(ref Guid service, ref Guid contract);
    }

    [ComImport, InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    [Guid("3F07F4BE-B107-441A-AF0F-39D82529072C")]
    public interface IVirtualDesktop
    {
        bool IsViewVisible(IntPtr view);
        Guid GetId();
        IntPtr GetName();
    }

    // Explorer's Windows 11 Task View ABI. The reserved methods preserve slot positions.
    // Neither reserved activation slot is ever called.
    [ComImport, InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    [Guid("53F5CA0B-158F-4124-900C-057158060B27")]
    private interface ITaskView
    {
        int Count();
        void MoveView(IntPtr view, IVirtualDesktop desktop);
        bool CanMoveView(IntPtr view);
        IVirtualDesktop Current();
        void List(out IntPtr objects);
        [PreserveSig] int Neighbour(IVirtualDesktop desktop, int direction, out IVirtualDesktop sibling);
        void ReservedActivate(IVirtualDesktop desktop);
        void ReservedActivateWithForeground(IVirtualDesktop desktop);
        IVirtualDesktop Create();
        void Reorder(IVirtualDesktop desktop, int index);
        void Remove(IVirtualDesktop desktop, IVirtualDesktop fallback);
        IVirtualDesktop Find(ref Guid id);
        void ReservedSwitchViews(IVirtualDesktop desktop, out IntPtr included, out IntPtr excluded);
        void SetName(IVirtualDesktop desktop, IntPtr name);
    }

    [ComImport, InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    [Guid("A5CD92FF-29BE-454C-8D04-D82879FB3F1B")]
    private interface IVirtualDesktopManager
    {
        bool IsWindowOnCurrentVirtualDesktop(IntPtr hwnd);
        Guid GetWindowDesktopId(IntPtr hwnd);
        void MoveWindowToDesktop(IntPtr hwnd, ref Guid id);
    }

    [ComImport, InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    [Guid("1841C6D7-4F9D-42C0-AF41-8747538F10E5")]
    private interface IApplicationViews
    {
        int All(out IntPtr views);
        int ZOrder(out IntPtr views);
        int ForApplication(string id, out IntPtr views);
        [PreserveSig] int ForWindow(IntPtr hwnd, out IntPtr view);
    }

    private delegate bool EnumCallback(IntPtr hwnd, IntPtr context);
    [DllImport("user32.dll")] private static extern bool EnumWindows(EnumCallback callback, IntPtr context);
    [DllImport("user32.dll")] private static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] private static extern uint GetWindowThreadProcessId(IntPtr hwnd, out int pid);
    [DllImport("user32.dll")] private static extern bool IsWindowVisible(IntPtr hwnd);
    [DllImport("user32.dll")] private static extern bool IsIconic(IntPtr hwnd);
    [DllImport("user32.dll")] private static extern IntPtr GetAncestor(IntPtr hwnd, uint flag);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] private static extern int GetClassName(IntPtr hwnd, StringBuilder text, int limit);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] private static extern int GetWindowText(IntPtr hwnd, StringBuilder text, int limit);
    [DllImport("user32.dll")] private static extern bool GetWindowRect(IntPtr hwnd, out WindowRect rect);
    [DllImport("user32.dll")] private static extern IntPtr MonitorFromRect(ref WindowRect rect, uint flags);
    [DllImport("user32.dll")] private static extern int GetSystemMetrics(int index);
    [DllImport("user32.dll", SetLastError = true)]
    private static extern bool SetWindowPos(IntPtr hwnd, IntPtr after, int x, int y, int width, int height, uint flags);
    [DllImport("dwmapi.dll")]
    private static extern int DwmGetWindowAttribute(IntPtr hwnd, uint attribute, out uint value, uint size);
    private const uint DwmwaCloaked = 14;
    private const uint DwmCloakedShell = 2;
    [DllImport("user32.dll")] private static extern bool PrintWindow(IntPtr hwnd, IntPtr dc, uint flags);
    [DllImport("user32.dll", SetLastError = true)] private static extern bool PostMessage(IntPtr hwnd, uint message, IntPtr wparam, IntPtr lparam);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] private static extern uint RegisterWindowMessage(string name);
    [DllImport("user32.dll")] private static extern IntPtr SetThreadDpiAwarenessContext(IntPtr context);
    [DllImport("combase.dll", ExactSpelling = true, CharSet = CharSet.Unicode)]
    private static extern int WindowsCreateString(string text, uint length, out IntPtr value);
    [DllImport("combase.dll", ExactSpelling = true)]
    private static extern IntPtr WindowsGetStringRawBuffer(IntPtr value, out uint length);
    [DllImport("combase.dll", ExactSpelling = true)]
    private static extern int WindowsDeleteString(IntPtr value);

    [StructLayout(LayoutKind.Sequential)]
    private struct WindowRect { public int Left, Top, Right, Bottom; }

    private sealed class DesktopState
    {
        public Guid Active { get; set; }
        public Guid[] Desktops { get; set; }
        public Guid? Created { get; set; }
        public string CreatedName { get; set; }
        public string CreatedNameWarning { get; set; }
        public long Foreground { get; set; }
        public int Build { get; set; }
        public int UpdateBuild { get; set; }
    }

    private sealed class WindowInfo
    {
        public long Hwnd { get; set; }
        public int ProcessId { get; set; }
        public string Title { get; set; }
        public string ClassName { get; set; }
        public Guid Desktop { get; set; }
        public long? DesktopOwnerHwnd { get; set; }
    }

    private static IShellServices Shell()
    {
        return (IShellServices)Activator.CreateInstance(
            Type.GetTypeFromCLSID(new Guid("C2F03A33-21F5-47FA-B4BB-156362A2F239")));
    }

    private static T Service<T>(IShellServices shell, Guid service)
    {
        Guid contract = typeof(T).GUID;
        return (T)shell.QueryService(ref service, ref contract);
    }

    private static ITaskView TaskView(IShellServices shell)
    {
        return Service<ITaskView>(shell, new Guid("C5E0CDCA-7B6E-41B2-9FC4-D93975CC467B"));
    }

    private static IVirtualDesktopManager WindowManager()
    {
        return (IVirtualDesktopManager)Activator.CreateInstance(
            Type.GetTypeFromCLSID(new Guid("AA509086-5CA9-4C25-8F95-589D3C07B48A")));
    }

    private static DesktopState RegistryState()
    {
        int build, update;
        using (var version = Registry.LocalMachine.OpenSubKey(@"SOFTWARE\Microsoft\Windows NT\CurrentVersion"))
        {
            build = Int32.Parse((string)version.GetValue("CurrentBuildNumber"));
            update = (int)version.GetValue("UBR", 0);
        }
        if ((build != 26100 && build != 26200 && build != 26300) || (build == 26100 && update < 2605))
            throw new InvalidOperationException("Unsupported Task View ABI on Windows build " + build + "." + update);
        using (var key = Registry.CurrentUser.OpenSubKey(@"Software\Microsoft\Windows\CurrentVersion\Explorer\VirtualDesktops"))
        {
            var active = key == null ? null : key.GetValue("CurrentVirtualDesktop") as byte[];
            var ids = key == null ? null : key.GetValue("VirtualDesktopIDs") as byte[];
            if (active == null || active.Length != 16 || ids == null || ids.Length == 0 || ids.Length % 16 != 0)
                throw new InvalidOperationException("Explorer needs an interactive Task View session with a desktop list.");
            var desktops = new Guid[ids.Length / 16];
            for (int i = 0; i < desktops.Length; i++)
            {
                var bytes = new byte[16];
                Buffer.BlockCopy(ids, i * 16, bytes, 0, bytes.Length);
                desktops[i] = new Guid(bytes);
            }
            return new DesktopState
            {
                Active = new Guid(active), Desktops = desktops, Foreground = GetForegroundWindow().ToInt64(),
                Build = build, UpdateBuild = update
            };
        }
    }

    private static DesktopState ReadState(ITaskView taskView)
    {
        var state = RegistryState();
        if (!state.Desktops.Contains(state.Active) || taskView.Count() != state.Desktops.Length ||
            taskView.Current().GetId() != state.Active)
            throw new InvalidOperationException("Task View changed during the check. Wait for Explorer to settle.");
        return state;
    }

    public static object ReadDesktops(bool create)
    {
        RegistryState();
        var taskView = TaskView(Shell());
        var before = ReadState(taskView);
        if (!create) return before;
        var newDesktop = taskView.Create();
        Guid created = newDesktop.GetId();
        for (int i = 0; i < 30; i++)
        {
            var after = RegistryState();
            if (after.Active != before.Active || (before.Foreground != 0 && after.Foreground != before.Foreground))
                throw new InvalidOperationException("Foreground or active desktop changed while creating the test desktop " + created);
            if (after.Desktops.Contains(created) && taskView.Current().GetId() == before.Active &&
                taskView.Count() == after.Desktops.Length)
            {
                string confirmedName = null;
                string nameWarning = null;
                try
                {
                    confirmedName = NameCreatedDesktop(taskView, newDesktop, created);
                    if (confirmedName == null)
                        nameWarning = "Explorer did not confirm the name of the test desktop.";
                }
                catch (COMException error)
                {
                    nameWarning = "Explorer could not name the test desktop (" + error.ErrorCode.ToString("X8") + ").";
                }
                var named = Fence(taskView, before.Active, created);
                if (before.Foreground != 0 && named.Foreground != before.Foreground)
                    throw new InvalidOperationException("Foreground changed while naming the test desktop " + created);
                named.Created = created;
                named.CreatedName = confirmedName;
                named.CreatedNameWarning = nameWarning;
                return named;
            }
            Thread.Sleep(35);
        }
        throw new InvalidOperationException("Explorer did not confirm the created desktop " + created);
    }

    private static string NameCreatedDesktop(ITaskView taskView, IVirtualDesktop desktop, Guid id)
    {
        string label = "Win+Tab E2E " + id.ToString("N").Substring(0, 8);
        IntPtr name;
        Marshal.ThrowExceptionForHR(WindowsCreateString(label, (uint)label.Length, out name));
        try { taskView.SetName(desktop, name); }
        finally { WindowsDeleteString(name); }

        IntPtr confirmed = desktop.GetName();
        try
        {
            uint length;
            IntPtr buffer = WindowsGetStringRawBuffer(confirmed, out length);
            return length == label.Length && Marshal.PtrToStringUni(buffer, (int)length) == label ? label : null;
        }
        finally { WindowsDeleteString(confirmed); }
    }

    private static DesktopState Fence(ITaskView taskView, Guid active, Guid desktop)
    {
        var state = ReadState(taskView);
        if (state.Active != active || state.Active == desktop)
            throw new InvalidOperationException("The active desktop changed or the test desktop is active. Automation is paused.");
        if (!state.Desktops.Contains(desktop))
            throw new InvalidOperationException("The test desktop no longer exists.");
        return state;
    }

    private static int Owner(IntPtr hwnd)
    {
        int pid;
        GetWindowThreadProcessId(hwnd, out pid);
        return pid;
    }

    public static bool ProcessMatches(int pid, long started)
    {
        const uint queryAndSynchronize = 0x00101000;
        const int invalidParameter = 87;
        if (pid <= 0) return false;
        using (var process = OpenProcess(queryAndSynchronize, false, pid))
        {
            if (process.IsInvalid)
            {
                int error = Marshal.GetLastWin32Error();
                if (error == invalidParameter) return false;
                throw new Win32Exception(error, "Could not open the recorded window process.");
            }
            if (!ProcessIsRunning(process)) return false;
            long created, exited, kernel, user;
            if (!GetProcessTimes(process, out created, out exited, out kernel, out user))
            {
                int error = Marshal.GetLastWin32Error();
                if (!ProcessIsRunning(process)) return false;
                throw new Win32Exception(error, "Could not verify the process start time.");
            }
            if (DateTime.FromFileTimeUtc(created).Ticks != started) return false;
            uint session;
            if (!ProcessIdToSessionId(pid, out session))
            {
                int error = Marshal.GetLastWin32Error();
                if (!ProcessIsRunning(process)) return false;
                throw new Win32Exception(error, "Could not verify the window process session.");
            }
            uint workerSession;
            if (!ProcessIdToSessionId(GetCurrentProcessId(), out workerSession))
                throw new Win32Exception(Marshal.GetLastWin32Error(), "Could not verify the worker session.");
            return session == workerSession && ProcessIsRunning(process);
        }
    }

    private static bool ProcessIsRunning(SafeFileHandle process)
    {
        const uint waitTimeout = 258;
        uint result = WaitForSingleObject(process, 0);
        if (result == 0) return false;
        if (result == waitTimeout) return true;
        throw new Win32Exception(Marshal.GetLastWin32Error(), "Could not check whether the process exited.");
    }

    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern SafeFileHandle OpenProcess(uint access, bool inherit, int processId);

    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern bool GetProcessTimes(SafeFileHandle process, out long created, out long exited,
        out long kernel, out long user);

    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern bool ProcessIdToSessionId(int pid, out uint session);

    [DllImport("kernel32.dll")]
    private static extern int GetCurrentProcessId();

    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern uint WaitForSingleObject(SafeFileHandle handle, uint timeout);

    [DllImport("kernel32.dll", SetLastError = true, CharSet = CharSet.Unicode, ExactSpelling = true)]
    private static extern bool QueryFullProcessImageNameW(SafeFileHandle process, uint flags,
        StringBuilder image, ref int length);

    [StructLayout(LayoutKind.Sequential)]
    private struct ImageFileId
    {
        public ulong Volume, Low, High;
    }

    [DllImport("kernel32.dll", SetLastError = true, CharSet = CharSet.Unicode, ExactSpelling = true)]
    private static extern SafeFileHandle CreateFileW(string path, uint access, uint share,
        IntPtr security, uint creation, uint flags, IntPtr template);

    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern bool GetFileInformationByHandleEx(SafeFileHandle file, int informationClass,
        out ImageFileId identity, uint size);

    [DllImport("kernel32.dll", SetLastError = true, CharSet = CharSet.Unicode, ExactSpelling = true)]
    private static extern IntPtr FindFirstFileNameW(string path, uint flags, ref uint length, StringBuilder name);

    [DllImport("kernel32.dll", SetLastError = true, CharSet = CharSet.Unicode, ExactSpelling = true)]
    private static extern bool FindNextFileNameW(IntPtr search, ref uint length, StringBuilder name);

    [DllImport("kernel32.dll")]
    private static extern bool FindClose(IntPtr search);

    private static bool TryImageFileId(string path, out ImageFileId identity)
    {
        const uint readAttributes = 0x80, shareAll = 7, openExisting = 3;
        const int fileIdInfo = 18;
        identity = default(ImageFileId);
        using (var file = CreateFileW(path, readAttributes, shareAll, IntPtr.Zero, openExisting, 0, IntPtr.Zero))
            return !file.IsInvalid && GetFileInformationByHandleEx(
                file, fileIdInfo, out identity, (uint)Marshal.SizeOf(typeof(ImageFileId)));
    }

    private static string LaunchMutexName(string executable)
    {
        const string prefix = @"Local\WinTabVisualTests.Launch.";
        ImageFileId identity;
        if (!TryImageFileId(executable, out identity)) return prefix + "UnknownFile";
        return prefix + identity.Volume.ToString("X16") + identity.Low.ToString("X16") + identity.High.ToString("X16");
    }

    private static string LaunchNameMutex(string executable)
    {
        var name = Encoding.Unicode.GetBytes(Path.GetFileName(executable).ToUpperInvariant());
        using (var sha = SHA256.Create())
            return @"Local\WinTabVisualTests.LaunchName." + BitConverter.ToString(sha.ComputeHash(name));
    }

    private static bool TakeLaunchMutex(Mutex mutex)
    {
        try { return mutex.WaitOne(0); }
        catch (AbandonedMutexException) { return true; }
    }

    private static byte[] ImageDigest(string path)
    {
        using (var stream = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.Read | FileShare.Delete))
        using (var sha = SHA256.Create())
            return sha.ComputeHash(stream);
    }

    private static bool? IdenticalImageCopy(string executable, string candidate, ref byte[] expectedDigest)
    {
        try
        {
            if (new FileInfo(executable).Length != new FileInfo(candidate).Length) return false;
            if (expectedDigest == null) expectedDigest = ImageDigest(executable);
            return expectedDigest.SequenceEqual(ImageDigest(candidate));
        }
        catch (IOException) { return null; }
        catch (UnauthorizedAccessException) { return null; }
    }

    private static HashSet<string> ImageNames(string executable, out bool linksEnumerated)
    {
        const int endOfEnumeration = 38;
        var names = new HashSet<string>(StringComparer.OrdinalIgnoreCase) {
            Path.GetFileNameWithoutExtension(executable)
        };
        var name = new StringBuilder(32768);
        uint length = (uint)name.Capacity;
        var search = FindFirstFileNameW(executable, 0, ref length, name);
        linksEnumerated = false;
        if (search == new IntPtr(-1)) return names;
        try
        {
            do
            {
                names.Add(Path.GetFileNameWithoutExtension(name.ToString()));
                length = (uint)name.Capacity;
            } while (FindNextFileNameW(search, ref length, name));
            linksEnumerated = Marshal.GetLastWin32Error() == endOfEnumeration;
        }
        finally { FindClose(search); }
        return names;
    }

    public sealed class LaunchConflictFailure : InvalidOperationException
    {
        internal LaunchConflictFailure() : base("Verified parallel instance no longer matches.")
        {
            Details = new { kind = "startup_conflict", reason = "peer_changed" };
        }

        internal LaunchConflictFailure(string message, bool matched) : base(message)
        {
            Details = new { kind = "startup_conflict", reason = matched ? "image_match" : "unresolved" };
        }
        public object Details { get; private set; }
    }

    public static object InspectExecutableLaunch(string executable, bool rejectMatches,
        int peerPid = 0, long peerCreated = 0, int[] existingPids = null, long[] existingTimes = null)
    {
        bool pinned = peerPid != 0 || peerCreated != 0;
        bool family = existingPids != null || existingTimes != null;
        if (family && (pinned || !rejectMatches || existingPids == null || existingTimes == null ||
            existingPids.Length == 0 || existingPids.Length > 128 || existingPids.Length != existingTimes.Length ||
            existingPids.Distinct().Count() != existingPids.Length))
            throw new LaunchConflictFailure();
        if (pinned && (!rejectMatches || peerPid <= 0 || peerCreated <= 0))
            throw new LaunchConflictFailure();
        bool peerFile = false;
        const uint queryLimitedInformation = 0x1000;
        const int invalidParameter = 87;
        var matches = new List<int>();
        var copies = new List<int>();
        var unresolved = new List<int>();
        byte[] expectedDigest = null;
        bool linksEnumerated;
        var names = ImageNames(executable, out linksEnumerated);
        ImageFileId expected;
        bool identityRead = TryImageFileId(executable, out expected);
        foreach (var process in Process.GetProcesses())
        {
            using (process)
            {
                string processName;
                try { processName = process.ProcessName; }
                catch (InvalidOperationException) { continue; }
                catch (Win32Exception) { continue; }
                if (!names.Contains(processName)) continue;
                using (var handle = OpenProcess(queryLimitedInformation, false, process.Id))
                {
                    if (handle.IsInvalid)
                    {
                        if (Marshal.GetLastWin32Error() != invalidParameter) unresolved.Add(process.Id);
                        continue;
                    }
                    var image = new StringBuilder(32768);
                    int length = image.Capacity;
                    if (!QueryFullProcessImageNameW(handle, 0, image, ref length))
                    {
                        unresolved.Add(process.Id);
                        continue;
                    }
                    string imagePath = image.ToString();
                    if (pinned && process.Id == peerPid)
                    {
                        ImageFileId peerIdentity;
                        peerFile = identityRead && TryImageFileId(imagePath, out peerIdentity) &&
                            peerIdentity.Volume == expected.Volume && peerIdentity.Low == expected.Low &&
                            peerIdentity.High == expected.High;
                    }
                    if (String.Equals(imagePath, executable, StringComparison.OrdinalIgnoreCase))
                    {
                        matches.Add(process.Id);
                        continue;
                    }
                    ImageFileId current;
                    if (!identityRead || !TryImageFileId(imagePath, out current))
                        unresolved.Add(process.Id);
                    else if (current.Volume == expected.Volume && current.Low == expected.Low && current.High == expected.High)
                        matches.Add(process.Id);
                    else
                    {
                        var copy = IdenticalImageCopy(executable, imagePath, ref expectedDigest);
                        if (copy == true)
                        {
                            matches.Add(process.Id);
                            copies.Add(process.Id);
                        }
                        else if (copy == null) unresolved.Add(process.Id);
                    }
                }
            }
        }
        if (family)
        {
            if (!linksEnumerated || !identityRead || unresolved.Count != 0 || copies.Count != 0 ||
                matches.Count != existingPids.Length || !new HashSet<int>(matches).SetEquals(existingPids))
                throw new LaunchConflictFailure();
            for (int i = 0; i < existingPids.Length; ++i)
                if (existingTimes[i] <= 0 ||
                    !ProcessMatches(existingPids[i], DateTime.FromFileTimeUtc(existingTimes[i]).Ticks))
                    throw new LaunchConflictFailure();
        }
        else if (pinned)
        {
            if (!linksEnumerated || !peerFile || matches.Count != 1 || matches[0] != peerPid ||
                unresolved.Count != 0 || copies.Count != 0 ||
                !ProcessMatches(peerPid, DateTime.FromFileTimeUtc(peerCreated).Ticks))
                throw new LaunchConflictFailure();
        }
        else if (rejectMatches && (matches.Count > 0 || unresolved.Count > 0))
            throw new LaunchConflictFailure("Startup blocked before creating a process. " +
                "Inspect the running instances with inspect_executable_launch and verify a separate startup route. " +
                "Matching PID(s): " + String.Join(", ", matches) +
                ". Unresolved candidate PID(s): " + String.Join(", ", unresolved) + ".", matches.Count > 0);
        return new
        {
            Executable = executable,
            KnownImageNames = names.OrderBy(name => name, StringComparer.OrdinalIgnoreCase).ToArray(),
            HardLinksEnumerated = linksEnumerated,
            FileIdentityRead = identityRead,
            MatchingProcessIds = matches.OrderBy(pid => pid).ToArray(),
            IdenticalImageCopyProcessIds = copies.OrderBy(pid => pid).ToArray(),
            UnresolvedSameNameProcessIds = unresolved.OrderBy(pid => pid).ToArray()
        };
    }

    private static void CheckProcess(int pid, long started)
    {
        if (!ProcessMatches(pid, started))
            throw new InvalidOperationException("The window process identity no longer matches.");
    }

    private static WindowInfo Describe(IVirtualDesktopManager manager, IntPtr hwnd, int pid, bool starting = false)
    {
        var title = new StringBuilder(512);
        var type = new StringBuilder(256);
        GetWindowText(hwnd, title, title.Capacity);
        GetClassName(hwnd, type, type.Capacity);
        Guid desktop;
        try { desktop = manager.GetWindowDesktopId(hwnd); }
        catch (COMException e)
        {
            if (!starting || e.ErrorCode != unchecked((int)0x8002802B)) throw;
            desktop = Guid.Empty;
        }
        return new WindowInfo
        {
            Hwnd = hwnd.ToInt64(), ProcessId = pid, Title = title.ToString(), ClassName = type.ToString(),
            Desktop = desktop
        };
    }

    private static bool ConfirmInactiveLocation(IVirtualDesktopManager manager, WindowInfo location, Guid desktop)
    {
        IntPtr rootOwner;
        if (!WinTab.WindowDesktopBinding.Matches(new IntPtr(location.Hwnd), location.ProcessId, location.Desktop,
            desktop, manager.GetWindowDesktopId, manager.IsWindowOnCurrentVirtualDesktop, out rootOwner))
            return false;
        if (rootOwner != IntPtr.Zero)
        {
            location.Desktop = desktop;
            location.DesktopOwnerHwnd = rootOwner.ToInt64();
        }
        return true;
    }

    private static WindowInfo CheckWindowLocation(Guid active, Guid desktop, int pid, long started, long handle)
    {
        RegistryState();
        Fence(TaskView(Shell()), active, desktop);
        CheckProcess(pid, started);
        var hwnd = new IntPtr(handle);
        if (Owner(hwnd) != pid || !IsWindowVisible(hwnd) || GetAncestor(hwnd, 2) != hwnd)
            throw new InvalidOperationException("The handle no longer identifies a visible test window.");
        var manager = WindowManager();
        var location = Describe(manager, hwnd, pid);
        if (!ConfirmInactiveLocation(manager, location, desktop))
            throw new InvalidOperationException("The window is no longer on the isolated desktop.");
        return location;
    }

    private static IntPtr CheckWindow(Guid active, Guid desktop, int pid, long started, long handle)
    {
        return new IntPtr(CheckWindowLocation(active, desktop, pid, started, handle).Hwnd);
    }

    public static object Verify(Guid active, Guid desktop, int pid, long started, long handle)
    {
        return CheckWindowLocation(active, desktop, pid, started, handle);
    }

    private static IntPtr CheckOwnedActionWindow(Guid active, Guid desktop, int pid, long started, long handle,
        Guid jobId, IntPtr expectedForeground)
    {
        var window = CheckWindow(active, desktop, pid, started, handle);
        using (var job = TestProcessJob.Open(jobId, false))
        using (var process = Process.GetProcessById(pid))
        {
            if (job == null || process.HasExited || process.StartTime.ToUniversalTime().Ticks != started)
                throw new InvalidOperationException("The action requires its original test process tree.");
            job.CheckMember(process);
        }
        if (GetForegroundWindow() != expectedForeground)
            throw new InvalidOperationException("Foreground changed during the request. Check the effect before retrying.");
        return window;
    }

    public static object Bind(Guid active, Guid desktop, int pid, long handle)
    {
        using (var process = Process.GetProcessById(pid))
        {
            long started = process.StartTime.ToUniversalTime().Ticks;
            return new { Window = Verify(active, desktop, pid, started, handle), Started = started };
        }
    }

    private static List<IntPtr> WindowsOf(Func<int, bool> ownsProcess, bool visible = true)
    {
        var result = new List<IntPtr>();
        EnumWindows(delegate (IntPtr hwnd, IntPtr context) {
            if (ownsProcess(Owner(hwnd)) && IsWindowVisible(hwnd) == visible && GetAncestor(hwnd, 2) == hwnd)
                result.Add(hwnd);
            return true;
        }, IntPtr.Zero);
        return result;
    }

    public static object OwnedWindows(Guid active, Guid desktop, int pid, long started, Guid testJob)
    {
        RegistryState();
        var taskView = TaskView(Shell());
        Fence(taskView, active, desktop);
        if (testJob == Guid.Empty) CheckProcess(pid, started);
        var manager = WindowManager();
        var result = new List<WindowInfo>();
        var unplaced = new List<WindowInfo>();
        using (var job = testJob == Guid.Empty ? null : TestProcessJob.Open(testJob, false))
        {
            var processIds = job == null ? new HashSet<int>() : job.ProcessIds();
            if (testJob == Guid.Empty) processIds.Add(pid);
            foreach (var hwnd in WindowsOf(processIds.Contains))
            {
                int owner = Owner(hwnd);
                if (!processIds.Contains(owner)) continue;
                try
                {
                    using (var process = job == null ? null : Process.GetProcessById(owner))
                    {
                        if (job != null)
                        {
                            if (process.HasExited) continue;
                            job.CheckMember(process);
                        }
                        var location = Describe(manager, hwnd, owner);
                        if (ConfirmInactiveLocation(manager, location, desktop))
                            result.Add(location);
                        else if (location.Desktop != Guid.Empty && location.Desktop != desktop && Owner(hwnd) == owner)
                            unplaced.Add(location);
                    }
                }
                catch (ArgumentException) { } // The owner disappeared after enumeration.
                catch (InvalidOperationException) { } // The candidate exited or no longer belongs to the job.
                catch (COMException) { } // Explorer no longer knows the window.
            }
        }
        if (testJob == Guid.Empty) CheckProcess(pid, started);
        Fence(taskView, active, desktop);
        return new { Windows = result.ToArray(), UnplacedWindows = unplaced.ToArray() };
    }

    public static object ResolveJobWindow(Guid active, Guid desktop, long handle, Guid testJob)
    {
        int pid = Owner(new IntPtr(handle));
        if (pid <= 0) throw new InvalidOperationException("The selected window has no live owner.");
        using (var job = TestProcessJob.Open(testJob, false))
        using (var process = Process.GetProcessById(pid))
        {
            if (job == null || process.HasExited)
                throw new InvalidOperationException("The test process tree or window owner is no longer available.");
            var started = process.StartTime.ToUniversalTime().Ticks;
            job.CheckMember(process);
            return new { Window = CheckWindowLocation(active, desktop, pid, started, handle), Started = started };
        }
    }

    public static object ObserveRunLocation(Guid desktop, int pid, long started, long handle)
    {
        RegistryState();
        var taskView = TaskView(Shell());
        var before = ReadState(taskView);
        bool? alive = pid == 0 ? (bool?)null : ProcessMatches(pid, started);
        object reviewWindow = null;
        var hwnd = new IntPtr(handle);
        if (alive == true && before.Desktops.Contains(desktop) && Owner(hwnd) == pid &&
            IsWindowVisible(hwnd) && GetAncestor(hwnd, 2) == hwnd)
        {
            try
            {
                var manager = WindowManager();
                var location = Describe(manager, hwnd, pid);
                bool onDesktop = location.Desktop == desktop ||
                                 (before.Active != desktop && ConfirmInactiveLocation(manager, location, desktop));
                bool minimized = IsIconic(hwnd);
                bool? onMonitor = minimized ? (bool?)false : null;
                if (!minimized)
                {
                    WindowRect bounds;
                    try { onMonitor = WindowIntersectsMonitor(hwnd, out bounds); }
                    catch (InvalidOperationException) { }
                }
                alive = ProcessMatches(pid, started);
                if (alive == true && onDesktop && Owner(hwnd) == pid && IsWindowVisible(hwnd))
                    reviewWindow = new { hwnd = location.Hwnd, title = location.Title,
                        minimized = minimized, intersects_monitor = onMonitor };
            }
            catch (COMException)
            {
                // A window can disappear while Explorer answers the desktop query.
                alive = ProcessMatches(pid, started);
            }
        }
        var after = ReadState(taskView);
        if (before.Active != after.Active || !before.Desktops.SequenceEqual(after.Desktops))
            throw new InvalidOperationException("Task View changed while checking the test window. Read run status again.");
        return new { DesktopState = after, ProcessAlive = alive, ReviewWindow = reviewWindow };
    }

    public static object TestWindows(Guid active, Guid desktop)
    {
        RegistryState();
        var taskView = TaskView(Shell());
        Fence(taskView, active, desktop);
        var manager = WindowManager();
        var result = new List<WindowInfo>();
        foreach (var hwnd in WindowsOf(pid => pid > 0))
        {
            try
            {
                if (manager.GetWindowDesktopId(hwnd) != desktop || manager.IsWindowOnCurrentVirtualDesktop(hwnd))
                    continue;
                int pid = Owner(hwnd);
                if (pid == 0) continue;
                var window = Describe(manager, hwnd, pid);
                if (window.Desktop == desktop && Owner(hwnd) == pid)
                    result.Add(window);
            }
            catch (COMException)
            {
                // A window can disappear while Explorer answers the desktop query.
            }
        }
        Fence(taskView, active, desktop);
        return new { Windows = result.ToArray() };
    }

    private static string Quote(string arg)
    {
        var value = new StringBuilder("\"");
        int slashes = 0;
        foreach (char ch in arg)
        {
            if (ch == '\\') { slashes++; continue; }
            value.Append('\\', ch == '"' ? slashes * 2 + 1 : slashes);
            value.Append(ch);
            slashes = 0;
        }
        value.Append('\\', slashes * 2);
        return value.Append('"').ToString();
    }

    private static void MoveOwnWindow(IShellServices shell, ITaskView taskView, Guid desktop, IntPtr hwnd)
    {
        var views = Service<IApplicationViews>(shell, typeof(IApplicationViews).GUID);
        IntPtr view;
        Marshal.ThrowExceptionForHR(views.ForWindow(hwnd, out view));
        if (view == IntPtr.Zero) throw new InvalidOperationException("Explorer has not registered the test window.");
        try { taskView.MoveView(view, taskView.Find(ref desktop)); }
        finally { Marshal.Release(view); }
    }

    private static bool WindowIntersectsMonitor(IntPtr hwnd, out WindowRect bounds)
    {
        var previous = SetThreadDpiAwarenessContext(new IntPtr(-4));
        if (previous == IntPtr.Zero)
            throw new InvalidOperationException("Could not read the startup window in physical screen coordinates.");
        try
        {
            if (IsIconic(hwnd) || !GetWindowRect(hwnd, out bounds) ||
                bounds.Right <= bounds.Left || bounds.Bottom <= bounds.Top)
                throw new InvalidOperationException("Could not verify the startup window bounds.");
            return MonitorFromRect(ref bounds, 0) != IntPtr.Zero;
        }
        finally { SetThreadDpiAwarenessContext(previous); }
    }

    private static IntPtr FindHiddenStartupWindow(int launchPid, string windowClass, int[] minimum)
    {
        var type = new StringBuilder(256);
        var matches = WindowsOf(pid => pid == launchPid, false).Where(hwnd =>
        {
            WindowRect bounds;
            return GetClassName(hwnd, type, type.Capacity) != 0 && type.ToString() == windowClass &&
                GetWindowRect(hwnd, out bounds) &&
                bounds.Right - bounds.Left >= minimum[0] && bounds.Bottom - bounds.Top >= minimum[1];
        }).ToArray();
        if (matches.Length > 1)
            throw new InvalidOperationException("Several hidden windows match the startup window class and dimensions.");
        return matches.SingleOrDefault();
    }

    private static void SetStartupPosition(IntPtr hwnd, int x, int y)
    {
        var previous = SetThreadDpiAwarenessContext(new IntPtr(-4));
        if (previous == IntPtr.Zero)
            throw new InvalidOperationException("Could not set the startup window position in physical screen coordinates.");
        try
        {
            // Preserve size, z-order and activation. Let the app handle the request on its own thread.
            if (!SetWindowPos(hwnd, IntPtr.Zero, x, y, 0, 0, 0x4015))
                throw new System.ComponentModel.Win32Exception(Marshal.GetLastWin32Error());
        }
        finally { SetThreadDpiAwarenessContext(previous); }
    }

    public sealed class LaunchExitFailure : InvalidOperationException
    {
        internal LaunchExitFailure(string message, object details) : base(message) { Details = details; }
        public object Details { get; private set; }
    }

    public static object Launch(Guid active, Guid desktop, string executable, string[] arguments,
        string directory, string windowClass, int timeoutMs, string actionDirectory,
        IDictionary<string, string> environment, string[] clearEnvironmentPrefixes, Guid testJob, bool appContainer,
        bool parallelLaunchVerified, bool requireOffscreenStart, int[] hiddenMinSize = null,
        bool lessPrivilegedAppContainer = false, int cpuLimitPercent = 0, string externalReviewHold = null,
        bool blockChildProcesses = false, int peerPid = 0, long peerCreated = 0,
        int[] existingPids = null, long[] existingTimes = null)
    {
        if ((existingPids != null || existingTimes != null) &&
            (parallelLaunchVerified || !requireOffscreenStart || testJob == Guid.Empty || !String.IsNullOrEmpty(externalReviewHold)))
            throw new LaunchConflictFailure();
        if ((peerPid != 0 || peerCreated != 0) && (peerPid <= 0 || peerCreated <= 0 ||
            parallelLaunchVerified || !requireOffscreenStart || testJob == Guid.Empty ||
            !String.IsNullOrEmpty(externalReviewHold)))
            throw new LaunchConflictFailure();
        if (blockChildProcesses && (!appContainer || testJob == Guid.Empty || !requireOffscreenStart))
            throw new ArgumentException("Blocking child processes requires managed offscreen AppContainer startup.");
        if (String.IsNullOrEmpty(externalReviewHold)) externalReviewHold = null;
        if (externalReviewHold != null && (!requireOffscreenStart ||
            testJob == Guid.Empty || parallelLaunchVerified))
            throw new ArgumentException("External focus review requires a managed offscreen launch without parallel startup.");
        if (cpuLimitPercent != 0 && testJob == Guid.Empty)
            throw new ArgumentException("CPU limits require a managed test job.");
        if (lessPrivilegedAppContainer && !appContainer)
            throw new ArgumentException("LPAC requires AppContainer startup.");
        bool externalStaging = hiddenMinSize != null && hiddenMinSize.Length != 0;
        if (externalStaging && (!requireOffscreenStart || testJob == Guid.Empty || String.IsNullOrEmpty(windowClass)
                || hiddenMinSize.Length != 2 || hiddenMinSize.Any(dimension => dimension <= 0)))
            throw new InvalidOperationException("Hidden staging needs a verified class, dimensions, and a test job.");
        RegistryState();
        var shell = Shell();
        var taskView = TaskView(shell);
        var state = Fence(taskView, active, desktop);
        var manager = WindowManager();
        var info = new ProcessStartInfo(executable)
        {
            UseShellExecute = false, CreateNoWindow = true, WindowStyle = ProcessWindowStyle.Hidden,
            WorkingDirectory = directory, Arguments = String.Join(" ", (arguments ?? new string[0]).Select(Quote))
        };
        if (appContainer)
        {
            if (testJob == Guid.Empty) throw new InvalidOperationException("AppContainer requires a test job.");
            info.EnvironmentVariables.Clear();
            info.EnvironmentVariables["SystemRoot"] = Environment.GetFolderPath(Environment.SpecialFolder.Windows);
            info.EnvironmentVariables["PATH"] = Environment.SystemDirectory;
        }
        if (!info.EnvironmentVariables.ContainsKey("WINDIR"))
            info.EnvironmentVariables["WINDIR"] = Environment.GetFolderPath(Environment.SpecialFolder.Windows);
        if (clearEnvironmentPrefixes != null && clearEnvironmentPrefixes.Length > 0)
        {
            foreach (string key in info.EnvironmentVariables.Keys.Cast<string>().ToArray())
            {
                if (clearEnvironmentPrefixes.Any(prefix => key.StartsWith(prefix, StringComparison.OrdinalIgnoreCase)))
                    info.EnvironmentVariables.Remove(key);
            }
        }
        info.EnvironmentVariables.Remove("WINTAB_VISUAL_ACTION_PIPE");
        foreach (var entry in environment)
            info.EnvironmentVariables[entry.Key] = entry.Value;
        info.EnvironmentVariables.Remove("WINTAB_VISUAL_ACTION_DIR");
        if (!String.IsNullOrEmpty(actionDirectory))
            info.EnvironmentVariables["WINTAB_VISUAL_ACTION_DIR"] = actionDirectory;
        info.EnvironmentVariables.Remove("WINTAB_VISUAL_TARGET_DESKTOP");
        if (requireOffscreenStart)
            info.EnvironmentVariables["WINTAB_VISUAL_TARGET_DESKTOP"] = desktop.ToString("D");
        var launchMutex = new Mutex(false, LaunchMutexName(executable));
        Mutex nameMutex = null;
        bool ownsLaunchMutex = false;
        bool ownsNameMutex = false;
        TestProcessJob job = null;
        Process process = null;
        LaunchForegroundMonitor foreground = null;
        var launchIds = new HashSet<int>();
        IntPtr stagedWindow = IntPtr.Zero;
        WindowRect stagedBounds = new WindowRect();
        IntPtr hiddenWindow = IntPtr.Zero;
        WindowRect initialBounds = new WindowRect();
        bool confirmedBeforeShow = false;
        bool restoring = false;
        bool awaitingShellCloak = false;
        uint? shellCloakBeforeRestore = null;
        IntPtr previousDpi = IntPtr.Zero;
        var timer = new Stopwatch();
        long? firstWindowMs = null;
        int? candidatePid = null;
        string phase = "starting";
        try
        {
            if (externalStaging)
            {
                previousDpi = SetThreadDpiAwarenessContext(new IntPtr(-4));
                if (previousDpi == IntPtr.Zero)
                    throw new InvalidOperationException("Could not read the monitor layout for hidden staging.");
            }
            nameMutex = new Mutex(false, LaunchNameMutex(executable));
            ownsNameMutex = TakeLaunchMutex(nameMutex);
            if (ownsNameMutex) ownsLaunchMutex = TakeLaunchMutex(launchMutex);
            if (!ownsLaunchMutex)
                throw new InvalidOperationException("Another WinTab client is starting this executable. " +
                    "Check the running instances before retrying.");
            if (!parallelLaunchVerified)
                InspectExecutableLaunch(executable, true, peerPid, peerCreated, existingPids, existingTimes);
            foreground = new LaunchForegroundMonitor(state.Foreground, active, manager, externalReviewHold);
            foreground.Check(Fence(taskView, active, desktop).Foreground, "before_start", launchIds);
            job = testJob == Guid.Empty ? null : TestProcessJob.Create(testJob, cpuLimitPercent);
            process = job == null ? Process.Start(info) : job.Start(info, Quote(executable), testJob,
                appContainer, lessPrivilegedAppContainer, actionDirectory, blockChildProcesses);
            timer.Start();
            int launchPid = process.Id;
            launchIds.Add(launchPid);
            phase = "waiting_for_window";
            while (timer.ElapsedMilliseconds < timeoutMs)
            {
                var processIds = job == null ? launchIds : job.ProcessIds();
                launchIds.UnionWith(processIds);
                foreground.Check(Fence(taskView, active, desktop).Foreground, "startup", launchIds);
                if (processIds.Count == 0 || (job == null && process.HasExited))
                    throw new InvalidOperationException("All tracked test processes exited before presenting a window.");
                if (externalStaging && !confirmedBeforeShow)
                {
                    if (hiddenWindow == IntPtr.Zero)
                    {
                        hiddenWindow = FindHiddenStartupWindow(launchPid, windowClass, hiddenMinSize);
                        if (hiddenWindow != IntPtr.Zero)
                        {
                            job.CheckMember(process);
                            if (Owner(hiddenWindow) != launchPid || IsWindowVisible(hiddenWindow) ||
                                !WindowIntersectsMonitor(hiddenWindow, out initialBounds))
                                throw new InvalidOperationException("The startup window was not hidden on a monitor.");
                            SetStartupPosition(hiddenWindow, checked(GetSystemMetrics(76) + GetSystemMetrics(78) + 64), 32);
                        }
                    }
                    if (hiddenWindow != IntPtr.Zero)
                    {
                        if (Owner(hiddenWindow) != launchPid)
                            throw new InvalidOperationException("The hidden startup window changed ownership.");
                        WindowRect bounds;
                        if (!IsWindowVisible(hiddenWindow) && !WindowIntersectsMonitor(hiddenWindow, out bounds))
                            confirmedBeforeShow = !IsWindowVisible(hiddenWindow);
                    }
                }
                var handles = WindowsOf(processIds.Contains);
                if (handles.Count > 0 && !firstWindowMs.HasValue)
                {
                    firstWindowMs = timer.ElapsedMilliseconds;
                    phase = "checking_window";
                }
                var testWindows = handles.Select(hwnd => Describe(manager, hwnd, Owner(hwnd), true)).ToArray();
                if (requireOffscreenStart)
                {
                    foreach (var unplaced in testWindows.Where(candidate => candidate.Desktop != desktop))
                    {
                        WindowRect bounds;
                        if (WindowIntersectsMonitor(new IntPtr(unplaced.Hwnd), out bounds))
                            throw new InvalidOperationException("A test window reached a monitor before assignment to its test desktop.");
                    }
                }
                var windows = testWindows
                    .Where(window => String.IsNullOrEmpty(windowClass) || window.ClassName == windowClass).ToArray();
                if (windows.Length > 1)
                    throw new InvalidOperationException("Several matching windows appeared. Choose a specific class.");
                if (windows.Length == 1)
                {
                    var window = windows[0];
                    var hwnd = new IntPtr(window.Hwnd);
                    int pid = window.ProcessId;
                    candidatePid = pid;
                    phase = "checking_owner";
                    if (externalStaging && (!confirmedBeforeShow || hiddenWindow != hwnd))
                        throw new InvalidOperationException("The startup window appeared before hidden placement was verified.");
                    // The launcher handle was acquired before resume. Avoid looking up that PID
                    // again on the first frame. A child still needs its own handle and job check.
                    if (pid != launchPid && job == null)
                        throw new InvalidOperationException("Window ownership changed before placement.");
                    using (var child = pid == launchPid ? null : Process.GetProcessById(pid))
                    {
                        var windowProcess = child ?? process;
                        if (job != null) job.CheckMember(windowProcess);
                        long started = windowProcess.StartTime.ToUniversalTime().Ticks;
                        CheckProcess(pid, started);
                        foreground.Check(Fence(taskView, active, desktop).Foreground, "before_placement", launchIds);
                        if (!processIds.Contains(pid) || Owner(hwnd) != pid || !IsWindowVisible(hwnd) ||
                            GetAncestor(hwnd, 2) != hwnd)
                            throw new InvalidOperationException("Window ownership changed before placement.");
                        if (requireOffscreenStart && stagedWindow != hwnd)
                        {
                            if (WindowIntersectsMonitor(hwnd, out stagedBounds))
                                throw new InvalidOperationException("The startup window was not observed outside all monitors.");
                            stagedWindow = hwnd;
                        }
                        if (window.Desktop != desktop)
                        {
                            phase = "assigning_desktop";
                            try { MoveOwnWindow(shell, taskView, desktop, hwnd); }
                            catch (COMException e)
                            {
                                if (e.ErrorCode != unchecked((int)0x8002802B)) throw;
                                Thread.Sleep(45);
                                continue;
                            }
                        }
                        phase = "checking_desktop";
                        var observed = Describe(manager, hwnd, pid, true);
                        foreground.Check(Fence(taskView, active, desktop).Foreground, "after_placement", launchIds);
                        if (Owner(hwnd) != pid)
                            throw new InvalidOperationException("Window ownership changed during placement.");
                        if (observed.Desktop == desktop && !manager.IsWindowOnCurrentVirtualDesktop(hwnd))
                        {
                            phase = "checking_display";
                            uint? shellCloakAtPlacement = null;
                            if (externalStaging)
                            {
                                uint cloak;
                                Marshal.ThrowExceptionForHR(DwmGetWindowAttribute(hwnd, DwmwaCloaked, out cloak, sizeof(uint)));
                                awaitingShellCloak = (cloak & DwmCloakedShell) == 0;
                                if (awaitingShellCloak)
                                {
                                    if (restoring)
                                        throw new InvalidOperationException("The Shell stopped cloaking the test window during placement.");
                                    Thread.Sleep(10);
                                    continue;
                                }
                                if (!restoring)
                                {
                                    shellCloakBeforeRestore = cloak;
                                    SetStartupPosition(hwnd, initialBounds.Left, initialBounds.Top);
                                    restoring = true;
                                    continue;
                                }
                            }
                            WindowRect displayedBounds;
                            if (requireOffscreenStart && !WindowIntersectsMonitor(hwnd, out displayedBounds))
                            {
                                Thread.Sleep(externalStaging ? 10 : 40);
                                continue;
                            }
                            if (requireOffscreenStart)
                            {
                                uint cloak;
                                Marshal.ThrowExceptionForHR(DwmGetWindowAttribute(hwnd, DwmwaCloaked, out cloak, sizeof(uint)));
                                if ((cloak & DwmCloakedShell) == 0)
                                    throw new InvalidOperationException("The startup window reached a monitor before the Shell cloaked it.");
                                shellCloakAtPlacement = cloak;
                            }
                            phase = "final_checks";
                            if (job != null) job.VerifyCpuLimit(cpuLimitPercent);
                            if (blockChildProcesses)
                            {
                                if (pid != launchPid)
                                    throw new InvalidOperationException("Expected the original single-process test window.");
                                TestAppContainer.VerifyChildPolicy(process.Handle);
                            }
                            CheckProcess(pid, started);
                            if (Owner(hwnd) != pid || !IsWindowVisible(hwnd))
                                throw new InvalidOperationException("Window ownership changed during placement.");
                            foreground.Check(Fence(taskView, active, desktop).Foreground, "placement_complete", launchIds);
                            return new { Window = observed, Started = started, LaunchProcessId = launchPid,
                                FirstWindowMs = firstWindowMs, PlacementMs = timer.ElapsedMilliseconds,
                                test_resources = job == null ? null : job.Resources(),
                                ForegroundPreserved = foreground.Review == null, ExternalReview = foreground.Review,
                                AppContainerSid = appContainer ? job.ContainerSid.Value : null,
                                LessPrivilegedAppContainer = lessPrivilegedAppContainer,
                                ChildProcessesBlocked = blockChildProcesses,
                                PositionedBeforeShow = confirmedBeforeShow,
                                ShellCloakBeforeRestore = shellCloakBeforeRestore, ShellCloakAtPlacement = shellCloakAtPlacement,
                                OffscreenStartVerified = requireOffscreenStart,
                                OffscreenBounds = requireOffscreenStart ? (WindowRect?)stagedBounds : null };
                        }
                    }
                }
                Thread.Sleep(externalStaging ? 10 : 40);
            }
            if (awaitingShellCloak)
                throw new InvalidOperationException("The Shell did not cloak the test window before the placement deadline.");
            throw new InvalidOperationException(requireOffscreenStart && stagedWindow != IntPtr.Zero
                ? "The test window did not move onto a monitor after assignment to its desktop."
                : "Timed out waiting for a visible window from the tracked test processes.");
        }
        catch (Exception failure)
        {
            // Read only a confirmed exit from the retained handle, before our cleanup could
            // cause one. An exited launcher with living children is not a failed test tree.
            object exit = null;
            if (process != null && !(failure is LaunchFocusFailure))
            {
                try
                {
                    if (process.HasExited && (job == null || job.ActiveProcesses() == 0))
                        exit = new { kind = "startup_exit", phase = phase, launch_pid = process.Id,
                            launch_exit_code = process.ExitCode, elapsed_ms = timer.ElapsedMilliseconds,
                            first_window_ms = firstWindowMs, candidate_pid = candidatePid };
                }
                catch (InvalidOperationException) { }
                catch (Win32Exception) { }
            }
            if (job != null) TestProcessJob.Release(testJob, job.ContainerSid != null);
            else if (process != null && !process.HasExited) process.Kill();
            if (exit != null) throw new LaunchExitFailure(failure.Message, exit);
            throw;
        }
        finally
        {
            if (previousDpi != IntPtr.Zero) SetThreadDpiAwarenessContext(previousDpi);
            if (foreground != null) foreground.Dispose();
            if (ownsLaunchMutex) launchMutex.ReleaseMutex();
            launchMutex.Dispose();
            if (ownsNameMutex) nameMutex.ReleaseMutex();
            if (nameMutex != null) nameMutex.Dispose();
            if (process != null) process.Dispose();
        }
    }

    public static object TestTreeStatus(Guid testJob, bool appContainer, bool release)
    {
        using (var job = TestProcessJob.Open(testJob, false))
        {
            uint count = job == null ? 0u : job.ActiveProcesses();
            var resources = job == null ? null : job.Resources();
            if (release && count == 0) TestProcessJob.Release(testJob, appContainer);
            return new { count = count, resources = resources,
                pids = job == null || count == 0 ? new int[0] : job.ProcessIds().ToArray() };
        }
    }

    public static uint TestTreeProcesses(Guid testJob, bool appContainer)
    {
        using (var job = TestProcessJob.Open(testJob, false))
        {
            uint count = job == null ? 0u : job.ActiveProcesses();
            if (count == 0) TestProcessJob.Release(testJob, appContainer);
            return count;
        }
    }

    public static void CloseWorkerJobs()
    {
        TestProcessJob.CloseWorkerJobs();
    }

    public static object StopTestTree(Guid active, Guid desktop, Guid testJob, int pid, long started)
    {
        var taskView = TaskView(Shell());
        var before = Fence(taskView, active, desktop);
        using (var job = TestProcessJob.Open(testJob, true))
        {
            if (pid != 0 && ProcessMatches(pid, started))
            {
                if (job == null) throw new InvalidOperationException("The test process is alive but its job no longer matches.");
                using (var process = Process.GetProcessById(pid))
                {
                    if (process.HasExited || process.StartTime.ToUniversalTime().Ticks != started)
                        throw new InvalidOperationException("The test process changed before stopping its job.");
                    job.CheckMember(process);
                }
            }
            uint count = job == null ? 0u : job.ActiveProcesses();
            if (Fence(taskView, active, desktop).Foreground != before.Foreground)
                throw new InvalidOperationException("Foreground changed before stopping the test job.");
            if (count > 0) job.Terminate();
            // A job can report zero before the original process handle is signalled.
            // Never turn a termination request alone into a successful shutdown.
            var elapsed = Stopwatch.StartNew();
            uint remaining;
            bool originalAlive;
            do
            {
                remaining = job == null ? 0u : job.ActiveProcesses();
                originalAlive = pid != 0 && ProcessMatches(pid, started);
                if (remaining == 0 && !originalAlive) break;
                Thread.Sleep(25);
            } while (elapsed.ElapsedMilliseconds < 3000);
            return new { StopRequested = count > 0, PreviousProcessCount = count,
                StopConfirmed = remaining == 0 && !originalAlive, RemainingProcesses = remaining,
                OriginalProcessAlive = originalAlive };
        }
    }

    public static object Inspect(Guid active, Guid desktop, int pid, long started, long handle, int limit)
    {
        var window = AutomationElement.FromHandle(CheckWindow(active, desktop, pid, started, handle));
        var elements = window.FindAll(TreeScope.Descendants,
            new PropertyCondition(AutomationElement.ProcessIdProperty, pid));
        var results = new List<object>();
        foreach (AutomationElement element in elements)
        {
            var current = element.Current;
            if (current.IsPassword) continue;
            object value;
            string text = element.TryGetCurrentPattern(ValuePattern.Pattern, out value)
                ? ((ValuePattern)value).Current.Value : null;
            results.Add(new {
                Id = current.AutomationId, Name = current.Name, Type = current.ControlType.ProgrammaticName,
                Enabled = current.IsEnabled, Value = text,
                Patterns = element.GetSupportedPatterns().Select(item => item.ProgrammaticName).ToArray()
            });
            if (results.Count == limit) break;
        }
        CheckWindow(active, desktop, pid, started, handle);
        return new { Elements = results, Truncated = elements.Count > results.Count };
    }

    public static object Observe(Guid active, Guid desktop, int pid, long started, long handle)
    {
        CheckWindow(active, desktop, pid, started, handle);
        return new { Foreground = GetForegroundWindow().ToInt64() };
    }

    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern bool GetNamedPipeServerProcessId(SafePipeHandle pipe, out uint serverPid);

    public static object DispatchAdapter(Guid active, Guid desktop, int pid, long started, long handle,
        long expectedForeground, string pending, string requestPath, string reviewPath, string actionPipe)
    {
        if (!String.IsNullOrEmpty(actionPipe))
        {
            using (var pipe = new NamedPipeClientStream(".", actionPipe, PipeDirection.Out,
                PipeOptions.Asynchronous, System.Security.Principal.TokenImpersonationLevel.Identification))
            {
                pipe.Connect(500);
                uint serverPid;
                if (!GetNamedPipeServerProcessId(pipe.SafePipeHandle, out serverPid))
                    throw new Win32Exception(Marshal.GetLastWin32Error());
                if (serverPid != (uint)pid)
                    throw new InvalidOperationException("The private queue belongs to another process.");
                // Verify the live window again after connecting, before making the request visible.
                CheckWindow(active, desktop, pid, started, handle);
                if (GetForegroundWindow().ToInt64() != expectedForeground || File.Exists(reviewPath))
                    throw new InvalidOperationException("Foreground changed or review started before queue dispatch.");
                byte[] id = Encoding.ASCII.GetBytes(Path.GetFileNameWithoutExtension(pending));
                File.Move(pending, requestPath);
                var write = pipe.WriteAsync(id, 0, id.Length);
                if (!write.Wait(500))
                    throw new TimeoutException("The private action queue did not accept the notification in time.");
                return new { SignalPosted = true, QueueOwnerPid = serverPid };
            }
        }
        uint message = RegisterWindowMessage("WinTabVisualTests.ActionAdapter.v1");
        if (message == 0)
            throw new InvalidOperationException("Windows could not register the adapter notification.");
        var hwnd = CheckWindow(active, desktop, pid, started, handle);
        if (GetForegroundWindow().ToInt64() != expectedForeground)
            throw new InvalidOperationException("Foreground changed before publishing the adapter action.");
        if (File.Exists(reviewPath))
            throw new InvalidOperationException("The test run is paused for review.");
        File.Move(pending, requestPath);
        if (!PostMessage(hwnd, message, IntPtr.Zero, IntPtr.Zero))
            throw new InvalidOperationException("Windows could not deliver the adapter notification.");
        return new { SignalPosted = true };
    }

    public static object Capture(Guid active, Guid desktop, int pid, long started, long handle, string path)
    {
        var hwnd = CheckWindow(active, desktop, pid, started, handle);
        if (IsIconic(hwnd)) throw new InvalidOperationException("A minimized window cannot provide a reliable frame.");
        IntPtr dpi = SetThreadDpiAwarenessContext(new IntPtr(-4));
        try
        {
            WindowRect rect;
            if (!GetWindowRect(hwnd, out rect)) throw new InvalidOperationException("Could not read the window bounds.");
            int width = rect.Right - rect.Left, height = rect.Bottom - rect.Top;
            if (width < 2 || height < 2 || width > 4096 || height > 4096)
                throw new InvalidOperationException("Window bounds are outside the 2–4096 pixel capture range.");
            using (var bitmap = new Bitmap(width, height, PixelFormat.Format24bppRgb))
            {
                using (var graphics = Graphics.FromImage(bitmap))
                {
                    graphics.Clear(Color.Magenta);
                    var dc = graphics.GetHdc();
                    bool printed;
                    try { printed = PrintWindow(hwnd, dc, 2); }
                    finally { graphics.ReleaseHdc(dc); }
                    if (!printed) throw new InvalidOperationException("PrintWindow did not return a frame.");
                }
                CheckWindow(active, desktop, pid, started, handle);
                using (var file = new FileStream(path, FileMode.CreateNew, FileAccess.Write))
                    bitmap.Save(file, ImageFormat.Png);
            }
            return new { Width = width, Height = height, Method = "PrintWindow" };
        }
        finally { if (dpi != IntPtr.Zero) SetThreadDpiAwarenessContext(dpi); }
    }

    public static object Close(Guid active, Guid desktop, int pid, long started, long handle)
    {
        var hwnd = CheckWindow(active, desktop, pid, started, handle);
        if (!PostMessage(hwnd, 0x0010, IntPtr.Zero, IntPtr.Zero))
            throw new InvalidOperationException("Windows rejected the graceful close request.");
        return new { CloseRequested = true, ProcessId = pid, Hwnd = handle };
    }
}
