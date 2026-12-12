function Find-ImageGenPython {
    if ($env:IMAGEGEN_PYTHON) {
        return $env:IMAGEGEN_PYTHON
    }
    $codexDirectory = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $HOME '.codex' }
    $managed = Join-Path $codexDirectory 'imagegen/venv'
    if (Test-Path -LiteralPath (Join-Path $codexDirectory 'imagegen/settings.json') -PathType Leaf) {
        $relative = if ([Environment]::OSVersion.Platform -eq [PlatformID]::Win32NT) { 'Scripts/python.exe' } else { 'bin/python' }
        $interpreter = Join-Path $managed $relative
        if (Test-Path -LiteralPath $interpreter -PathType Leaf) { return $interpreter }
    }
    if ([Environment]::OSVersion.Platform -ne [PlatformID]::Win32NT) {
        return 'python3'
    }
    $architecture = @{
        X64 = 'AMD64'
        Arm64 = 'ARM64'
    }[[string][System.Runtime.InteropServices.RuntimeInformation]::OSArchitecture]
    if ($architecture) {
        $scriptDirectory = Split-Path -Parent $MyInvocation.MyCommand.ScriptBlock.File
        $runtime = Join-Path $scriptDirectory "..\runtime\$architecture\python.exe"
        if (Test-Path -LiteralPath $runtime -PathType Leaf) {
            return (Get-Item -LiteralPath $runtime).FullName
        }
    }
    return 'python.exe'
}
