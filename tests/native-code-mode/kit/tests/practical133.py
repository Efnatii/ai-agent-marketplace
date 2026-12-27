"""Run the selected recipes on the user's installed packages through a fresh ephemeral App Server.
The caller supplies the existing profile explicitly. No untrusted source code or model output is executed.
"""
from pathlib import Path
import hashlib,json,os,sys,subprocess,threading,queue,itertools,re,contextlib
sys.dont_write_bytecode=True
from installed_server import Live,root,install
from harness129 import make,load,digest,check
from local_host import Fixture,MODEL,pack
from roundtrip import result
plugin=root/'plugins/native-code-mode'
class Ephemeral(Live):
    def __init__(self,cli,home,work,fixture,preview):
        self.i=itertools.count(1)
        self.q=queue.Queue()
        self.events=[]
        self.work=work
        self.fixture=fixture
        self.err=open(os.devnull,'wb')
        assert fixture.url.startswith('http://127.0.0.1:') and MODEL=='openrouter/openrouter-free' # local_host protocol label only
        args=[str(cli),'app-server']
        for key in (f'model={pack(MODEL)}','service_tier="default"','model_provider="fixture"',
            'model_providers.fixture.name="Offline conformance test"',
            f'model_providers.fixture.base_url={pack(fixture.url)}','model_providers.fixture.wire_api="responses"',
            'model_providers.fixture.requires_openai_auth=false','model_providers.fixture.request_max_retries=0',
            'model_providers.fixture.stream_max_retries=0'):
            args+=['-c',key]
        if preview:
            args+=['-c','mcp_servers.native_js.args='+pack(['--max-semi-space-size=8',str(plugin/'server.mjs')])]
        self.proc=subprocess.Popen(args,env={**os.environ,'CODEX_HOME':str(home)},cwd=work,
            stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=self.err,creationflags=subprocess.CREATE_NO_WINDOW)
        def read():
            try:
                for line in self.proc.stdout:self.q.put(json.loads(line))
            finally:self.q.put(None)
        self.reader=threading.Thread(target=read,daemon=True)
        self.reader.start()

