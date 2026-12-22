$ErrorActionPreference = 'Stop'
function Invoke-Machine([object[]]$Case) {
    $left = [System.Collections.Generic.Stack[string]]::new()
    $right = [System.Collections.Generic.Stack[string]]::new()
    $word = [string]$Case[1]
    $rules = $programs[[int]$Case[0]]
    $position = $steps = 0
    $state = 'a'
    $symbol = if ($word.Length) { [string]$word[0] } else { '_' }
    for ($i=$word.Length-1; $i -ge 1; $i--) { $right.Push([string]$word[$i]) }
    while ($true) {
        $row = $null
        foreach ($rule in $rules) {
            if ($rule[0] -ceq $state -and $rule[1] -ceq $symbol) { $row = $rule; break }
        }
        if ($null -eq $row -or $steps -eq $Case[2]) { break }
        if ($row[3] -eq 1) {
            $left.Push($row[2])
            $symbol = if ($right.Count) { $right.Pop() } else { '_' }
        } else {
            $right.Push($row[2])
            $symbol = if ($left.Count) { $left.Pop() } else { '_' }
        }
        $position += [int]$row[3]
        $state = $row[4]
        $steps++
    }
    $status = if ($null -eq $row) { 'halt' } else { 'limit' }
    $result = @($state,$position,$steps,$status)
    $prefix = $left.ToArray()
    [Array]::Reverse($prefix)
    $tape = @($prefix) + @($symbol) + $right.ToArray()
    for ($i=0; $i -lt $tape.Count; $i++) {
        if ($tape[$i] -cne '_') { $result += ('{0}{1}' -f ($position-$prefix.Length+$i),$tape[$i]) }
    }
    return $result -join ','
}
$lines = foreach ($case in $corpus) { Invoke-Machine -Case $case }
[Console]::WriteLine(($lines -join [Environment]::NewLine))
