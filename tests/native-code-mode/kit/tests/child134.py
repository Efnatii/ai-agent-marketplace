"""Verify real App Server child threads with deterministic inputs on a private loopback model."""
from pathlib import Path
import sys,re,threading,hashlib,json
sys.dont_write_bytecode=True
from installed_server import root,install
import local_host
# Match the registered role catalog on the local loopback protocol fixture.
local_host.MODEL="gpt-6.1-terra"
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
    check(__debug__ and re.fullmatch('(?:pilot[0-9]+|(?:remote|local|field)1(?:29|30|31|32|33|34))',label) and re.fullmatch('[a-z0-9-]+',tag),'test id')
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
    check(checked.get("multi_agent_version")=="v2","requires the existing v2 role fixture")
    pinned=output/'registered.json'
    make(pinned,dict(models=[checked]))
    evidence.update(modelCatalog=digest(pinned),reviewRequired=checked.get('node_repl_auto_review_required'))
    # Do not synthesize approvals. In this registered profile Node requires
    # a real guardian. Keep that case separate from the three language probes.
    review=bool(checked.get('node_repl_auto_review_required'))
    evidence['runtimes']=([]if review else ['node'])+['python','powershell','bun']
    n=len(evidence['runtimes'])
    extra=['features.multi_agent=true','model_catalog_json='+pack(str(pinned)),'model_reasoning_effort="medium"',
           'features.multi_agent_v2.enabled=false',
           'agents.default_subagent_model='+pack(MODEL),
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
                peer=re.search(r'You are .?/root/verify_([ab])',developer)
                if peer:child=peer[1].upper()
                if child is None:
                    origin=[pack(m)for m in req.get('input',[])if m.get('type') in ('message','agent_message') and m.get('role') not in ['developer','system']]
                    child=next((who for key,who in markers.items()if any(key in text for text in origin)),None)
                reference='native-code-mode/'+version+'/skills/native-execution/SKILL.md'
                notes.append([child or 'parent',req.get('model'),req.get('service_tier'),reference in developer and 'native-code-mode:native-execution' in developer,sorted(set(re.findall(r'/root/verify_[ab]',developer))),[v['type']for v in req['input'][-5:]]])
                return plans[child].reply(req) if child else old(req)
        server.reply=dispatch
        def collab(name,params):
            return dict(type='function_call',name=name,namespace='collaboration',arguments=pack(params))
        launch=[collab('spawn_agent',dict(message=message,task_name='verify_'+role.lower(),
                model=MODEL,reasoning_effort="medium",fork_turns='none'))for message,role in markers.items()]
        first,last=stages('PARENT',review)
        try:
            out,events=c.turn(tid,[first,*launch,collab('wait_agent',dict(timeout_ms=60000)),last],
                              name='Проверить загрузку Native у двух дочерних потоков',timeout=204)
            deadline=__import__('time').monotonic()+72
            def completed_children():
                return {v['threadId']for k,v in c.events if k=='turn/completed' and v.get('threadId')and v['threadId']!=tid}
            while not server.failures and len(completed_children())<2 and len([a for a in events if a.get('type')=='subAgentActivity'])>=2:
                c.take(deadline)
        finally:
            make(output/'trace.json',dict(requests=notes,errors=server.failures,
                 returned=[str(v)[:200]for v in server.responses if 'Script completed'not in str(v)][:5],
                 streams=[(k,v.get('threadId'),v.get('thread',{}).get('id'),list(v.get('item',{}).keys()))for k,v in c.events if k=='thread/started' or v.get('item',{}).get('type')=='subAgentActivity'],
                 children={role:len(task.responses) for role,task in plans.items()},
                 events=[(m,b.get('threadId'),b.get('item',{}).get('type'),b.get('item',{}).get('receiverThreadIds',[]))for m,b in c.events if m in ('turn/completed','item/completed')]))
        mainRows=decode(out)
        check(len(mainRows)==2,'parent result shape')
        uids=[]
        for ev in events:
            if ev['type']=='collabAgentToolCall':
                for rid in ev.get('receiverThreadIds',[]):
                    if rid!=tid and rid not in uids:uids.append(rid)
        if not uids:
            agents={a.get('agentPath',''):a.get('agentThreadId') for a in events if a.get('type')=='subAgentActivity' and a.get('model')==MODEL}
            check(len(agents)==2,'agent activity '+str(agents))
            uids=[agents['/root/verify_'+k]for k in ('a','b')]
            check(set(uids)==completed_children(),'wrong child threads')
        check(len(uids)==len(set(uids))==2 and tid not in uids,'distinct threads')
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
