// All lanes are the bundled node_repl. Only the primary one handles discovery
// and the public MCP handshake. Secondary handshakes stay inside the bridge.
import {superviseNodeRepl} from './native-node-supervisor.mjs';
import path from 'node:path';
import {isolateNodeKernelAssets} from './native-repl-runtime.mjs';
import {THREAD_LIMIT,residentCapacity,automaticCapacity} from './native-language-sessions.mjs';
import {nameForSession} from './native-inline-routing.mjs';

export function createNodePool(executable,assets,presentation) {
  const handshake={},leases=new Map();
  const create=(assets,secondary=false)=>superviseNodeRepl(executable,assets,presentation,{leases,handshake:secondary?handshake:undefined});
  const first={assets,server:create(assets),primary:true};
  const table=new Map();
  const release=async item=>{
    await item.server.close();
    if(!item.primary)await item.assets.release?.();
  };
  const choose=async (meta,args,reset)=>{
    const {sessionScope:scope,thread}=meta;
    const key=name=>JSON.stringify([scope,name,meta.project]);
    let name=nameForSession(args,{reset});
    const owned=[];
    for(const [id,item]of table){
      if(item.thread!==thread)continue;
      if(item.scope!==scope){
        await release(item);
        table.delete(id);
        if(item===first)first.server=create(assets,true);
      }else owned.push(item);
    }
    if(name==='auto'){
      name=undefined;
      let vacancy,idle,queued,lanes=0,recent=0;
      for(let n=1;n<=THREAD_LIMIT;n++){
        const candidate='worker-'+n,worker=table.get(key(candidate));
        if(!worker){vacancy??=candidate;continue;}
        if(!worker.reviewing && !worker.server.busy){
          if(worker.server.resident){name=candidate;break;}
          idle??=candidate;continue;
        }
        lanes++;recent+=worker.autoCalls??0;
        if(!worker.reviewing && (!queued||worker.server.load<queued.server.load))queued=worker;
      }
      const budget=automaticCapacity('node',undefined,undefined,table.size-owned.length,recent);
      if(!name&&queued&&lanes>=budget)name=queued.name;
      name??=idle??vacancy??queued?.name;
      if(!name)throw Error('Все сеансы Node заняты. Новый код не запускался.');
    }
    const identity=key(name);
    const existing=table.get(identity);
    if(existing?.server.resident){
      if(args.session_id==='auto')existing.autoCalls=Math.min(64,(existing.autoCalls??0)+1);
      return existing;
    }
    const capacity=residentCapacity();
    if(owned.filter(item=>item.server.resident).length>=THREAD_LIMIT||
       Array.from(table.values()).filter(item=>item.server.resident).length>=capacity)
      throw Error('Достигнут предел активных сеансов Node. Код не выполнялся. Выберите ранее открытый сеанс.');
    // Reopening an expired name consumes a slot just like a first start.
    if(existing)return existing;
    if(table.size>=capacity*2) {
      const disposable=Array.from(table.entries()).find(([,e])=>!e.primary&&!e.server.resident);
      if(disposable){await release(disposable[1]);table.delete(disposable[0]);}
    }
    const primary=!meta.project&&name==='main'&&!Array.from(table.values()).includes(first);
    let item=first;
    if(!primary){
      if(!handshake.initialization)throw Error('Дождитесь подключения Node. Код не выполнялся.');
      const env=meta.project?{...assets.environment,
        NODE_REPL_NODE_MODULE_DIRS:[path.join(meta.project,'node_modules'),assets.environment.NODE_REPL_NODE_MODULE_DIRS]
          .filter(Boolean).join(path.delimiter)}:assets.environment;
      const nested=await isolateNodeKernelAssets(env);
      item={assets:nested,server:create(nested,true)};
    }
    Object.assign(item,{name,scope,thread,autoCalls:args.session_id==='auto'?1:0});
    table.set(identity,item);
    return item;
  };
  return {
    async route(message,auth) {
      // Codex uses server/discover on its current stdio transport. Keep the
      // original handshake, including its protocol and negotiation metadata.
      if(message.method==='initialize'||message.method==='server/discover') handshake.initialization=message;
      if(message.method==='notifications/initialized') handshake.initialized=message;
      if(message.method==='codex/connection/close'){
        const id=message.params?.leaseId;
        // Only release the closing lease. Keep other chats and active jobs intact.
        leases.delete(id);
        for(const [key,item] of table)if(!item.primary && item.server.hasLease(id)){
          table.delete(key);
          await release(item);
        }
      }
      if(message.method==='notifications/cancelled') {
        for(const item of table.values())if(item.server.owns(message.params.requestId))return item;
      }
      if(!auth)return first;
      return choose(auth,message.params.arguments??{},message.params.name==='js_reset');
    },
    async close() {
      const all=new Set([...table.values(),first]);
      leases.clear();
      await Promise.allSettled(Array.from(all,release));
      table.clear();
    },
  };
}
