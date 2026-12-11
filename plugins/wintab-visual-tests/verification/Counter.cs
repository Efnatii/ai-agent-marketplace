using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Runtime.InteropServices;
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
        var manifest = new Dictionary<string, object> { { "protocol", 1 }, { "pid", pid },
                                                        { "actions", new[] { "record_action" } } };
        if (!legacy) manifest.Add("review_hold", true);
        WriteJson(serializer, Path.Combine(directory, "ready.json"), manifest);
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

    [STAThread]
    private static void Main(string[] args)
    {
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
        new Application().Run(new Counter());
    }
}
