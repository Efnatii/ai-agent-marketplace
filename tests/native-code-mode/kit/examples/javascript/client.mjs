// Use a trusted profile created by "install.py agent". Never load a provider-supplied manifest.
import {readFile,realpath} from 'node:fs/promises';
import {createHash} from 'node:crypto';
import path from 'node:path';
import {pathToFileURL} from 'node:url';
import {Client} from '@modelcontextprotocol/sdk/client/index.js';
import {StdioClientTransport} from '@modelcontextprotocol/sdk/client/stdio.js';
import {example} from './pipeline.mjs';

const json = async name=>JSON.parse((await readFile(name,'utf8')).replace(/^\uFEFF/,''));
const hash = data=>createHash('sha256').update(data).digest('hex');
export async function connect(home) {
  const root=await realpath(home);
  const marker=await json(path.join(root,'native-agent-profile.json'));
  if (marker.policy!=='workspace-read-v1') throw Error('Expected an isolated external profile');
  const spec = (await json(path.join(root,'native-mcp.json'))).mcpServers.native_js;
  const runtime = await json(path.join(root,'packages/native/runtimes.json'));
  const [command,entry,cwd]=await Promise.all([spec.command,spec.args[0],spec.cwd].map(f=>realpath(f)));
  const rel=path.relative(root,entry).split(path.sep).join('/');
  const id=rel.match(/^code-mode\/native-plugin\/sources\/([a-f0-9]{20})\/plugins\/native-code-mode\/agent\.mjs$/)?.[1];
  if (!id || command!==await realpath(runtime.node) || spec.args.length!==1 ||
      await realpath(spec.env.NATIVE_AGENT_HOME)!==root || await realpath(spec.env.NATIVE_WORKSPACE)!==cwd)
    throw Error('Unexpected stdio settings');
  const inventory=await readFile(path.resolve(entry,'../../../inventory.json'));
  if (!hash(inventory).startsWith(id) ||
      JSON.parse(inventory)['plugins/native-code-mode/agent.mjs']!==hash(await readFile(entry)))
    throw Error('The active entry point differs from the profile manifest');
  const transport=new StdioClientTransport({command,args:[entry],cwd,
    env:{NATIVE_AGENT_HOME:root,NATIVE_WORKSPACE:cwd,NATIVE_HEADLESS:'1'},stderr:'pipe'});
  const client=new Client({name:'native-standalone-example',version:'1.0.0'},{capabilities:{}});
  transport.stderr?.on('data',()=>{});
  try {
    await client.connect(transport);
    const list=await client.listTools();
    if (list.tools.filter(x=>x.name==='js'&&x.title==='Native').length!==1)
      throw Error('No matching Native tool');
    return {client,call:spec=>client.callTool({name:'js',arguments:spec}),list,id};
  } catch(error) {
    await client.close().catch(()=>{});
    throw error;
  }
}
if (process.argv[1] && pathToFileURL(process.argv[1]).href===import.meta.url) {
  if (process.argv.length!==3) throw Error('node client.mjs PROFILE');
  const {client,call}=await connect(process.argv[2]);
  try {
    const {sum}=await example(call);
    console.log('Сумма трёх результатов равна '+sum+'.');
  } finally {await client.close()}
}
