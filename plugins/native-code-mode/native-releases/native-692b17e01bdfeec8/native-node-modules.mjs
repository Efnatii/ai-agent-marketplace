// Loaded only by Native's own Node file workers and separate user modules.
// Node ESM ignores NODE_PATH. Retry only a missing package, never a denied
// subpath, a relative filename, a builtin or the broken entry of a local package.
import modules, {isBuiltin} from 'node:module';
const register=modules.registerHooks;
import path from 'node:path';
import {pathToFileURL} from 'node:url';
import {lstatSync} from 'node:fs';

const bare=/^(?:@[\w.-]+\/)?[\w-][\w.-]*(?:\/[\w@+.-]+)*$/u;
export function packageFallback(dirs) {
  const roots=dirs.split(path.delimiter).map(dir=>{
    if(!path.isAbsolute(dir)||path.basename(dir)!=='node_modules')throw Error('Expected managed node_modules');
    return {dir,anchor:pathToFileURL(path.join(path.dirname(dir),'native-application.mjs')).href,
      prefix:pathToFileURL(dir+path.sep).href};
  });
  return function resolve(specifier,context,nextResolve) {
    try { return nextResolve(specifier,context); }
    catch (original) {
      if (original.code!=='ERR_MODULE_NOT_FOUND' || isBuiltin(specifier) ||
          !context.parentURL?.startsWith('file:') || roots.some(root=>context.parentURL===root.anchor) ||
          !bare.test(specifier) || specifier.split('/').some(k=>k==='.'||k==='..')) throw original;
      const name=specifier.split('/').slice(0,specifier.startsWith('@')?2:1).join('/');
      if (!original.message.startsWith("Cannot find package '"+name+"' ")) throw original;
      // Choose by ownership, not by the outcome of executing the package.
      // A bad entry point in an overlay must not load a different version.
      const chosen=roots.length===1?roots[0]:roots.find(r=>lstatSync(path.join(r.dir,name),{throwIfNoEntry:false}));
      if(!chosen)throw original;
      const {anchor,prefix}=chosen;
      let mapped;
      try { mapped=nextResolve(specifier,{...context,parentURL:anchor}); }
      catch (err) {
        if (err.code==='ERR_MODULE_NOT_FOUND')throw original;
        throw err;
      }
      if (!mapped.url.startsWith(prefix)) throw original;
      return mapped;
    }
  };
}

if (new URL(import.meta.url).searchParams.has('native') && process.env.NODE_PATH && typeof register==='function')
  register({resolve:packageFallback(process.env.NODE_PATH)});
