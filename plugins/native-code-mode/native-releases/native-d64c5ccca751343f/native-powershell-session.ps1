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
function ConvertFrom-NativeData($item) {
    $payload = $item.v
    switch -CaseSensitive ($item.t) {
        n { return $null }
        b { return [bool]$payload }
        s { return $encoding.GetString([Convert]::FromBase64String($payload)) }
        y { return ,([Convert]::FromBase64String($payload)) }
        f { return [double]::Parse($payload, [Globalization.CultureInfo]::InvariantCulture) }
        i {
            $small = [long]0
            if ([long]::TryParse($payload, [ref]$small)) { return $small }
            return [System.Numerics.BigInteger]::Parse($payload, [Globalization.CultureInfo]::InvariantCulture)
        }
        ia {
            # Match the existing Object[] of Int64 on both 5.1 and 7.
            return ,([object[]]([long[]]$payload))
        }
        a {
            $array = [Collections.Generic.List[object]]::new()
            foreach ($child in $payload) { $array.Add((ConvertFrom-NativeData $child)) }
            return ,$array.ToArray()
        }
        o {
            $map = [Collections.Hashtable]::new([StringComparer]::Ordinal)
            foreach ($entry in $payload) {
                $key = $encoding.GetString([Convert]::FromBase64String($entry.k))
                $map.Add($key,(ConvertFrom-NativeData $entry.v))
            }
            return $map
        }
        default { throw 'Unknown Native type' }
    }
}
function ConvertTo-NativeData($obj, $level) {
    $script:valueCount += 1
    if ($level -gt 20 -or $script:valueCount -gt 8192) { throw 'Cyclic or too many Native values' }
    if ($null -eq $obj) { return @{t='n'} }
    if ($obj -is [bool]) { return @{t='b'; v=$obj} }
    if ($obj -is [string]) {
        if ($obj.Length -gt 262144) { throw 'String too large for Native' }
        return @{t='s'; v=[Convert]::ToBase64String($encoding.GetBytes($obj))}
    }
    if ($obj -is [byte[]]) {
        if ($obj.Length -gt 262144) { throw 'Byte array too large for Native' }
        return @{t='y'; v=[Convert]::ToBase64String($obj)}
    }
    if ($obj -is [int] -or $obj -is [long] -or $obj -is [uint32] -or $obj -is [uint64] -or
        $obj -is [byte] -or $obj -is [sbyte] -or $obj -is [int16] -or $obj -is [uint16] -or
        $obj -is [System.Numerics.BigInteger]) {
        return @{t='i';v=$obj.ToString([Globalization.CultureInfo]::InvariantCulture)}
    }
    if ($obj -is [double] -or $obj -is [single]) {
        if ([double]::IsInfinity($obj) -or [double]::IsNaN($obj)) { throw 'Non-finite Native value' }
        $text = ([double]$obj).ToString('R',[Globalization.CultureInfo]::InvariantCulture)
        if ($obj -eq 0 -and [BitConverter]::DoubleToInt64Bits([double]$obj) -lt 0) { $text='-0' }
        return @{t='f'; v=$text}
    }
    $entries = [Collections.Generic.List[object]]::new()
    if ($obj -is [Collections.IList]) {
        foreach ($child in $obj) { $entries.Add((ConvertTo-NativeData $child ($level + 1))) }
        return @{t='a'; v=$entries.ToArray()}
    }
    if ($obj -is [Collections.IDictionary]) {
        foreach ($pair in $obj.GetEnumerator()) {
            if ($pair.Key -isnot [string]) { throw 'Only string keys are supported' }
            $entries.Add(@{k=[Convert]::ToBase64String($encoding.GetBytes($pair.Key));v=(ConvertTo-NativeData $pair.Value ($level + 1))})
        }
        return @{t='o'; v=$entries.ToArray()}
    }
    if ($obj -is [PSCustomObject]) {
        foreach ($prop in $obj.PSObject.Properties) {
            if ($prop.MemberType -ne 'NoteProperty') { throw 'Only plain objects are supported' }
            $entries.Add(@{k=[Convert]::ToBase64String($encoding.GetBytes($prop.Name));v=(ConvertTo-NativeData $prop.Value ($level + 1))})
        }
        return @{t='o'; v=$entries.ToArray()}
    }
    throw 'Unsupported Native type'
}
try {
    while ($null -ne ($line = $control.ReadLine())) {
        $cell = ConvertFrom-Json -InputObject $line
        if ($cell.token -cnotmatch '^[0-9a-f]{32}$') { throw 'Invalid cell token' }
        $status = 0
        $incoming = [Collections.Hashtable]::new([StringComparer]::Ordinal)
        foreach ($record in $cell.exchange.items) {
            $incoming.Add([string]$record.name, (ConvertFrom-NativeData $record.value))
        }
        $runner.SessionStateProxy.SetVariable('NativeValues', $incoming)
        $aliasCreated = $incoming.Count -gt 0 -and $null -eq $runner.SessionStateProxy.PSVariable.Get('inputs')
        if ($aliasCreated) { $runner.SessionStateProxy.SetVariable('inputs', $incoming) }
        $empty = [object]::new()
        $runner.SessionStateProxy.SetVariable('NativeExport',$empty)
        $cellHost.BeginCell()
        $cwdStart = $null
        try { $cwdStart = $runner.SessionStateProxy.Path.CurrentFileSystemLocation.ProviderPath } catch {}
        $script = [powershell]::Create()
        $script.Runspace = $runner
        try {
            if ($cell.script) {
                # Use the PowerShell file loader, including normal policy checks.
                # No interpolation or conversion of the file into inline code.
                $null = $script.AddCommand([string]$cell.script)
                foreach ($arg in $cell.args) { $null = $script.AddArgument([string]$arg) }
                $runner.SessionStateProxy.SetVariable('LASTEXITCODE', 0)
            } else {
                $null = $script.AddScript([string]$cell.code, $false)
            }
            $null = $script.AddCommand('Out-String').AddParameter('Stream').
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
            if ($aliasCreated -and [object]::ReferenceEquals($runner.SessionStateProxy.GetVariable('inputs'), $incoming)) {
                $runner.SessionStateProxy.PSVariable.Remove('inputs')
            }
        }
        [Console]::Out.Flush()
        [Console]::Error.Flush()
        # The runspace reports an explicit exit to its host, separately from
        # terminating errors and the exit code of the last external program.
        $exitCode = $cellHost.ExitCode
        if ($cell.script -and $exitCode -eq 0) {
            $exitCode = [int]$runner.SessionStateProxy.GetVariable('LASTEXITCODE')
        }
        if ($exitCode -ne 0) { $status = 1 }
        $payloadText = $null
        if ($status -eq 0 -and $cell.exchange.save) {
            try {
                $value = $runner.SessionStateProxy.GetVariable('NativeExport')
                if ([object]::ReferenceEquals($value,$empty)) { throw 'Set $NativeExport first' }
                $script:valueCount = 0
                $encoded = ConvertTo-NativeData $value 0
                $payloadText = ConvertTo-Json -InputObject $encoded -Compress -Depth 90
                if ($encoding.GetByteCount($payloadText) -gt 262144) { throw 'Native exchange exceeds 256 KiB' }
            } catch {
                $payloadText = $null
                [Console]::Error.WriteLine($_.Exception.GetBaseException().Message)
                $status = 1
            }
        }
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
            if ($payloadText) { $details = $details.Substring(0,$details.Length-1) + ',"exported":' + $payloadText + '}' }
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
