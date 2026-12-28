// All files are local fixtures. No network, model, interpreter or credentials.
import {randomUUID} from 'node:crypto';
import {DatabaseSync} from 'node:sqlite';
import {mkdtempSync,readFileSync,readdirSync,writeFileSync,mkdirSync,realpathSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join,resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
import assert from 'node:assert/strict';

export const plugin=resolve(process.env.NATIVE_TEST_PLUGIN || join(import.meta.dirname,'../plugins/native-code-mode'));
const [rel,...extra]=readdirSync(join(plugin,'native-releases'));
assert.deepEqual(extra,[]);
const url=name=>pathToFileURL(join(plugin,'native-releases',rel,name));
export const {readCodeModeHistory:read}=await import(url('native-code-mode-history.mjs'));
export const {nativeViewPage}=await import(url('native-raw-view.mjs'));

export function makeHistory(data){
  const tid=randomUUID(),turn=randomUUID(),parent='item_'+randomUUID().replaceAll('-','').slice(0,20);
  const base=realpathSync(mkdtempSync(join(tmpdir(),'native-135-')));
  process.env.CODEX_SQLITE_HOME=base;
  const folder=join(base,'sessions');
  mkdirSync(folder);
  const file=join(folder,'rollout-2026-12-27T23-03-00-'+tid+'.jsonl');
  const db=new DatabaseSync(join(base,'state_5.sqlite'));
  db.exec('CREATE TABLE threads(id TEXT PRIMARY KEY, rollout_path TEXT NOT NULL)');
  db.prepare('INSERT INTO threads VALUES (?,?)').run(tid,file);
  db.close();
  const lines=[];
  let n=0,bytes=0;
  function add(type,payload){
    const at=bytes;
    const row=JSON.stringify({timestamp:new Date(Date.UTC(2026,11,27,23,3,0,n)).toISOString(),ordinal:n++,type,payload})+'\n';
    bytes+=Buffer.byteLength(row); lines.push(row); return at;
  }
  add('session_meta',{id:tid,session_id:randomUUID(),timestamp:'2026-12-27T23:03:00.000Z',source:'vscode',cwd:base});
  const link={call_id:'call_7a6ab3c8d2',internal_chat_message_metadata_passthrough:{turn_id:turn}};
  const cell=add('response_item',{type:'custom_tool_call',id:parent,...link,name:'exec',namespace:'functions',status:'completed',
    input:'const rows = await tools.mcp__native_js__js(request);\ntext(rows.content.length);'});
  const records=data.map((d,index)=>{
    const title=d.title??'Расчёт № '+(index+1);
    const item={type:'McpToolCall',server:'native_js',tool:'js',id:'exec-'+randomUUID(),status:d.failed?'failed':'completed',
      arguments:{title,...d.args},result:{content:[{type:'text',text:d.text??'Проверено'}],...d.body,
        _meta:{'native-execution/code-mode-parent':d.parent??parent,'native-execution/title':title,...d.meta}}};
    const position=add('event_msg',{type:'item_completed',turn_id:d.turn??turn,thread_id:tid,item});
    return {title,position,item};
  });
  add('response_item',{type:'custom_tool_call_output',id:'item_2',...link,output:'Script completed\nOutput:\n1'});
  writeFileSync(file,lines.join(''),{flag:'wx'});
  const linked=(opts={})=>read(base,tid,{linkedItem:parent,cell,...opts});
  return {file,base,tid,parent,records,cell,linked,list:()=>read(base,tid,{cell,view:'cell_calls'}),
    ordinary:position=>read(base,tid,{invocation:position}),
    open:position=>linked({readResult:{block:0,offset:0,position}})};
}

export function table(args={}){
  const rows=Array.from({length:16},(_,i)=>({'Позиция':'QF'+(i+1),'Поле':'Секция № '+(1+i%4),'Количество':i+1}));
  const title='Сверить строки ведомости';
  const data={columns:Object.keys(rows[0]),rows,start:0,count:rows.length,total:rows.length,...args};
  return {title,args:{op:'view',inputs:{kind:'table',title:'Ведомость аппаратов',data:rows}},text:'16 строк',
    meta:{'native-execution/workbench':{op:'view',view:{kind:'table',title:'Ведомость аппаратов',data,key:'TEST-GRANT-DO-NOT-RESTORE',locations:{source:'TEST-PATH-GRANT'}}}}};
}

export function fixture(home, large = false){
  if(!home){
    const data=table();
    if(large) for(const row of data.meta['native-execution/workbench'].view.data.rows){
      row['Поле']='Данные 🔧 '.repeat(251)+row['Позиция'];
    }
    const f=makeHistory([data]);
    const item=f.records[0].item;
    const rank=Date.UTC(2026,11,27,23,3);
    item.result._meta['native-execution/view-rank']=rank;
    item.result._meta['native-execution/latest-batch']={waveId:rank,revision:1,firstGroupStart:0,current:0,
      currentVersion:0,tracksContinuations:false,parts:[0],titles:[item.arguments.title],states:['report'],pageGroups:[],companions:[]};
    return {base:f.base,tid:f.tid,item};
  }
  const base=realpathSync(home);
  process.env.CODEX_SQLITE_HOME=base;
  const source=JSON.parse(readFileSync(join(base,'index.json'))).table;
  const tid=source.thread;
  const folder=join(base,'sessions');
  const files=readdirSync(folder,{recursive:true}).filter(p=>p.endsWith(tid+'.jsonl'));
  assert.equal(files.length,1);
  const rec=readFileSync(join(folder,files[0]),'utf8').trimEnd().split('\n').map(s=>JSON.parse(s).payload);
  const items=rec.filter(row=>row.type==='item_completed'&&row.item?.type==='McpToolCall').map(row=>row.item);
  assert.equal(items.length,1);
  const item=items[0];
  assert.equal(item.id,source.calls[0].id);
  assert.equal(item.arguments.op,'view');
  for (const key of ['native-execution/failure-watch','native-execution/cell-archive-token','openai/widgetSessionId'])delete item.result._meta[key];
  return {base,tid,item};
}