def run(profile,tag,mode):
    home=Path(profile).resolve(strict=True)
    check(__debug__ and re.fullmatch('[a-z0-9-]{2,30}',tag) and mode in ('preview','installed'),'mode')
    check((home/'packages/native/runtimes.json').is_file(),'Expected managed runtimes')
    work=root/'work'/('practical-'+tag)
    check(work.resolve()==work and work.is_relative_to(root/'work'),'Directory')
    work.mkdir(exist_ok=False,parents=True)
    cli=install.prepare.resolve_tools()/'codex.exe'
    config=home/'config.toml'
    before=digest(config)
    release=load(plugin/'plugin.json')['version']
    check(release=='1.0.33','version')
    engine,=(plugin/'native-releases').iterdir()
    stamp=(engine/'flow.sha256').read_text('ascii').strip()
    tests=root/'tests'
    recipes=load(tests/'recipes-130.json')
    cases=load(tests/'real-choice-130.json')
    assert [r[0] for r in recipes]==[q[0] for q in cases[:12]]
    state=dict(inventory=digest(root/'inventory.json'),script=digest(__file__),recipes=digest(tests/'recipes-130.json'),
               tasks=digest(tests/'real-choice-130.json'),cli=digest(cli),version=release,flow=stamp,mode=mode,
               inference=False,speed='standard',calls=0,terminal=0,cases=[],turns=[],accepted=False)
    save=lambda:(work/'checks.json').write_bytes((json.dumps(state,ensure_ascii=False,indent=2)+'\n').encode('utf8'))
    fx=Fixture()
    def turn(caption,source):
        replies,events=c.turn(tid,[source],name=caption,timeout=118)
        rows=[e for e in events if e['type']=='mcpToolCall']
        state['terminal']+=sum(e['type']=='commandExecution' for e in events)
        state['calls']+=len(rows)
        state['turns'].append(dict(caption=caption,source=hashlib.sha256(source.encode()).hexdigest(),
            operations=[e['arguments'].get('op') or ('wait' if 'job_id' in e['arguments'] else e['arguments'].get('language','node'))for e in rows]))
        save()
        check(not state['terminal'] and all(e['server']=='native_js' and e['tool']=='js' and e.get('status')=='completed'and e['arguments'].get('title') for e in rows),'unexpected event')
        return result(replies)
    try:
        with contextlib.closing(Ephemeral(cli,home,work,fx,mode=='preview')) as c:
            c.init()
            t=c.rpc('thread/start',dict(model=MODEL,modelProvider='fixture',serviceTier='default',
                         allowProviderModelFallback=False,cwd=str(work),ephemeral=True))
            tid=t['thread']['id']
            check(t['model']==MODEL and t['modelProvider']=='fixture' and t.get('serviceTier') in (None,'default','standard'),'offline selection')
            check(any(s['name']=='native_js'and 'js'in s['tools']for s in c.servers(tid)),'Native not connected')
            seed="""from openpyxl import Workbook
book=Workbook()
sheet=book.active
sheet.title='Ввод'
sheet.append(['Партия','Количество','Итог'])
sheet.append([4,9,'=A2*B2'])
sheet['C2'].number_format='0.00'
sheet['D2']='=1+2'
book.create_sheet('Резерв')
book.save('sample.xlsx')
book.save('test.xlsx')
book.close()
print(2)"""
            node=r'''const draft='function quote() {function nested(){}}; function price(){}';
const rawRows='name,id\n"QF,7",1\n"Ввод\nЗапас",2\n"Клемма ""А""",3';
nodeRepl.write('ready')'''
            init="""const entry=await tools.mcp__native_js__js({op:'kit',title:'Загрузить проверенные функции Code Mode',output_format:'raw'});
const kit=entry.structuredContent;
if(entry.isError||kit?.version!=="""+pack(release)+"""||kit?.sha256!=="""+pack(stamp)+""")throw Error('kit '+kit?.version);
store("verified_flow_130",kit);
const f=eval(kit.script)(tools,{catalog:()=>ALL_TOOLS,resources:kit.resources});
const rows=await Promise.allSettled(["""+pack(dict(title='Запомнить исходники в Node',language='node',code=node))+","+pack(dict(title='Подготовить две контрольные книги Excel',language='python',code=seed))+"""].map(x=>f.native(x)));
text(JSON.stringify(rows.map(r=>r.status==='fulfilled'?String(r.value.structuredContent?.stdout?.text??r.value.content?.[0]?.text).trim():String(r.reason).slice(0,160))));"""
            inputs=turn('Подготовить данные в двух средах',init)
            check(inputs==['ready','2'],inputs)
            books={n:digest(work/n)for n in ['sample.xlsx','test.xlsx']}
            # Independent branches retain the session they actually need.
            for subset in [[0,6,8,9],[1,7,10],[2,11],[3],[4],[5]]:
                choices={k:dict(title=title,code=code)for _,k,title,code,_ in recipes}
                src="""const kit=load("verified_flow_130");
const f=eval(kit.script)(tools,{catalog:()=>ALL_TOOLS,resources:kit.resources});
const branches="""+pack(choices)+""";
const rows=await Promise.allSettled("""+pack([cases[i][1]for i in subset])+""".map(async q=>{
 const {choice,reply}=await f.auto(q,branches);
 const s=reply.structuredContent;
 if(reply.isError||s?.exit_code||s?.stderr?.text)throw Error('Native '+(s?.stderr?.text||reply.content[0].text).slice(-190));
 return {key:choice.key,version:choice.version??null,value:String(s?.stdout?.text??s?.streams?.stdout?.text??reply.content[0].text).trim()};
}));
text(JSON.stringify(rows.map(r=>r.status==='fulfilled'?r.value:{failure:String(r.reason).slice(-220)})));"""
                replies=turn('Проверить расчёт · '+', '.join(recipes[i][0]for i in subset),src)
                check(len(replies)==len(subset),'branch count')
                for i,v in zip(subset,replies):
                    tag,key,_,_,answer=recipes[i]
                    ok=v.get('key')==key and v.get('value')==answer and bool(v.get('version'))==('/'in key)
                    state['cases'].append(dict(case=tag,ok=ok,**v))
                save()
            check(not fx.failures and not any(k=='rejectedRequest'for k,_ in c.events),'client errors')
            state['workbooksUnchanged']=books=={n:digest(work/n)for n in books}
            all_ok=all(r['ok']for r in state['cases'])
            check(len(state['cases'])==12 and state['workbooksUnchanged'] and all_ok,[r for r in state['cases']if not r['ok']])
    finally:
        fx.close()
        state['unchanged']=before==digest(config)
        save()
    check(state['unchanged'] and c.proc.returncode==0,'changed profile or server exit')
    state['accepted']=True
    save()
    print(state['version'],mode,len(state['cases']),'cases',state['calls'],'calls')
if __name__=='__main__':run(*sys.argv[1:])
