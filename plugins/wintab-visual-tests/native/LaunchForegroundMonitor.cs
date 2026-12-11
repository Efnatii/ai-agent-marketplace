using System;
using System.Collections.Generic;
using System.ComponentModel;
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

    private sealed class LaunchForegroundMonitor : IDisposable
    {
        private const uint ForegroundEvent = 0x0003;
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

        private sealed class ForegroundChange
        {
            internal long Hwnd;
            internal int Pid;
            internal uint? Time;
        }

        private readonly object gate = new object();
        private readonly long baseline;
        private readonly ManualResetEventSlim ready = new ManualResetEventSlim();
        private readonly Thread thread;
        private volatile bool stopping;
        private uint threadId;
        private Exception failure;
        private ForegroundChange first;

        internal LaunchForegroundMonitor(long baseline)
        {
            this.baseline = baseline;
            thread = new Thread(Listen) { IsBackground = true, Name = "WinTab launch foreground" };
            thread.Start();
            if (!ready.Wait(2000))
            {
                Dispose();
                throw new InvalidOperationException("Windows did not confirm the launch foreground observer.");
            }
            CheckListener();
        }

        private void Listen()
        {
            WinEventProc callback = (hook, type, hwnd, objectId, childId, eventThread, timestamp) => {
                if (objectId == 0 && childId == 0 && hwnd != IntPtr.Zero)
                    RecordForeground(hwnd, timestamp);
            };
            var root = GCHandle.Alloc(callback);
            IntPtr subscription = IntPtr.Zero;
            try
            {
                Message message;
                PeekMessage(out message, IntPtr.Zero, 0, 0, 0);
                threadId = GetCurrentThreadId();
                subscription = SetWinEventHook(ForegroundEvent, ForegroundEvent, IntPtr.Zero,
                    callback, 0, 0, OutOfContext);
                if (subscription == IntPtr.Zero)
                    throw new Win32Exception(Marshal.GetLastWin32Error(), "Could not observe foreground changes.");
                ready.Set();
                int result;
                while (!stopping && (result = GetMessage(out message, IntPtr.Zero, 0, 0)) != 0)
                {
                    if (result < 0)
                        throw new Win32Exception(Marshal.GetLastWin32Error(), "Foreground observation stopped.");
                    DispatchMessage(ref message);
                }
            }
            catch (Exception error) { lock (gate) failure = error; }
            finally
            {
                if (subscription != IntPtr.Zero) UnhookWinEvent(subscription);
                root.Free();
                ready.Set();
            }
        }

        private void RecordForeground(IntPtr hwnd, uint timestamp)
        {
            long handle = hwnd.ToInt64();
            if (handle == baseline) return;
            lock (gate)
            {
                if (first == null) first = new ForegroundChange { Hwnd = handle, Pid = Owner(hwnd), Time = timestamp };
            }
        }

        private void CheckListener()
        {
            lock (gate)
            {
                if (failure != null)
                    throw new InvalidOperationException("The launch foreground observer failed.", failure);
            }
        }

        internal void Check(long foreground, string stage, ISet<int> testPids)
        {
            CheckListener();
            ForegroundChange change;
            lock (gate) change = first;
            if (change == null && foreground != baseline)
                change = new ForegroundChange { Hwnd = foreground, Pid = Owner(new IntPtr(foreground)) };
            if (change == null) return;
            throw new LaunchFocusFailure(new {
                stage = stage,
                source = change.Time.HasValue ? "win_event" : "foreground_snapshot",
                expected_hwnd = baseline, observed_hwnd = change.Hwnd, observed_pid = change.Pid,
                tracked_test_pid = change.Pid > 0 && testPids.Contains(change.Pid),
                event_time_ms = change.Time
            });
        }

        public void Dispose()
        {
            stopping = true;
            if (threadId != 0) PostThreadMessage(threadId, QuitMessage, UIntPtr.Zero, IntPtr.Zero);
            if (thread.Join(500)) ready.Dispose();
        }
    }
}
