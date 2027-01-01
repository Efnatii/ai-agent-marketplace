#Requires -Version 7.0
param(
    [switch]$CompactTools, [switch]$CodexTools, [switch]$Call, [switch]$ListTools,
    [ValidatePattern('^[a-f0-9]{64}$')][string]$ArchiveSha256
)
if ($CompactTools -and $CodexTools) { throw 'Choose one Instant tool profile.' }
if ($Call -and $ListTools) { throw 'Choose either -Call or -ListTools.' }
. (Join-Path $PSScriptRoot 'Bootstrap.ps1')
if ($PSBoundParameters.ContainsKey('ArchiveSha256') -and $ArchiveSha256 -ne $InstantManifest.sha256) {
    throw 'Instant package changed. Reload the Instant MCP configuration before starting this client.'
}
$homePath = $env:INSTANT_INSTALL_ROOT
if (-not $homePath -and $env:INSTANT_PLUGIN_MODE -ne 'offline' -and (Test-Path -LiteralPath $InstantClsid)) {
    $library = (Get-Item -LiteralPath $InstantClsid).GetValue('')
    $suffix = '\local\deployments\kompas-instant\Instant.dll'
    if ($library -is [string] -and $library.EndsWith($suffix,[StringComparison]::OrdinalIgnoreCase)) {
        $homePath = $library.Substring(0,$library.Length-$suffix.Length)
    }
}
# The durable client always runs from the verified, versioned cache. A live
# request takes a separate lease on the deployment for the full transaction.
$binding = Initialize-InstantFiles (Resolve-InstantHome $homePath) -LaunchingMcp
$python = $binding.Python
$options = @('--reference-root', (Join-Path $binding.Root 'local/runtime/kompas-instant'))
if ($env:INSTANT_PLUGIN_MODE -eq 'offline') {
    $options += @('--offline','--offline-reason','forced_offline')
} else {
    $known = Get-InstantBinding
    if ($known) { $python = $known.Python }
    $options += @('--published', $InstantManifest.content)
}
if ($CompactTools) { $options += '--compact-tools' }
if ($CodexTools) { $options += '--codex-tools' }
if ($Call) { $options += '--call' }
if ($ListTools) { $options += '--list-tools' }
& $python -I -B $binding.Launcher mcp @options
exit $LASTEXITCODE
