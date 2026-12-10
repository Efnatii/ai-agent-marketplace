. (Join-Path $PSScriptRoot 'Find-ImageGenPython.ps1')
$python = Find-ImageGenPython
$runner = Join-Path $PSScriptRoot 'proxy_image.py'
# Preserve the boundaries of arguments, including quotes and newlines.
$argumentFile = [System.IO.Path]::GetTempFileName()
try {
    $json = ConvertTo-Json -InputObject @($args | ForEach-Object { [string] $_ }) -Compress
    [System.IO.File]::WriteAllText($argumentFile, $json, [System.Text.UTF8Encoding]::new($false))
    & $python -B $runner --argv-file $argumentFile
    $exitCode = $LASTEXITCODE
} finally {
    [System.IO.File]::Delete($argumentFile)
}
exit $exitCode
