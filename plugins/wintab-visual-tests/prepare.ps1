# Windows PowerShell 5.1. Install only the embedded interpreter into the current user's LocalAppData.
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$folder = Join-Path $env:LOCALAPPDATA 'WinTabVisualTests\runtime'
$dest = Join-Path $folder 'py31411'
$guard = $null
$stage = $null
try {
    if (-not [Environment]::Is64BitProcess -or [Runtime.InteropServices.RuntimeInformation]::OSArchitecture -ne 'X64') {
        throw 'WinTab requires 64-bit Windows 11 on x64.'
    }
    $entry = (Get-Content -Raw -LiteralPath (Join-Path $PSScriptRoot 'windows.lock.json') | ConvertFrom-Json).python
    if ($entry.url -ne 'https://www.python.org/ftp/python/3.14.11/python-3.14.11-embed-amd64.zip' -or
        $entry.sha256 -ne '52b9775fe08eb7344068fb2ea161482cd78fdccbbe921603271cd60aaaec5964') {
        throw 'The Python version in windows.lock.json does not match this launcher. Reinstall the plugin.'
    }
    [void][IO.Directory]::CreateDirectory($folder)
    $limit = [DateTime]::UtcNow.AddSeconds(130)
    while (-not $guard) {
        try {
            $guard = [IO.File]::Open((Join-Path $folder 'py31411.lock'), 'OpenOrCreate', 'ReadWrite', 'None')
        } catch [IO.IOException] {
            if ([DateTime]::UtcNow -gt $limit) { throw 'Another WinTab setup is still running.' }
            Start-Sleep -Milliseconds 250
        }
    }
    if ((Test-Path -LiteralPath (Join-Path $dest 'ready')) -and (Test-Path -LiteralPath (Join-Path $dest 'python.exe'))) {
        return
    }
    if (Test-Path -LiteralPath $dest) { throw "Incomplete WinTab runtime at $dest. Rename that directory after closing its tests, then run wintab.cmd check." }
    $stage = Join-Path $folder ('setup-' + [Guid]::NewGuid().ToString('N'))
    [void][IO.Directory]::CreateDirectory($stage)
    $zip = Join-Path $stage 'python.zip'
    $unpack = Join-Path $stage 'python'
    if ($env:MODE -eq 'check') {
        [Console]::Out.WriteLine('WinTab: downloading Python 3.14.11 from www.python.org for this user.')
    }
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    Invoke-WebRequest -UseBasicParsing -Uri $entry.url -OutFile $zip -TimeoutSec 100
    if ((Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash -ne $entry.sha256) { throw 'Python SHA-256 mismatch.' }
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    [IO.Compression.ZipFile]::ExtractToDirectory($zip, $unpack)
    [IO.File]::WriteAllText((Join-Path $unpack 'ready'), $entry.sha256)
    [IO.Directory]::Move($unpack, $dest)
} catch {
    [Console]::Error.WriteLine("WinTab setup failed. Check www.python.org access and LocalAppData permissions. " + $_.Exception.Message)
    exit 1
} finally {
    if ($guard) { $guard.Dispose() }
    if ($stage -and [IO.Directory]::Exists($stage)) {
        $resolved = (Resolve-Path -LiteralPath $stage).ProviderPath
        if ([IO.Path]::GetDirectoryName($resolved) -eq [IO.Path]::GetFullPath($folder) -and
            [IO.Path]::GetFileName($resolved) -match '^setup-[0-9a-f]{32}$') {
            Remove-Item -LiteralPath $resolved -Recurse -Force
        }
    }
}
