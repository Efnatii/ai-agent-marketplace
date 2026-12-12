using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Runtime.InteropServices;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Interop;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using System.Windows.Threading;

sealed class EdgeReviewWindow : Window
{
    [ComImport, InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    [Guid("A5CD92FF-29BE-454C-8D04-D82879FB3F1B")]
    private interface IWindowDesktop
    {
        bool IsWindowOnCurrentVirtualDesktop(IntPtr hwnd);
        Guid GetWindowDesktopId(IntPtr hwnd);
    }

    [StructLayout(LayoutKind.Sequential)]
    private struct Position { public IntPtr Hwnd, After; public int X, Y, Width, Height; public uint Flags; }
    [StructLayout(LayoutKind.Sequential)]
    private struct Rectangle { public int Left, Top, Right, Bottom; }
    [DllImport("user32.dll")] private static extern int GetSystemMetrics(int index);
    [DllImport("user32.dll", SetLastError = true)] private static extern bool SetWindowPos(IntPtr hwnd, IntPtr after, int x, int y, int width, int height, uint flags);
    [DllImport("user32.dll")] private static extern bool GetWindowRect(IntPtr hwnd, out Rectangle rectangle);
    [DllImport("user32.dll")] private static extern bool IsWindowVisible(IntPtr hwnd);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] private static extern int RegisterWindowMessage(string name);
    [DllImport("dwmapi.dll")] private static extern int DwmGetWindowAttribute(IntPtr hwnd, int attribute, out uint value, int size);

    private readonly JavaScriptSerializer json = new JavaScriptSerializer();
    private readonly Image image = new Image();
    private readonly TextBlock status = new TextBlock { Text = "Starting Edge…", Margin = new Thickness(10) };
    private readonly DispatcherTimer frameTimer = new DispatcherTimer { Interval = TimeSpan.FromMilliseconds(100) };
    private readonly string adapter = Required("WINTAB_VISUAL_ACTION_DIR");
    private readonly string output = Required("WINTAB_VISUAL_EDGE_OUTPUT");
    private readonly Guid target = new Guid(Required("WINTAB_VISUAL_TARGET_DESKTOP"));
    private readonly IWindowDesktop desktop = (IWindowDesktop)Activator.CreateInstance(
        Type.GetTypeFromCLSID(new Guid("AA509086-5CA9-4C25-8F95-589D3C07B48A")));
    private IntPtr hwnd;
    private Process host;
    private DateTime frameStamp;
    private bool ready;
    private bool closed;
    private bool usingClickChannel;
    private int sequence;

    private static string Required(string name)
    {
        var value = Environment.GetEnvironmentVariable(name);
        if (String.IsNullOrEmpty(value)) throw new InvalidOperationException("Missing environment variable " + name);
        return value;
    }

    private EdgeReviewWindow()
    {
        Title = "Edge review | Win+Tab";
        Width = 820;
        Height = 620;
        MinWidth = 360;
        MinHeight = 260;
        WindowStartupLocation = WindowStartupLocation.Manual;
        ShowActivated = false;
        var panel = new Grid { Background = new SolidColorBrush(Color.FromRgb(239, 244, 249)) };
        panel.Children.Add(new Viewbox { Child = image, Margin = new Thickness(8), Stretch = Stretch.Uniform });
        panel.Children.Add(status);
        Content = panel;
        image.MouseLeftButtonUp += async (sender, args) =>
        {
            if (!ready || !IsActive || !IsCurrentDesktop()) return;
            var point = args.GetPosition(image);
            try
            {
                var response = await Click(point.X / image.Width, point.Y / image.Height, null);
                if (!Equals(response["ok"], true)) status.Text = "Edge did not accept the click.";
            }
            catch (Exception error) { RecordError(error); }
        };
        frameTimer.Tick += (sender, args) => ReadFrame();
        Closed += (sender, args) => CloseBrowser();
    }

    private bool IsCurrentDesktop()
    {
        return desktop.GetWindowDesktopId(hwnd) == target && desktop.IsWindowOnCurrentVirtualDesktop(hwnd);
    }

    private bool IsCloakedByShell()
    {
        const int dwmwaCloaked = 14;
        const uint dwmCloakedShell = 2;
        uint flags;
        Marshal.ThrowExceptionForHR(DwmGetWindowAttribute(hwnd, dwmwaCloaked, out flags, sizeof(uint)));
        return (flags & dwmCloakedShell) != 0;
    }

