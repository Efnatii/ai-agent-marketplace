"""Real app-server and Code Mode, offline scripted model transport only."""
from pathlib import Path
import json,sys,tempfile,time,hashlib
sys.dont_write_bytecode=True
from live61 import ROOT,PLUGIN,binary,receipt
from local_host import local_host,pack

def verify(home,disabled=False):
    home=Path(home).resolve()
    assert (home/'.release61-lab').read_text(encoding='utf8').strip()=='synthetic-61' and not (home/'auth.json').exists()
    engine,=(PLUGIN/'native-releases').iterdir()
    pin=(engine/'flow.sha256').read_text(encoding='utf8').strip()
    cfg=json.loads((home/'packages/native/runtimes.json').read_bytes())
    command={'command':cfg['node'],'args':['--max-semi-space-size=8',str(PLUGIN/'server.mjs')],
             'cwd':str(PLUGIN),'startup_timeout_sec':30,'tool_timeout_sec':180,'supports_parallel_tool_calls':True}
    extra=['mcp_servers.native_js.'+k+'='+pack(v) for k,v in command.items()] if not disabled else []
    if not disabled:extra+=['mcp_servers.native_js.env.CODEX_HOME='+pack(str(home))]
    extra+=['sandbox_mode="danger-full-access"']
    with tempfile.TemporaryDirectory(prefix='app-test-',dir=home.parent) as fresh:
        profile=Path(fresh)/'empty'
        profile.mkdir()
        work=Path(fresh)/'documents'
        work.mkdir()
        (work/'line.ts').write_text('const count: number = 17;\nconsole.log(count * 3);\n','utf8')
        (work/'line.js').write_text('console.log(Number(process.argv[2]) * 3);\n','utf8')
        (work/'line.ps1').write_text('param([int]$n)\nWrite-Output ($n * 3)\n','utf8')
        rules=(PLUGIN/'skills/native-execution/references/agents-fragment.md').read_text('utf8')
        if not disabled:(profile/'AGENTS.md').write_text(rules,'utf8')
        state=dict(mode='synthetic',provider='loopback',live_model=False,enabled=not disabled,script=pin,phases=[])
        if not disabled:state['rules_sha256']=hashlib.sha256(rules.encode('utf8')).hexdigest()
        with local_host(binary(home),profile,work,Path(fresh)/'err.txt',extra) as (client,fixture):
            tid=client.start()['thread']['id']
            if disabled:
                status=client.rpc('mcpServerStatus/list',dict(threadId=tid,detail='full',limit=100))['data']
            else:status=client.catalog(tid)
            target=[v for v in status if v['name']=='native_js']
            state['tools']=sorted(target[0]['tools']) if target else []
            assert ('js' in state['tools'])!=disabled
            def phase(ident,source,tid=tid):
                t=time.monotonic()
                answers,events=client.turn(tid,['// @exec: {"yield_time_ms": 60000}\n'+source],name='Проверить '+ident,timeout=165)
                answer=pack(answers).replace('\\"','"')
                calls=[e for e in events if e.get('type')=='mcpToolCall']
                if ident=='failure':
                    assert len(calls)==2
                    a,b=calls
                    assert 'code' in a['arguments'] and set(b['arguments'])=={'title','show_error'} and b['arguments']['show_error'] is True
                    original=a['result']['_meta']
                    displayed=b['result']['_meta']
                    assert original.get('native-execution/is-error') and displayed.get('native-execution/is-error')
                    assert not original.get('ui',{}).get('resourceUri') and displayed['ui']['resourceUri'].endswith('/latest.html')
                    assert original['native-execution/code-mode-parent']==displayed['native-execution/code-mode-parent']
                    state['failure']={'executions':1,'same_cell_views':1,'error_preserved':True,'visible_resource':True}
                assert not any(e.get('type')=='commandExecution' for e in events)
                assert all(e['server']=='native_js' for e in calls)
                assert 'ACCEPT61' in answer,(ident,answer[-780:])
                if ident=='data':
                    args=[e['arguments'] for e in calls]
                    assert len(args)>=5 and 'code' in args[0] and 'code' not in args[1]
                    assert args[1]['edit']['action']=='rerun' and args[0]['args']!=args[1]['args']
                    assert sum(a.get('op')=='table.check' for a in args)==3
                    assert all(a.get('op')=='table.check' or 'job_id' in a for a in args[2:-1])
                    assert len(args[-1]['job_ids'])==2
                    state['input_changes']=dict(same_source=True,values=[4,4.5],checks=['ok','application'],
                        background_check=False,exit_code=0,group_completed=2,group_invalid=1)
                if ident in ('resume','control'):
                    arguments=[e['arguments'] for e in calls]
                    edits=[a['edit']['action'] for a in arguments if a.get('edit')]
                    reads=sum(a.get('op')=='checkpoint.get' for a in arguments)
                    if ident=='control':
                        assert edits==['history','rerun'] and reads==0
                    else:
                        assert edits==['rerun'] and reads==2
                    state.setdefault('continuation',{})[ident]=dict(value=21,reruns=edits.count('rerun'),
                        history_lookups=edits.count('history'),matched_checkpoint_reads=int(bool(reads)),
                        other_version_refused=bool(reads),extra_checks=len(calls)-2)
                print(ident,len(calls),answer[-320:],flush=True)
                state['phases'].append(dict(id=ident,calls=len(calls),ms=round((time.monotonic()-t)*1000),terminal_calls=0))
                return answer
            lookup=r"""
const name='mcp__native_js__js';
const exact=typeof ALL_TOOLS!=='undefined'&&ALL_TOOLS.find(e=>e.name===name);
const found=exact||typeof tools.tool_search==='function'&&(await tools.tool_search({query:'native_js js language code script_path',limit:12})).tools.find(e=>e.name===name);
"""
            if disabled:
                phase('disabled',lookup+"if(found)throw Error('unexpected'); text('ACCEPT61 unavailable');")
                state['status']='unavailable'
            else:
                init=lookup+"""
if(!found)throw Error('Основной инструмент не найден');
const kit=await tools[name]({title:'Подготовить Code Mode для проверки',op:'kit',output_format:'raw'});
const result=kit.structuredContent;
if(kit.isError||!result?.script||result?.sha256!=="""+pack(pin)+""")throw Error('Клиент не готов '+JSON.stringify([kit.isError,kit.content?.[0]?.text?.slice(0,125),result?.script?.length,result?.sha256]));
store('checked61',result);
"""
                prefix=r"""
const kit61=load('checked61');
const f=eval(kit61.script)(tools,{catalog:()=>ALL_TOOLS,scope:'lab61'});
const asText=r=>r.structuredContent?.stdout?.text??r.content?.filter(v=>v.type==='text').map(v=>v.text).join('\n');
const assure=(n,m)=>{if(!n)throw Error(m)};
"""
                manifest_version=json.loads((PLUGIN/'plugin.json').read_text('utf8'))['version']
                phase('load',init+prefix+"assure(kit61.version==="+pack(manifest_version)+",'package mismatch');"+"""
const manifest=await f.health({synthetic:true,rules:'packaged'});
assure(manifest.available&&manifest.version===kit61.version,'version');
text(['ACCEPT61',manifest.version,kit61.script.length,manifest.stage]);""")
                for file in ('exchange','batch','data','checkpoint','control','resume','files','failure'):
                    if file=='control':
                        cut=len(client.events)
                        client.rpc('thread/compact/start',{'threadId':tid},timeout=30)
                        deadline=time.monotonic()+32
                        while not any(k=='turn/completed' and v.get('threadId')==tid for k,v in client.events[cut:]):
                            client.take(deadline)
                        actual=[v['turn']['status'] for k,v in client.events[cut:] if k=='turn/completed' and v.get('threadId')==tid]
                        types=[v['item']['type'] for k,v in client.events[cut:] if k=='item/completed']
                        assert actual==['completed'] and 'contextCompaction' in types,(actual,types,fixture.failures)
                        state['compaction']={'rpc':'thread/compact/start','items':types,'provider':'loopback'}
                        print('compaction confirmed',types,flush=True)
                    phase(file,prefix+(ROOT/'tests'/('cell61-'+file+'.js')).read_text('utf8'))
                state['status']='verified'
                state['asserted_operations']={'cross_language':'Щит 51','stale_version_refused':True,
                    'rejected_invalid_batch':30,'other_row_completed':True,'tail_bytes':3,'full_pages':3,'full_bytes':83003,
                    'file_results':[51,51,51,12],'initial':12,'edited':18,'continued':21}
                state['version']=manifest_version
            assert not fixture.failures
            state['model_network_requests']=0
        receipt('code-mode-'+('off' if disabled else 'on')+'-61',state)

if __name__=='__main__':verify(sys.argv[1],'--disabled' in sys.argv)
