#Requires -Version 7.0
# No setup or registry writes from the stdio entry point.
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
if (-not $IsWindows -or -not [Environment]::Is64BitProcess) { throw 'Нужна Windows x64 и PowerShell 7 x64.' }
$InstantManifest = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'payload/manifest.json') -Encoding utf8 -Raw | ConvertFrom-Json -AsHashtable
$InstantClsid = 'HKCU:\Software\Classes\CLSID\{672B97AB-7D77-442D-A8F6-0B3E8AB80D8F}\InprocServer32'
$InstantSettings = 'HKCU:\Software\EGACI\KompasInstant'

function Resolve-InstantHome([string]$Requested) {
    if (-not $Requested) { $Requested = Join-Path ([Environment]::GetFolderPath('UserProfile')) '.instant-kompas' }
    if (-not [IO.Path]::IsPathFullyQualified($Requested)) { throw 'Укажите абсолютный путь через -InstallRoot.' }
    $full = [IO.Path]::GetFullPath($Requested).TrimEnd('\')
    if ($full.Length -lt 4 -or $full.StartsWith('\\') -or $full -eq $PSScriptRoot -or
        $full.StartsWith($PSScriptRoot + '\', [StringComparison]::OrdinalIgnoreCase)) {
        throw 'Укажите постоянную локальную папку вне кэша плагина.'
    }
    return $full
}

function Assert-InstantHash([string]$Path, [string]$Expected) {
    if ($Expected -notmatch '^[0-9a-f]{64}$' -or -not [IO.File]::Exists($Path) -or
        ([IO.File]::GetAttributes($Path) -band [IO.FileAttributes]::ReparsePoint)) { throw "Не найден файл поставки $Path" }
    $stream = [IO.File]::Open($Path, [IO.FileMode]::Open, [IO.FileAccess]::Read, [IO.FileShare]::ReadWrite)
    try { $actual = [Convert]::ToHexString([Security.Cryptography.SHA256]::HashData($stream)) }
    finally { $stream.Dispose() }
    if ($actual -ine $Expected) { throw "Файл изменился после сборки. Проверьте $Path" }
}

function Get-InstantBinding([ref]$Reason) {
    # Keep the no-argument contract for Setup-Instant. Only pass stable reason
    # codes to stdio. Registry values, filenames and exceptions stay local.
    if ($null -ne $Reason) { $Reason.Value = 'forced_offline' }
    if ($env:INSTANT_PLUGIN_MODE -eq 'offline') { return }
    if ($null -ne $Reason) { $Reason.Value = 'not_registered' }
    if (-not (Test-Path -LiteralPath $InstantClsid)) { return }
    if ($null -ne $Reason) { $Reason.Value = 'invalid_registration' }
    $dll = (Get-Item -LiteralPath $InstantClsid).GetValue('')
    if (-not $dll -or -not [IO.Path]::IsPathFullyQualified($dll) -or [IO.Path]::GetFileName($dll) -ine 'Instant.dll' -or
        -not (Test-Path -LiteralPath $InstantSettings)) { return }
    $settings = Get-Item -LiteralPath $InstantSettings
    $pipe = $settings.GetValue('Pipe')
    $storage = $settings.GetValue('WebViewStorage')
    if (-not $storage -or -not [IO.Path]::IsPathFullyQualified($storage) -or
        $pipe -cnotmatch '^\\\\\.\\pipe\\EGACI\.KompasInstant\.[0-9a-f]{20}$') { return }
    if ($null -ne $Reason) { $Reason.Value = 'missing_runtime' }
    $python = $settings.GetValue('Python')
    if (-not $python -or -not [IO.Path]::IsPathFullyQualified($python) -or
        [IO.Path]::GetFileName($python) -ine 'python.exe' -or -not [IO.File]::Exists($python)) { return }
    $base = [IO.Path]::GetDirectoryName($dll)
    if ($null -ne $Reason) { $Reason.Value = 'bundle_mismatch' }
    try {
        foreach ($entry in $InstantManifest.bundle.GetEnumerator()) {
            Assert-InstantHash (Join-Path $base $entry.Key) $entry.Value
        }
    } catch { return }
    if ($null -ne $Reason) { $Reason.Value = 'registered' }
    [pscustomobject]@{Python=$python; Launcher=(Join-Path $base 'service/launch.py'); Binding='--registered'}
}

function Get-InstantInstallMutexName([string]$Root) {
    # Two versions can share the same Python directory. Independent installations
    # never publish files to one another, even when their archives are identical.
    $path = [IO.Path]::GetFullPath($Root).TrimEnd('\').ToUpperInvariant()
    $bytes = [Text.Encoding]::UTF8.GetBytes($path)
    $key = [Convert]::ToHexString([Security.Cryptography.SHA256]::HashData($bytes))
    return "Local\Instant.Install.$key"
}

function Initialize-InstantFiles([string]$Root, [switch]$LaunchingMcp) {
    $asset = $InstantManifest.archive
    if ($asset -notmatch '^Instant-AI-agentic-KOMPAS-3D-MCP-[0-9]+\.[0-9]+\.[0-9]+-win-x64\.zip$') {
        throw 'Неверное имя поставки Instant.'
    }
    $archive = Join-Path $PSScriptRoot "payload/$asset"
    $hash = $InstantManifest.sha256
    Assert-InstantHash $archive $hash
    $cache = Join-Path $Root 'local/cache/kompas-instant'
    $id = $hash.Substring(0,16)
    $destination = Join-Path $cache $id
    $mutex = [Threading.Mutex]::new($false,(Get-InstantInstallMutexName $Root))
    $held = $false
    try {
        try { $held = $mutex.WaitOne(120000) } catch [Threading.AbandonedMutexException] { $held=$true }
        if (-not $held) { throw 'Другая проверка поставки ещё не завершена.' }
        $null = [IO.Directory]::CreateDirectory($cache)
        $folder = Get-Item -LiteralPath $cache
        while ($folder) {
            if ($folder.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw 'Выберите локальную папку без перенаправления.' }
            if ($folder.FullName -ieq $Root) { break }
            $folder=$folder.Parent
        }
        if (-not [IO.Directory]::Exists($destination)) {
            $stage = Join-Path $cache ('.unpack-' + [guid]::NewGuid().ToString('N'))
            try {
                [IO.Compression.ZipFile]::ExtractToDirectory($archive,$stage)
                Assert-InstantHash (Join-Path $stage 'manifest.json') $InstantManifest.content
                [IO.Directory]::Move($stage,$destination)
            } finally {
                if ([IO.Directory]::Exists($stage) -and [IO.Directory]::GetParent($stage).FullName -ieq $cache -and
                    [IO.Path]::GetFileName($stage) -match '^\.unpack-[a-f0-9]{32}$' -and
                    -not ([IO.File]::GetAttributes($stage) -band [IO.FileAttributes]::ReparsePoint)) {
                    Remove-Item -LiteralPath $stage -Recurse -Force
                }
            }
        }
        if ([IO.File]::GetAttributes($destination) -band [IO.FileAttributes]::ReparsePoint) { throw 'Неверная папка поставки.' }
        Assert-InstantHash (Join-Path $destination 'manifest.json') $InstantManifest.content
        $setup = Join-Path $destination 'Setup-Instant.ps1'
        Assert-InstantHash $setup $InstantManifest.setup
        # Directories appear by atomic rename after staging. Only the first
        # installer has to hold the lock while Setup publishes Python. Warm
        # readers still verify every file before launching the interpreter.
        $contents = Get-Content -LiteralPath (Join-Path $destination 'manifest.json') -Raw -Encoding utf8 |
            ConvertFrom-Json -AsHashtable
        $pythonHash = $contents.files['python.zip']
        if ($pythonHash -notmatch '^[0-9a-f]{64}$') { throw 'Не указан проверяемый архив Python.' }
        $runtime = Join-Path $Root ('local/runtime/kompas-instant/python/' + $pythonHash.Substring(0,16))
        if ([IO.Directory]::Exists($runtime)) {
            $mutex.ReleaseMutex()
            $held = $false
        }
        $verified = & $setup -VerifyOnly -Client Stdio -RuntimeHome $Root -LaunchingMcp:$LaunchingMcp
        if ($verified.Version -ne $InstantManifest.version -or -not $verified.Python) { throw 'Установка не прошла проверку.' }
        [pscustomobject]@{Root=$Root; Bundle=$destination; Version=$verified.Version; Python=$verified.Python
                          Launcher=(Join-Path $destination 'package/service/launch.py'); Binding='--offline'}
    } finally {
        if ($held) { $mutex.ReleaseMutex() }
        $mutex.Dispose()
    }
}
