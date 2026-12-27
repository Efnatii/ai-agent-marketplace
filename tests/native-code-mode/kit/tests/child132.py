"""Verify real App Server child threads with deterministic inputs on a private loopback model."""
from pathlib import Path
import sys,re,threading,hashlib,json
sys.dont_write_bytecode=True
from installed_server import root,install
from local_host import local_host,pack,MODEL,Fixture,short_id
from harness129 import check,load,make,digest
from roundtrip import result

class Plan:
    reply=Fixture.reply
    plan=Fixture.plan
    def __init__(self,inputs):
        self.items=[];self.requests=[];self.responses=[];self.expect=None
        self.plan(inputs)

def stages(role,review):
    version=dict(title='Прочитать версию Native · '+role,op='help')
    def calls(phase):
        marker=pack(role)
        def x(lang,code):
            return dict(title=phase+' · '+lang+' · '+role,language=lang,code=code,**({}if lang=='node' else {'yield_after_ms':13500}))
        rows=[
            x('node','const ncmMarker='+marker+';nodeRepl.write(ncmMarker)' if phase=='Записать' else 'nodeRepl.write(ncmMarker)'),
            x('python','ncmMarker='+marker+'\nprint(ncmMarker)' if phase=='Записать' else 'print(ncmMarker)'),
            x('powershell',('$ncmMarker='+marker+'\n' if phase=='Записать'else '')+'[Console]::WriteLine($ncmMarker)'),
            x('bun',('const ncmMarker='+marker+';' if phase=='Записать'else '')+'console.log(ncmMarker)')]
        return rows[1:] if review else rows
    def cell(rows):
        return """const batch="""+pack(rows)+""";
        const jobs=await Promise.allSettled(batch.map(async a=>{
         const r=await tools.mcp__native_js__js({...a,output_format:'raw'}),s=r.structuredContent;
         if(r.isError)throw Error((r.content?.[0]?.text||'no error string').slice(-120));
         if(a.op==='help')return s?.version??'missing';
         if(s?.job_id&&s.exit_code!==0)throw Error('exit '+s.exit_code);
         return String(s?.stdout?.text??s?.streams?.stdout?.text??r.content?.[0]?.text).trim();
        }));
        text(JSON.stringify(jobs.map(x=>x.status==='fulfilled'?x.value:String(x.reason).slice(-148))));"""
    return [cell([version,*calls('Записать')]),cell(calls('Прочитать'))]
def decode(rows):
    return [result([r]) for r in rows if 'Script completed'in pack(r)]
