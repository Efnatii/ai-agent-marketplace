using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.Diagnostics;
using System.Globalization;
using Path = System.IO.Path;
using System.IO;
using System.Runtime.InteropServices;
using System.Threading;
using System.Text;
using System.Web.Script.Serialization;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Interop;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using System.Windows.Threading;

sealed class StudioPreview : Window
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
    [DllImport("dwmapi.dll")] private static extern int DwmGetWindowAttribute(IntPtr hwnd, int attribute, out uint value, int size);
    private readonly Guid target = new Guid(Required("WINTAB_VISUAL_TARGET_DESKTOP"));
    private readonly IWindowDesktop desktop = (IWindowDesktop)Activator.CreateInstance(
        Type.GetTypeFromCLSID(new Guid("AA509086-5CA9-4C25-8F95-589D3C07B48A")));
    private IntPtr hwnd;
    private static string Required(string name)
    {
        var value = Environment.GetEnvironmentVariable(name);
        if (String.IsNullOrEmpty(value)) throw new InvalidOperationException("Missing environment variable " + name);
        return value;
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
        place.Tick += (sender, args) =>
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
            BeginPreview();
        };
        Closed += (sender, args) => place.Stop();
        place.Start();
    }

    // The viewer is the only window on the interactive desktop. Studio itself
    // inherits our kill-on-close job but receives a private Win32 desktop.
    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    private struct Startup
    {
        public int Size;
        public string Reserved, Desktop, Title;
        public int X, Y, Width, Height, Cols, Rows, Fill, Flags;
        public short Show, ReservedCount;
        public IntPtr ReservedBytes, Input, Output, Error;
    }
    [StructLayout(LayoutKind.Sequential)]
    private struct Child { public IntPtr Process, Thread; public int Pid, Tid; }
    private delegate bool EnumWindow(IntPtr window, IntPtr arg);
    [DllImport("user32.dll", SetLastError = true, CharSet = CharSet.Unicode)]
    private static extern IntPtr CreateDesktop(string name, string device, IntPtr mode, uint flags, uint access, IntPtr attributes);
    [DllImport("user32.dll")] private static extern bool CloseDesktop(IntPtr desk);
    [DllImport("user32.dll", SetLastError = true)] private static extern bool SetThreadDesktop(IntPtr desk);
    [DllImport("user32.dll")] private static extern IntPtr GetThreadDesktop(int tid);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    private static extern bool GetUserObjectInformation(IntPtr handle, int index, StringBuilder value, int bytes, out int needed);
    [DllImport("user32.dll", SetLastError = true)] private static extern bool EnumDesktopWindows(IntPtr desk, EnumWindow callback, IntPtr arg);
    [DllImport("user32.dll")] private static extern int GetWindowThreadProcessId(IntPtr window, out int pid);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] private static extern int GetClassName(IntPtr window, StringBuilder value, int size);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] private static extern int GetWindowText(IntPtr window, StringBuilder value, int size);
    [DllImport("user32.dll")] private static extern bool PrintWindow(IntPtr window, IntPtr dc, uint flags);
    [DllImport("kernel32.dll", SetLastError = true, CharSet = CharSet.Unicode)]
    private static extern bool CreateProcess(string exe, StringBuilder line, IntPtr p, IntPtr t, bool inherit, int flags,
        IntPtr env, string directory, ref Startup startup, out Child child);
    [DllImport("kernel32.dll")] private static extern bool CloseHandle(IntPtr handle);
    [DllImport("kernel32.dll")] private static extern int WaitForSingleObject(IntPtr handle, int ms);
    [DllImport("kernel32.dll")] private static extern int GetCurrentThreadId();
    [DllImport("kernel32.dll")] private static extern bool IsProcessInJob(IntPtr process, IntPtr job, out bool assigned);
    [DllImport("kernel32.dll", SetLastError = true, CharSet = CharSet.Unicode)]
    private static extern bool QueryFullProcessImageName(IntPtr process, int flags, StringBuilder path, ref int size);

    private readonly string app = Required("WINTAB_STUDIO_APP");
    private readonly string program = Required("WINTAB_STUDIO_EXE");
    private readonly string home = Required("WINTAB_STUDIO_HOME");
    private readonly string guard = Required("WINTAB_STUDIO_VISIT");
    private readonly string mode = Required("WINTAB_STUDIO_MODE");
    private readonly string name = Required("WINTAB_STUDIO_SURFACE");
    private readonly JavaScriptSerializer json = new JavaScriptSerializer();
    private readonly Image image = new Image { Stretch = Stretch.Uniform };
    private readonly TextBlock status = new TextBlock { Margin = new Thickness(18, 10, 18, 10), FontSize = 14,
        Foreground = Brushes.White, TextWrapping = TextWrapping.Wrap };
    private readonly int viewer = Process.GetCurrentProcess().Id;
    private volatile bool closed;
    private Child child;
    private long created;
    private int frames;
    private int emptyFrames;
    private string lastTitle = "";
    private string lastClass = "";
    private long lastHandle;
    private string[] visible = new string[0];
    private int? exit;

    private StudioPreview()
    {
        Title = app + " | Win+Tab · только просмотр";
        ShowActivated = false;
        Width = Math.Min(1260, Math.Max(480, SystemParameters.WorkArea.Width - 180));
        Height = Math.Min(840, Math.Max(320, SystemParameters.WorkArea.Height - 160));
        WindowStartupLocation = WindowStartupLocation.Manual;
        var pane = new DockPanel { Background = new SolidColorBrush(Color.FromRgb(23, 30, 40)) };
        status.Text = app + "  /  Ожидание проверки стола";
        DockPanel.SetDock(status, Dock.Top);
        pane.Children.Add(status);
        pane.Children.Add(image);
        Content = pane;
        Closed += delegate { closed = true; };
    }

    private void BeginPreview()
    {
        // The MCP server releases the gate only AFTER normal placement checks,
        // foreground event processing and the second duplicate-process check.
        var timer = new DispatcherTimer { Interval = TimeSpan.FromMilliseconds(50) };
        timer.Tick += delegate {
            if (!File.Exists(Path.Combine(home, "start"))) return;
            timer.Stop();
            if (closed || File.Exists(guard) || desktop.GetWindowDesktopId(hwnd) != target ||
                desktop.IsWindowOnCurrentVirtualDesktop(hwnd) || !IsCloakedByShell())
            {
                Publish("blocked", "Изменился рабочий стол. Запуск отменён.", null);
                return;
            }
            var thread = new Thread(Watch) { IsBackground = true, Name = "Studio preview" };
            thread.Start();
        };
        timer.Start();
    }

    private void Publish(string state, string message, BitmapSource frame)
    {
        var stamp = DateTime.UtcNow;
        var dest = Path.Combine(home, "state.json");
        var temp = dest + ".tmp";
        var value = new { viewer_pid = viewer, application = app, mode = mode, state = state,
            pid = child.Pid, started = created.ToString(CultureInfo.InvariantCulture), desktop = name,
            hwnd = lastHandle, window_class = lastClass, title = lastTitle, visible_classes = visible,
            frames = frames, empty_frames = emptyFrames, utc = stamp.ToString("o"), exit_code = exit, message = message };
        File.WriteAllText(temp, json.Serialize(value), new UTF8Encoding(false));
        if (File.Exists(dest)) File.Replace(temp, dest, null);
        else File.Move(temp, dest);
        Dispatcher.Invoke(new Action(delegate {
            status.Text = app + (child.Pid > 0 ? "  /  PID " + child.Pid : "") + "     ·     " + message;
            if (frame != null) image.Source = frame;
            else if (state != "exited") image.Source = null;
        }));
    }

    private bool PrivateWindow(IntPtr window)
    {
        int pid, needed;
        int tid = GetWindowThreadProcessId(window, out pid);
        if (pid != child.Pid || tid <= 0 || !IsWindowVisible(window) || WaitForSingleObject(child.Process, 0) != 258)
            return false;
        var desk = new StringBuilder(128);
        return GetUserObjectInformation(GetThreadDesktop(tid), 2, desk, 256, out needed) && desk.ToString() == name;
    }

    private IntPtr Select(IntPtr surface)
    {
        var classes = new List<string>();
        var matched = new List<IntPtr>();
        var expected = app == "FL Studio" ? "TFruityLoopsMainForm" : "GHOST_WindowClass";
        EnumWindow find = delegate(IntPtr window, IntPtr arg) {
            if (!PrivateWindow(window)) return true;
            var cls = new StringBuilder(256);
            if (GetClassName(window, cls, cls.Capacity) <= 0) return true;
            if (classes.Count < 32) classes.Add(cls.ToString());
            if (cls.ToString() == expected) matched.Add(window);
            return true;
        };
        if (!EnumDesktopWindows(surface, find, IntPtr.Zero) && Marshal.GetLastWin32Error() != 0)
            throw new Win32Exception(Marshal.GetLastWin32Error());
        visible = classes.ToArray();
        lastHandle = 0; lastTitle = lastClass = "";
        if (matched.Count > 1) throw new InvalidOperationException("Найдено несколько главных окон. Автовыбор отключён.");
        if (matched.Count == 0 || !PrivateWindow(matched[0])) return IntPtr.Zero;
        var title = new StringBuilder(256);
        GetWindowText(matched[0], title, title.Capacity);
        lastHandle = matched[0].ToInt64();
        lastClass = expected;
        lastTitle = title.ToString();
        return matched[0];
    }

    private BitmapSource ReadFrame(IntPtr window)
    {
        Rectangle bounds;
        if (!PrivateWindow(window) || !GetWindowRect(window, out bounds)) return null;
        int width = bounds.Right - bounds.Left, height = bounds.Bottom - bounds.Top;
        if (width < 160 || height < 100 || width > 8192 || height > 8192 || (long)width * height > 20000000)
            return null;
        using (var bitmap = new System.Drawing.Bitmap(width, height, System.Drawing.Imaging.PixelFormat.Format32bppRgb))
        {
            using (var g = System.Drawing.Graphics.FromImage(bitmap))
            {
                var dc = g.GetHdc();
                try { if (!PrintWindow(window, dc, 2)) return null; }
                finally { g.ReleaseHdc(dc); }
            }
            if (!PrivateWindow(window)) return null;
            // Reject an empty or uniform client surface, even if PrintWindow returned TRUE.
            var palette = new HashSet<int>();
            for (int y = height/6; y < height * 5/6; y += Math.Max(1, height/30))
                for (int x = width/8; x < width * 7/8; x += Math.Max(1, width/48))
                    palette.Add(bitmap.GetPixel(x, y).ToArgb());
            if (palette.Count < 4) return null;
            var data = bitmap.LockBits(new System.Drawing.Rectangle(0,0,width,height),
                System.Drawing.Imaging.ImageLockMode.ReadOnly, bitmap.PixelFormat);
            try
            {
                var source = BitmapSource.Create(width, height, 96, 96, PixelFormats.Bgr32, null,
                    data.Scan0, checked(data.Stride * height), data.Stride);
                source.Freeze();
                return source;
            }
            finally { bitmap.UnlockBits(data); }
        }
    }

    private void Watch()
    {
        IntPtr surface = IntPtr.Zero, original = GetThreadDesktop(GetCurrentThreadId());
        try
        {
            bool assigned;
            if (!IsProcessInJob(Process.GetCurrentProcess().Handle, IntPtr.Zero, out assigned) || !assigned)
                throw new InvalidOperationException("Запуск требует управляемого дерева процессов.");
            surface = CreateDesktop(name, null, IntPtr.Zero, 0, 0x000F01FF, IntPtr.Zero);
            if (surface == IntPtr.Zero || !SetThreadDesktop(surface)) throw new Win32Exception(Marshal.GetLastWin32Error());
            string input = Path.Combine(home, app == "FL Studio" ? "Preview.flp" : "Preview.blend");
            string exeName = app == "FL Studio" ? "FL64" : "blender";
            var startup = new Startup { Size = Marshal.SizeOf(typeof(Startup)), Desktop = name };
            var line = new StringBuilder("\"" + program + "\" ");
            if (app == "Blender") line.Append("--disable-autoexec --no-window-focus ");
            if (mode == "render") line.Append("/Ewav /R /O\"" + home + "\" ");
            line.Append("\"" + input + "\"");
            using (var mutex = new Mutex(false, @"Local\WinTabVisualTests.Studio." + exeName))
            {
                if (!mutex.WaitOne(0)) throw new InvalidOperationException("Другая проверка уже запускает приложение.");
                try
                {
                    if (closed || File.Exists(guard) || !File.Exists(input) ||
                        Process.GetProcessesByName(exeName).Length != 0 ||
                        (app == "FL Studio" && (Process.GetProcessesByName("FL").Length != 0 ||
                            Process.GetProcessesByName("FL64 (scaled)").Length != 0)))
                        throw new InvalidOperationException("Изменилось состояние прогона или приложение уже открыто.");
                    if (!CreateProcess(program, line, IntPtr.Zero, IntPtr.Zero, false, 0x08000000,
                        IntPtr.Zero, Path.GetDirectoryName(program), ref startup, out child))
                        throw new Win32Exception(Marshal.GetLastWin32Error());
                }
                finally { mutex.ReleaseMutex(); }
            }
            CloseHandle(child.Thread);
            if (!IsProcessInJob(child.Process, IntPtr.Zero, out assigned) || !assigned)
                throw new InvalidOperationException("Не подтверждена принадлежность процесса дереву.");
            using (var proc = Process.GetProcessById(child.Pid))
            {
                created = proc.StartTime.ToUniversalTime().Ticks;
                // The loader can still be initializing. Query the image on the creation
                // handle instead of enumerating modules in the target address space.
                var path = new StringBuilder(32768);
                int chars = path.Capacity;
                if (!QueryFullProcessImageName(child.Process, 0, path, ref chars) ||
                    !String.Equals(path.ToString(), program, StringComparison.OrdinalIgnoreCase))
                    throw new InvalidOperationException("Не совпадает исполняемый файл.");
                Publish("starting", "Запуск на изолированном рабочем столе Windows", null);
                while (!closed && WaitForSingleObject(child.Process, frames == 0 ? 180 : 680) == 258)
                {
                    var selected = Select(surface);
                    if (selected == IntPtr.Zero)
                    {
                        Publish("waiting", "Ожидание главного окна", null);
                        continue;
                    }
                    var frame = ReadFrame(selected);
                    if (frame == null)
                    {
                        ++emptyFrames;
                        Publish("no_frame", "Главное окно найдено. Кадр недоступен. Используйте API приложения.", null);
                        continue;
                    }
                    ++frames;
                    Publish("live", "Только просмотр     ·     кадр " + frames + "     ·     " + lastTitle, frame);
                }
                if (!closed && proc.HasExited)
                {
                    exit = proc.ExitCode;
                    Publish("exited", "Процесс завершился с кодом " + exit + ". Проверьте выходной файл.", null);
                }
            }
        }
        catch (Exception error)
        {
            try { Publish("error", error.Message, null); }
            catch { Environment.ExitCode = 1; }
        }
        finally
        {
            if (child.Process != IntPtr.Zero) CloseHandle(child.Process);
            if (surface != IntPtr.Zero)
            {
                SetThreadDesktop(original);
                CloseDesktop(surface);
            }
        }
    }

    [STAThread]
    private static void Main()
    {
        RenderOptions.ProcessRenderMode = RenderMode.SoftwareOnly;
        var app = new Application();
        var view = new StudioPreview();
        app.DispatcherUnhandledException += (sender, args) => { args.Handled = true; app.Shutdown(1); };
        view.PrepareFirstFrame();
        Environment.ExitCode = app.Run(view);
    }
}
