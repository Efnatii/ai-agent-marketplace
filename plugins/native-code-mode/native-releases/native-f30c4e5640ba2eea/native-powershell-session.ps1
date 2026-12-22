# This source runs through the same inline PowerShell entry point and policy.
$ErrorActionPreference = 'Stop'
$encoding = [Text.UTF8Encoding]::new($false)
[Console]::OutputEncoding = $encoding
$control = [IO.StreamReader]::new([Console]::OpenStandardInput(), $encoding)
[Console]::SetIn([IO.TextReader]::Null)
$stdout = [Console]::OpenStandardOutput()
$stderr = [Console]::OpenStandardError()
$settings = [System.Management.Automation.Runspaces.InitialSessionState]::CreateDefault2()
$settings.LanguageMode = $ExecutionContext.SessionState.LanguageMode
$cellHost = [Codex.Native.PowerShellCellHost]::new($PSVersionTable.PSVersion)
$runner = [runspacefactory]::CreateRunspace($cellHost, $settings)
$runner.Open()
$writeOutput = [scriptblock]::Create('[Console]::Out.WriteLine([string]$_)')
try {
    while ($null -ne ($line = $control.ReadLine())) {
        $cell = ConvertFrom-Json -InputObject $line
        if ($cell.token -cnotmatch '^[0-9a-f]{32}$') { throw 'Invalid cell token' }
        $status = 0
        $cellHost.BeginCell()
        $cwdStart = $null
        try { $cwdStart = $runner.SessionStateProxy.Path.CurrentFileSystemLocation.ProviderPath } catch {}
        $script = [powershell]::Create()
        $script.Runspace = $runner
        try {
            $null = $script.AddScript([string]$cell.code, $false).AddCommand('Out-String').AddParameter('Stream').
                AddCommand('Microsoft.PowerShell.Core\ForEach-Object').AddParameter('Process', $writeOutput)
            $cellHost.ForwardStreams($script)
            $startedAt = $cellHost.ProcessTimestamp()
            $startFrame = $encoding.GetBytes([char]0 + 'codex-cell:' + $cell.token + ':0' + [char]5 + "$PID $startedAt" + [char]0)
            $stderr.Write($startFrame, 0, $startFrame.Length)
            $stderr.Flush()
            try {
                $null = $script.Invoke()
            } catch {
                [Console]::Error.WriteLine($_.Exception.GetBaseException().Message)
                $status = 1
            }
            if ($script.Streams.Error.Count -gt 0) { $status = 1 }
        } finally {
            $finishedAt = $cellHost.ProcessTimestamp()
            $script.Dispose()
        }
        [Console]::Out.Flush()
        [Console]::Error.Flush()
        # The runspace reports an explicit exit to its host, separately from
        # terminating errors and the exit code of the last external program.
        $exitCode = $cellHost.ExitCode
        if ($exitCode -ne 0) { $status = 1 }
        $marker = [char]0 + 'codex-cell:' + $cell.token + ':' + $status
        $boundary = $encoding.GetBytes($marker + [char]0)
        $errorBoundary = $boundary
        $observation = @{}
        $observation.processWindow = @{ pid = [string]$PID; start = $startedAt; end = $finishedAt }
        if ($exitCode -ne 0) { $observation.exitCode = $exitCode }
        try {
            $cwdEnd = $runner.SessionStateProxy.Path.CurrentFileSystemLocation.ProviderPath
            if ($cwdStart -and $cwdEnd) {
                $observation.workingDirectory = @{ start = $cwdStart; end = $cwdEnd }
            }
        } catch {
            # Location reporting is optional. Always complete the stream boundary.
        }
        if ($observation.Count -gt 0) {
            $details = ConvertTo-Json -InputObject $observation -Compress -Depth 3
            if ($encoding.GetByteCount($details) -gt 22 * 1024) {
                $observation.Remove('workingDirectory')
                $details = ConvertTo-Json -InputObject $observation -Compress -Depth 3
            }
            $errorBoundary = $encoding.GetBytes($marker + [char]2 + $details + [char]0)
        }
        $stdout.Write($boundary, 0, $boundary.Length)
        $stderr.Write($errorBoundary, 0, $errorBoundary.Length)
        $stdout.Flush()
        $stderr.Flush()
    }
} finally {
    $runner.Dispose()
    $control.Dispose()
}
