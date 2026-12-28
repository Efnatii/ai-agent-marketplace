#Requires -Version 7.0
. (Join-Path $PSScriptRoot 'Bootstrap.ps1')
$reason = $null
$binding = Get-InstantBinding -Reason ([ref]$reason)
$options = @()
if (-not $binding) {
    $binding = Initialize-InstantFiles (Resolve-InstantHome $env:INSTANT_INSTALL_ROOT) -LaunchingMcp
    $options = @('--reference-root', (Join-Path $binding.Root 'local/runtime/kompas-instant'),
                 '--offline-reason', $reason)
}
& $binding.Python -I -B $binding.Launcher mcp $binding.Binding @options
exit $LASTEXITCODE
