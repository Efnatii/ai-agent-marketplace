"""Paired, deterministic transport measurements. Real Codex App Server, local responder.
No inference. No provider delay. Typed native calls can overlap in *both* routes.
"""
from pathlib import Path
import contextlib,hashlib,itertools,json,random,re,sys,time,traceback
sys.dont_write_bytecode=True
from local_host import local_host,MODEL,pack,sha,short_id
ROOT=Path(__file__).resolve().parents[1]
CONF=('features.code_mode_only=false','features.code_mode_only_strict_3p_tools=false')
ROUTES=('direct','parallel','cell')
def prepare(work,seed):
    rng=random.Random(3017+seed)
    writes={}
    sums=[]
    for i in range(4):
        values=[rng.randrange(10,95) for _ in range(192+i)]
        sums.append(sum(values))
        writes['input'+str(i)+'.json']=values
    key='-'.join(map(str,sums))
    value='N'+hashlib.sha256(key.encode()).hexdigest()[:10]
    writes['lookup.json']={**{str(rng.getrandbits(52)):'DECOY' for _ in range(90)},key:value}
    blobs={f:pack(data).encode() for f,data in writes.items()}
    for name,raw in blobs.items():
        path=work/name
        if not path.exists():path.write_bytes(raw)
        assert not path.is_symlink() and path.read_bytes()==raw
    return dict(seed=seed,files={n:sha(b) for n,b in blobs.items()},sums=sums,key=key,expected=value)
def calls(folder):
    task=folder.name
    def p(i):return pack(task+'/input'+str(i)+'.json')
    name=lambda i:'Сосчитать сумму группы '+str(i+1)
    return [
     dict(title=name(0),code='{\nconst fs=await import("node:fs/promises");const values=JSON.parse(await fs.readFile('+p(0)+',"utf8"));\nnodeRepl.write("PART[" + values.reduce((a,b)=>a+b,0) + "]");\n}',output_format='report'),
     dict(title=name(1),language='python',code='import json\nfrom pathlib import Path\nprint("PART[%d]" % sum(json.loads(Path('+p(1)+').read_text("utf8"))))',yield_after_ms=15000,output_format='report'),
     dict(title=name(2),language='powershell',code='$entries = Get-Content -Raw -Encoding UTF8 -LiteralPath '+p(2)+' | ConvertFrom-Json\n"PART[$(($entries | Measure-Object -Sum).Sum)]"',yield_after_ms=15000,output_format='report'),
     dict(title=name(3),language='bun',source_type='typescript',code='{\nconst data: number[] = JSON.parse((await import("node:fs")).readFileSync('+p(3)+',"utf8"));\nconsole.log("PART[" + data.reduce((a,b)=>a+b,0) + "]");\n}',yield_after_ms=15000,output_format='report')]
def lookup(folder):
    return {'title':'Прочитать запись по вычисленному ключу','output_format':'report',
        'code':'{\nconst fs=await import("node:fs/promises");const index=JSON.parse(await fs.readFile('+pack(folder.name+'/lookup.json')+',"utf8"));\nnodeRepl.write("ANSWER[" + index["@@KEY@@"] + "]");\n}'}
def in_cell(specs,follow):
    code='// @exec: {"yield_time_ms": 60000}\n'
    code+='const look='+pack(follow)+',specs='+pack(specs)+';\n'
    return code+r'''
const read=async s=>{
  const r=await tools.mcp__native_js__js(s);
  if(r.isError||r.structuredContent?.state==='running')throw Error('operation rejected');
  return r.content.filter(x=>x.type==='text').map(x=>x.text).join('\n');
};
const results=await Promise.allSettled(specs.map(read));
const parts=results.map((r,i)=>{
  if(r.status!=='fulfilled')throw Error(i+' '+r.reason);
  const hits=[...r.value.matchAll(/PART\[(\d+)\]/g)];
  if(hits.length!==1)throw Error('Unexpected branch '+i+' '+r.value.slice(-180));
  return Number(hits[0][1]);
});
if (look) {
  const key=parts.join('-');
  const value=await read({...look,code:look.code.replace('@@KEY@@',key)});
  const match=value.match(/ANSWER\[(N[\da-f]{10})\]/);
  if(!match)throw Error('missing lookup');
  text({parts,answer:match[1]});
} else text({parts});'''
def sniff(blocks,regex):
    if isinstance(blocks,str):message=blocks
    else:message='\n'.join(q.get('text','')for q in blocks)
    hits=re.findall(regex,message)
    if len(hits)!=1:raise ValueError('Wrong number of answers '+str(len(hits))+' '+message[-165:])
    return hits[0]
