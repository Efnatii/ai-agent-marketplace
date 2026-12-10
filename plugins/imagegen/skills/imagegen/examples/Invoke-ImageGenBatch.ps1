param(
    [Parameter(Mandatory)] [string] $PromptDirectory,
    [Parameter(Mandatory)] [string] $OutputDirectory,
    [string] $Config,
    [string[]] $Reference = @()
)

$ErrorActionPreference = 'Stop'
$runner = Join-Path $PSScriptRoot '../scripts/imagegen.ps1'
$prompts = @(Get-ChildItem -LiteralPath $PromptDirectory -File -Filter '*.txt' | Sort-Object Name)
if ($prompts.Count -eq 0) {
    throw "No UTF-8 prompt files found in $PromptDirectory."
}

foreach ($prompt in $prompts) {
    $output = Join-Path $OutputDirectory ($prompt.BaseName + '.png')
    $command = @('generate', '--prompt-file', $prompt.FullName, '--out', $output)
    if ($Config) { $command += @('--config', $Config) }
    foreach ($image in $Reference) { $command += @('--reference', $image) }
    & $runner @command
    if ($LASTEXITCODE -ne 0) {
        throw "Image generation failed for $($prompt.Name) with exit code $LASTEXITCODE."
    }
}
