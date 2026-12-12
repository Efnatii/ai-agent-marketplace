using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.IO;
using System.Runtime.InteropServices;
using System.Threading;

public static partial class TestDesktop
{
    public sealed class LaunchFocusFailure : InvalidOperationException
    {
        internal LaunchFocusFailure(object details)
            : base("Foreground changed during test startup. See launch_interruption in run_status.")
        {
            Details = details;
        }

        public object Details { get; private set; }
    }

    private sealed class WinEventListener : IDisposable
    {
        private const uint OutOfContext = 0;
        private const uint QuitMessage = 0x0012;

        [StructLayout(LayoutKind.Sequential)]
        private struct Message
        {
            public IntPtr Hwnd;
            public uint Id;
            public UIntPtr WParam;
            public IntPtr LParam;
            public uint Time;
            public int X, Y;
            public uint Private;
        }

        private delegate void WinEventProc(IntPtr hook, uint type, IntPtr hwnd,
            int objectId, int childId, uint eventThread, uint eventTimestamp);
        [DllImport("user32.dll", SetLastError = true)]
        private static extern IntPtr SetWinEventHook(uint first, uint last, IntPtr module,
            WinEventProc callback, uint process, uint thread, uint flags);
        [DllImport("user32.dll")] private static extern bool UnhookWinEvent(IntPtr hook);
        [DllImport("user32.dll", EntryPoint = "PeekMessageW")]
        private static extern bool PeekMessage(out Message message, IntPtr window, uint first, uint last, uint options);
        [DllImport("user32.dll", EntryPoint = "GetMessageW", SetLastError = true)]
        private static extern int GetMessage(out Message message, IntPtr window, uint first, uint last);
        [DllImport("user32.dll", EntryPoint = "DispatchMessageW")]
        private static extern IntPtr DispatchMessage(ref Message message);
        [DllImport("user32.dll", EntryPoint = "PostThreadMessageW")]
        private static extern bool PostThreadMessage(uint thread, uint message, UIntPtr parameter, IntPtr value);
        [DllImport("kernel32.dll")] private static extern uint GetCurrentThreadId();

        private readonly uint eventId;
        private readonly uint processId;
        private readonly Action<IntPtr, uint> record;
        private readonly object lifetime = new object();
        private readonly ManualResetEventSlim ready = new ManualResetEventSlim();
        private readonly Thread thread;
        private volatile bool stopping;
        private uint threadId;
        private volatile Exception failure;

        internal WinEventListener(uint eventId, uint processId, Action<IntPtr, uint> record)
        {
            this.eventId = eventId;
            this.processId = processId;
            this.record = record;
            thread = new Thread(Listen) { IsBackground = true, Name = "WinTab window events" };
            thread.Start();
            if (!ready.Wait(2000))
            {
                Dispose();
                throw new InvalidOperationException("Windows did not confirm the event observer.");
            }
            try { CheckListener(); }
            catch { Dispose(); throw; }
        }

        private void Listen()
        {
            WinEventProc callback = (hook, type, hwnd, objectId, childId, eventThread, timestamp) => {
                if (objectId != 0 || childId != 0 || hwnd == IntPtr.Zero) return;
                try { record(hwnd, timestamp); }
                catch (Exception error) { failure = error; stopping = true; }
            };
            var root = GCHandle.Alloc(callback);
            IntPtr subscription = IntPtr.Zero;
            try
            {
                Message message;
                PeekMessage(out message, IntPtr.Zero, 0, 0, 0);
                lock (lifetime) threadId = GetCurrentThreadId();
                subscription = SetWinEventHook(eventId, eventId, IntPtr.Zero,
                    callback, processId, 0, OutOfContext);
                if (subscription == IntPtr.Zero)
                    throw new Win32Exception(Marshal.GetLastWin32Error(), "Could not observe the selected Windows event.");
                ready.Set();
                int result;
                while (!stopping && (result = GetMessage(out message, IntPtr.Zero, 0, 0)) != 0)
                {
                    if (result < 0)
                        throw new Win32Exception(Marshal.GetLastWin32Error(), "Windows event observation stopped.");
                    DispatchMessage(ref message);
                }
            }
            catch (Exception error) { failure = error; }
            finally
            {
                if (subscription != IntPtr.Zero) UnhookWinEvent(subscription);
                lock (lifetime) threadId = 0;
                root.Free();
                ready.Set();
            }
        }

        internal bool IsHealthy()
        {
            return failure == null && !stopping && thread.IsAlive;
        }

        internal void CheckListener()
        {
            if (!IsHealthy())
                throw new InvalidOperationException("The Windows event observer stopped.", failure);
        }

        public void Dispose()
        {
            lock (lifetime)
            {
                stopping = true;
                if (threadId != 0) PostThreadMessage(threadId, QuitMessage, UIntPtr.Zero, IntPtr.Zero);
            }
            if (thread.Join(500)) ready.Dispose();
        }
    }

    private sealed class LaunchForegroundMonitor : IDisposable
    {
        private const uint ForegroundEvent = 0x0003;
        [DllImport("user32.dll", CharSet = CharSet.Unicode, ExactSpelling = true)]
        private static extern IntPtr FindWindowW(string className, string title);

