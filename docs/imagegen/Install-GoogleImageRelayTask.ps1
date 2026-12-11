[CmdletBinding()]
param(
    [Parameter(Mandatory)] [string] $Upstream,
    [Parameter(Mandatory)] [string] $StateDir,
    [string] $Python,
    [ValidateRange(1, 65535)] [int] $Port = 15551
)

$ErrorActionPreference = 'Stop'
foreach ($directory in @($Upstream, $StateDir)) {
    if ($directory -notmatch '^(?:[A-Za-z]:[\\/]|\\\\[^\\]+\\[^\\]+)') {
        throw "Specify an absolute directory: $directory"
    }
}
$server = (Get-Item -LiteralPath $Upstream).FullName
$state = (Get-Item -LiteralPath $StateDir).FullName
$entry = (Get-Item -LiteralPath (Join-Path $PSScriptRoot 'run-google-image-relay.py')).FullName
if (-not (Test-Path -LiteralPath (Join-Path $server 'google_ai_scraper\app.py') -PathType Leaf)) {
    throw 'Specify the server directory of the pinned Google AI Mode checkout.'
}
if (-not $Python) {
    $Python = Join-Path $server '.venv\Scripts\pythonw.exe'
}
if ($Python -notmatch '^(?:[A-Za-z]:[\\/]|\\\\[^\\]+\\[^\\]+)') {
    throw 'Specify the absolute path to pythonw.exe in the prepared bridge environment.'
}
$pythonPath = (Get-Item -LiteralPath $Python).FullName
if ((Split-Path -Leaf $pythonPath) -ine 'pythonw.exe') {
    throw 'Select pythonw.exe from the Python environment used by the bridge.'
}

$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
$taskName = "ImageGen Google AI Mode ${Port} $($identity.User.Value)"
$log = Join-Path $state "relay-$Port.log"
$arguments = '-I -B "{0}" --upstream "{1}" --port {2} --log-file "{3}"' -f $entry, $server, $Port, $log
$action = New-ScheduledTaskAction -Execute $pythonPath -Argument $arguments -WorkingDirectory $state
$principal = New-ScheduledTaskPrincipal -UserId $identity.Name -LogonType Interactive -RunLevel Limited
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $identity.Name
$settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -StartWhenAvailable `
    -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1) -MultipleInstances IgnoreNew `
    -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
$existing = Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue
if ($existing -and $existing.Actions.Arguments -notlike '*run-google-image-relay.py*') {
    throw "A different task already uses the name $taskName."
}
Register-ScheduledTask -TaskName $taskName -Action $action -Principal $principal -Trigger $trigger `
    -Settings $settings -Description 'Loopback bridge for ImageGen and the selected Google browser profile.' -Force | Out-Null
Start-ScheduledTask -TaskName $taskName

$url = "http://127.0.0.1:$Port/health"
$deadline = [DateTime]::UtcNow.AddSeconds(15)
do {
    try {
        $health = Invoke-RestMethod -Uri $url -TimeoutSec 2
        if ($health.status -eq 'ok' -and $null -ne $health.extension_connected) {
            [pscustomobject]@{ TaskName = $taskName; URL = $url; ExtensionConnected = $health.extension_connected; Log = $log }
            return
        }
    } catch {
        Start-Sleep -Milliseconds 400
    }
} while ([DateTime]::UtcNow -lt $deadline)
throw "The local bridge did not respond at $url. See $log and the task result for $taskName."
