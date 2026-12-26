// An explicit, local stdio endpoint for MCP hosts that don't speak Codex's
// experimental sandbox protocol. It never accepts a policy from a tool call.
import {realpath,readFile,stat} from 'node:fs/promises';
import path from 'node:path';
import {bindAgent} from './native-releases/native-0f09a30e681bd83c/agent-permissions.mjs';
const required = async key => {
  const name=process.env[key];
  if (!name || !path.isAbsolute(name)) throw Error('Укажите абсолютный путь в '+key);
  const target=await realpath(name);
  if (!(await stat(target)).isDirectory() || !/^[a-z]:\\.+/i.test(target))
    throw Error('Нужен локальный каталог в '+key);
  return target;
};
if(process.platform!=='win32'||process.arch!=='x64'||process.argv.length!==2) throw Error('Нужна Windows x64, параметры запуска передаются при установке.');
const [home,workspace]=await Promise.all([required('NATIVE_AGENT_HOME'),required('NATIVE_WORKSPACE')]);
if ((await readFile(path.join(home,'native-agent-profile.json'),'utf8')).trim() !== '{"policy":"workspace-read-v1"}')
  throw Error('Подготовьте отдельный профиль MCP командой install.py agent.');
bindAgent({home,workspace,headless:process.env.NATIVE_HEADLESS==='1'});
const keep=/^(path|systemroot|windir|systemdrive|userprofile|username|homedrive|homepath|localappdata|appdata|temp|tmp|programfiles(?:\(x86\))?|programw6432|programdata|pathext|processor_architecture|number_of_processors|lang|lc_all|comspec)$/i;
for (const name of Object.keys(process.env)) if (!keep.test(name)) delete process.env[name];
process.env.CODEX_HOME=home;
process.chdir(workspace);
await import('./server.mjs');
