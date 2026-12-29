// Connection-scoped, explicitly enabled by agent.mjs only.
// The regular Codex transport preserves the original message by identity.
import path from 'node:path';
import {readFile,realpath} from 'node:fs/promises';
import {randomUUID} from 'node:crypto';
import {pathToFileURL} from 'node:url';
let mode;
// Codex negotiates its own UI through the stock transport. Only agent.mjs
// uses MCP Apps capabilities to decide whether to retain a live tab strip.
let externalWidgets;
export function usesNativeWidgets() { return !mode || externalWidgets !== false; }
export function localRuntimeInfo(routes, maxWaitMs, idleMs) {
  return {
    entry:'js', platform:process.platform, arch:process.arch,
    permissions:mode ? 'workspace-read-v1' : 'host',
    widgets:usesNativeWidgets(), sessionIdleSeconds:idleMs/1000, routes, maxWaitMs,
  };
}
export function distinctRoots(home,workspace) {
  const outside=(a,b)=>{
    const tail=path.relative(a,b);
    return tail==='..'||tail.startsWith('..'+path.sep)||path.isAbsolute(tail);
  };
  return [home,workspace].every(p=>typeof p==='string'&&path.isAbsolute(p)&&path.parse(p).root!==path.resolve(p))&&
    outside(home,workspace)&&outside(workspace,home);
}
export function bindAgent({home,workspace,headless = false}) {
  if (mode) throw Error('Профиль подключения уже задан.');
  if (!distinctRoots(home,workspace)) throw Error('Нужны отдельные каталоги данных и проекта. Корень диска не подходит.');
  mode=Object.freeze({home,workspace,headless});
}
export async function authorityBoundary(packages,nativeEnv,kernelEnv) {
  if (!mode) return message=>message;
  const {home,workspace}=mode;
  if (!packages || !path.isAbsolute(nativeEnv.CODEX_CLI_PATH ?? '')) throw Error('Нет проверенной среды выполнения Codex.');
  const binary=await realpath(nativeEnv.CODEX_CLI_PATH);
  const resources=path.dirname(binary);
  if (!/\\WindowsApps\\OpenAI\.Codex_[\d.]+_x64__2p2nqsd0c76g0\\app\\resources\\codex\.exe$/i.test(binary))
    throw Error('Для внешнего подключения требуется зарегистрированный Codex.');
  const venv=await readFile(path.join(packages.root,'python','pyvenv.cfg'),'utf8');
  const pybase=/^home\s*=\s*(.+)$/mi.exec(venv)?.[1]?.trim();
  if (!pybase || !path.isAbsolute(pybase)) throw Error('Не удалось проверить базовый Python.');
  const roots=await Promise.all([workspace,import.meta.dirname,resources,path.dirname(packages.node),
    packages.root,pybase,process.env.SystemRoot,kernelEnv.TEMP].map(p=>realpath(p)));
  const entries=[...new Set(roots)].map(folder=>({path:{type:'path',path:folder},access:'read'}));
  const state={codexLinuxSandboxExe:null,permissionProfile:{type:'managed',
    file_system:{type:'restricted',entries},network:'restricted'},
    sandboxCwd:pathToFileURL(workspace).href,useLegacyLandlock:false,useMxc:true};
  const fixed={threadId:randomUUID(),sessionId:randomUUID(),'codex/sandbox-state':state,
    'codex/sandbox-launcher':{codexExecutable:binary}};
  return message=>{
    if (message.method === 'initialize' && externalWidgets === undefined) {
      const caps = message.params?.capabilities;
      // Empty capabilities also occur on hosts that *do* render our
      // resources. Only a positive opt-in may suppress widget metadata.
      const optOut = mode.headless || caps?.experimental?.['native-execution/headless'] === true;
      externalWidgets = !optOut || !!(caps?.extensions?.['io.modelcontextprotocol/ui'] ||
        caps?.experimental?.['io.modelcontextprotocol/ui'] || caps?.experimental?.['mcp-ui']);
    }
    if (message.method!=='tools/call')return message;
    const remote=message.params?._meta??{};
    if (!remote || typeof remote!=='object' || Object.keys(remote).some(k=>
          /^(codex\/|native-execution\/|threadId$|sessionId$|itemId$|windowId$|callId$|x-codex-)/i.test(k)))
      throw Error('Внешний клиент не задаёт профиль, путь запуска или идентификатор сеанса.');
    const meta={...structuredClone(fixed),callId:randomUUID(),itemId:randomUUID()};
    if (['string','number'].includes(typeof remote.progressToken)) meta.progressToken=remote.progressToken;
    return {...message,params:{...message.params,_meta:meta}};
  };
}