        private sealed class ForegroundChange
        {
            internal long Hwnd;
            internal int Pid;
            internal uint? Time;
        }

        private readonly object gate = new object();
        private readonly long baseline;
        private readonly WinEventListener listener;
        private readonly Queue<ForegroundChange> changes = new Queue<ForegroundChange>();
        private readonly Dictionary<long, Tuple<int, long>> existing;
        private readonly Guid active;
        private readonly IVirtualDesktopManager manager;
        private readonly string visitHold;
        private readonly int originalPid;
        private readonly IntPtr taskbar;
        private bool overflow;
        internal object Review { get; private set; }

        internal LaunchForegroundMonitor(long baseline, Guid active, IVirtualDesktopManager manager, string visitHold)
        {
            this.baseline = baseline;
            this.active = active;
            this.manager = manager;
            this.visitHold = visitHold;
            originalPid = Owner(new IntPtr(baseline));
            listener = new WinEventListener(ForegroundEvent, 0, RecordForeground);
            if (visitHold == null) return;
            try
            {
                existing = new Dictionary<long, Tuple<int, long>>();
                taskbar = FindWindowW("Shell_TrayWnd", null);
                // Only numeric identity. No titles, content or paths of working windows.
                foreach (var hwnd in WindowsOf(pid => pid > 0))
                {
                    int pid = Owner(hwnd);
                    if (pid <= 0) continue;
                    using (var process = OpenProcess(0x00101000, false, pid))
                    {
                        long created, exited, kernel, user;
                        if (!process.IsInvalid && GetProcessTimes(process, out created, out exited, out kernel, out user)
                            && Owner(hwnd) == pid && ProcessIsRunning(process))
                            existing[hwnd.ToInt64()] = Tuple.Create(pid, DateTime.FromFileTimeUtc(created).Ticks);
                    }
                }
            }
            catch { listener.Dispose(); throw; }
        }

        private void RecordForeground(IntPtr hwnd, uint timestamp)
        {
            long handle = hwnd.ToInt64();
            int pid = Owner(hwnd);
            if (handle == baseline && pid == originalPid) return;
            lock (gate)
            {
                if (changes.Count >= 64) { overflow = true; return; }
                changes.Enqueue(new ForegroundChange { Hwnd = handle, Pid = pid, Time = timestamp });
            }
        }

        private bool KnownWorkingWindow(ForegroundChange change)
        {
            Tuple<int, long> identity;
            if (existing == null || !existing.TryGetValue(change.Hwnd, out identity) ||
                change.Pid <= 0 || change.Pid != identity.Item1) return false;
            var hwnd = new IntPtr(change.Hwnd);
            try
            {
                if (Owner(hwnd) != change.Pid || !IsWindowVisible(hwnd) || GetAncestor(hwnd, 2) != hwnd ||
                    !ProcessMatches(change.Pid, identity.Item2)) return false;
                // The primary taskbar belongs to Explorer across Task View desktops. During
                // a taskbar click it can briefly take focus before the application does.
                if (hwnd == taskbar)
                    return desktopReview != null && change.Pid == desktopReview.ExplorerPid &&
                        identity.Item2 == desktopReview.ExplorerStarted && Owner(GetShellWindow()) == change.Pid &&
                        hwnd == FindWindowW("Shell_TrayWnd", null) && Owner(hwnd) == change.Pid;
                return manager.GetWindowDesktopId(hwnd) == active && manager.IsWindowOnCurrentVirtualDesktop(hwnd) &&
                    Owner(hwnd) == change.Pid;
            }
            catch (COMException) { return false; }
            catch (Win32Exception) { return false; }
        }

        internal void Check(long foreground, string stage, ISet<int> testPids)
        {
            listener.CheckListener();
            if (existing != null && (desktopReview == null || !desktopReview.IsHealthy() ||
                Owner(GetShellWindow()) != desktopReview.ExplorerPid || File.Exists(visitHold)))
                throw new InvalidOperationException("The desktop review watch was interrupted or recorded a visit.");
            List<ForegroundChange> pending;
            lock (gate)
            {
                if (overflow) throw new InvalidOperationException("Too many foreground changes during startup.");
                pending = new List<ForegroundChange>(changes);
                changes.Clear();
            }
            int current = Owner(new IntPtr(foreground));
            if (foreground != baseline || current != originalPid)
                pending.Add(new ForegroundChange { Hwnd = foreground, Pid = current });
            foreach (var change in pending)
            {
                bool tracked = change.Pid > 0 && testPids.Contains(change.Pid);
                bool external = !tracked && testPids.Count != 0 && KnownWorkingWindow(change);
                var details = new {
                    kind = external ? "external_review" : "focus_change", stage = stage,
                    source = change.Time.HasValue ? "win_event" : "foreground_snapshot",
                    expected_hwnd = baseline, observed_hwnd = change.Hwnd, observed_pid = change.Pid,
                    tracked_test_pid = tracked, event_time_ms = change.Time
                };
                if (!external) throw new LaunchFocusFailure(details);
                // Finish offscreen placement only. Every later event still has to qualify.
                if (Review == null) Review = details;
            }
        }

        public void Dispose()
        {
            listener.Dispose();
        }
    }
}
