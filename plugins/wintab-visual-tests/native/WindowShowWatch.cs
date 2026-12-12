using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.Runtime.InteropServices;
using Microsoft.Win32.SafeHandles;

public static partial class TestDesktop
{
    private static readonly Dictionary<Guid, WindowShowWatch> ShowWatches = new Dictionary<Guid, WindowShowWatch>();

    private sealed class WindowShowWatch : IDisposable
    {
        private const uint ObjectShow = 0x8002;
        private const int Capacity = 128;
        private readonly object gate = new object();
        private readonly Queue<object> events = new Queue<object>();
        private readonly int pid;
        private readonly SafeFileHandle source;
        private readonly WinEventListener listener;
        private long sequence;

        internal WindowShowWatch(int pid, long started)
        {
            this.pid = pid;
            source = OpenProcess(0x00101000, false, pid);
            try
            {
                if (source.IsInvalid)
                    throw new Win32Exception(Marshal.GetLastWin32Error(), "Could not hold the window event source.");
                CheckProcess(pid, started);
                listener = new WinEventListener(ObjectShow, (uint)pid, Record);
            }
            catch { source.Dispose(); throw; }
        }

        private void Record(IntPtr hwnd, uint timestamp)
        {
            bool? liveTopLevel = null;
            bool? onMonitor = null;
            uint? cloak = null;
            if (Owner(hwnd) == pid)
            {
                var root = GetAncestor(hwnd, 2);
                if (root != IntPtr.Zero && root != hwnd) return;
                if (root == hwnd && IsWindowVisible(hwnd))
                {
                    WindowRect rect;
                    if (GetWindowRect(hwnd, out rect) && rect.Right > rect.Left && rect.Bottom > rect.Top)
                        onMonitor = MonitorFromRect(ref rect, 0) != IntPtr.Zero;
                    uint bits;
                    if (DwmGetWindowAttribute(hwnd, DwmwaCloaked, out bits, sizeof(uint)) >= 0)
                        cloak = bits;
                    liveTopLevel = true;
                }
            }
            if (Owner(hwnd) != pid)
            {
                liveTopLevel = null;
                onMonitor = null;
                cloak = null;
            }
            lock (gate)
            {
                if (events.Count == Capacity) events.Dequeue();
                events.Enqueue(new {
                    sequence = ++sequence, hwnd = hwnd.ToInt64(), pid = pid, event_time_ms = timestamp,
                    visible_top_level_at_delivery = liveTopLevel, intersects_monitor_at_delivery = onMonitor,
                    dwm_cloaked_at_delivery = cloak
                });
            }
        }

        internal object Read(bool watching)
        {
            lock (gate)
                return new {
                    pid = pid, watching = watching && listener.IsHealthy(), process_alive = ProcessIsRunning(source),
                    observed = sequence, dropped = sequence - events.Count, events = events.ToArray()
                };
        }

        public void Dispose()
        {
            listener.Dispose();
            source.Dispose();
        }
    }

    public static object StartWindowShowWatch(Guid active, Guid desktop, int pid, long started, long handle, Guid runId)
    {
        CheckWindow(active, desktop, pid, started, handle);
        var watcher = new WindowShowWatch(pid, started);
        try { CheckWindow(active, desktop, pid, started, handle); }
        catch { watcher.Dispose(); throw; }
        WindowShowWatch previous;
        if (ShowWatches.TryGetValue(runId, out previous)) previous.Dispose();
        ShowWatches[runId] = watcher;
        return watcher.Read(true);
    }

    public static object ReadWindowShowWatch(Guid runId, bool stop)
    {
        WindowShowWatch watcher;
        if (!ShowWatches.TryGetValue(runId, out watcher))
            throw new InvalidOperationException("There is no window show observer in this native owner. Start it again.");
        if (!stop) return watcher.Read(true);
        ShowWatches.Remove(runId);
        try { return watcher.Read(false); }
        finally { watcher.Dispose(); }
    }

    public static void CloseWindowShowWatches()
    {
        foreach (var watcher in ShowWatches.Values) watcher.Dispose();
        ShowWatches.Clear();
    }
}
