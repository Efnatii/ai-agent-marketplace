# Windows PowerShell 5.1 and PowerShell 7. Local Node-RED instance for this one Atlas profile.
[CmdletBinding()]
param(
    [ValidateSet('Ensure','Status','Stop')][string]$Action='Ensure',
    [string]$HomePath=(Join-Path $env:USERPROFILE '.memory-atlas'),
    [string]$Resources='',
    [ValidateRange(1024,65535)][int]$Port=18764
)
$ErrorActionPreference='Stop'
$root=[IO.Path]::GetFullPath($HomePath).TrimEnd('\')
if (!$Resources) { $Resources=$root }
$Resources=[IO.Path]::GetFullPath($Resources)
$desk=Join-Path $root 'client\desk'
$runtime=[IO.Path]::GetFullPath($PSScriptRoot)
$red=Join-Path $runtime 'node_modules\node-red\red.js'
$config=Join-Path $runtime 'settings.js'
$endpoint="http://127.0.0.1:$Port"
$pidFile=Join-Path $desk "host-$Port.pid"
$envFile=Join-Path $desk "host-$Port.env"
$utf8=New-Object System.Text.UTF8Encoding($false)
$requests=Join-Path $root ([string]([char]0x417)+[char]0x430+[char]0x43f+[char]0x440+[char]0x43e+[char]0x441+[char]0x44b)
function Get-AtlasInstance {
    if (!(Test-Path -LiteralPath $pidFile -PathType Leaf)) { return }
    $saved=[int][IO.File]::ReadAllText($pidFile)
    if ($saved -le 0) {return}
    $owner=Get-CimInstance -ClassName Win32_Process -Filter "ProcessId=$saved"
    if ($owner -and $owner.Name -eq 'node.exe' -and $owner.CommandLine -and
        $owner.CommandLine.Contains('"' + $red + '"') -and $owner.CommandLine.Contains('"' + $config + '"') -and
        $owner.CommandLine.Contains('--userDir "' + $desk + '"') -and $owner.CommandLine.Contains('--env-file="' + $envFile + '"')) {return $owner}
}
function Get-AtlasHealth {
    $client=New-Object Net.WebClient
    try {
        $client.Proxy=$null
        $client.Headers.Add('Content-Type','application/json')
        $client.Headers.Add('X-Atlas-Client','1')
        $client.Encoding=[Text.Encoding]::UTF8
        $info=$client.UploadString("$endpoint/api/info",'POST','{}') | ConvertFrom-Json
        if ($info.version -and $info.projects.current) {return $info}
    } catch {return} finally {$client.Dispose()}
}
function Write-AtlasStatus($info,$number) {
    [PSCustomObject]@{running=[bool]$info;pid=$number;address="$endpoint/";version=$info.version;cards=$info.cards;vectors=$info.vectors;active=$info.running;waiting=$info.waiting} | ConvertTo-Json -Compress
}
$mutex=New-Object Threading.Mutex($false,"Local\Atlas-Canvas-$Port")
$held=$false
try {
    try {$held=$mutex.WaitOne(23000)} catch [Threading.AbandonedMutexException] {$held=$true}
    if (!$held) {throw 'Another Atlas startup has not finished.'}
    $owner=Get-AtlasInstance
    if ($owner) {
        $info=Get-AtlasHealth
        if ($Action -eq 'Stop') {
            if ($info.running -or $info.waiting) {throw 'Finish or cancel active queries before stopping Atlas.'}
            Stop-Process -Id $owner.ProcessId -ErrorAction Stop
            Wait-Process -Id $owner.ProcessId -Timeout 10 -ErrorAction SilentlyContinue
            if (Get-AtlasInstance) {throw 'The Atlas instance did not stop.'}
            Write-AtlasStatus $null $null
            return
        }
        if ($Action -eq 'Ensure' -and !$info) {throw 'Atlas process exists but the loopback endpoint did not answer.'}
        Write-AtlasStatus $info $owner.ProcessId
        return
    }
    if ($Action -ne 'Ensure') {Write-AtlasStatus $null $null; return}
    foreach ($path in @($red,$config,(Join-Path $root 'client\query\Taskfile.yml'),(Join-Path $Resources 'bin\task.exe'))) {
        if (!(Test-Path -LiteralPath $path -PathType Leaf)) {throw "Atlas component not found $path"}
    }
    $node=(Get-Command node.exe -CommandType Application | Select-Object -First 1).Source
    if (Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue) {throw "Port $Port is already in use."}
    foreach ($dir in @($desk,$requests)) {
        $existing=[IO.Directory]::CreateDirectory($dir)
        if (($existing.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) {throw 'Unexpected link in workspace path.'}
    }
    $vars=@("ATLAS_PORT=$Port","ATLAS_PROFILE=$root","ATLAS_BIN=$Resources\bin","ATLAS_MODELS=$Resources\models","USERPROFILE=$env:USERPROFILE","LOCALAPPDATA=$env:LOCALAPPDATA","APPDATA=$env:APPDATA")
    $codex=Get-Command codex.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($codex -and (Test-Path -LiteralPath $codex.Source -PathType Leaf)) { $vars+="ATLAS_CODEX_EXE=$($codex.Source)" }
    if ($vars -match "[\r\n]") {throw 'Unexpected characters in home path.'}
    [IO.File]::WriteAllLines($envFile,[string[]]$vars,$utf8)
    $arguments='"'+$node+'" --env-file="'+$envFile+'" --permission --allow-child-process --allow-fs-read=* "--allow-fs-write='+$desk+'" "--allow-fs-write='+$requests+'" "'+$red+'" --userDir "'+$desk+'" --settings "'+$config+'"'
    # The listener outlives the short CLI and is not registered at logon.
    $start=New-CimInstance -ClassName Win32_ProcessStartup -ClientOnly -Property @{ShowWindow=[uint16]0}
    $result=Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{CommandLine=$arguments;CurrentDirectory=$runtime;ProcessStartupInformation=$start}
    if ($result.ReturnValue -ne 0) {throw "Cannot start Node-RED. Windows returned $($result.ReturnValue)."}
    [IO.File]::WriteAllText($pidFile,[string]$result.ProcessId,$utf8)
    for ($i=0;$i -lt 60;$i++) {
        Start-Sleep -Milliseconds 250
        if (!(Get-Process -Id $result.ProcessId -ErrorAction SilentlyContinue)) {break}
        $info=Get-AtlasHealth
        if ($info -and (Get-AtlasInstance)) {Write-AtlasStatus $info $result.ProcessId;return}
    }
    throw "Atlas did not start on $endpoint. Check Node.js, dependencies and the client profile."
} finally {
    if ($held) {[void]$mutex.ReleaseMutex()}
    $mutex.Dispose()
}
