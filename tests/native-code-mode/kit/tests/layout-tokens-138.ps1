param([Parameter(Mandatory=$true)][string]$File)
$ErrorActionPreference = 'Stop'
$cases = ([IO.File]::ReadAllText($File) | ConvertFrom-Json).items | Where-Object language -eq 'powershell'
function Get-TokenSequence([string]$Source) {
    $tokens = $null
    $syntaxErrors = $null
    $ast = [System.Management.Automation.Language.Parser]::ParseInput($Source,[ref]$tokens,[ref]$syntaxErrors)
    if ($syntaxErrors.Count) { throw $syntaxErrors[0].Message }
    $types = $ast.FindAll({param($item) $true},$true) | ForEach-Object {$_.GetType().Name}
    $parts = $tokens | Where-Object Kind -NotIn @('NewLine','EndOfInput') | ForEach-Object {$_.Kind.ToString() + '#' + $_.Text}
    return ($types -join ',') + '::' + ($parts -join ' ')
}
$results = foreach ($row in $cases) {
    $original = Get-TokenSequence $row.source
    $shown = Get-TokenSequence $row.text
    [pscustomobject]@{id=$row.id;ok=($original -ceq $shown)}
}
ConvertTo-Json -InputObject @($results) -Compress