class Trial:
    def __init__(self,route,folder,case):
        self.route=route
        self.case=case
        self.specs=calls(folder)[:1 if case=='short' else 4]
        self.look=None if case=='short'else lookup(folder)
        self.next=list(enumerate(self.specs))
        self.waiting={}
        self.parts=[None for x in self.specs]
        self.answer=None
        self.responses=[]
        self.requests=[]
        self.codeBytes=0
        self.returnBytes=0
        self.finished=False
    def issue(self,idx,spec):
        cid='call_'+short_id()
        self.waiting[cid]=idx
        self.codeBytes+=len(pack(spec).encode())
        return dict(type='function_call',name='js',namespace='mcp__native_js',arguments=pack(spec),id='item_'+short_id(),call_id=cid,status='completed')
    def responder(self,req):
        assert req['model']==MODEL and req.get('service_tier')in(None,'default','standard') and not self.finished
        self.requests.append(dict(response=len(self.requests)+1,model=MODEL,speed='standard',t=time.perf_counter_ns()))
        if len(self.requests)>9:raise ValueError('Unexpected repeated response')
        for cid,idx in self.waiting.items():
            hits=[v for v in req.get('input',[])if v.get('call_id')==cid and v['type'] in ('custom_tool_call_output','function_call_output')]
            assert len(hits)==1,(idx,len(hits))
            data=hits[0]['output']
            self.responses.append(data)
            self.returnBytes+=len(pack(data).encode())
            if idx=='cell':
                s=data[-1]['text'] if isinstance(data,list)else data
                rec=json.loads(s.split('Output:\n')[-1])
                self.parts=rec['parts']
                self.answer=rec.get('answer')
            elif idx=='final':self.answer=sniff(data,r'ANSWER\[(N[\da-f]{10})\]')
            else:self.parts[idx]=int(sniff(data,r'PART\[(\d+)\]'))
        self.waiting.clear()
        if self.route=='cell' and len(self.requests)==1:
            source=in_cell(self.specs,self.look)
            self.codeBytes+=len(source.encode())
            cid='call_'+short_id()
            self.waiting[cid]='cell'
            return dict(type='custom_tool_call',input=source,name='exec',namespace='functions',id='item_'+short_id(),call_id=cid,status='completed')
        if self.route!='cell':
            if self.next:
                if self.route=='direct' or len(self.next)==1:return self.issue(*self.next.pop(0))
                block=[self.issue(i,s)for i,s in self.next]
                self.next.clear()
                return block
            if self.look and self.answer is None:
                key='-'.join(str(i)for i in self.parts)
                assert re.fullmatch(r'\d+(-\d+){3}',key)
                return self.issue('final',{**self.look,'code':self.look['code'].replace('@@KEY@@',key)})
        self.finished=True
        return dict(id='msg_'+short_id(),type='message',role='assistant',status='completed',content=[dict(type='output_text',text='Проверка завершена.',annotations=[])])
def timed(client,fixture,thread,dataset,case,route,folder):
    trial=Trial(route,folder,case)
    # This is the explicitly local Responses fixture, never the agent or the application.
    fixture.reply=trial.responder
    client.clock_events=[]
    begin=time.perf_counter_ns()
    answers,events=client.turn(thread,[],name='Измерить короткое чтение' if case=='short' else 'Найти запись по четырём суммам')
    elapsed=(time.perf_counter_ns()-begin)/1000000
    calls0=[e for e in events if e['type']=='mcpToolCall']
    assert trial.finished and all(t['server']=='native_js' and t['tool']=='js' and t['status']=='completed' for t in calls0)
    expected=trial.specs+([{**trial.look,'code':trial.look['code'].replace('@@KEY@@',dataset['key'])}] if trial.look else [])
    assert sorted(sha(t['arguments'])for t in calls0)==sorted(sha(t)for t in expected),'inputs differ'
    assert trial.parts==dataset['sums'][:len(trial.specs)] and trial.answer==(dataset['expected']if trial.look else None)
    timelines={}
    for event,key,instant in client.clock_events:
        timelines.setdefault(key,{})[event.split('/')[1]]=round((instant-begin)/1000000,3)
    records=[]
    for op in calls0:
        t=timelines[op['id']]
        records.append(dict(language=op['arguments'].get('language','node'),input=sha(op['arguments']),duration=op.get('durationMs'),
                            child=op['arguments']['title'].startswith('Прочитать'),**t))
    independent=[q for q in records if not q['child']]
    overlap=sum(x['completed']-x['started']for x in independent)-(max(x['completed']for x in independent)-min(x['started']for x in independent))
    gap=next((x['started']-max(z['completed']for z in independent)for x in records if x['child']),None)
    return dict(ok=True,ms=round(elapsed,3),answer=trial.answer,sums=trial.parts,requests=len(trial.requests),toolArgsBytes=trial.codeBytes,
        outputBytes=trial.returnBytes,calls=records,overlapMinusGaps=round(overlap,3),gap=round(gap,3)if gap is not None else None)
