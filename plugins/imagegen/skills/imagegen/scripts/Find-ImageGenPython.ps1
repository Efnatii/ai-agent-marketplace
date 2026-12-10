function Find-ImageGenPython {
    if ($env:IMAGEGEN_PYTHON) {
        return $env:IMAGEGEN_PYTHON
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
