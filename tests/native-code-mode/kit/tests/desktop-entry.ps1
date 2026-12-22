param(
 [Parameter(Mandatory=$true)][string]$ProfileDirectory,
 [Parameter(Mandatory=$true)][int]$Attempt,
 [Parameter(Mandatory=$true)][string]$TaskViewReceipt,
 [int]$WindowWidth = 1280
)
$VerifyLiveWait = $true
$VerifyBenchmarkNativeIdentity = $true
$KeepWindowForReview = $false
$RenderOnInactiveDesktop = $true
$ObserveSeconds = 15
$ErrorActionPreference='Stop'
$ProgressPreference = 'SilentlyContinue'
$root = [IO.Path]::GetFullPath($PSScriptRoot)
$profilePath = (Resolve-Path -LiteralPath $ProfileDirectory).Path
$expected = [IO.Path]::GetFullPath((Join-Path $root '..\work\desktop-plugin'))
if ($profilePath -ne $expected -or (Test-Path -LiteralPath (Join-Path $profilePath 'codex\auth.json'))) { throw 'Expected the isolated offline test home.' }
$prepared = Get-Content -LiteralPath (Join-Path $profilePath 'desktop-profile.json') -Raw | ConvertFrom-Json
$desktopReceipt = (Resolve-Path -LiteralPath $TaskViewReceipt).Path
$desktop = Get-Content -LiteralPath $desktopReceipt -Raw | ConvertFrom-Json
if (!$desktop.SameForegroundWindow -or $desktop.CurrentAfter -ne $desktop.CurrentBefore -or
    $desktop.CountAfter -ne ($desktop.CountBefore + 1) -or $desktop.Created -eq $desktop.CurrentAfter) {
    throw 'The test desktop was not created without changing the user desktop and focus.'
}
$app = (Resolve-Path -LiteralPath $prepared.appExecutable).Path
$cli = (Resolve-Path -LiteralPath $prepared.cliExecutable).Path
$testHome = (Resolve-Path -LiteralPath $prepared.codexHome).Path
$appsRoot = Join-Path $env:ProgramFiles 'WindowsApps'
$privateCli = Join-Path (Join-Path ([IO.Path]::GetDirectoryName($app)) 'resources') 'codex.exe'
if ([IO.Path]::GetDirectoryName($testHome) -ne $profilePath -or
    !$app.StartsWith((Join-Path $appsRoot 'OpenAI.Codex_'), [StringComparison]::OrdinalIgnoreCase) -or
    [IO.Path]::GetFileName($app) -ne 'ChatGPT.exe' -or
    $cli -ne $privateCli) {
    throw 'Unexpected app, launcher, or Codex home.'
}
$signedBinaries = foreach ($file in @($app, $cli)) {
    $signature = Get-AuthenticodeSignature -LiteralPath $file
    if ($signature.Status -ne 'Valid' -or $signature.SignerCertificate.Subject -notmatch 'OpenAI') {
        throw "Signature check failed for $file"
    }
    @{
        path = $file
        sha256 = (Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash.ToLowerInvariant()
        signer = $signature.SignerCertificate.Subject
        status = [string]$signature.Status
    }
}

if ($null -eq ('NativeAcceptanceDesktop' -as [type])) {
    Add-Type -Path (Join-Path $root 'desktop-probe.cs')
}
$target = [Guid]$desktop.Created
$desktopKey = Get-ItemProperty -LiteralPath 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\VirtualDesktops'
$desktopBytes = [byte[]]$desktopKey.VirtualDesktopIDs
$activeBytes = [byte[]]$desktopKey.CurrentVirtualDesktop
if (!$desktopBytes.Length -or $desktopBytes.Length % 16 -ne 0 -or $activeBytes.Length -ne 16) {
    throw 'Task View did not provide a complete current desktop list.'
}
$active = [Guid]::new($activeBytes)
$desktopIds = @(for ($offset = 0; $offset -lt $desktopBytes.Length; $offset += 16) {
    [Guid]::new([byte[]]$desktopBytes[$offset..($offset + 15)])
})
if ($target -eq $active -or $target -notin $desktopIds -or $active -notin $desktopIds) {
    throw 'The previously verified test desktop is not available as a separate desktop.'
}
$null = [NativeAcceptanceDesktop]::ReadOrCreate($active, $desktopIds.Count, $false)
$foreground = [NativeAcceptanceDesktop]::Foreground()
$userData = Join-Path $profilePath "electron-$Attempt"
$portFile = Join-Path $userData 'DevToolsActivePort'
$receipt = Join-Path $profilePath "desktop-launch-$Attempt.json"
if ((Test-Path -LiteralPath $userData) -or (Test-Path -LiteralPath $receipt)) { throw 'This prepared profile has already been used.' }
$null = New-Item -ItemType Directory -Path $userData

$launch = [Diagnostics.ProcessStartInfo]::new($app)
$launch.WorkingDirectory = $userData
$launch.UseShellExecute = $false
$launch.WindowStyle = [Diagnostics.ProcessWindowStyle]::Hidden
$launch.CreateNoWindow = $true
$launch.Arguments = '--disable-background-networking --disable-component-update --remote-debugging-port=0 --remote-debugging-address=127.0.0.1 --user-data-dir="{0}"' -f $userData
if ($RenderOnInactiveDesktop) {
    $launch.Arguments += ' --disable-backgrounding-occluded-windows'
}
foreach ($key in @($launch.EnvironmentVariables.Keys)) {
    if ($key -match '^(CODEX_|NODE_|ELECTRON_|OPENAI_|MCP_)') { $launch.EnvironmentVariables.Remove($key) }
}
$launch.EnvironmentVariables['CODEX_CLI_PATH'] = $cli
$launch.EnvironmentVariables['CODEX_SQLITE_HOME'] = $testHome
$launch.EnvironmentVariables['CODEX_HOME'] = $testHome
$launch.EnvironmentVariables['CODEX_ELECTRON_USER_DATA_PATH'] = $userData
$launch.EnvironmentVariables['CODEX_ELECTRON_START_IN_BACKGROUND'] = '1'
$launch.EnvironmentVariables['ELECTRON_ENABLE_LOGGING'] = '1'
$launch.EnvironmentVariables['ELECTRON_ENABLE_STACK_DUMPING'] = '1'
$launch.EnvironmentVariables['ELECTRON_LOG_FILE'] = Join-Path $profilePath "electron-$Attempt.log"
if ($prepared.provider -eq 'isolated_audit') {
    $launch.EnvironmentVariables['CDX_HISTORY_FIXTURE_KEY'] = 'loopback-history-without-model'
    $launch.EnvironmentVariables['NO_PROXY'] = '127.0.0.1,localhost'
}
$launch.RedirectStandardOutput = $true
$launch.RedirectStandardError = $true

if ($target -ne [guid]$desktop.Created -or $active -ne [guid]$desktop.CurrentBefore -or
    $foreground -ne [long]$env:RH_USER_FOREGROUND -or [NativeAcceptanceDesktop]::Foreground() -ne $foreground) {
    throw 'The verified desktop or active window changed before launch. No launch attempted.'
}
$lastCheck = [NativeAcceptanceDesktop]::ReadOrCreate($active, $desktopIds.Count, $false)
if (!$lastCheck.SameForegroundWindow -or [NativeAcceptanceDesktop]::Foreground() -ne $foreground) {
    throw 'The last foreground fingerprint changed. No launch attempted.'
}
$process = [Diagnostics.Process]::Start($launch)
$readOutput = $process.StandardOutput.ReadToEndAsync()
$readErrors = $process.StandardError.ReadToEndAsync()
$evidence = [ordered]@{
    pid = $process.Id
    executable = $app
    appSha256 = $signedBinaries[0].sha256
    binaries = @($signedBinaries)
    cliExecutable = $cli
    codexHome = $testHome
    desktop = $target
    desktopCount = $desktopIds.Count
    beforeDesktop = $active
    beforeForeground = $foreground
    beforeForegroundOwner = [NativeAcceptanceDesktop]::WindowOwner($foreground)
    userData = $userData
    candidate = $prepared.candidate
    occlusionTestFlag = [bool]$RenderOnInactiveDesktop
}
$passed = $false
$keepOpen = $false
try {
    $deadline = [Diagnostics.Stopwatch]::StartNew()
    $precedingForeground = $foreground
    while ($deadline.Elapsed.TotalSeconds -lt 30) {
        if ($process.HasExited) { throw "Isolated Codex App exited with $($process.ExitCode)." }
        $currentForeground = [NativeAcceptanceDesktop]::Foreground()
        if ($currentForeground -ne $precedingForeground) {
            $frontOwner = [NativeAcceptanceDesktop]::WindowOwner($currentForeground)
            $evidence['foregroundTransition'] = [ordered]@{
                previous = $precedingForeground
                hwnd = $currentForeground
                owner = $frontOwner
                elapsedMs = $deadline.ElapsedMilliseconds
            }
            $null = [NativeAcceptanceDesktop]::ReadOrCreate($active, $desktopIds.Count, $false)
            if ($frontOwner -eq $process.Id) { throw 'The test instance gained focus during startup.' }
            if (!$VerifyLiveWait -and !$VerifySavedLiveWait) { throw 'The foreground window changed during startup.' }
            $precedingForeground = $currentForeground
        }
        $handles = @([NativeAcceptanceDesktop]::WindowsOf($process.Id))
        if ($handles.Count -eq 1 -and !$evidence.Contains('window')) {
            try {
                $proof = [NativeAcceptanceDesktop]::MoveTestWindow($handles[0], $process.Id, $active, $target)
                if ($proof.WindowDesktop -ne $target -or $proof.ActiveDesktop -ne $active -or !$proof.SameForegroundWindow) {
                    throw 'The isolated window or foreground did not match the test desktop.'
                }
                $evidence['window'] = $proof
            } catch {
                $cause = $_.Exception.GetBaseException()
                if ($cause.HResult -ne -2147319765) { throw }
                $evidence['placementWait'] = 'Explorer has not registered the visible window.'
            }
        }
        if ($evidence.Contains('window') -and (Test-Path -LiteralPath $portFile)) {
            $port = [int](Get-Content -LiteralPath $portFile -TotalCount 1)
            $listeners = @(Get-NetTCPConnection -OwningProcess $process.Id -LocalPort $port -State Listen -ErrorAction SilentlyContinue)
            if ($listeners.Count -ne 1 -or $listeners[0].LocalAddress -ne '127.0.0.1') {
                throw 'The verified desktop process does not own the loopback DevTools listener.'
            }
            $evidence['debugPort'] = $port
            if ($WindowWidth -gt 0) {
                $evidence['windowWidth'] = [NativeAcceptanceDesktop]::ResizeTestWindow(
                    $evidence.window.Hwnd, $process.Id, $active, $target, $WindowWidth)
                $evidence['requestedWindowWidth'] = $WindowWidth
            }
            $evidence['phase'] = 'placed'
            $evidence['passed'] = $true
            [IO.File]::WriteAllText($receipt, ($evidence | ConvertTo-Json -Depth 4) + [Environment]::NewLine)
            $passed = $true
            break
        }
        Start-Sleep -Milliseconds 100
    }
    if (!$passed) { throw 'No isolated Codex window and test debugging endpoint were confirmed before the deadline.' }
    $observe = [Diagnostics.Stopwatch]::StartNew()
    $done = Join-Path $profilePath "desktop-launch-$Attempt.done"

    $inspector = Join-Path $root 'renderer.mjs'
    $node = (Get-Command node.exe -CommandType Application -ErrorAction Stop | Select-Object -First 1).Source
    & $node $inspector $profilePath $Attempt 'live-wait'
    if ($LASTEXITCODE -ne 0) { throw "Renderer inspection exited with $LASTEXITCODE." }
    if ($VerifyBenchmarkNativeIdentity) {
        $bridge = $prepared.bridge
        $module = $bridge
        if ((Get-FileHash -LiteralPath $bridge -Algorithm SHA256).Hash.ToLowerInvariant() -ne $prepared.entrySHA) {throw 'Module mismatch'}
        $loaded = @(Get-CimInstance Win32_Process -Filter "Name='node.exe'" | Where-Object {
            $_.CommandLine -and $_.CommandLine.Replace('/','\').IndexOf($bridge,[StringComparison]::OrdinalIgnoreCase) -ge 0 -and $_.ExecutablePath -eq $node
        })
        $loaded = @($loaded | Where-Object {
            $candidate = $_
            for ($depth = 0; $depth -lt 7 -and $candidate -and $candidate.ProcessId -ne $process.Id; $depth++) {
                $candidate = Get-CimInstance -ClassName Win32_Process -Filter "ProcessId=$($candidate.ParentProcessId)"
            }
            $candidate -and $candidate.ProcessId -eq $process.Id
        })
        $parentIds = @($loaded | Select-Object -ExpandProperty ParentProcessId -Unique)
        $allowMultipleLoaders = $VerifyWarmedNativeIdentity -or $VerifyBenchmarkNativeIdentity
        if ($parentIds.Count -ne 1 -or (!$allowMultipleLoaders -and $loaded.Count -ne 1)) {
            throw "Native identity mismatch: $($loaded.Count) loaders under $($parentIds.Count) App Server processes."
        }
        $server = Get-CimInstance Win32_Process -Filter "ProcessId=$($parentIds[0])"
        if ($server.ExecutablePath -ne $cli) { throw 'The Native process parent is not the signed App Server.' }
        $ancestor = $server
        for ($depth = 0; $depth -lt 6 -and $ancestor -and $ancestor.ProcessId -ne $process.Id; $depth++) {
            $ancestor = Get-CimInstance Win32_Process -Filter "ProcessId=$($ancestor.ParentProcessId)"
        }
        if (!$ancestor -or $ancestor.ProcessId -ne $process.Id) {
            throw 'The Native process is outside the isolated Codex App process tree.'
        }
        $evidence['bridge'] = @{
            pid = $loaded[0].ProcessId
            loaderPids = @($loaded | Select-Object -ExpandProperty ProcessId)
            loaderCreatedAtMs = @($loaded | ForEach-Object { ([DateTimeOffset]$_.CreationDate).ToUnixTimeMilliseconds() })
            serverPid = $server.ProcessId
            serverCreatedAtMs = ([DateTimeOffset]$server.CreationDate).ToUnixTimeMilliseconds()
            loader = $bridge
            sha256 = (Get-FileHash -LiteralPath $module -Algorithm SHA256).Hash.ToLowerInvariant()
        }
    }
    while ($observe.Elapsed.TotalSeconds -lt $ObserveSeconds -and !(Test-Path -LiteralPath $done)) {
        if ($process.HasExited) { throw "Isolated Codex App exited during the observation with $($process.ExitCode)." }
        $null = [NativeAcceptanceDesktop]::ReadTestWindow($evidence.window.Hwnd, $process.Id, $active, $target)
        Start-Sleep -Milliseconds 400
    }
    $evidence['observationWindow'] = [NativeAcceptanceDesktop]::ReadTestWindow(
        $evidence.window.Hwnd, $process.Id, $active, $target)
    $evidence['phase'] = if (Test-Path -LiteralPath $done) { 'observed' } else { 'expired' }
    $keepOpen = [bool]$KeepWindowForReview
} catch {
    if ($KeepWindowForReview -and $evidence.window -and !$process.HasExited) {
        $nowBytes = [byte[]](Get-ItemProperty -LiteralPath 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\VirtualDesktops').CurrentVirtualDesktop
        if ($nowBytes.Length -eq 16 -and [Guid]::new($nowBytes) -eq $target) { $keepOpen = $true }
    }
    $evidence['error'] = $_.Exception.Message
    $evidence['phase'] = 'failed'
    $passed = $false
    throw
} finally {
    $evidence['passed'] = $passed
    $evidence['afterForeground'] = [NativeAcceptanceDesktop]::Foreground()
    $evidence['afterForegroundOwner'] = [NativeAcceptanceDesktop]::WindowOwner($evidence.afterForeground)
    $evidence['keptForReview'] = $keepOpen
    if ($keepOpen -and !$process.HasExited) {
        $evidence['reviewUntilUtc'] = [DateTime]::UtcNow.AddSeconds($ReviewSeconds).ToString('o')
        $evidence['exited'] = $false
        [IO.File]::WriteAllText($receipt, ($evidence | ConvertTo-Json -Depth 4) + [Environment]::NewLine)
        $null = $process.WaitForExit($ReviewSeconds * 1000)
    }
    # Close only the process object started by this test. Never match by
    # executable name, and revalidate the visible Win+Tab desktop and HWND.
    if (!$process.HasExited -and $evidence.window -and !$keepOpen) {
        $null = [NativeAcceptanceDesktop]::ReadTestWindow(
            $evidence.window.Hwnd, $process.Id, $active, $target)
        if ($process.MainWindowHandle.ToInt64() -eq $evidence.window.Hwnd) {
            $evidence['closeRequested'] = $process.CloseMainWindow()
            if ($evidence.closeRequested) { $null = $process.WaitForExit(4000) }
        }
    }
    if (!$process.HasExited) {
        $evidence['closedTestProcess'] = $process.Id
        $process.Kill()
    }
    $evidence['exited'] = $process.WaitForExit(15000)
    [IO.File]::WriteAllText($receipt, ($evidence | ConvertTo-Json -Depth 4) + [Environment]::NewLine)
    if ($readOutput.IsCompleted) {
        [IO.File]::WriteAllText((Join-Path $profilePath "desktop-launch-$Attempt.out.log"), $readOutput.Result)
    }
    if ($readErrors.IsCompleted) {
        [IO.File]::WriteAllText((Join-Path $profilePath "desktop-launch-$Attempt.err.log"), $readErrors.Result)
    }
}
[Console]::WriteLine(($evidence | ConvertTo-Json -Compress -Depth 4))
