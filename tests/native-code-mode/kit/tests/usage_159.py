"""Stock App Server. Reuse one program, change arguments, resolve Playwright and measure local HTML offline."""
from pathlib import Path
import sys, re, uuid, json, hashlib
sys.dont_write_bytecode = True
root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / 'tests'))
from application_157 import local_host, pack, result, install, read

query = 'Измерить размеры main в пикселях при двух размерах окна после отрисовки страницы без видимых окон'
script = """import fs from 'node:fs/promises';
const jobs = await Promise.allSettled(process.argv.slice(1).map(f => fs.readFile(f, 'utf8')));
console.log(jobs.length);"""
program = """import { chromium } from 'playwright';
import { createReadStream } from 'node:fs';
import { createHash } from 'node:crypto';
const executablePath = process.argv[1];
const hash = createHash('sha256');
for await (const chunk of createReadStream(executablePath)) hash.update(chunk);
if (hash.digest('hex') !== process.argv[2]) throw Error('Unverified browser');
const browser = await chromium.launch({ headless: true, executablePath, timeout: 15000 });
try {
    const page = await browser.newPage({offline:true, serviceWorkers:'block'});
    await page.setContent('<style>main{width:320px;height:80px}@media(max-width:500px){main{width:220px;height:120px}}</style><main>42</main>');
    const sizes = [];
    for (const width of [360, 1280]) {
        await page.setViewportSize({width, height:640});
        sizes.push(await page.locator('main').evaluate(x => [x.offsetWidth, x.offsetHeight, x.textContent]));
    }
    console.log(JSON.stringify(sizes));
} finally {
    await browser.close();
}"""
flow = """
if (typeof tools.tool_search === 'function') {
    await tools.tool_search({query:'native_js js language python powershell bun code script_path', limit:1});
}
async function call(args) {
    const res = await tools.mcp__native_js__js({...args,output_format:'raw'});
    if (res.isError) throw Error(JSON.stringify(res.content).slice(0,350));
    const value = res.structuredContent;
    if (value?.state === 'running') return await call({title:'Дождаться результата',job_id:value.job_id,wait_ms:15000});
    if (value?.exit_code) throw Error('exit '+value.exit_code+' '+value.stderr?.text?.slice(0,320));
    return value;
}
const initial = await call({title:'Сверить число файлов',language:'node',mode:'isolated',code_ref:spec.key,code:spec.script,args:spec.files,yield_after_ms:15000});
const updated = await call({title:'Показать прочитанные значения',edit:{ref:initial.source_revision.ref,changes:[{start:3,end:3,expected:'console.log(jobs.length);',text:'for (const job of jobs) console.log(JSON.stringify(job.status === "fulfilled" ? job.value : {error:job.reason.message}));'}]},args:spec.files,yield_after_ms:15000});
const replay = await call({title:'Прочитать в обратном порядке с повтором',edit:{ref:updated.source_revision.ref,action:'rerun'},args:[spec.files[1],...spec.files],yield_after_ms:15000});
const guide = await call({title:'Подобрать библиотеку для проверки вёрстки',op:'help',inputs:{project:true,query:spec.query}});
const pick = guide.selection;
if (!pick?.browser?.executablePath || !pick.launch) throw Error('Missing browser advice for '+pick?.name);
const {expected,revision,exact,executablePath} = pick.browser;
const run = await call({title:'Измерить ширину и высоту страницы без сети',...pick.launch,code_ref:spec.key+'br',code:spec.program,args:[executablePath,spec.checksum],yield_after_ms:15000,timeout_ms:60000});
text(JSON.stringify({
    tool: pick.name, version: pick.version, expected, revision, exact,
    sizes: JSON.parse(run.stdout.text),
    values: [initial,updated,replay].map(r=>r.stdout.text.trim().split(String.fromCharCode(10)).map(s=>JSON.parse(s))),
    same: updated.source_revision.ref===replay.source_revision.ref,
    versions:[initial,updated,replay].map(r=>r.source_revision.version)
}));
"""

