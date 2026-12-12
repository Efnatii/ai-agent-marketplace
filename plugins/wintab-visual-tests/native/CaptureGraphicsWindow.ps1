param(
    [Parameter(Mandatory)][long]$WindowHandle,
    [Parameter(Mandatory)][int]$ExpectedPid,
    [Parameter(Mandatory)][long]$ExpectedStarted,
    [Parameter(Mandatory)][guid]$ExpectedDesktop,
    [Parameter(Mandatory)][string]$PngPath,
    [Parameter(Mandatory)][string]$EncoderDirectory
)

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$captureSource = @'
using System;
using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Runtime.InteropServices.WindowsRuntime;

public static class OwnedWindowCapture {
    [ComImport, Guid("A5CD92FF-29BE-454C-8D04-D82879FB3F1B"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    private interface IVirtualDesktopManager {
        [PreserveSig] int IsWindowOnCurrentVirtualDesktop(IntPtr hwnd, [MarshalAs(UnmanagedType.Bool)] out bool current);
        [PreserveSig] int GetWindowDesktopId(IntPtr hwnd, out Guid desktop);
    }

    [ComImport, Guid("3628E81B-3CAC-4C60-B7F4-23CE0E0C3356"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    private interface ICaptureInterop {
        [PreserveSig] int CreateForWindow(IntPtr hwnd, ref Guid iid, out IntPtr item);
    }

    [StructLayout(LayoutKind.Sequential)]
    private struct FrameSize {
        public int Width, Height;
    }

    [ComImport, Guid("589B103F-6BBC-5DF5-A991-02E28B3B66D5"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    private interface IFramePoolFactory {
        [PreserveSig] int GetIids(out uint count, out IntPtr ids);
        [PreserveSig] int GetRuntimeClassName(out IntPtr name);
        [PreserveSig] int GetTrustLevel(out int level);
        [PreserveSig] int CreateFreeThreaded(IntPtr device, int format, int count, FrameSize size, out IntPtr pool);
    }

    [DllImport("user32.dll")] private static extern uint GetWindowThreadProcessId(IntPtr hwnd, out uint pid);
    [DllImport("user32.dll")] private static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] private static extern bool IsIconic(IntPtr hwnd);
    [DllImport("dwmapi.dll")] private static extern int DwmGetWindowAttribute(IntPtr hwnd, uint attr, out uint value, uint size);
    [DllImport("d3d11.dll")]
    private static extern int D3D11CreateDevice(IntPtr adapter, int driver, IntPtr software, uint flags,
        IntPtr levels, uint count, uint sdkVersion, out IntPtr device, IntPtr selectedLevel, IntPtr context);
    [DllImport("d3d11.dll")]
    private static extern int CreateDirect3D11DeviceFromDXGIDevice(IntPtr dxgi, out IntPtr runtimeDevice);

    public static uint VerifyTarget(IntPtr hwnd, int expectedPid, long expectedStarted, Guid expectedDesktop) {
        uint pid;
        if (GetWindowThreadProcessId(hwnd, out pid) == 0 || pid != expectedPid || hwnd == GetForegroundWindow())
            throw new InvalidOperationException("The selected HWND is not the owned background window.");
        using (var process = Process.GetProcessById(expectedPid)) {
            if (process.HasExited || process.StartTime.ToUniversalTime().Ticks != expectedStarted)
                throw new InvalidOperationException("The recorded application process has exited.");
        }
        if (IsIconic(hwnd))
            throw new InvalidOperationException("A minimized window cannot provide a reliable frame.");
        var type = Type.GetTypeFromCLSID(new Guid("AA509086-5CA9-4C25-8F95-589D3C07B48A"), true);
        var manager = (IVirtualDesktopManager)Activator.CreateInstance(type);
        try {
            Guid desktop = DesktopId(manager, hwnd);
            IntPtr rootOwner;
            if (!WinTab.WindowDesktopBinding.Matches(hwnd, expectedPid, desktop, expectedDesktop,
                window => DesktopId(manager, window), window => IsCurrent(manager, window), out rootOwner))
                throw new InvalidOperationException("The test desktop is active or the window moved.");
            uint cloak;
            Marshal.ThrowExceptionForHR(DwmGetWindowAttribute(hwnd, 14, out cloak, 4));
            return cloak;
        } finally { Marshal.ReleaseComObject(manager); }
    }

    private static Guid DesktopId(IVirtualDesktopManager manager, IntPtr hwnd) {
        Guid desktop;
        Marshal.ThrowExceptionForHR(manager.GetWindowDesktopId(hwnd, out desktop));
        return desktop;
    }

    private static bool IsCurrent(IVirtualDesktopManager manager, IntPtr hwnd) {
        bool result;
        Marshal.ThrowExceptionForHR(manager.IsWindowOnCurrentVirtualDesktop(hwnd, out result));
        return result;
    }

    public static object OpenItem(Type itemType, IntPtr hwnd) {
        var factory = (ICaptureInterop)WindowsRuntimeMarshal.GetActivationFactory(itemType);
        var iid = new Guid("79C3F95B-31F7-4EC2-A464-632EF5D30760");
        IntPtr item;
        Marshal.ThrowExceptionForHR(factory.CreateForWindow(hwnd, ref iid, out item));
        if (item == IntPtr.Zero) throw new InvalidOperationException("Capture item was empty");
        try { return Marshal.GetObjectForIUnknown(item); }
        finally { Marshal.Release(item); }
    }

    public static object CreatePool(Type poolType, Guid deviceId, int pixelFormat, int width, int height) {
        IntPtr device, dxgi = IntPtr.Zero, runtime = IntPtr.Zero, typed = IntPtr.Zero, pool = IntPtr.Zero;
        int hr = D3D11CreateDevice(IntPtr.Zero, 1, IntPtr.Zero, 0x20, IntPtr.Zero, 0, 7,
            out device, IntPtr.Zero, IntPtr.Zero);
        if (hr < 0)
            hr = D3D11CreateDevice(IntPtr.Zero, 5, IntPtr.Zero, 0x20, IntPtr.Zero, 0, 7,
                out device, IntPtr.Zero, IntPtr.Zero);
        Marshal.ThrowExceptionForHR(hr);
        try {
            var iid = new Guid("54EC77FA-1377-44E6-8C32-88FD5F44C84C");
            Marshal.ThrowExceptionForHR(Marshal.QueryInterface(device, ref iid, out dxgi));
            Marshal.ThrowExceptionForHR(CreateDirect3D11DeviceFromDXGIDevice(dxgi, out runtime));
            Marshal.ThrowExceptionForHR(Marshal.QueryInterface(runtime, ref deviceId, out typed));
            var factory = (IFramePoolFactory)WindowsRuntimeMarshal.GetActivationFactory(poolType);
            var size = new FrameSize { Width = width, Height = height };
            Marshal.ThrowExceptionForHR(factory.CreateFreeThreaded(typed, pixelFormat, 2, size, out pool));
            if (pool == IntPtr.Zero) throw new InvalidOperationException("Capture pool was empty");
            return Marshal.GetObjectForIUnknown(pool);
        } finally {
            if (pool != IntPtr.Zero) Marshal.Release(pool);
            if (typed != IntPtr.Zero) Marshal.Release(typed);
            if (runtime != IntPtr.Zero) Marshal.Release(runtime);
            if (dxgi != IntPtr.Zero) Marshal.Release(dxgi);
            Marshal.Release(device);
        }
    }
}
'@
Add-Type -TypeDefinition ($captureSource + "`n" +
    [IO.File]::ReadAllText((Join-Path $PSScriptRoot 'WindowDesktopBinding.cs')))

$hwnd = [IntPtr]$WindowHandle
$report = [ordered]@{ hwnd = $WindowHandle; pid = $ExpectedPid; desktop = $ExpectedDesktop; frames = 0 }
$pool = $session = $frame = $null
try {
    $stage = 'validate-target'
    $report.cloakBefore = [OwnedWindowCapture]::VerifyTarget($hwnd, $ExpectedPid, $ExpectedStarted, $ExpectedDesktop)
    $stage = 'is-supported'
    $report.supported = [Windows.Graphics.Capture.GraphicsCaptureSession,Windows.Graphics.Capture,ContentType=WindowsRuntime]::IsSupported()
    if (-not $report.supported) { throw 'Windows Graphics Capture unavailable' }
    $stage = 'build-encoder'
    $EncoderPath = Join-Path $EncoderDirectory 'SaveCaptureFrame.dll'
    $framework = [Runtime.InteropServices.RuntimeEnvironment]::GetRuntimeDirectory()
    $metadata = Join-Path $env:SystemRoot 'System32/WinMetadata'
    $refs = @('Windows.Graphics.winmd', 'Windows.Storage.winmd', 'Windows.Foundation.winmd') |
        ForEach-Object { '/reference:' + (Join-Path $metadata $_) }
    $refs += '/reference:' + [Reflection.Assembly]::Load(
        'System.Runtime, Version=4.0.0.0, Culture=neutral, PublicKeyToken=b03f5f7f11d50a3a').Location
    $flags = @('/nologo', '/utf8output', '/target:library', "/out:$EncoderPath") +
        $refs + @((Join-Path $PSScriptRoot 'SaveCaptureFrame.cs'))
    $compiler = New-Object Diagnostics.ProcessStartInfo
    $compiler.FileName = Join-Path $framework 'csc.exe'
    $compiler.Arguments = ($flags | ForEach-Object { '"' + $_ + '"' }) -join ' '
    $compiler.UseShellExecute = $false
    $compiler.CreateNoWindow = $true
    $compiler.RedirectStandardOutput = $true
    $compiler.RedirectStandardError = $true
    $compiler.StandardOutputEncoding = [Text.Encoding]::UTF8
    $compiler.StandardErrorEncoding = [Text.Encoding]::UTF8
    $build = [Diagnostics.Process]::Start($compiler)
    try {
        $output = $build.StandardOutput.ReadToEndAsync()
        $errors = $build.StandardError.ReadToEndAsync()
        if (-not $build.WaitForExit(8000)) {
            $build.Kill()
            throw 'Timed out building the capture encoder.'
        }
        if ($build.ExitCode -ne 0 -or -not [IO.File]::Exists($EncoderPath)) {
            $diagnostic = ($output.GetAwaiter().GetResult() + $errors.GetAwaiter().GetResult()).Trim()
            throw ('Could not build the capture encoder (exit {0}): {1}' -f $build.ExitCode, $diagnostic)
        }
    } finally {
        $build.Dispose()
    }
    Add-Type -LiteralPath $EncoderPath
    $stage = 'open-item'
    $itemType = [Windows.Graphics.Capture.GraphicsCaptureItem,Windows.Graphics.Capture,ContentType=WindowsRuntime]
    $item = [OwnedWindowCapture]::OpenItem($itemType, $hwnd)
    $report.itemSize = @($item.Size.Width, $item.Size.Height)
    if ($item.Size.Width -lt 2 -or $item.Size.Width -gt 4096 -or
        $item.Size.Height -lt 2 -or $item.Size.Height -gt 4096) {
        throw 'Window bounds are outside the 2–4096 pixel capture range.'
    }
    $stage = 'create-pool'
    $deviceType = [Windows.Graphics.DirectX.Direct3D11.IDirect3DDevice,Windows.Graphics.DirectX.Direct3D11,ContentType=WindowsRuntime]
    $poolType = [Windows.Graphics.Capture.Direct3D11CaptureFramePool,Windows.Graphics.Capture,ContentType=WindowsRuntime]
    $format = [Windows.Graphics.DirectX.DirectXPixelFormat,Windows.Graphics.DirectX,ContentType=WindowsRuntime]::B8G8R8A8UIntNormalized
    $pool = [OwnedWindowCapture]::CreatePool($poolType, $deviceType.GUID, [int]$format, $item.Size.Width, $item.Size.Height)
    $stage = 'create-session'
    $session = $pool.CreateCaptureSession($item)
    $session.IsCursorCaptureEnabled = $false
    $stage = 'start-capture'
    $null = [OwnedWindowCapture]::VerifyTarget($hwnd, $ExpectedPid, $ExpectedStarted, $ExpectedDesktop)
    $session.StartCapture()
    $stage = 'wait-frame'
    $timer = [Diagnostics.Stopwatch]::StartNew()
    do {
        $frame = $pool.TryGetNextFrame()
        if ($frame) { break }
        Start-Sleep -Milliseconds 50
    } while ($timer.ElapsedMilliseconds -lt 5000)
    if (-not $frame) { throw 'No frame was delivered during the five-second observation' }
    $report.frames = 1
    $report.frameSize = @($frame.ContentSize.Width, $frame.ContentSize.Height)
    if ($report.frameSize[0] -ne $report.itemSize[0] -or $report.frameSize[1] -ne $report.itemSize[1]) {
        $stage = 'frame-size-changed'
        throw 'The window resized during capture. Capture the settled window again.'
    }
    $stage = 'encode-png'
    [SaveCaptureFrame]::WritePng($frame.Surface, $PngPath)
    $report.cloakAfter = [OwnedWindowCapture]::VerifyTarget($hwnd, $ExpectedPid, $ExpectedStarted, $ExpectedDesktop)
    $report.image = [IO.Path]::GetFileName($PngPath)
    $stage = 'complete'
} catch {
    $detail = $_.Exception.GetBaseException()
    $report.hresult = '0x{0:X8}' -f $detail.HResult
    $report.error = $detail.Message
} finally {
    foreach ($owned in @($frame, $session, $pool)) {
        if ($owned -is [IDisposable]) { $owned.Dispose() }
    }
}
$report.stage = $stage
$report | ConvertTo-Json -Compress -Depth 4