def run(cli,profile,label,blocks):
    assert __debug__ and 1<=blocks<=10 and profile.is_relative_to(ROOT/'work') and label.replace('-','').isalnum()
    project=profile.parent/'Задания'
    dataset_dir=project/'bench-4'
    dataset_dir.mkdir(exist_ok=True)
    data=prepare(dataset_dir,566)
    out=ROOT/'evidence'/('bench-'+label+'.json')
    logs=ROOT/'work'/('bench-'+label)
    logs.mkdir(exist_ok=True)
    marker=profile/'code-mode/native-plugin/current.json'
    conf=profile/'config.toml'
    pinned=dict(cli=sha(cli.read_bytes()),plugin=sha(marker.read_bytes()),config=sha(conf.read_bytes()),
             script=sha(Path(__file__).read_bytes()),transport=sha((ROOT/'tests/local_host.py').read_bytes()),data=data,blocks=blocks)
    if out.exists():
        output=json.loads(out.read_bytes())
        assert output['pinned']==pinned and output['complete']==False
    else:
        status=json.loads(marker.read_bytes())
        output=dict(pinned=pinned,engine=status['engine'],version=status['version'],auth=False,inference=False,provider='loopback',complete=False,cases=[])
    def save():
        temp=out.with_suffix('.tmp')
        temp.write_text(json.dumps(output,indent=2,ensure_ascii=False),'utf8')
        temp.replace(out)
    save()
    # Full permutations balance both early and late arms. Cold, then warm on the same connection.
    perms=list(itertools.permutations(ROUTES))
    for block in range(blocks):
        order=perms[[0,5,3,2,1,4,0,5,3,2][block]]
        for case in (('short','bundle') if block%2==0 else ('bundle','short')):
            for place,route in enumerate(order):
                if any(c['case']==case and c['block']==block and c['route']==route for c in output['cases']):continue
                assert sha(conf.read_bytes())==pinned['config'] and sha(marker.read_bytes())==pinned['plugin']
                start=time.perf_counter_ns()
                rec=dict(case=case,block=block,route=route,place=place,results=[])
                try:
                    with local_host(cli,profile,project,logs/(case+'-'+str(block)+'-'+route+'-'+short_id()+'.log'),CONF)as(app,fixture):
                        h=app.start()
                        tid=h['thread']['id']
                        live=app.catalog(tid)
                        assert len([r for r in live if r['name']=='native_js' and 'js'in r.get('tools',{})])==1
                        assert h['sandbox']['type']=='readOnly' and h['approvalPolicy']=='never'
                        rec.update(setupMs=round((time.perf_counter_ns()-start)/1000000,3),tid=sha(tid))
                        for state in ('cold','warm'):
                            rec['results'].append(dict(state=state,**timed(app,fixture,tid,data,case,route,dataset_dir)))
                except Exception:
                    rec['failure']=traceback.format_exc()[-990:]
                    print(case,route,rec['failure'],flush=True)
                output['cases'].append(rec)
                save()
                print(block,case,route,[r['ms']for r in rec['results']],flush=True)
                if blocks==1 and 'failure'in rec:raise RuntimeError('Pilot failed, see receipt')
    output.update(complete=True,failures=sum('failure'in row for row in output['cases']))
    save()
    print(len(output['cases']),'sessions',sum(len(r['results'])for r in output['cases']),'turns',output['failures'],'failures')
    if output['failures']:raise SystemExit(2)
if __name__=='__main__':run(Path(sys.argv[1]),Path(sys.argv[2]).resolve(),sys.argv[3],int(sys.argv[4]))
