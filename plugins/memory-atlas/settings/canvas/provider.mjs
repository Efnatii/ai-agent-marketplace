// Изолированный вызов стандартного MCP SDK. Один запрос без доступа к объекту HTTP-запроса клиента.
import {Client} from '@modelcontextprotocol/sdk/client/index.js';
import {StdioClientTransport} from '@modelcontextprotocol/sdk/client/stdio.js';
import {readFileSync} from 'node:fs';
const [cwd,file]=process.argv.slice(2);
const client=new Client({name:'memory-atlas',version:'0.5.0'},{capabilities:{}});
try{
  const args=JSON.parse(readFileSync(file,'utf8'));
  const transport=new StdioClientTransport({command:process.execPath,args:['./server.mjs'],cwd,stderr:'ignore'});
  await client.connect(transport);
  const result=await client.callTool({name:'search',arguments:args},undefined,{timeout:65000});
  process.stdout.write(JSON.stringify({content:result.content}));
}finally{await client.close();}
