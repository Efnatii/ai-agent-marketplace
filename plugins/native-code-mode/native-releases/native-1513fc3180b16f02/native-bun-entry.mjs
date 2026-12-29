// Shared by the persistent and single-use Bun runtimes. This module
// is supplied to Bun in memory under the original sandbox permissions.
import {pathToFileURL} from 'node:url';
import {createRequire} from 'node:module';
import {statSync,readFileSync} from 'node:fs';
import path from 'node:path';
// Bun 1.4 on Windows keys a file: import by its resolved filename, ignoring
// URL query parameters. A script is an invocation. Its unchanged dependencies
// and the interactive session, on the other hand, should stay warm.
const localModules = new Map();
function revision(file) {
  try {
    const s = statSync(file,{bigint:true});
    return [s.dev,s.ino,s.size,s.mtimeNs,s.ctimeNs].join('/');
  } catch { return null; }
}
// Bun can keep a rejected import even when the failed modules are absent
// from Object.keys(require.cache). Follow local imports only on failure.
// Never run the script a second time or mask its original exception.
function forgetFailedImports(cache,entry,local) {
  const seen = new Set();
  const todo = [entry];
  let remaining = 2 * 1024 * 1024;
  while (todo.length && seen.size < 128) {
    const file = todo.pop();
    if (seen.has(file)) continue;
    seen.add(file);
    if (file !== entry && !Object.hasOwn(cache,file)) delete cache[file];
    if (!/\.[cm]?[jt]sx?$/i.test(file)) continue;
    try {
      const meta = statSync(file);
      if (!meta.isFile() || meta.size > remaining) continue;
      remaining -= meta.size;
      const loader = /x$/i.test(file) ? 'tsx' : 'ts';
      const imports = new Bun.Transpiler({loader}).scanImports(readFileSync(file,'utf8'));
      for (const {path:spec} of imports) {
        if (!spec.startsWith('.') && !path.isAbsolute(spec)) continue;
        const base = path.dirname(file);
        let child;
        try { child = Bun.resolveSync(spec,base); } catch { child = path.resolve(base,spec); }
        if (local(child) && !seen.has(child)) todo.push(child);
      }
    } catch { /* Unreadable or invalid source retains its own diagnostic. */ }
  }
}
async function runResolved(script, resolved) {
  const cache = createRequire(script).cache;
  const directory = path.dirname(resolved);
  const dir = directory.endsWith(path.sep) ? directory : directory + path.sep;
  const local = file => file.startsWith(dir) && file !== resolved &&
    !/[\\/]node_modules[\\/]/i.test(file) && /\.(?:[cm]?[jt]sx?|jsonc?|toml|ya?ml)$/i.test(file);
  delete cache[resolved];
  localModules.delete(resolved);
  // A re-export can retain an old leaf even after the leaf is removed.
  // Reset the local group on an edit, never the package cache or other roots.
  let changed = false;
  for (const [file, before] of localModules) {
    if (!Object.hasOwn(cache,file)) localModules.delete(file);
    else if (local(file) && (before === null || revision(file) !== before)) changed = true;
  }
  if (changed) {
    for (const file of localModules.keys()) if (local(file)) {
      delete cache[file];
      localModules.delete(file);
    }
  }
  try { return await import(pathToFileURL(script).href); }
  catch (error) {
    forgetFailedImports(cache,resolved,local);
    throw error;
  }
  finally {
    for (const file of Object.keys(cache)) {
      if (local(file) && !localModules.has(file)) localModules.set(file,revision(file));
    }
  }
}
// In a read-only MXC profile Bun's resolver may be denied directory traversal
// above the workspace even though the selected entry itself is readable.
// Only the exact current entry is provided. Imports still use the sandbox.
let activeEntry, fileLoader;
export async function runFile(cell) {
  let resolved;
  try { resolved = Bun.resolveSync(cell.script, path.dirname(cell.script)); } catch {}
  if (resolved) return runResolved(cell.script,resolved);
  fileLoader ??= Promise.resolve(Bun.plugin({name:'native-file-session',setup(build) {
    build.onLoad({filter:/./,namespace:'native-entry'},async args => {
      if (!activeEntry || args.path !== activeEntry.token) throw Error('Unknown file invocation');
      const {script} = activeEntry;
      const loader = /\.tsx$/i.test(script) ? 'tsx' : /\.jsx$/i.test(script) ? 'jsx' : /\.[cm]?ts$/i.test(script) ? 'ts' : 'js';
      return {loader,contents:await Bun.file(script).text(),resolveDir:path.dirname(script)};
    });
  }}));
  await fileLoader;
  activeEntry = cell;
  try { return await import('native-entry:' + cell.token); }
  finally { activeEntry = undefined; }
}
