$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Console]::InputEncoding = [System.Text.UTF8Encoding]::new($false)
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)

Add-Type -AssemblyName System.Drawing, WindowsBase, UIAutomationTypes, UIAutomationClient
Add-Type -Path @(
    (Join-Path $PSScriptRoot 'WindowsDesktop.cs')
    (Join-Path $PSScriptRoot 'WindowShowWatch.cs')
    (Join-Path $PSScriptRoot 'WindowDesktopBinding.cs')
    (Join-Path $PSScriptRoot 'LaunchForegroundMonitor.cs')
    (Join-Path $PSScriptRoot 'UiaButton.cs')
    (Join-Path $PSScriptRoot 'DesktopReviewWatch.cs')
    (Join-Path $PSScriptRoot 'NativeEditControls.cs')
    (Join-Path $PSScriptRoot 'NativeComboBox.cs')
    (Join-Path $PSScriptRoot 'TestProcessJob.cs')
    (Join-Path $PSScriptRoot 'TestAppContainer.cs')
) -ReferencedAssemblies @(
    [System.Drawing.Bitmap].Assembly.Location
    [System.Windows.Rect].Assembly.Location
    [System.Windows.Automation.AutomationIdentifier].Assembly.Location
    [System.Windows.Automation.AutomationElement].Assembly.Location
)

