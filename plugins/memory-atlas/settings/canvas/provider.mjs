// Изолированный вызов стандартного MCP SDK. Один запрос без доступа к объекту HTTP-запроса клиента.
import {Client} from '@modelcontextprotocol/sdk/client/index.js';
import {StdioClientTransport} from '@modelcontextprotocol/sdk/client/stdio.js';
import {readFileSync} from 'node:fs';
const [cwd,file]=process.argv.slice(2);
// Только каталог из установленных плагинов, закреплённый в настройке клиента.
if(file==='--status'||file==='--connect'){
  const {pathToFileURL}=await import('node:url');
  const {join}=await import('node:path');
  const {bridgeHealth}=await import(pathToFileURL(join(cwd,'bridge-client.mjs')).href);
  const h=await bridgeHealth(file==='--connect');
  process.stdout.write(JSON.stringify({status:h.status,count:Number(h.connected_profiles)||0,version:h.extension_version||'',reader:h.profile_reader_version||''}));
  process.exitCode=0;
}else{
const client=new Client({name:'memory-atlas',version:'0.6.10'},{capabilities:{}});
try{
  const args=JSON.parse(readFileSync(file,'utf8'));
  const transport=new StdioClientTransport({command:process.execPath,args:['./server.mjs'],cwd,stderr:'ignore'});
  await client.connect(transport);
  const result=await client.callTool({name:'search',arguments:args},undefined,{timeout:65000});
  process.stdout.write(JSON.stringify({content:result.content}));
}finally{await client.close();}
}
