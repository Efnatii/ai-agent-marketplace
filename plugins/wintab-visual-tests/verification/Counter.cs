using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.IO.Pipes;
using System.Runtime.InteropServices;
using System.Security.AccessControl;
using System.Security.Principal;
using System.Text;
using System.Web.Script.Serialization;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Interop;
using System.Windows.Media;
using System.Windows.Threading;

sealed class Counter : Window
{
    private int count;

    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    private static extern int RegisterWindowMessage(string name);

    [ComImport, InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    [Guid("A5CD92FF-29BE-454C-8D04-D82879FB3F1B")]
    private interface IWindowDesktop
    {
        bool IsWindowOnCurrentVirtualDesktop(IntPtr hwnd);
        Guid GetWindowDesktopId(IntPtr hwnd);
    }

    private const int WindowPositionChanging = 0x46;
    private const uint NoActivate = 0x0010, NoZOrder = 0x0004, NoSize = 0x0001, NoMove = 0x0002;

    [StructLayout(LayoutKind.Sequential)]
    private struct Position { public IntPtr Hwnd, After; public int X, Y, Width, Height; public uint Flags; }
    [StructLayout(LayoutKind.Sequential)]
    private struct Rectangle { public int Left, Top, Right, Bottom; }
    [DllImport("user32.dll")] private static extern int GetSystemMetrics(int index);
    [DllImport("user32.dll", SetLastError = true)] private static extern bool SetWindowPos(IntPtr hwnd, IntPtr after, int x, int y, int width, int height, uint flags);
    [DllImport("user32.dll")] private static extern bool GetWindowRect(IntPtr hwnd, out Rectangle rectangle);
    [DllImport("user32.dll")] private static extern bool IsWindowVisible(IntPtr hwnd);
    [DllImport("dwmapi.dll")] private static extern int DwmGetWindowAttribute(IntPtr hwnd, int attribute, out uint value, int size);

    private static bool IsCloakedByShell(IntPtr hwnd)
    {
        const int dwmwaCloaked = 14;
        const uint dwmCloakedShell = 2;
        uint flags;
        Marshal.ThrowExceptionForHR(DwmGetWindowAttribute(hwnd, dwmwaCloaked, out flags, sizeof(uint)));
        return (flags & dwmCloakedShell) != 0;
    }

    private bool exitBeforeDisplay;

    private void PrepareFirstFrame(Guid desktop)
    {
        WindowStartupLocation = WindowStartupLocation.Manual;
        Left = SystemParameters.VirtualScreenLeft + SystemParameters.VirtualScreenWidth + 256;
        Top = SystemParameters.VirtualScreenTop + 32;
        var handle = new WindowInteropHelper(this).EnsureHandle();
        if (IsWindowVisible(handle)) throw new InvalidOperationException("The startup window was shown before staging.");
        int monitorRight = checked(GetSystemMetrics(76) + GetSystemMetrics(78));
        int stagingX = monitorRight + 64;
        int stagingY = GetSystemMetrics(77) + 32;
        var source = HwndSource.FromHwnd(handle);
        HwndSourceHook protectPlacement = (IntPtr window, int message, IntPtr wparam, IntPtr lparam, ref bool handled) =>
        {
            if (message == WindowPositionChanging)
            {
                var placement = (Position)Marshal.PtrToStructure(lparam, typeof(Position));
                placement.X = stagingX;
                placement.Y = stagingY;
                placement.Flags = (placement.Flags & ~NoMove) | NoActivate;
                Marshal.StructureToPtr(placement, lparam, false);
            }
            return IntPtr.Zero;
        };
        source.AddHook(protectPlacement);
        if (!SetWindowPos(handle, IntPtr.Zero, stagingX, stagingY, 0, 0, NoActivate | NoSize | NoZOrder))
            throw new System.ComponentModel.Win32Exception(Marshal.GetLastWin32Error(), "Could not place the first frame outside all monitors.");
        Rectangle beforeShow;
        if (!GetWindowRect(handle, out beforeShow) || beforeShow.Left < monitorRight || IsWindowVisible(handle))
            throw new InvalidOperationException("The hidden window was not staged outside every monitor.");

        var manager = (IWindowDesktop)Activator.CreateInstance(
            Type.GetTypeFromCLSID(new Guid("AA509086-5CA9-4C25-8F95-589D3C07B48A")));
        var timer = new DispatcherTimer { Interval = TimeSpan.FromMilliseconds(20) };
        timer.Tick += delegate
        {
            try
            {
                if (!IsWindowVisible(handle) || manager.GetWindowDesktopId(handle) != desktop ||
                    manager.IsWindowOnCurrentVirtualDesktop(handle) || !IsCloakedByShell(handle)) return;
            }
            catch (COMException) { return; }
            Rectangle staged;
            if (!GetWindowRect(handle, out staged) || staged.Left < monitorRight)
                throw new InvalidOperationException("Could not verify the offscreen first frame.");

            if (exitBeforeDisplay) ExitForStartupCheck(0);
            source.RemoveHook(protectPlacement);
            timer.Stop();
            if (!SetWindowPos(handle, IntPtr.Zero, 96, 96, 0, 0, NoActivate | NoSize | NoZOrder))
                throw new InvalidOperationException("Could not position the test window for viewing.");
            if (manager.GetWindowDesktopId(handle) != desktop || manager.IsWindowOnCurrentVirtualDesktop(handle) ||
                !IsCloakedByShell(handle))
                throw new InvalidOperationException("The window left the cloaked test desktop before its first display.");
        };
        timer.Start();
    }

    private Counter()
    {
        string store = Environment.GetEnvironmentVariable("WINTAB_VISUAL_COUNTER_STORE");
        if (File.Exists(store)) count = Int32.Parse(File.ReadAllText(store));
        Title = "Win+Tab visual test counter";
        Width = 536;
        Height = 324;
        WindowStartupLocation = WindowStartupLocation.CenterScreen;
        ShowActivated = false;
        var panel = new StackPanel
        {
            Background = new SolidColorBrush(Color.FromRgb(239, 244, 249))
        };
        var content = new TextBlock
        {
            Text = "Recorded actions: " + count, TextAlignment = TextAlignment.Center,
            VerticalAlignment = VerticalAlignment.Center, FontSize = 32, FontWeight = FontWeights.Bold,
            Foreground = new SolidColorBrush(Color.FromRgb(20, 33, 54))
        };
        AutomationProperties.SetAutomationId(content, "CounterValue");
        var result = new Border
        {
            Child = content, Height = 132, Margin = new Thickness(24, 28, 24, 0),
            Background = new SolidColorBrush(Color.FromRgb(216, 226, 238))
        };
        var increment = new Button
        {
            Content = "Record action", Height = 52, Margin = new Thickness(24, 30, 24, 0), FontSize = 19
        };
        AutomationProperties.SetAutomationId(increment, "Increment");
        Action recordAction = delegate
        {
            int next = count + 1;
            if (!String.IsNullOrEmpty(store)) File.WriteAllText(store, next.ToString());
            content.Text = "Recorded actions: " + (count = next);
            result.Background = new SolidColorBrush(Color.FromRgb(176, 235, 204));
        };
        increment.Click += delegate { recordAction(); };
        panel.Children.Add(result);
        panel.Children.Add(increment);
        Content = panel;
        Loaded += delegate { StartAdapter(recordAction); };
    }

    private void StartAdapter(Action recordAction)
    {
        string directory = Environment.GetEnvironmentVariable("WINTAB_VISUAL_ACTION_DIR");
        if (String.IsNullOrEmpty(directory)) return;
        var desktop = (IWindowDesktop)Activator.CreateInstance(
            Type.GetTypeFromCLSID(new Guid("AA509086-5CA9-4C25-8F95-589D3C07B48A")));
        var handle = new WindowInteropHelper(this).Handle;
        var serializer = new JavaScriptSerializer();
        string runPath = Path.Combine(Directory.GetParent(Directory.GetParent(directory).FullName).FullName, "run.json");
        string release = Environment.GetEnvironmentVariable("WINTAB_VISUAL_COUNTER_RELEASE_FLAG");
        bool legacy = Environment.GetEnvironmentVariable("WINTAB_VISUAL_COUNTER_LEGACY_ADAPTER") == "1";
        int pid;
        using (var process = Process.GetCurrentProcess()) pid = process.Id;
        Action<string, string> finish = (id, claimed) =>
        {
            var data = serializer.Deserialize<Dictionary<string, object>>(File.ReadAllText(claimed));
            bool ok = (string)data["id"] == id && (string)data["action"] == "record_action" &&
                !desktop.IsWindowOnCurrentVirtualDesktop(handle) &&
                (legacy ? data.Count == 3 : AllowsAction(serializer, runPath, directory, data));
            if (ok) recordAction();
            UpdateLayout();
            WriteJson(serializer, Path.Combine(directory, id + ".response.json"),
                new { id = id, pid = pid, ok = ok, result = new { recorded_actions = count } });
        };
        Action<string> consume = request =>
        {
            string id = Path.GetFileName(request).Split('.')[0];
            Guid token;
            if (!Guid.TryParseExact(id, "N", out token) || !File.Exists(request)) return;
            string claimed = Path.Combine(directory, id + ".working.json");
            try { File.Move(request, claimed); }
            catch (FileNotFoundException) { return; }
            if (String.IsNullOrEmpty(release) || File.Exists(release))
            {
                finish(id, claimed);
                return;
            }
            var timer = new DispatcherTimer { Interval = TimeSpan.FromMilliseconds(30) };
            timer.Tick += delegate
            {
                if (!File.Exists(release)) return;
                timer.Stop();
                finish(id, claimed);
            };
            timer.Start();
            Closed += delegate { timer.Stop(); };
        };
        var manifest = new Dictionary<string, object> { { "protocol", 1 }, { "pid", pid },
                                                        { "actions", new[] { "record_action" } } };
        if (!legacy) manifest.Add("review_hold", true);
        string pipe = Environment.GetEnvironmentVariable("WINTAB_VISUAL_ACTION_PIPE");
        if (!String.IsNullOrEmpty(pipe))
        {
            StartPrivateQueue(pipe, directory, consume);
            manifest.Add("action_pipe", pipe);
        }
        else
        {
            StartMessageAdapter(directory, handle, consume);
        }
        WriteJson(serializer, Path.Combine(directory, "ready.json"), manifest);
    }

    private static void StartMessageAdapter(string directory, IntPtr handle, Action<string> consume)
    {
        int signal = RegisterWindowMessage("WinTabVisualTests.ActionAdapter.v1");
        if (signal == 0) throw new InvalidOperationException("Could not register the test adapter notification.");
        HwndSource.FromHwnd(handle).AddHook(delegate(IntPtr hwnd, int message, IntPtr wp, IntPtr lp, ref bool handled)
        {
            if (message == signal)
            {
                foreach (var request in Directory.GetFiles(directory, "*.request.json")) consume(request);
                handled = true;
            }
            return IntPtr.Zero;
        });
    }

    private void StartPrivateQueue(string name, string directory, Action<string> consume)
    {
        var permissions = new PipeSecurity();
        using (var user = WindowsIdentity.GetCurrent())
            permissions.AddAccessRule(new PipeAccessRule(user.User, PipeAccessRights.FullControl, AccessControlType.Allow));
        var pipe = new NamedPipeServerStream(name, PipeDirection.In, 1, PipeTransmissionMode.Byte,
            PipeOptions.Asynchronous, 4096, 4096, permissions);
        Closed += delegate { pipe.Dispose(); };
        var listener = new System.Threading.Thread(delegate()
        {
            try
            {
                using (var reader = new BinaryReader(pipe, Encoding.ASCII, true))
                {
                    while (true)
                    {
                        pipe.WaitForConnection();
                        byte[] bytes = reader.ReadBytes(32);
                        pipe.Disconnect();
                        Guid token;
                        if (bytes.Length != 32 || !Guid.TryParseExact(Encoding.ASCII.GetString(bytes), "N", out token))
                            continue;
                        string request = Path.Combine(directory, token.ToString("N") + ".request.json");
                        Dispatcher.BeginInvoke(consume, request);
                    }
                }
            }
            catch (ObjectDisposedException) { }
            catch (IOException) { pipe.Dispose(); }
            catch (OperationCanceledException) { pipe.Dispose(); }
        });
        listener.IsBackground = true;
        listener.Start();
    }

    private static bool AllowsAction(JavaScriptSerializer serializer, string runPath, string directory,
                                     Dictionary<string, object> request)
    {
        try
        {
            Dictionary<string, object> run;
            using (var stream = new FileStream(runPath, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete))
            using (var reader = new StreamReader(stream))
                run = serializer.Deserialize<Dictionary<string, object>>(reader.ReadToEnd());
            object state, currentEpoch, requestedEpoch;
            Guid epoch;
            return run.TryGetValue("state", out state) && (string)state == "ready" &&
                run.TryGetValue("review_epoch", out currentEpoch) &&
                request.TryGetValue("review_epoch", out requestedEpoch) && Equals(currentEpoch, requestedEpoch) &&
                Guid.TryParseExact(currentEpoch as string, "N", out epoch) &&
                !File.Exists(Path.Combine(Path.GetDirectoryName(runPath), "desktop-" + epoch.ToString("N") + ".hold")) &&
                !File.Exists(Path.Combine(directory, "review-" + epoch.ToString("N") + ".hold"));
        }
        catch (IOException) { return false; }
        catch (UnauthorizedAccessException) { return false; }
        catch (ArgumentException) { return false; }
    }

    private static void WriteJson(JavaScriptSerializer serializer, string path, object data)
    {
        File.WriteAllText(path + ".tmp", serializer.Serialize(data));
        File.Move(path + ".tmp", path);
    }

    private static void ExitForStartupCheck(int code)
    {
        string path = Environment.GetEnvironmentVariable("WINTAB_VISUAL_EXIT_RECEIPT");
        if (String.IsNullOrEmpty(path)) throw new InvalidOperationException("Missing exit receipt.");
        using (var current = Process.GetCurrentProcess())
            File.WriteAllText(path, current.Id + " " + code);
        Environment.Exit(code);
    }

    [STAThread]
    private static void Main(string[] args)
    {
        if (args.Length == 1 && args[0] == "--exit-before-window") ExitForStartupCheck(37);
        bool slowReview = args.Length == 1 && args[0] == "--slow-review";
        if (slowReview) System.Threading.Thread.Sleep(26000);
        if (args.Length == 1 && args[0] == "--launch-child")
        {
            using (var current = Process.GetCurrentProcess())
            using (Process.Start(new ProcessStartInfo(current.MainModule.FileName, "--after-launch " + current.Id) {
                UseShellExecute = false, CreateNoWindow = true, WindowStyle = ProcessWindowStyle.Hidden
            })) {}
            return;
        }
        if (args.Length == 2 && args[0] == "--after-launch")
        {
            try
            {
                using (var launcher = Process.GetProcessById(Int32.Parse(args[1])))
                    if (!launcher.WaitForExit(5000)) throw new TimeoutException("The test launcher did not exit.");
            }
            catch (ArgumentException) {}
        }
        RenderOptions.ProcessRenderMode = System.Windows.Interop.RenderMode.SoftwareOnly;
        var app = new Application();
        var window = new Counter();
        window.exitBeforeDisplay = args.Length == 1 && args[0] == "--exit-before-display";
        var target = Environment.GetEnvironmentVariable("WINTAB_VISUAL_TARGET_DESKTOP");
        if (!String.IsNullOrEmpty(target))
        {
            try { window.PrepareFirstFrame(new Guid(target)); }
            catch (Exception error)
            {
                Console.Error.WriteLine(error);
                Environment.ExitCode = 1;
                return;
            }
            app.DispatcherUnhandledException += delegate(object sender, DispatcherUnhandledExceptionEventArgs error)
            {
                Console.Error.WriteLine(error.Exception);
                error.Handled = true;
                app.Shutdown(1);
            };
        }
        if (slowReview)
        {
            var lifetime = new DispatcherTimer { Interval = TimeSpan.FromSeconds(15) };
            lifetime.Tick += delegate { lifetime.Stop(); app.Shutdown(0); };
            lifetime.Start();
        }
        Environment.ExitCode = app.Run(window);
    }
}