def verify(label, dest, checksum):
    assert __debug__ and label in ('accept159', 'remote159', 'field159')
    assert re.fullmatch('[a-f0-9]{64}',checksum)
    home = root / 'work' / ('mp-' + label) / 'codex'
    assert home.resolve()==home and home.is_dir() and not (home/'auth.json').exists()
    approval = read(root/'evidence'/('marketplace-'+label+'.json'))
    assert approval['accepted'] and approval['inventory']==install.digest(root/'inventory.json')
    cli = install.prepare.resolve_tools()/'codex.exe'
    assert install.digest(cli)==approval['cli']
    plugin = home/'plugins/cache/efnatii-ai-agent-marketplace/native-code-mode/1.0.59'
    engine, = (plugin/'native-releases').iterdir()
    assert engine.resolve()==engine
    for name,digest in read(root/'inventory.json').items():
        if name.startswith('plugins/'):
            assert install.digest(plugin/Path(name).relative_to('plugins/native-code-mode'))==digest
    assert dest.resolve()==dest
    dest.mkdir(exist_ok=False)
    workspace = dest / 'cells'
    workspace.mkdir()
    files = ['one.txt','two words.txt']
    for i,name in enumerate(files):
        (workspace/name).write_text(str(9*(i+1)),encoding='ascii')
    prior = install.digest(home/'config.toml')
    spec = dict(query=query,program=program,script=script,files=files,checksum=checksum,key='probe'+uuid.uuid4().hex[:12])
    cell = '// @exec: {"yield_time_ms": 60000}\nconst spec='+pack(spec)+'\n'+flow
    with local_host(cli,home,workspace,dest/'host.log',['sandbox_mode="workspace-write"']) as (server,fixture):
        start = server.start()
        assert start['sandbox']['type']=='workspaceWrite' and start['approvalPolicy']=='never'
        tid = start['thread']['id']
        assert any(s['name']=='native_js' and 'js' in s['tools'] for s in server.catalog(tid))
        raw,items = server.turn(tid,[cell],name=query,timeout=155)
        try:
            record = result(raw)
        except Exception:
            print(str(raw)[-620:])
            raise
        assert not any(i.get('type')=='commandExecution' for i in items)
        calls = [i for i in items if i.get('type')=='mcpToolCall']
        assert all(i.get('status')=='completed' and i.get('server')=='native_js' for i in calls)
        runs = [i for i in calls if 'args' in (i.get('arguments') or {})]
        assert len(runs)==4 and any(i['arguments'].get('op')=='help' for i in calls)
        views=[]
        for call,expected in zip(runs[:-1], (files,files,[files[1],*files]),strict=True):
            assert call['arguments']['args']==expected
            view=call['result']['_meta']['native-execution/arguments']
            assert view==dict(count=len(expected),rows=[[k,v] for k,v in enumerate(expected,1)])
            views.append(view)
        assert Path(runs[3]['arguments']['args'][0]).name=='chrome.exe'
        assert record['sizes']==[[220,120,'42'],[320,80,'42']]
        assert record['versions']==[1,2,2] and record['values']==[[2],['9','18'],['18','9','18']] and record['same']
        assert record['tool']=='playwright' and record['exact']==(record['revision']==record['expected'])
    assert prior==install.digest(home/'config.toml')
    record.update(driver=install.digest(Path(__file__)),host=approval['cli'],inventory=approval['inventory'],
                  engine=engine.name,browserSha256=checksum,views=views,unchanged=True,fixture=True,inference=False,
                  directShell=False,calls=len(calls),sandbox='workspaceWrite')
    (dest/'proof.json').write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(record['versions'],record['values'],record['tool'],record['expected'],record['revision'],record['sizes'])

if __name__=='__main__':
    verify(sys.argv[1],Path(sys.argv[2]),sys.argv[3])
