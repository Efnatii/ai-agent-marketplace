#Requires -Version 7.0
. (Join-Path $PSScriptRoot 'Bootstrap.ps1')
$binding = Get-InstantBinding
$options = @()
if (-not $binding) {
    $binding = Initialize-InstantFiles (Resolve-InstantHome $env:INSTANT_INSTALL_ROOT) -LaunchingMcp
    $options = @('--reference-root', (Join-Path $binding.Root 'local/runtime/kompas-instant'))
}
& $binding.Python -I -B $binding.Launcher mcp $binding.Binding @options
exit $LASTEXITCODE
