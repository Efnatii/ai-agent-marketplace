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
// A bundle for both runtimes is installed once. Bind only the local, pinned
// graph at connection time. Ordinary npm additions stay private to the runtime.
const activeGraphs = new Map();
export const sharedModules = root => activeGraphs.get(path.resolve(root));
async function commonGraph(root) {
  const folder=path.join(root,'node','NativePacks','analysis-js');
  try {
    const dir=path.join(folder,'node_modules');
    if(path.relative(dir,await fs.realpath(dir))!=='' || !(await fs.lstat(dir)).isDirectory())return;
    const matches=await Promise.all(['package.json','package-lock.json'].map(async name=>{
      const local=path.join(folder,name);
      const meta=await fs.lstat(local);
      if(!meta.isFile() || meta.size>2097152)return false;
      const expected=new URL('../../packages/native/analysis/'+name+'.lock',import.meta.url);
      const [a,b]=await Promise.all([fs.readFile(local),fs.readFile(expected)]);
      return a.equals(b);
    }));
    if(matches.every(Boolean))return dir;
  } catch(error) {
    if(!['ENOENT','ENOTDIR','EPERM','EACCES','ELOOP'].includes(error.code))throw error;
  }
}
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
  const shared=await commonGraph(root);
  if(shared)activeGraphs.set(path.resolve(root),shared);
  else activeGraphs.delete(path.resolve(root));
  const forRuntime=key=>[at(key,'node_modules'),shared].filter(Boolean).join(path.delimiter);
  // The host can supply paths for a different PowerShell edition.
  const builtinModules = path.join(path.dirname(powershell), 'Modules');
  const builtinKey = builtinModules.toLowerCase();
  const remainingModulePaths = psModulePath.split(path.delimiter)
    .filter(directory => path.resolve(directory).toLowerCase() !== builtinKey);
  const modulePath = [builtinModules, ...remainingModulePaths, modules].join(path.delimiter);
  return {
    root, node, npm, powershell, psInstaller, psResourceGet, modules, cache,
    nodeModules: forRuntime('node'),
    bun: at('toolchains', 'bun', bunVersion, 'bun.exe'),
    python: at('python', 'Scripts', 'python.exe'),
    environments: {
      python: { PIP_CACHE_DIR: cache('pip') },
      powershell: { PSModulePath: modulePath },
      bun: { NODE_PATH: forRuntime('bun'), BUN_INSTALL_CACHE_DIR: cache('bun'), BUN_TMPDIR: at('cache', 'bun', 'tmp') },
    },
  };
}
