// Launch the independent package and registered Desktop checks before importing
// presentation and execution. The checked binary and the real REPL handshake
// remain authoritative on every connection, even across Desktop updates.
import path from 'node:path';
import os from 'node:os';
import {nativePackages} from './native-package-layout.mjs';
import {resolveNativeDesktop,prepareNativeTemp,isolateNodeKernelAssets} from './native-repl-runtime.mjs';

export const codexHome=process.env.CODEX_HOME || path.join(os.homedir(),'.codex');
const started=performance.now();
const marks={start_ms:started};
const stage=(key,promise)=>promise.then(value=>{marks[key]=performance.now()-started;return value});
const packagesReady=stage('packages_ms',nativePackages(path.join(codexHome,'packages','native')));
const desktopReady=stage('desktop_ms',resolveNativeDesktop(codexHome,process.argv[2]??'--registered-desktop-runtime',process.env));
const prepared=Promise.all([packagesReady,desktopReady]).then(async ([packages,desktop])=>{
  const env=await prepareNativeTemp(codexHome,desktop.environment);
  if(packages)env.NODE_REPL_NODE_MODULE_DIRS=[env.NODE_REPL_NODE_MODULE_DIRS,packages.nodeModules].filter(Boolean).join(path.delimiter);
  const assets=await isolateNodeKernelAssets(env);
  marks.assets_ms=performance.now()-started;
  return {packages,desktop,assets};
});
// Keep failures observable even when an asynchronous import takes longer.
prepared.catch(()=>{});
export const runtimeReady=prepared;
export function startProfile(){
  return Object.fromEntries(Object.entries(marks).map(([k,v])=>[k,Math.round(v*100)/100]));
}
export function markReady(){marks.connected_ms??=performance.now()-started;}
