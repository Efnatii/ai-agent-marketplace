import path from 'node:path';
import fs from 'node:fs/promises';
import { lstatSync, readFileSync, realpathSync, readdirSync } from 'node:fs';
import { createHash } from 'node:crypto';

// The process supervisor exits before Main at 253 UTF-16 units. The same
// executable can reach CreateProcess via a namespace-prefixed absolute path.
// Account for the drive or UNC prefix *before* choosing the verified helper.
export const hostUnits=file=>path.win32.toNamespacedPath(file).length;
// Select once per bridge. Never resolve executables through PATH or the project.
export function nativeHelper(source, packagesRoot) {
  if (process.platform !== 'win32' || hostUnits(source) <= 252) return source;
  if (!packagesRoot || !path.isAbsolute(packagesRoot)) {
    throw Error('Укажите подготовленный профиль Native для запуска по длинному пути.');
  }
  const digest = data => createHash('sha256').update(data).digest('hex');
  const expected = digest(readFileSync(source));
  const directory = path.join(packagesRoot, 'toolchains', 'win-' + expected.slice(0,20));
  const target = path.join(directory, 'host.exe');
  if (hostUnits(target) > 252) throw Error('Слишком длинный путь к среде Native. Выберите более короткий путь к профилю.');
  try {
    // Verify the complete digest, the physical location and the absence of
    // neighbouring configuration files before invoking this private binary.
    const st = lstatSync(target);
    if (st.isFile() && st.nlink === 1 && !st.isSymbolicLink() &&
        realpathSync.native(target).toLowerCase() === target.toLowerCase() &&
        readdirSync(directory).length === 1 && st.size === lstatSync(source).size &&
        digest(readFileSync(target)) === expected) return target;
  } catch (error) {
    if (!['ENOENT','ENOTDIR','EACCES','EPERM'].includes(error?.code)) throw error;
  }
  throw Error('Не удалось проверить программу Native ' + path.basename(source) +
    ' для длинного пути. Повторите подготовку среды и проверьте её файлы.');
}

// One profile owns the package stores. The REPL's thread and sandbox identity
// are managed separately by the existing session code.
export async function nativePackages(root) {
  let manifest;
  try { manifest = JSON.parse(await fs.readFile(path.join(root, 'runtimes.json'), 'utf8')); }
  catch (error) { if (error.code === 'ENOENT') return null; throw error; }
  const { node, npm, powershell, psInstaller, psResourceGet, bunVersion, psModulePath } = manifest;
  if (manifest.schemaVersion !== 1 || !/^\d+\.\d+\.\d+$/.test(bunVersion) ||
      ![node, npm, powershell, psInstaller, psResourceGet].every(value => typeof value === 'string' && path.isAbsolute(value)) ||
      typeof psModulePath !== 'string' || !psModulePath) throw Error('Invalid Native package layout');
  const at = (...parts) => path.join(root, ...parts);
  const cache = (name) => at('cache', name);
  const modules = at('powershell', 'Modules');
  // The host can supply paths for a different PowerShell edition.
  const builtinModules = path.join(path.dirname(powershell), 'Modules');
  const builtinKey = builtinModules.toLowerCase();
  const remainingModulePaths = psModulePath.split(path.delimiter)
    .filter(directory => path.resolve(directory).toLowerCase() !== builtinKey);
  const modulePath = [builtinModules, ...remainingModulePaths, modules].join(path.delimiter);
  return {
    root, node, npm, powershell, psInstaller, psResourceGet, modules, cache,
    nodeModules: at('node', 'node_modules'),
    bun: at('toolchains', 'bun', bunVersion, 'bun.exe'),
    python: at('python', 'Scripts', 'python.exe'),
    environments: {
      python: { PIP_CACHE_DIR: cache('pip') },
      powershell: { PSModulePath: modulePath },
      bun: { NODE_PATH: at('bun', 'node_modules'), BUN_INSTALL_CACHE_DIR: cache('bun'), BUN_TMPDIR: at('cache', 'bun', 'tmp') },
    },
  };
}
