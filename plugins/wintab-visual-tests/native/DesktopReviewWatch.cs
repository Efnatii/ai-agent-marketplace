using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Threading;

public static partial class TestDesktop
{
    [DllImport("user32.dll")] private static extern IntPtr GetShellWindow();
    private const string ReviewEventPrefix = @"Local\WinTabVisualTests.DesktopReview.";

    [ComImport, Guid("0CD45E71-D927-4F15-8B0A-8FEF525337BF"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    private interface IDesktopNotificationService
    {
        uint Register(IDesktopReviewNotifications sink);
        void Unregister(uint cookie);
    }

    // Explorer notification layout for the Windows 11 Task View builds guarded by RegistryState.
    // Reference: Ciantic/VirtualDesktopAccessor, winvd src/interfaces.rs.
    [ComVisible(true), Guid("B9E5E94D-233E-49AB-AF5C-2B4541C3AADE"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    public interface IDesktopReviewNotifications
    {
        [PreserveSig] int Created(IntPtr desktop);
        [PreserveSig] int DestroyBegin(IntPtr desktop, IntPtr fallback);
        [PreserveSig] int DestroyFailed(IntPtr desktop, IntPtr fallback);
        [PreserveSig] int Destroyed(IntPtr desktop, IntPtr fallback);
        [PreserveSig] int Moved(IntPtr desktop, long oldIndex, long newIndex);
        [PreserveSig] int NameChanged(IntPtr desktop, IntPtr name);
        [PreserveSig] int ViewChanged(IntPtr view);
        [PreserveSig] int CurrentChanged(IVirtualDesktop previous, IVirtualDesktop next);
        [PreserveSig] int WallpaperChanged(IntPtr desktop, IntPtr wallpaper);
        [PreserveSig] int Switched(IntPtr desktop);
        [PreserveSig] int RemoteConnected(IntPtr desktop);
    }

    [ComVisible(true), ClassInterface(ClassInterfaceType.None)]
    public sealed class DesktopReviewNotifications : IDesktopReviewNotifications
    {
        private readonly Action<Guid> visited;
        internal DesktopReviewNotifications(Action<Guid> visited) { this.visited = visited; }
        public int Created(IntPtr desktop) { return 0; }
        public int DestroyBegin(IntPtr desktop, IntPtr fallback) { return 0; }
        public int DestroyFailed(IntPtr desktop, IntPtr fallback) { return 0; }
        public int Destroyed(IntPtr desktop, IntPtr fallback) { return 0; }
        public int Moved(IntPtr desktop, long oldIndex, long newIndex) { return 0; }
        public int NameChanged(IntPtr desktop, IntPtr name) { return 0; }
        public int ViewChanged(IntPtr view) { return 0; }
        public int CurrentChanged(IVirtualDesktop previous, IVirtualDesktop next)
        {
            try { visited(next.GetId()); return 0; }
            catch (Exception error) { return Marshal.GetHRForException(error); }
        }
        public int WallpaperChanged(IntPtr desktop, IntPtr wallpaper) { return 0; }
        public int Switched(IntPtr desktop) { return 0; }
        public int RemoteConnected(IntPtr desktop) { return 0; }
    }

    private sealed class DesktopReviewWatch
    {
        private sealed class RunWatch
        {
            internal Guid Desktop;
            internal long ArmedAfter;
            internal string VisitHold;
            internal string ActionHold;
        }

        private readonly object gate = new object();
        private readonly Dictionary<Guid, RunWatch> runs = new Dictionary<Guid, RunWatch>();
        private readonly BlockingCollection<KeyValuePair<Guid, long>> events =
            new BlockingCollection<KeyValuePair<Guid, long>>();
        private readonly ManualResetEventSlim ready = new ManualResetEventSlim();
        private readonly Thread thread;
        private Exception failure;
        private long sequence;
        internal readonly string HealthId = Guid.NewGuid().ToString("N");
        private readonly EventWaitHandle healthy;
        internal readonly int ExplorerPid;
        internal readonly long ExplorerStarted;

        internal DesktopReviewWatch(int explorerPid, long explorerStarted)
        {
            ExplorerPid = explorerPid;
            ExplorerStarted = explorerStarted;
            healthy = new EventWaitHandle(false, EventResetMode.ManualReset, ReviewEventPrefix + HealthId);
            thread = new Thread(Listen) { IsBackground = true, Name = "WinTab desktop review" };
            thread.SetApartmentState(ApartmentState.MTA);
            thread.Start();
        }

        private void RecordVisit(Guid desktop)
        {
            try { events.Add(new KeyValuePair<Guid, long>(desktop, Interlocked.Increment(ref sequence))); }
            catch (InvalidOperationException) { } // The worker is shutting down.
        }

        private void Listen()
        {
            try
            {
                var sink = new DesktopReviewNotifications(RecordVisit);
                var service = Service<IDesktopNotificationService>(
                    Shell(), new Guid("A501FDEC-4A09-464C-AE4E-1B9C21B84918"));
                uint cookie = service.Register(sink);
                healthy.Set();
                ready.Set();
                try
                {
                    foreach (var visit in events.GetConsumingEnumerable())
                    {
                        lock (gate)
                        {
                            foreach (var item in runs.Where(item => item.Value.Desktop == visit.Key &&
                                item.Value.ArmedAfter < visit.Value).ToArray())
                            {
                                var run = item.Value;
                                try
                                {
                                    if (!String.IsNullOrEmpty(run.ActionHold)) TouchHold(run.ActionHold);
                                }
                                finally { TouchHold(run.VisitHold); }
                                runs.Remove(item.Key);
                            }
                        }
                    }
                }
                finally
                {
                    healthy.Reset();
                    try { service.Unregister(cookie); }
                    catch (COMException) { } // Explorer may already have exited.
                    GC.KeepAlive(sink);
                }
            }
            catch (Exception error)
            {
                lock (gate) failure = error;
            }
            finally
            {
                healthy.Dispose();
                ready.Set();
            }
        }

        private static void TouchHold(string path)
        {
            using (var stream = new FileStream(path, FileMode.OpenOrCreate, FileAccess.Write,
                FileShare.ReadWrite | FileShare.Delete)) { }
        }

        internal bool IsHealthy()
        {
            lock (gate) return failure == null && thread.IsAlive;
        }

        internal void Arm(Guid runId, Guid desktop, string visitHold, string actionHold)
        {
            if (!ready.Wait(2500))
                throw new InvalidOperationException("Explorer did not confirm the desktop review subscription.");
            lock (gate)
            {
                if (failure != null)
                    throw new InvalidOperationException("Desktop review watch stopped.", failure);
                RunWatch previous;
                long armedAfter = runs.TryGetValue(runId, out previous) && previous.VisitHold == visitHold
                    ? previous.ArmedAfter : Interlocked.Read(ref sequence);
                runs[runId] = new RunWatch {
                    Desktop = desktop, ArmedAfter = armedAfter,
                    VisitHold = visitHold, ActionHold = actionHold
                };
            }
        }

        internal void Close()
        {
            events.CompleteAdding();
            thread.Join(1000);
        }
    }

    private static DesktopReviewWatch desktopReview;

    public static object ArmReviewWatch(Guid active, Guid desktop, Guid runId, string visitHold, string actionHold)
    {
        var taskView = TaskView(Shell());
        Fence(taskView, active, desktop);
        int explorerPid = Owner(GetShellWindow());
        using (var explorer = Process.GetProcessById(explorerPid))
        using (var worker = Process.GetCurrentProcess())
        {
            long explorerStarted = explorer.StartTime.ToUniversalTime().Ticks;
            if (desktopReview == null || desktopReview.ExplorerPid != explorerPid ||
                desktopReview.ExplorerStarted != explorerStarted || !desktopReview.IsHealthy())
            {
                CloseReviewWatch();
                desktopReview = new DesktopReviewWatch(explorerPid, explorerStarted);
            }
            desktopReview.Arm(runId, desktop, visitHold, actionHold);
            Fence(taskView, active, desktop);
            return new { WorkerPid = worker.Id, WorkerStarted = worker.StartTime.ToUniversalTime().Ticks,
                ExplorerPid = explorerPid, ExplorerStarted = explorerStarted, HealthId = desktopReview.HealthId };
        }
    }

    public static bool ReviewWatchAlive(int workerPid, long workerStarted, int explorerPid, long explorerStarted,
        string healthId)
    {
        if (Owner(GetShellWindow()) != explorerPid || !ProcessMatches(explorerPid, explorerStarted) ||
            !ProcessMatches(workerPid, workerStarted)) return false;
        Guid id;
        EventWaitHandle signal;
        if (!Guid.TryParseExact(healthId, "N", out id) ||
            !EventWaitHandle.TryOpenExisting(ReviewEventPrefix + id.ToString("N"), out signal)) return false;
        using (signal) return signal.WaitOne(0);
    }

    public static void VerifyReviewWatch(int workerPid, long workerStarted, int explorerPid, long explorerStarted,
        string healthId, string visitHold)
    {
        if (File.Exists(visitHold))
            throw new InvalidOperationException("The test desktop was visited. Resume the run after manual review.");
        if (!ReviewWatchAlive(workerPid, workerStarted, explorerPid, explorerStarted, healthId))
            throw new InvalidOperationException("The desktop review watch was interrupted. Resume the run to rearm it.");
    }

    public static void CloseReviewWatch()
    {
        if (desktopReview == null) return;
        desktopReview.Close();
        desktopReview = null;
    }
}
