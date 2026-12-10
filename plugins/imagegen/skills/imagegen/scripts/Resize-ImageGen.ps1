[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)] [string] $Source,
    [Parameter(Mandatory = $true)] [string] $Out,
    [ValidateRange(1, 32767)] [int] $Width,
    [ValidateRange(1, 32767)] [int] $Height,
    [ValidatePattern('^\d+,\d+,\d+,\d+$')] [string] $Crop
)

$ErrorActionPreference = 'Stop'
$sourcePath = (Get-Item -LiteralPath $Source).FullName
$destination = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Out)
$extension = [IO.Path]::GetExtension($destination).ToLowerInvariant()
if ($extension -notin '.png', '.jpg', '.jpeg') {
    throw 'The output must be PNG or JPEG.'
}
if (Test-Path -LiteralPath $destination) {
    throw 'Use a new output filename. Existing files are preserved.'
}

Add-Type -AssemblyName System.Drawing
$image = [Drawing.Image]::FromFile($sourcePath)
$bitmap = $null
$graphics = $null
$temporary = $null
try {
    $region = [Drawing.Rectangle]::new(0, 0, $image.Width, $image.Height)
    if ($Crop) {
        $x, $y, $cropWidth, $cropHeight = $Crop.Split(',') | ForEach-Object { [int] $_ }
        if ($cropWidth -lt 1 -or $cropHeight -lt 1 -or
            $x -gt ($image.Width - $cropWidth) -or $y -gt ($image.Height - $cropHeight)) {
            throw 'The crop must be a nonempty rectangle within the source image.'
        }
        $region = [Drawing.Rectangle]::new($x, $y, $cropWidth, $cropHeight)
    }
    $scale = 1.0
    if ($Width -and $Height) {
        $scale = [Math]::Min($Width / $region.Width, $Height / $region.Height)
    } elseif ($Width) {
        $scale = $Width / $region.Width
    } elseif ($Height) {
        $scale = $Height / $region.Height
    }
    $outputWidth = [Math]::Max(1, [int] [Math]::Round($region.Width * $scale))
    $outputHeight = [Math]::Max(1, [int] [Math]::Round($region.Height * $scale))
    $bitmap = [Drawing.Bitmap]::new($outputWidth, $outputHeight)
    $graphics = [Drawing.Graphics]::FromImage($bitmap)
    $graphics.InterpolationMode = [Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
    $format = [Drawing.Imaging.ImageFormat]::Png
    if ($extension -ne '.png') {
        $graphics.Clear([Drawing.Color]::White)
        $format = [Drawing.Imaging.ImageFormat]::Jpeg
    }
    $bounds = [Drawing.Rectangle]::new(0, 0, $outputWidth, $outputHeight)
    $graphics.DrawImage($image, $bounds, $region, [Drawing.GraphicsUnit]::Pixel)
    $parent = [IO.Path]::GetDirectoryName($destination)
    [IO.Directory]::CreateDirectory($parent) | Out-Null
    $temporary = [IO.Path]::Combine($parent, [Guid]::NewGuid().ToString('N') + '.tmp')
    $bitmap.Save($temporary, $format)
    [IO.File]::Move($temporary, $destination)
    Write-Output $destination
} finally {
    if ($graphics) { $graphics.Dispose() }
    if ($bitmap) { $bitmap.Dispose() }
    $image.Dispose()
    if ($temporary -and [IO.File]::Exists($temporary)) { [IO.File]::Delete($temporary) }
}
