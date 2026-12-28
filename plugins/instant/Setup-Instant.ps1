#Requires -Version 7.0
[CmdletBinding(SupportsShouldProcess)]
param(
    [string]$InstallRoot = $env:INSTANT_INSTALL_ROOT,
    [string]$KompasKit = (Join-Path $env:APPDATA 'ASCON/KOMPAS-3D/24/KOMPAS.kit.config'),
    [string]$KnowledgeDatabase,
    [string]$ProjectDatabase,
    [switch]$VerifyOnly
)
. (Join-Path $PSScriptRoot 'Bootstrap.ps1')
. (Join-Path $PSScriptRoot 'Reference.ps1')
if (-not $VerifyOnly -and $env:INSTANT_PLUGIN_MODE -eq 'offline') {
    throw 'В автономной проверке доступен только -VerifyOnly.'
}
$root = Resolve-InstantHome $InstallRoot
if (-not $VerifyOnly -and (Test-Path -LiteralPath $InstantClsid)) {
    $library = (Get-Item -LiteralPath $InstantClsid).GetValue('')
    $suffix = '\local\deployments\kompas-instant\Instant.dll'
    if (-not $library -or -not $library.EndsWith($suffix,[StringComparison]::OrdinalIgnoreCase)) {
        throw 'Обнаружена неизвестная регистрация панели. Проверьте путь до существующей установки.'
    }
    $existing = $library.Substring(0,$library.Length-$suffix.Length)
    if ($InstallRoot -and $existing -ine $root) { throw "Обновление доступно по прежнему пути $existing" }
    $root = Resolve-InstantHome $existing
}
$verified = Initialize-InstantFiles $root
$source = $projects = $null
if ($KnowledgeDatabase) {
    $source = Test-InstantKnowledgeSource $verified.Python $KnowledgeDatabase
}
if ($ProjectDatabase) {
    $projects = Test-InstantKnowledgeSource $verified.Python $ProjectDatabase -Project
}
if ($VerifyOnly) { return $verified }
if (-not $PSCmdlet.ShouldProcess($root,'Обновить панель Instant и сохранить чаты')) { return }
$installer = Join-Path $verified.Bundle 'capabilities/kompas-instant/Install-Instant.ps1'
$result = & $installer -Bundle (Join-Path $verified.Bundle 'package') -InstallRoot $root -Python $verified.Python -KompasKit $KompasKit -StopIdleService -Confirm:$false
if (-not (Get-InstantBinding)) { throw 'После установки не совпадают файлы зарегистрированной панели и плагина.' }
Set-InstantKnowledgeSource $root $source $projects
[pscustomobject]@{
    Version = $verified.Version
    Application = $result.Installed
    Reference = $result.Reference
    Backup = $result.Backup
    KitBackup = $result.KompasKit.Backup
    Next = 'Проверьте installation_status. Если версия клиента устарела, переподключите Instant. Откройте Instant в меню КОМПАС.'
}
