"""Native edit cross-turn acceptance in an isolated real App Server. No inference."""
from pathlib import Path
import time,sys,json,hashlib,os,argparse
sys.dont_write_bytecode=True
from local_host import local_host,pack,sha,short_id
from roundtrip import result,cell
p=argparse.ArgumentParser()
for k in ('cli','profile','directory','out'):p.add_argument(k,type=Path)
p.add_argument('--entry',type=Path)
args=p.parse_args()
assert __debug__ and args.directory.is_dir() and not (args.profile/'auth.json').exists()
assert not args.out.exists()
extra=()
if args.entry:
 assert args.entry.is_file() and args.entry.name=='server.mjs'
 extra=('mcp_servers.native_js.command='+pack(str(json.loads((args.profile/'packages/native/runtimes.json').read_bytes())['node'])),
        'mcp_servers.native_js.args='+pack([str(args.entry)]),'mcp_servers.native_js.enabled=true')
ev={'test':sha(Path(__file__).read_bytes()),'cli':sha(args.cli.read_bytes()),'inference':False,'runs':[],'started':time.time(),'ok':False}
def update():
 args.out.write_text(json.dumps(ev,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
def new(app,tid=None):
 h=app.start(tid)
 assert h['sandbox']['type']=='readOnly' and h['approvalPolicy']=='never'
 t=h['thread']['id']
 assert not tid or tid==t
 tools=next(r for r in app.catalog(t)if r['name']=='native_js')['tools']
 u=next(v for v in tools.values() if v['name']=='js')
 props=u['inputSchema']['properties']
 ev.setdefault('schemas',[]).append(dict(hash=sha(u),total=len(tools),fields=list(props)))
 update()
 assert 'edit' in props and 'code_ref'in props and 'save_as'in props,list(props)
 return t
def one(app,t,name,ops):
 before=time.perf_counter()
 answers,events=app.turn(t,[cell(ops)],name=name)
 ms=round((time.perf_counter()-before)*1000,1)
 actual=[o for o in events if o['type']=='mcpToolCall']
 out=result(answers)
 log={'case':name,'ms':ms,'tools':[{'tool':o['tool'],'status':o['status'],'server':o['server'],'hasCode':'code'in o['arguments'],'hasEdit':'edit'in o['arguments']} for o in actual],
      'values':[{k:d[k] for k in ['err','exit','waits','reason'] if k in d}|{'text':d.get('value','')[:150]}for d in out]}
 ev['runs'].append(log);update()
 assert len(actual)>=len(ops) and all(o['server']=='native_js' for o in actual),log
 assert len(out)==len(ops),log
 return out
def expect(a,want):
 for d,x in zip(a,want,strict=True):
  if x is None: assert d['err'],d
  else:assert not d.get('err') and d.get('value')==x,d
def cells(tag):
 params=[
   {'code':'nodeRepl.write("21")'},
   {'language':'python','code':'print(21)'},
   {'language':'powershell','code':'[Console]::WriteLine(21)'},
   {'language':'bun','source_type':'typescript','code':'console.log(String(21 as number))'}]
 return [{**a,'code_ref':tag+str(i),'title':'Исходное число в '+lang,'output_format':'raw'}for i,(a,lang)in enumerate(zip(params,['Node.js','Python','PowerShell','Bun']))]
def change(tag):
 return [dict(title='Изменить строку в '+name,output_format='raw',code_ref='v2_'+tag+str(i),
      edit={'ref':v['code_ref'],'changes':[{'start':1,'text':v['code'].replace('21','42')}]})
      for i,(v,name)in enumerate(zip(cells(tag),['Node.js','Python','PowerShell','Bun']))]
try:
 with local_host(args.cli,args.profile,args.directory,args.out.with_suffix('.log'),extra)as(app,fixture):
  first=new(app)
  expect(one(app,first,'Сохранить четыре исходника',cells('cell')),['21']*4)
  new(app,first)
  expect(one(app,first,'Поменять строки после продолжения',change('cell')),['42']*4)
  second=new(app)
  expect(one(app,second,'Проверить изоляцию источников',[{'title':'Проверить область видимости','edit':{'action':'show','ref':'v2_cell1'},'output_format':'raw'}]),[None])
  expect(one(app,second,'Проверить повторное использование имён',[cells('cell')[1]]),['21'])
  expect(one(app,first,'Проверить неизменённый повтор',[dict(title='Повторить версию в чистом сеансе',edit=dict(ref='v2_cell1',action='rerun'),mode='isolated',output_format='raw')]),['42'])
  failed=dict(title='Проверить синтаксис исходника',code_ref='failure',code='1 +',language='python',output_format='raw')
  expect(one(app,first,'Проверка ошибочного исходника',[failed]),[None])
  fix=dict(title='Внести исправление после ошибки',edit={'ref':'failure','changes':[{'start':1,'text':'print(21*2)'}]},output_format='raw')
  expect(one(app,first,'Исправление без передачи предыдущего исходника',[fix]),['42'])
  for t in [first,second]:app.rpc('thread/archive',dict(threadId=t))
  ev['ok']=True
finally:
 update()
print('App Server',len(ev['runs']),'ходов, операций',sum(len(m['tools'])for m in ev['runs']))
