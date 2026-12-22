import { spawn } from 'node:child_process';
import { mkdir, open, readFile, stat, unlink } from 'node:fs/promises';
import { basename, dirname, isAbsolute, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = dirname(fileURLToPath(import.meta.url));
const manifest = JSON.parse(await readFile(join(root, 'runtimes.json'), 'utf8'));
if (manifest.schemaVersion !== 1) throw Error('Не поддерживается версия runtimes.json.');

const cache = name => join(root, 'cache', name);
const python = join(root, 'python', 'Scripts', 'python.exe');
const modules = join(root, 'powershell', 'Modules');
const supported = ['node', 'bun', 'python', 'powershell'];
const [action, language, spec, version, repository = 'PSGallery', ...extra] = process.argv.slice(2);

function powershellCommand(source, variables) {
  const psCache = cache('psresource');
  const script = [
    '[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)',
    "$ErrorActionPreference = 'Stop'",
    source,
  ].join('\n');
  return {
    executable: manifest.psInstaller,
    args: ['-NoProfile', '-NonInteractive', '-Command', script],
    env: { ...process.env, CODEX_NATIVE_PS_MODULES: modules, CODEX_NATIVE_PS_CACHE: psCache, ...variables },
    extraDirectories: [modules, psCache],
  };
}

const localPowerShellPackage = String.raw`
$stage = Join-Path $env:CODEX_NATIVE_PS_CACHE ([Guid]::NewGuid().ToString('N'))
try {
  $zip = [IO.Compression.ZipFile]::OpenRead($env:CODEX_NATIVE_PS_PACKAGE)
  try {
    foreach ($entry in $zip.Entries) {
      if ($entry.FullName -match '[:\\]' -or $entry.FullName -match '(^|/)\.\.?(/|$)') {
        throw "Недопустимый путь в архиве модуля PowerShell."
      }
    }
    [IO.Compression.ZipFileExtensions]::ExtractToDirectory($zip, $stage)
  } finally {
    $zip.Dispose()
  }
  $specs = @(Get-ChildItem -LiteralPath $stage -File -Filter '*.nuspec')
  if ($specs.Count -ne 1) { throw "В архиве нужен один файл .nuspec." }
  $reader = [Xml.XmlReader]::Create($specs[0].FullName)
  try {
    $spec = [Xml.XmlDocument]::new()
    $spec.Load($reader)
  } finally {
    $reader.Dispose()
  }
  $name = [string]$spec.package.metadata.id
  $packageVersion = [string]$spec.package.metadata.version
  if ($name -notmatch '^[\w][\w.-]*[\w-]$|^\w$' -or
      $packageVersion -notmatch '^\d+(?:\.\d+){1,3}(?:[-+][\w.+-]+)?$') {
    throw "В .nuspec отсутствует корректное имя или версия модуля."
  }
  if ($spec.package.metadata.requireLicenseAcceptance -eq 'true') {
    throw "Для этого пакета требуется принять лицензию через менеджер репозитория."
  }
  $moduleFile = Join-Path $stage ($name + '.psd1')
  $module = Import-PowerShellDataFile -LiteralPath $moduleFile
  $moduleVersion = [version]$module.ModuleVersion
  if ($null -eq $moduleVersion -or $moduleVersion -ne [version]($packageVersion -split '[-+]', 2)[0]) {
    throw "Версия в манифесте модуля не совпадает с версией пакета."
  }
  foreach ($nameInPackage in @('_rels', 'package')) {
    $folder = Join-Path $stage $nameInPackage
    if ([IO.Directory]::Exists($folder)) { [IO.Directory]::Delete($folder, $true) }
  }
  foreach ($metadata in @('[Content_Types].xml', '.signature.p7s', $specs[0].Name)) {
    [IO.File]::Delete((Join-Path $stage $metadata))
  }
  $parent = Join-Path $env:CODEX_NATIVE_PS_MODULES $name
  $destination = Join-Path $parent $moduleVersion.ToString()
  if (Test-Path -LiteralPath $destination) { throw "Эта версия модуля уже установлена." }
  [void][IO.Directory]::CreateDirectory($parent)
  [IO.Directory]::Move($stage, $destination)
  "$name $packageVersion"
} finally {
  if ([IO.Directory]::Exists($stage)) { [IO.Directory]::Delete($stage, $true) }
}
`;

function command() {
  const local = isAbsolute(spec);
  if (language === 'node' || language === 'bun') {
    if (version || (local ? !/\.tgz$/i.test(spec) : !/^(?:@[\w.-]+\/)?\w[\w.-]*(?:@[\w.^~*+-]+)?$/.test(spec))) {
      throw Error('Укажите имя npm-пакета с необязательной версией или абсолютный путь к .tgz.');
    }
    const npm = basename(manifest.npm).toLowerCase() === 'npm.cmd'
      ? join(dirname(manifest.npm), 'node_modules', 'npm', 'bin', 'npm-cli.js')
      : manifest.npm;
    return {
      executable: manifest.node,
      args: [npm, 'install', '--ignore-scripts', '--save-exact', '--no-audit', '--no-fund',
        '--cache', cache('npm'), ...(local ? ['--offline'] : []), '--', spec],
    };
  }
  if (language === 'python') {
    if (version || (local ? !/\.whl$/i.test(spec) : !/^\w[\w.-]*(?:==[\w.*+-]+)?$/.test(spec))) {
      throw Error('Укажите имя пакета Python с необязательной версией или абсолютный путь к .whl.');
    }
    return {
      executable: python,
      args: ['-m', 'pip', '--require-virtualenv', 'install', '--no-input', '--disable-pip-version-check',
        '--cache-dir', cache('pip'), ...(local ? ['--no-index', '--find-links', dirname(spec)] : []), '--', spec],
    };
  }
  if (local) {
    if (version || !/\.nupkg$/i.test(spec)) throw Error('Укажите абсолютный путь к пакету PowerShell .nupkg.');
    return powershellCommand(localPowerShellPackage, {CODEX_NATIVE_PS_PACKAGE: spec});
  }
  if (!/^[\w][\w.-]*$/.test(spec) || (version && !/^\d[\w.+-]*$/.test(version)) || !repository.trim()) {
    throw Error('Укажите имя модуля PowerShell, при необходимости версию и имя зарегистрированного репозитория.');
  }
  const ps = [
    'Import-Module -Name $env:CODEX_NATIVE_PS_MANAGER',
    '$target = @{ Name = $env:CODEX_NATIVE_PS_NAME; Path = $env:CODEX_NATIVE_PS_MODULES; TemporaryPath = $env:CODEX_NATIVE_PS_CACHE; Repository = $env:CODEX_NATIVE_PS_REPOSITORY; TrustRepository = $true; PassThru = $true }',
    'if ($env:CODEX_NATIVE_PS_VERSION) { $target.Version = $env:CODEX_NATIVE_PS_VERSION }',
    '$saved = Save-PSResource @target',
    "if (-not $saved) { throw 'No module was saved.' }",
    "$saved | ForEach-Object { $_.Name + ' ' + $_.Version }",
  ].join('\n');
  return powershellCommand(ps, {CODEX_NATIVE_PS_MANAGER: manifest.psResourceGet, CODEX_NATIVE_PS_NAME: spec,
    CODEX_NATIVE_PS_REPOSITORY: repository, CODEX_NATIVE_PS_VERSION: version ?? ''});
}

if (action === 'status' && !language) {
  console.log([
    'Каталог Native: ' + root,
    'Node.js / npm: ' + join(root, 'node', 'node_modules'),
    'Bun / npm: ' + join(root, 'bun', 'node_modules'),
    'Python / pip: ' + python,
    'PowerShell: ' + modules,
    'Кэш: ' + join(root, 'cache'),
  ].join('\n'));
} else if (action === 'add' && supported.includes(language) && spec && !extra.length) {
  const { executable, args, env = process.env, extraDirectories = [] } = command();
  if (typeof executable !== 'string' || !isAbsolute(executable) || !(await stat(executable)).isFile()) {
    throw Error('В runtimes.json отсутствует доступный исполняемый файл установщика.');
  }
  const cwd = join(root, language);
  await Promise.all([cwd, ...extraDirectories].map(directory => mkdir(directory, { recursive: true })));
  const lockPath = join(cwd, '.install.lock');
  const lock = await open(lockPath, 'wx').catch(error => {
    if (error.code === 'EEXIST') throw Error('Установка этой среды уже запущена. Файл блокировки: ' + lockPath);
    throw error;
  });
  try {
    await lock.writeFile(String(process.pid));
    const child = spawn(executable, args, { cwd, env, shell: false, windowsHide: true, stdio: 'inherit' });
    process.exitCode = await new Promise((resolve, reject) => {
      child.once('error', reject);
      child.once('close', (code, signal) => resolve(signal ? 1 : code ?? 1));
    });
  } finally {
    await lock.close();
    await unlink(lockPath);
  }
} else {
  console.error('Команды: packages.mjs status или packages.mjs add node|bun|python|powershell ПАКЕТ [ВЕРСИЯ [РЕПОЗИТОРИЙ]]');
  process.exitCode = 2;
}