def main(label,tag,catalog,baseline=None):
    base=Path(baseline).resolve() if baseline else root
    check(__debug__ and re.fullmatch('(?:pilot[0-9]+|(?:remote|local|field)1(?:29|30|31|32))',label) and re.fullmatch('[a-z0-9-]+',tag),'test id')
    folder=base/'work'/('mp-'+label)
    home=folder/'codex';work=folder/'Задания'
    for p in (folder,home,work):check(p==p.resolve() and p.is_dir() and p.is_relative_to(base/'work'),'use local test home')
    check(not(home/'auth.json').exists(),'No credentials')
    before=digest(home/'config.toml')
    inventory=load(base/'inventory.json');version=load(base/'plugins/native-code-mode/plugin.json')['version']
    plug=home/'plugins/cache/efnatii-ai-agent-marketplace/native-code-mode'/version
    for k,h in inventory.items():
        if k.startswith('plugins/'):check(digest(plug/k.split('/',2)[2])==h,k)
    output=root/'work'/('agents-'+tag);output.mkdir()
    evidence=dict(inventory=digest(base/'inventory.json'),version=version,test=digest(__file__),model=MODEL,speed='standard',inference=False,agents={})
    markers={'NCM_'+short_id()+'_'+k:k for k in ['A','B']}
    cli=install.prepare.resolve_tools()/'codex.exe'
    source=Path(catalog).resolve(strict=True)
    checked,=[m for m in load(source)['models'] if m['slug']==MODEL]
    check('medium'in [e['effort']for e in checked['supported_reasoning_levels']],'declared model')
    check(checked.get("multi_agent_version")=="v1","requires the existing v1 role fixture")
    pinned=output/'registered.json'
    make(pinned,dict(models=[checked]))
    evidence.update(modelCatalog=digest(pinned),reviewRequired=checked.get('node_repl_auto_review_required'))
    # Do not synthesize approvals. In this registered profile Node requires
    # a real guardian. Keep that case separate from the three language probes.
    review=bool(checked.get('node_repl_auto_review_required'))
    evidence['runtimes']=([]if review else ['node'])+['python','powershell','bun']
    n=len(evidence['runtimes'])
    extra=['features.multi_agent=true','model_catalog_json='+pack(str(pinned)),'model_reasoning_effort="medium"',
           'features.multi_agent_v2.enabled=false','agents.default_subagent_model='+pack(MODEL),
           'agents.max_depth=1','agents.max_concurrent_threads_per_session=3']
    with local_host(cli,home,work,output/'host.log',extra) as(c,server):
        info=c.start();tid=info['thread']['id']
        check(info['sandbox']['type']=='readOnly' and not info['sandbox'].get('networkAccess'),'isolation')
        check(any(s['name']=='native_js'and s['tools'].get('js')for s in c.catalog(tid)),'registration')
        plans={k:Plan(stages(k,review))for k in markers.values()}
        old=server.reply
        notes=[]
        lock=threading.Lock()
        def dispatch(req):
            with lock:
                users=[pack(m.get('content',[]))for m in req.get('input',[]) if m.get('role')=='user']
                child=next((role for key,role in markers.items() if any(key in s for s in users)),None)
                developer=pack([m for m in req.get('input',[])if m.get('role')=='developer'])
                reference='native-code-mode/'+version+'/skills/native-execution/SKILL.md'
                notes.append([child or 'parent',req.get('model'),req.get('service_tier'),reference in developer and 'native-code-mode:native-execution' in developer])
                return plans[child].reply(req) if child else old(req)
        server.reply=dispatch
        launch="""// @exec: {"yield_time_ms": 60000}\nconst children=await Promise.allSettled("""+pack(list(markers))+""".map(message=>tools.multi_agent_v1__spawn_agent({
          message,model:"""+pack(MODEL)+""",reasoning_effort:"medium",fork_context:false
        })));
        const ids=children.map(x=>x.status==='fulfilled'?x.value.agent_id:null);
        if(ids.some(x=>!x))throw Error('Spawn '+JSON.stringify(children).slice(0,240));
        let pending=ids.slice();
        while(pending.length){
          const r=await tools.multi_agent_v1__wait_agent({targets:pending,timeout_ms:60000});
          if(r.timed_out||!Object.keys(r.status).length)throw Error('Children timed out');
          for(const [key,done]of Object.entries(r.status)){
            if(!done||typeof done!=='object'||!('completed'in done))throw Error('Child status '+JSON.stringify(done).slice(0,210));
            pending=pending.filter(x=>x!==key);
          }
        }
        text(JSON.stringify(ids));"""
        first,last=stages('PARENT',review)
        try:
            out,events=c.turn(tid,[first,launch,last],name='Сверить версии и разделение четырёх сред у двух субагентов',timeout=154)
        finally:
            make(output/'trace.json',dict(requests=notes,errors=server.failures,events=[(m,b.get('threadId'),b.get('item',{}).get('type'))for m,b in c.events if m in ('turn/completed','item/completed')],outputs={**{k:v.responses for k,v in plans.items()},'parent':server.responses}))
        mainRows=decode(out)
        check(len(mainRows)==3 and len(mainRows[1])==2,'parent result shape')
        uids=mainRows[1]
        check(len(set(uids+[tid]))==3,'distinct threads')
        for who,thread in zip(['PARENT','A','B'],[tid,*uids]):
            answers=[mainRows[0],mainRows[-1]] if who=='PARENT' else decode(plans[who].responses)
            check(answers==[[version]+[who]*n,[who]*n],who+' '+str(answers)[:480])
            th=c.rpc('thread/read',dict(threadId=thread,includeTurns=True))['thread']
            if who!='PARENT':check(tid in pack(th.get('source')),'child not linked to parent')
            steps=[e for turn in th['turns']for e in turn['items']]
            calls=[e for e in steps if e['type']=='mcpToolCall']
            good=[e for e in calls if e['status']=='completed']
            check(len(good)==len(calls)==1+2*n and all(e['server']=='native_js' and e['arguments'].get('title')for e in calls),'history '+who)
            check([e['arguments']['op'] for e in calls if 'op'in e['arguments']]==['help'],'version query')
            check(not any(e['type']=='commandExecution'for e in steps),'terminal')
            evidence['agents'][who]=dict(id=hashlib.sha256(thread.encode()).hexdigest(),nodeTested=not review,successful=len(good),outputs=answers,methods=[e['arguments'].get('language')or e['arguments']['op'] for e in calls])
        check(not server.failures and all(x[1]==MODEL and x[2]in (None,'default','standard')for x in notes),'fixture')
        evidence['skills']={role:all(n[3]for n in notes if n[0]==role) for role in ['parent','A','B']}
        check(all(evidence['skills'].values()),'skill delivery')
        evidence.update(events=len(notes),shell=0,calls=sum(len(p['methods']) for p in evidence['agents'].values()))
    check(before==digest(home/'config.toml'),'configuration drift')
    evidence.update(accepted=True,unchanged=True,cli=digest(cli))
    make(output/'result.json',evidence)
    print(version,'3 threads,',n,'languages,',evidence['calls'],'Native calls. Role checks passed.')
if __name__=='__main__':main(*sys.argv[1:])