try {
while ($null -ne ($line = [Console]::ReadLine())) {
    try {
        $request = ConvertFrom-Json -InputObject $line
        $active = [Guid]$request.active
        $desktop = [Guid]$request.desktop
        $hwnd = [long]$request.hwnd
        $pidValue = [int]$request.processId
        $started = [long]$request.started
        $watch = $request.reviewWatch
        if ($null -ne $watch) {
            [TestDesktop]::VerifyReviewWatch([int]$watch.WorkerPid, [long]$watch.WorkerStarted,
                [int]$watch.ExplorerPid, [long]$watch.ExplorerStarted, $watch.HealthId, $request.visitHold)
        }
        $value = switch ($request.operation) {
            'desktops' { [TestDesktop]::ReadDesktops($false) }
            'create' { [TestDesktop]::ReadDesktops($true) }
            'startWindowShowWatch' {
                [TestDesktop]::StartWindowShowWatch($active, $desktop, $pidValue, $started, $hwnd, [Guid]$request.runId)
            }
            'readWindowShowWatch' {
                [TestDesktop]::ReadWindowShowWatch([Guid]$request.runId, [bool]$request.stop)
            }
            'armReviewWatch' {
                [TestDesktop]::ArmReviewWatch($active, $desktop, [Guid]$request.runId,
                    $request.visitHold, $request.actionHold)
            }
            'reviewWatchAlive' {
                [TestDesktop]::ReviewWatchAlive([int]$request.WorkerPid, [long]$request.WorkerStarted,
                    [int]$request.ExplorerPid, [long]$request.ExplorerStarted, $request.HealthId)
            }
            'processMatches' { [TestDesktop]::ProcessMatches($pidValue, $started) }
            'observeRunLocation' {
                [TestDesktop]::ObserveRunLocation($desktop, $pidValue, $started, $hwnd)
            }
            'inspectExecutableLaunch' {
                [TestDesktop]::InspectExecutableLaunch($request.executable, [bool]$request.rejectMatches,
                    [int]$request.peerPid, [long]$request.peerCreated,
                    [int[]]$request.existingPids, [long[]]$request.existingTimes)
            }
            'launch' {
                $externalReviewHold = $null
                if ($request.pauseOnExternalFocus) {
                    if ($null -eq $watch -or !$request.visitHold) { throw 'A desktop review watch is required.' }
                    $externalReviewHold = $request.visitHold
                }
                $overrides = [System.Collections.Generic.Dictionary[string,string]]::new([StringComparer]::OrdinalIgnoreCase)
                if ($null -ne $request.environment) {
                    foreach ($entry in $request.environment.PSObject.Properties) {
                        $overrides.Add($entry.Name, [string]$entry.Value)
                    }
                }
                [TestDesktop]::Launch($active, $desktop, $request.executable, [string[]]$request.arguments,
                    $request.directory, $request.windowClass, [int]$request.timeoutMs, $request.actionDirectory,
                    $overrides, [string[]]$request.clearEnvironmentPrefixes, [Guid]$request.testJob,
                    [bool]$request.appContainer, [bool]$request.parallelLaunchVerified, [bool]$request.requireOffscreenStart,
                    [int[]]$request.hiddenMinSize, [bool]$request.lessPrivilegedAppContainer, [int]$request.cpuLimitPercent,
                    $externalReviewHold, [bool]$request.blockChildProcesses, [int]$request.peerPid, [long]$request.peerCreated,
                    [int[]]$request.existingPids, [long[]]$request.existingTimes)
            }
            'testTreeStatus' { [TestDesktop]::TestTreeStatus([Guid]$request.testJob, [bool]$request.appContainer, [bool]$request.release) }
            'testTreeProcesses' { [TestDesktop]::TestTreeProcesses([Guid]$request.testJob, [bool]$request.appContainer) }
            'stopTestTree' { [TestDesktop]::StopTestTree($active, $desktop, [Guid]$request.testJob, $pidValue, $started) }
            'ownedWindows' {
                [TestDesktop]::OwnedWindows($active, $desktop, $pidValue, $started, [Guid]$request.testJob)
            }
            'resolveJobWindow' {
                [TestDesktop]::ResolveJobWindow($active, $desktop, $hwnd, [Guid]$request.testJob)
            }
            'testWindows' {
                [TestDesktop]::TestWindows($active, $desktop)
            }
            'verify' {
                [TestDesktop]::Verify($active, $desktop, $pidValue, $started, $hwnd)
            }
            'bind' {
                [TestDesktop]::Bind($active, $desktop, $pidValue, $hwnd)
            }
            'inspect' {
                [TestDesktop]::Inspect($active, $desktop, $pidValue, $started, $hwnd, [int]$request.limit)
            }
            { $_ -in 'invokeUiaButton', 'selectNativeComboItem' } {
                if ($null -eq $watch -or [string]::IsNullOrEmpty($request.actionHold)) {
                    throw 'The action requires the desktop review watch and a pause marker.'
                }
                $verifyReview = [Action]{
                    [TestDesktop]::VerifyReviewWatch([int]$watch.WorkerPid, [long]$watch.WorkerStarted,
                        [int]$watch.ExplorerPid, [long]$watch.ExplorerStarted, $watch.HealthId, $request.visitHold)
                }
                if ($request.operation -eq 'invokeUiaButton') {
                    [TestDesktop]::InvokeUiaButton($active, $desktop, $pidValue, $started, $hwnd,
                        [Guid]$request.testJob, $request.automationId, $request.actionHold, $verifyReview)
                } else {
                    [TestDesktop]::SelectNativeComboItem($active, $desktop, $pidValue, $started, $hwnd,
                        [Guid]$request.testJob, [int]$request.controlId, [string]$request.item,
                        $request.actionHold, $verifyReview)
                }
            }
            'listNativeEdits' {
                [TestDesktop]::ListNativeEdits($active, $desktop, $pidValue, $started, $hwnd, [int]$request.limit)
            }
            'replaceNativeEditText' {
                [TestDesktop]::ReplaceNativeEditText($active, $desktop, $pidValue, $started, $hwnd,
                    [long]$request.control, [string]$request.text)
            }
            'observe' {
                [TestDesktop]::Observe($active, $desktop, $pidValue, $started, $hwnd)
            }
            'dispatchAdapter' {
                [TestDesktop]::DispatchAdapter($active, $desktop, $pidValue, $started, $hwnd,
                    [long]$request.expectedForeground, $request.pending, $request.requestPath, $request.reviewPath,
                    $request.actionPipe)
            }
            'capture' {
                [TestDesktop]::Capture($active, $desktop, $pidValue, $started, $hwnd, $request.path)
            }
            'close' {
                [TestDesktop]::Close($active, $desktop, $pidValue, $started, $hwnd)
            }
            default { throw 'Unknown native operation.' }
        }
        $response = @{ok = $true; value = $value}
    } catch {
        $failure = $_.Exception.GetBaseException()
        $response = @{ok = $false; error = $failure.Message}
        if ($failure -is [TestDesktop+LaunchFocusFailure] -or $failure -is [TestDesktop+LaunchExitFailure] -or
            $failure -is [TestDesktop+LaunchConflictFailure]) {
            $response.details = $failure.Details
        }
    }
    [Console]::WriteLine((ConvertTo-Json -InputObject $response -Depth 10 -Compress))
}
} finally {
    try { [TestDesktop]::CloseWindowShowWatches() }
    finally {
        try { [TestDesktop]::CloseReviewWatch() }
        finally { [TestDesktop]::CloseWorkerJobs() }
    }
}
