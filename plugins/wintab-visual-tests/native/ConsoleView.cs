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
using System.Windows.Input;
using System.Linq;
using Microsoft.Win32.SafeHandles;
using System.Security.Cryptography;
using System.ComponentModel;
using System.Windows.Documents;
using System.Windows.Controls;
using System.Windows.Interop;
using System.Windows.Media;
using System.Windows.Threading;

sealed class ConsoleView : Window
{
    // Same off-monitor first-frame protocol as the WPF review window.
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

    private bool placed;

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

            source.RemoveHook(protectPlacement);
            timer.Stop();
            if (!SetWindowPos(handle, IntPtr.Zero, 96, 96, 0, 0, NoActivate | NoSize | NoZOrder))
                throw new InvalidOperationException("Could not position the test window for viewing.");
            if (manager.GetWindowDesktopId(handle) != desktop || manager.IsWindowOnCurrentVirtualDesktop(handle) ||
                !IsCloakedByShell(handle))
                throw new InvalidOperationException("The window left the cloaked test desktop before its first display.");
            placed = true;
        };
        timer.Start();
    }

    [StructLayout(LayoutKind.Sequential)] struct XY { public short x, y; }
    [StructLayout(LayoutKind.Sequential)] struct Box { public short left, top, right, bottom; }
    [StructLayout(LayoutKind.Sequential)] struct Info {
        public XY size, cursor; public ushort attributes; public Box rect; public XY maximum;
    }
    [StructLayout(LayoutKind.Sequential)] struct Cell { public ushort ch, attr; }
    [StructLayout(LayoutKind.Sequential)] struct InputRecord {
        public ushort type, reserved; public int down; public ushort count, key, scan, ch; public uint state;
    }
    [DllImport("kernel32", SetLastError=true)] static extern bool AttachConsole(int pid);
    [DllImport("kernel32")] static extern bool FreeConsole();
    [DllImport("kernel32")] static extern IntPtr GetConsoleWindow();
    [DllImport("kernel32")] static extern int GetConsoleProcessList([Out] int[] ids, int max);
    [DllImport("kernel32", CharSet=CharSet.Unicode, SetLastError=true)]
    static extern SafeFileHandle CreateFile(string path, uint access, uint share, IntPtr attr, uint mode, uint opts, IntPtr template);
    [DllImport("kernel32", SetLastError=true)] static extern bool GetConsoleScreenBufferInfo(SafeFileHandle h, out Info i);
    [DllImport("kernel32", SetLastError=true)] static extern bool ReadConsoleOutputW(SafeFileHandle h, [Out] Cell[] cells, XY size, XY pos, ref Box area);
    [DllImport("kernel32", SetLastError=true)] static extern bool WriteConsoleInputW(SafeFileHandle h, InputRecord[] items, int size, out int sent);
    [DllImport("kernel32")] static extern bool GetNamedPipeClientProcessId(SafePipeHandle pipe, out int pid);
    [DllImport("user32")] static extern uint MapVirtualKey(uint key, uint mode);
    [DllImport("user32")] static extern IntPtr GetForegroundWindow();

    readonly int self = Process.GetCurrentProcess().Id;
    readonly string folder = Environment.CurrentDirectory;
    readonly string mode = Environment.GetEnvironmentVariable("WINTAB_CONSOLE_CASE");
    readonly string token = Environment.GetEnvironmentVariable("WINTAB_CONSOLE_MARKER");
    readonly Guid desktop = Guid.Parse(Environment.GetEnvironmentVariable("WINTAB_VISUAL_TARGET_DESKTOP"));
    readonly JavaScriptSerializer json = new JavaScriptSerializer();
    readonly Viewbox view = new Viewbox { Stretch = Stretch.Uniform };
    readonly TextBlock output = new TextBlock { FontFamily = new FontFamily("Consolas"), FontSize = 17,
        TextWrapping = TextWrapping.NoWrap, Foreground = Brushes.White };
    readonly TextBlock label = new TextBlock { FontSize = 14, Foreground = Brushes.LightGray, Margin = new Thickness(12) };
    readonly DispatcherTimer refresh = new DispatcherTimer { Interval = TimeSpan.FromMilliseconds(160) };
    readonly IWindowDesktop desktops = (IWindowDesktop)Activator.CreateInstance(
        Type.GetTypeFromCLSID(new Guid("AA509086-5CA9-4C25-8F95-589D3C07B48A")));
    Process child;
    IntPtr hwnd;
    bool manual, frozen;
    string pause, visit;
    int position;
    string file { get { return Path.Combine(folder,"WinTab.txt"); } }
    string exe { get { return Path.Combine(Environment.SystemDirectory,mode=="edit" ? "edit.exe" : "more.com"); } }

    static void Check(bool allowed, string reason) {
        if (!allowed) throw new InvalidOperationException(reason);
    }
    static string Hash(FileStream stream) {
        using (var h=SHA256.Create()) return BitConverter.ToString(h.ComputeHash(stream)).Replace("-","").ToLowerInvariant();
    }
    static void Native(bool ok) {
        if (!ok) throw new Win32Exception(Marshal.GetLastWin32Error());
    }
    bool OnDesk() {
        return placed && IsWindowVisible(hwnd) && desktops.GetWindowDesktopId(hwnd)==desktop;
    }
    void Members() {
        Check(child!=null && !child.HasExited && !IsWindowVisible(GetConsoleWindow()),"console unavailable");
        var ids = new int[4];
        Check(GetConsoleProcessList(ids,ids.Length)==2 && ids.Contains(self) && ids.Contains(child.Id),"console membership");
    }
    bool Held() {
        return frozen || manual || String.IsNullOrEmpty(pause) || String.IsNullOrEmpty(visit)
            || File.Exists(pause) || File.Exists(visit);
    }
    void Fence() {
        Check(!Held() && OnDesk() && desktops.IsWindowOnCurrentVirtualDesktop(hwnd)==false &&
            IsCloakedByShell(hwnd) && GetForegroundWindow()!=hwnd,"review");
        if(child!=null) Members();
    }

    void StartProgram() {
        Fence();
        Check(child==null && (mode=="edit" || mode=="more"), "one start");
        Check(new FileInfo(file).Length>0 && token.Length==12 && token.All(c=>"0123456789abcdef".Contains(c)), "fixture");
        Check(GetConsoleProcessList(new int[1],1)==0, "terminal already attached");
        Check(Process.GetProcessesByName(Path.GetFileNameWithoutExtension(exe)).Length==0,"already in use");
        var start=new ProcessStartInfo(exe) { UseShellExecute=false, CreateNoWindow=true, WorkingDirectory=folder,
            Arguments="WinTab.txt" };
        start.EnvironmentVariables.Clear();
        var windows=Environment.GetFolderPath(Environment.SpecialFolder.Windows);
        start.EnvironmentVariables["SystemRoot"]=windows;
        start.EnvironmentVariables["WINDIR"]=windows;
        start.EnvironmentVariables["PATH"]=Environment.SystemDirectory;
        foreach (var k in new[]{"HOME","USERPROFILE","APPDATA","LOCALAPPDATA","TEMP","TMP","XDG_CONFIG_HOME"})
            start.EnvironmentVariables[k]=folder;
        using (var input=new FileStream(exe,FileMode.Open,FileAccess.Read,FileShare.Read)) {
            Check(Hash(input)==Environment.GetEnvironmentVariable("WINTAB_CONSOLE_SHA256"),"binary changed");
            Fence();
            child=Process.Start(start);
        }
        Check(child!=null && child.Id!=self,"child");
        var wait=Stopwatch.StartNew();
        while(!AttachConsole(child.Id)) {
            int error=Marshal.GetLastWin32Error();
            if(error!=6 || wait.ElapsedMilliseconds>1800 || child.HasExited)
                throw new InvalidOperationException("AttachConsole "+error+", pid "+child.Id+", exited "+child.HasExited);
            System.Threading.Thread.Sleep(35);
        }
        Members();
        Check(String.Equals(child.MainModule.FileName,exe,StringComparison.OrdinalIgnoreCase),"wrong image");
        label.Text=Path.GetFileName(exe)+"   ·   PID "+child.Id+"   ·   WinTab.txt";
        refresh.Start();
    }

    int cx=-1, cy=-1;
    string[] ReadScreen() {
        Members();
        using(var con=CreateFile("CONOUT$",0x80000000,3,IntPtr.Zero,3,0,IntPtr.Zero)) {
            Native(!con.IsInvalid);
            Info info;
            Native(GetConsoleScreenBufferInfo(con,out info));
            var area=info.rect;
            cx=info.cursor.x-area.left; cy=info.cursor.y-area.top;
            int w=area.right-area.left+1, h=area.bottom-area.top+1;
            Check(w>0 && h>0 && w<=500 && h<=300,"unexpected dimensions");
            var cells=new Cell[w*h];
            Native(ReadConsoleOutputW(con,cells,new XY{x=(short)w,y=(short)h},new XY(),ref area));
            Check(area.right-area.left+1==w && area.bottom-area.top+1==h,"buffer resized");
            var rows=new string[h];
            for(int y=0;y<h;y++) {
                var b=new StringBuilder(w);
                for(int x=0;x<w;x++){
                    char c=(char)cells[y*w+x].ch;
                    b.Append(c<' ' ? ' ' : c);
                }
                rows[y]=b.ToString();
            }
            Members();
            return rows;
        }
    }

    void Draw() {
        if(child==null || frozen) return;
        try {
            var rows=ReadScreen();
            var text=String.Join("\n",rows);
            string signature=cx+","+cy+"\n"+text;
            if((string)output.Tag!=signature) {
                output.Tag=signature;
                int at=cy*(rows[0].Length+1)+cx;
                if(mode!="edit" || at<0 || at>=text.Length || text[at]=='\n') output.Text=text;
                else {
                    output.Inlines.Clear();
                    output.Inlines.Add(new Run(text.Substring(0,at)));
                    output.Inlines.Add(new Run(text.Substring(at,1)){Background=Brushes.PaleTurquoise,Foreground=Brushes.Black});
                    output.Inlines.Add(new Run(text.Substring(at+1)));
                }
            }
        } catch(Exception) {
            frozen=true; refresh.Stop(); label.Text="Сеанс завершён или изменился. Ввод отключён.";
        }
    }
    static void Pair(List<InputRecord> batch, ushort key, char value, uint state) {
        var item=new InputRecord {type=1,down=1,count=1,key=key,scan=(ushort)MapVirtualKey(key,0),ch=value,state=state};
        batch.Add(item);
        item.down=0;
        batch.Add(item);
    }
    void Send(List<InputRecord> batch,bool byHand) {
        Check(batch.Count>0 && batch.Count<=128 && !frozen,"keys");
        using(var con=CreateFile("CONIN$",0xc0000000,3,IntPtr.Zero,3,0,IntPtr.Zero)) {
            Native(!con.IsInvalid);
            Members();
            if(byHand) {
                Check(OnDesk() && desktops.IsWindowOnCurrentVirtualDesktop(hwnd) && GetForegroundWindow()==hwnd,"not active");
                manual=true;
                if(!String.IsNullOrEmpty(visit)) using(File.Open(visit,FileMode.OpenOrCreate,FileAccess.Write,FileShare.ReadWrite)) {}
                label.Text="Ручное управление  ·  автоматические действия остановлены";
            } else Fence();
            int sent;
            Native(WriteConsoleInputW(con,batch.ToArray(),batch.Count,out sent));
            Check(sent==batch.Count,"incomplete input");
        }
    }

    public sealed class Request {
        public string Op { get; set; }
        public string Pause { get; set; }
        public string Visit { get; set; }
        public long Hwnd { get; set; }
    }
    object Receive(Request request) {
        Check(request.Hwnd==hwnd.ToInt64() && !frozen && !manual, "unbound");
        pause=request.Pause; visit=request.Visit;
        Fence();
        string op=request.Op;
        if(op=="start") {
            Check(position==0,"start consumed");
            position=1;
            StartProgram();
        }
        if(op=="type" || op=="save" || op=="next") {
            var batch=new List<InputRecord>();
            string text=String.Join("\n",ReadScreen());
            if(op=="type") {
                Check(mode=="edit" && position==1 && text.Contains("WinTab proof") && !text.Contains(token),"type");
                foreach(char c in token) Pair(batch,(ushort)Char.ToUpperInvariant(c),c,0);
            } else if(op=="save") {
                Check(mode=="edit" && position==2 && text.Contains(token+"  |  WinTab proof"),"save");
                Pair(batch,0x53,(char)19,8);
            } else {
                Check(mode=="more" && position==1 && text.Contains("WinTab first"),"page");
                Pair(batch,0x20,' ',0);
            }
            position++;
            Send(batch,false);
        } else Check(op=="read" || op=="start","unknown");
        Fence();
        string[] screen=ReadScreen();
        string visible=String.Join("\n",screen);
        return new {pid=child.Id, host=self, step=position, rows=screen.Length, columns=screen[0].Length,
            first=visible.Contains(mode=="edit"?"WinTab proof":"WinTab first"), match=visible.Contains(token),
            edited=visible.Contains(token+"  |  WinTab proof"), top=screen[0].TrimEnd(), last=screen[screen.Length-2].TrimEnd()};
    }

    void Listen() {
        var acl=new PipeSecurity();
        using(var me=WindowsIdentity.GetCurrent())
            acl.AddAccessRule(new PipeAccessRule(me.User,PipeAccessRights.FullControl,AccessControlType.Allow));
        string name=Environment.GetEnvironmentVariable("WINTAB_CONSOLE_NAME");
        int caller=Int32.Parse(Environment.GetEnvironmentVariable("WINTAB_CONSOLE_OWNER"));
        var worker=new System.Threading.Thread(delegate() {
            try {
                using(var pipe=new NamedPipeServerStream(name,PipeDirection.InOut,1,PipeTransmissionMode.Message,
                        PipeOptions.None,4096,4096,acl)) {
                    while(true) {
                        pipe.WaitForConnection();
                        try {
                            int pid;
                            Check(GetNamedPipeClientProcessId(pipe.SafePipeHandle,out pid) && pid==caller,"client");
                            var bytes=new byte[4096];
                            int n=pipe.Read(bytes,0,bytes.Length);
                            Check(n>0 && pipe.IsMessageComplete,"incomplete request");
                            var req=json.Deserialize<Request>(Encoding.UTF8.GetString(bytes,0,n));
                            object result;
                            try {
                                result=Dispatcher.Invoke(new Func<object>(delegate{return Receive(req);}));
                            } catch(Exception e) {
                                result=new {failure=e.GetBaseException().Message+" ("+e.GetBaseException().TargetSite.Name+")"};
                            }
                            var response=Encoding.UTF8.GetBytes(json.Serialize(result));
                            pipe.Write(response,0,response.Length);
                            pipe.WaitForPipeDrain();
                        } finally {pipe.Disconnect();}
                    }
                }
            } catch(Exception) { Dispatcher.BeginInvoke(new Action(delegate{frozen=true;})); }
        });
        worker.IsBackground=true;
        worker.Start();
    }

    ConsoleView() {
        Title="Win+Tab  ·  "+(mode=="edit"?"Microsoft Edit":"More");
        Width=1000; Height=680; ShowActivated=false;
        Background=new SolidColorBrush(Color.FromRgb(21,27,37));
        var layout=new DockPanel();
        DockPanel.SetDock(label,Dock.Top);
        layout.Children.Add(label);
        view.Margin=new Thickness(10,4,10,12);
        view.Child=output;
        layout.Children.Add(view);
        Content=layout;
        refresh.Tick+=delegate{Draw();};
        Loaded+=delegate {
            hwnd=new WindowInteropHelper(this).Handle;
            Listen();
        };
        Closed+=delegate {refresh.Stop(); if(child!=null) {FreeConsole();child.Dispose();}};
    }
    protected override void OnTextInput(TextCompositionEventArgs e) {
        base.OnTextInput(e);
        if(!IsActive || child==null || e.Handled || String.IsNullOrEmpty(e.Text) || e.Text.Any(c=>c<' ')) return;
        var batch=new List<InputRecord>();
        foreach(char c in e.Text) Pair(batch,(ushort)Char.ToUpperInvariant(c),c,0);
        try {Send(batch,true); e.Handled=true;} catch(Exception){frozen=true;}
    }
    protected override void OnKeyDown(KeyEventArgs e) {
        base.OnKeyDown(e);
        if(!IsActive || child==null || e.Handled) return;
        bool control=Keyboard.Modifiers==ModifierKeys.Control;
        int vk=KeyInterop.VirtualKeyFromKey(e.Key);
        char value;
        if(control && vk==83 && mode=="edit") value=(char)19;
        else if(vk==8 || vk==9 || vk==13 || vk==27) value=(char)vk;
        else if(vk>=33 && vk<=46) value=(char)0;
        else return;
        var batch=new List<InputRecord>();
        Pair(batch,(ushort)vk,value,control?8u:0u);
        try {Send(batch,true); e.Handled=true;} catch(Exception){frozen=true;}
    }

    [STAThread] static void Main() {
        RenderOptions.ProcessRenderMode=RenderMode.SoftwareOnly;
        var app=new Application();
        var win=new ConsoleView();
        try {win.PrepareFirstFrame(win.desktop);}
        catch(Exception){Environment.ExitCode=1;return;}
        app.DispatcherUnhandledException+=delegate(object sender,DispatcherUnhandledExceptionEventArgs args){
            args.Handled=true;app.Shutdown(1);
        };
        Environment.ExitCode=app.Run(win);
    }
}
