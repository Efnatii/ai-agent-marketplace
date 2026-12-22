import path from 'node:path';
import fs from 'node:fs/promises';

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
