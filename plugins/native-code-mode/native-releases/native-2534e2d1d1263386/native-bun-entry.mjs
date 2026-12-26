// Shared by the persistent and single-use Bun runtimes. This module
// is supplied to Bun in memory under the original sandbox permissions.
import {pathToFileURL} from 'node:url';
import path from 'node:path';
// In a read-only MXC profile Bun's resolver may be denied directory traversal
// above the workspace even though the selected entry itself is readable.
// Only the exact current entry is provided. Imports still use the sandbox.
let activeEntry, fileLoader;
export async function runFile(cell) {
  const entry = pathToFileURL(cell.script);
  let resolved = false;
  try { resolved = !!Bun.resolveSync(cell.script, path.dirname(cell.script)); } catch {}
  if (resolved) {
    entry.searchParams.set('native_run',cell.token);
    return import(entry.href);
  }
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
