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

// These modules are independent of the registered package resolver. Start only
// the connection's own primary REPL, after all policy and asset checks. The
// supervisor owns it from birth. No packet, lease or user code is sent early.
let connection;
export function connectPrimary(){
  return connection??=preparePrimary();
}
async function preparePrimary(){
  const [ctx,{createNodePool},{nodeProcessReceiptChannel},{authorityBoundary}]=await Promise.all([
    runtimeReady, import('./native-node-pool.mjs'), import('./native-node-receipt-host.mjs'),
    import('./agent-permissions.mjs'),
  ]);
  const {assets,packages,desktop}=ctx;
  try {
    const processes=nodeProcessReceiptChannel();
    const env=assets.environment;
    env.NODE_REPL_JS_BANNER=processes.banner(env.NODE_REPL_JS_BANNER);
    const acceptPacket=await authorityBoundary(packages,desktop.environment,env);
    let presentation;
    const native=createNodePool(desktop.nativeExecutable,assets,{
      output:handler=>presentation.output(handler),
    });
    marks.primary_ms=performance.now()-started;
    return {...ctx,processes,acceptPacket,native,
      attach(real) {
        if(presentation)throw Error('Повторное подключение обработчика Native.');
        presentation=real;
        marks.bridge_ms=performance.now()-started;
      },
    };
  } catch(error) {
    await assets.release?.().catch(()=>{});
    throw error;
  }
}
export function startProfile(){
  return Object.fromEntries(Object.entries(marks).map(([k,v])=>[k,Math.round(v*100)/100]));
}
export function markReady(){marks.connected_ms??=performance.now()-started;}