    private void PrepareFirstFrame()
    {
        const uint noActivate = 0x0010, noZOrder = 0x0004, noSize = 0x0001, noMove = 0x0002;
        Left = SystemParameters.VirtualScreenLeft + SystemParameters.VirtualScreenWidth + 256;
        Top = SystemParameters.VirtualScreenTop + 32;
        hwnd = new WindowInteropHelper(this).EnsureHandle();
        int monitorRight = checked(GetSystemMetrics(76) + GetSystemMetrics(78));
        int stagingX = monitorRight + 64, stagingY = GetSystemMetrics(77) + 32;
        var source = HwndSource.FromHwnd(hwnd);
        HwndSourceHook protectPlacement = (IntPtr window, int message, IntPtr wp, IntPtr lp, ref bool handled) =>
        {
            if (message == 0x46) // WM_WINDOWPOSCHANGING
            {
                var placement = (Position)Marshal.PtrToStructure(lp, typeof(Position));
                placement.X = stagingX;
                placement.Y = stagingY;
                placement.Flags = (placement.Flags & ~noMove) | noActivate;
                Marshal.StructureToPtr(placement, lp, false);
            }
            return IntPtr.Zero;
        };
        source.AddHook(protectPlacement);
        if (!SetWindowPos(hwnd, IntPtr.Zero, stagingX, stagingY, 0, 0, noActivate | noSize | noZOrder))
            throw new Win32Exception(Marshal.GetLastWin32Error());
        Rectangle beforeShow;
        if (!GetWindowRect(hwnd, out beforeShow) || beforeShow.Left < monitorRight || IsWindowVisible(hwnd))
            throw new InvalidOperationException("The viewer was not staged outside every monitor.");

        var place = new DispatcherTimer { Interval = TimeSpan.FromMilliseconds(20) };
        place.Tick += async (sender, args) =>
        {
            try
            {
                if (!IsWindowVisible(hwnd) || desktop.GetWindowDesktopId(hwnd) != target || IsCurrentDesktop() ||
                    !IsCloakedByShell()) return;
            }
            catch (COMException) { return; }
            Rectangle staged;
            if (!GetWindowRect(hwnd, out staged) || staged.Left < monitorRight)
                throw new InvalidOperationException("The first viewer frame intersected a monitor.");
            source.RemoveHook(protectPlacement);
            place.Stop();
            if (!SetWindowPos(hwnd, IntPtr.Zero, 96, 96, 0, 0, noActivate | noSize | noZOrder) ||
                desktop.GetWindowDesktopId(hwnd) != target || IsCurrentDesktop() || !IsCloakedByShell())
                throw new InvalidOperationException("The viewer could not be positioned on the inactive test desktop.");
            await StartBrowser();
        };
        Closed += (sender, args) => place.Stop();
        place.Start();
    }

    private void ReadFrame()
    {
        if (closed) return;
        string path = Path.Combine(output, "viewport.png");
        DateTime stamp = File.GetLastWriteTimeUtc(path);
        if (stamp == frameStamp || !File.Exists(path)) return;
        try
        {
            var bitmap = new BitmapImage();
            using (var stream = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete))
            {
                bitmap.BeginInit();
                bitmap.CacheOption = BitmapCacheOption.OnLoad;
                bitmap.StreamSource = stream;
                bitmap.EndInit();
            }
            bitmap.Freeze();
            image.Width = bitmap.PixelWidth;
            image.Height = bitmap.PixelHeight;
            image.Source = bitmap;
            frameStamp = stamp;
        }
        catch (IOException) { }
    }

    private async Task<Dictionary<string, object>> ReadResponse(int milliseconds)
    {
        var reading = host.StandardOutput.ReadLineAsync();
        if (await Task.WhenAny(reading, Task.Delay(milliseconds)) != reading)
            throw new TimeoutException("Timed out waiting for the private Edge process.");
        string line = await reading;
        if (line == null) throw new IOException("The private Edge process closed its command channel.");
        return json.Deserialize<Dictionary<string, object>>(line);
    }

    private async Task StartBrowser()
    {
        try
        {
            host = Process.Start(new ProcessStartInfo(Required("WINTAB_VISUAL_EDGE_PYTHON"),
                "-B \"" + Required("WINTAB_VISUAL_EDGE_HOST") + "\" --from-viewer")
            {
                UseShellExecute = false, CreateNoWindow = true,
                RedirectStandardInput = true, RedirectStandardOutput = true, RedirectStandardError = true
            });
            host.ErrorDataReceived += (sender, args) =>
            {
                if (args.Data != null)
                {
                    try { File.AppendAllText(Path.Combine(adapter, "edge-host.log"), args.Data + "\n"); }
                    catch (IOException) { }
                }
            };
            host.BeginErrorReadLine();
            host.Exited += (sender, args) => Dispatcher.BeginInvoke(new Action(() =>
            {
                if (ready && !closed) RecordError(new IOException("The private Edge process exited."));
            }));
            host.EnableRaisingEvents = true;
            var response = await ReadResponse(33000);
            if (closed) return;
            if (!Equals(response["ready"], true)) throw new InvalidOperationException("Edge did not report a viewport.");
            ReadFrame();
            if (image.Source == null) throw new IOException("Edge did not publish its first frame.");
            StartAdapter(response);
            ready = true;
            status.Visibility = Visibility.Collapsed;
            frameTimer.Start();
        }
        catch (Exception error) { if (!closed) RecordError(error); }
    }

    private void RecordError(Exception error)
    {
        if (closed) return;
        File.WriteAllText(Path.Combine(adapter, "edge-error.txt"), error.Message);
        status.Text = "Edge test stopped. Close the test window and start a new run.";
        status.Visibility = Visibility.Visible;
        ready = false;
    }

    private void StartAdapter(Dictionary<string, object> browser)
    {
        int signal = RegisterWindowMessage("WinTabVisualTests.ActionAdapter.v1");
        if (signal == 0) throw new Win32Exception(Marshal.GetLastWin32Error());
        int pid;
        using (var process = Process.GetCurrentProcess()) pid = process.Id;
        HwndSource.FromHwnd(hwnd).AddHook(delegate(IntPtr window, int message, IntPtr wp, IntPtr lp, ref bool handled)
        {
            if (message == signal)
            {
                foreach (string request in Directory.GetFiles(adapter, "*.request.json")) Consume(request, pid);
                handled = true;
            }
            return IntPtr.Zero;
        });
        WriteJson(Path.Combine(adapter, "ready.json"),
            new { protocol = 1, pid = pid, actions = new[] { "click" }, review_hold = true,
                  browser_pid = browser["pid"], width = browser["width"], height = browser["height"] });
    }

    private async void Consume(string request, int pid)
    {
        string id = Path.GetFileName(request).Split('.')[0];
        Guid token;
        if (!Guid.TryParseExact(id, "N", out token)) return;
        string claimed = Path.Combine(adapter, id + ".working.json");
        try { File.Move(request, claimed); }
        catch (FileNotFoundException) { return; }
        Dictionary<string, object> result;
        try
        {
            var data = json.Deserialize<Dictionary<string, object>>(File.ReadAllText(claimed));
            if (!ready || desktop.GetWindowDesktopId(hwnd) != target || IsCurrentDesktop() ||
                !Equals(id, data["id"]) || !Equals("click", data["action"]))
                throw new InvalidOperationException("The current test window cannot accept agent input.");
            var point = (Dictionary<string, object>)data["parameters"];
            var epoch = data["review_epoch"] as string;
            Guid epochGuid;
            if (!Guid.TryParseExact(epoch, "N", out epochGuid))
                throw new InvalidOperationException("The agent's review permission is missing.");
            result = await Click(Coordinate(point["x"]), Coordinate(point["y"]), epoch);
        }
        catch (Exception error)
        {
            result = new Dictionary<string, object> { { "ok", false }, { "error", error.Message } };
        }
        if (!closed)
            WriteJson(Path.Combine(adapter, id + ".response.json"), new { id = id, pid = pid, ok = result["ok"],
                result = Equals(result["ok"], true) ? result["result"] : new { error = result["error"] } });
    }

    private static double Coordinate(object value)
    {
        if (!(value is int || value is long || value is decimal || value is double))
            throw new ArgumentException("Coordinates must be numbers from 0 inclusive to 1 exclusive.");
        return Convert.ToDouble(value, CultureInfo.InvariantCulture);
    }

    private async Task<Dictionary<string, object>> Click(double x, double y, string epoch)
    {
        if (usingClickChannel || !ready || host.HasExited)
            throw new InvalidOperationException("The test browser cannot accept another click.");
        if (!(x >= 0 && x < 1 && y >= 0 && y < 1))
            throw new ArgumentOutOfRangeException("Coordinates must lie within the viewport.");
        usingClickChannel = true;
        try
        {
            int id = ++sequence;
            await host.StandardInput.WriteLineAsync(json.Serialize(new {
                id = id, action = "click", x = x, y = y, manual = epoch == null, reviewEpoch = epoch
            }));
            var response = await ReadResponse(16000);
            if (!Equals(response["id"], id)) throw new IOException("The click response does not match the request.");
            return response;
        }
        catch (Exception error)
        {
            RecordError(error);
            throw;
        }
        finally { usingClickChannel = false; }
    }

    private void WriteJson(string path, object data)
    {
        File.WriteAllText(path + ".tmp", json.Serialize(data));
        File.Move(path + ".tmp", path);
    }

    private void CloseBrowser()
    {
        closed = true;
        frameTimer.Stop();
        if (host == null) return;
        try { host.StandardInput.Close(); }
        catch (IOException) { }
        try { if (!host.WaitForExit(3500) && !host.HasExited) host.Kill(); }
        catch (InvalidOperationException) { }
        host.Dispose();
    }

    [STAThread]
    private static void Main()
    {
        RenderOptions.ProcessRenderMode = RenderMode.SoftwareOnly;
        var app = new Application();
        var window = new EdgeReviewWindow();
        window.PrepareFirstFrame();
        app.DispatcherUnhandledException += (sender, args) =>
        {
            args.Handled = true;
            window.RecordError(args.Exception);
            app.Shutdown(1);
        };
        Environment.ExitCode = app.Run(window);
    }
}
