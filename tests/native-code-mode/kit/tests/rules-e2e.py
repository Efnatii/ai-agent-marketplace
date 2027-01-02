"""Local release check. The only model transport is a loopback fixture with a fixed cell."""
import argparse, json, os, sys, subprocess, tempfile, time
from pathlib import Path
sys.dont_write_bytecode=True
root=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(root),str(root/'tests')]
import install
from cli_registration import env_for
from local_host import local_host, pack

parser=argparse.ArgumentParser()
parser.add_argument('--bun',type=Path,required=True)
parser.add_argument('--previous',type=Path)
opts=parser.parse_args()
assert __debug__ and opts.bun.is_absolute() and opts.bun.exists()
if opts.previous:
    assert opts.previous.resolve()!=root
    assert install.digest(opts.previous/'inventory.json')=='4a94348f6fb6b64e5cea10c7f0ed4c547d81b08d6f9c9a3eeb8e81f3abcf2fb3'
guide=root/'plugins/native-code-mode/skills/native-execution/references/agents-fragment.md'
rules=guide.read_text('utf-8-sig').strip()
version=install.load(root/'plugins/native-code-mode/plugin.json')['version']
report=dict(version=version,inventory=install.digest(root/'inventory.json'),steps=[],provider='loopback fixture',external_requests=0)
out=(root/'build'/'recheck63' if (root/'SHA256SUMS.txt').exists() else root/'evidence')/'rules63-e2e.json'
scratch=root/'build'
scratch.mkdir(exist_ok=True)
assert scratch.resolve()==scratch and not scratch.is_symlink()
def emit():
    out.parent.mkdir(exist_ok=True,parents=True)
    out.write_bytes(install.encode(report))

def execute(kit,action):
    prev=agents.read_bytes() if agents.exists() else None
    r=subprocess.run([sys.executable,'-I','-B',str(kit/'install.py'),action,'--profile',str(profile),'--bun',str(opts.bun)],
      cwd=root,shell=False,env=dict(env_for(profile),PYTHONUTF8='1'),stdin=subprocess.DEVNULL,
      capture_output=True,encoding='utf-8',errors='replace',timeout=300,creationflags=subprocess.CREATE_NO_WINDOW)
    if r.returncode:raise RuntimeError(action+' '+r.stderr[-460:])
    val=json.loads(r.stdout)
    assert (agents.read_bytes() if agents.exists() else None)==prev
    report['steps'].append(dict(action=action,version=val.get('version'),advice=val.get('agent_rules',{}).get('state'),
        registered=val.get('registered'),unchanged=True,alreadyInstalled=val.get('alreadyInstalled',False)))
    emit()
    print(action,report['steps'][-1]['version'],report['steps'][-1]['advice'],flush=True)
    return val

def find(data,field):
    if isinstance(data,dict):
        if field in data:yield data[field]
        for x in data.values():yield from find(x,field)
    if isinstance(data,list):
        for x in data:yield from find(x,field)

def exercise():
    cli=install.prepare.resolve_tools()/'codex.exe'
    with local_host(cli,profile,work,work/'stderr.txt') as (client,fixture):
        seen=[]
        original=fixture.reply
        def scoped(req):
            # Compare our own fixture marker only. Do not retain prompts.
            seen.append(any(rules in text.replace('\r\n','\n') for text in find(req,'text') if isinstance(text,str)))
            return original(req)
        fixture.reply=scoped
        entry=client.start()
        tid=entry['thread']['id']
        status,=[s for s in client.catalog(tid) if s['name']=='native_js']
        js=status['tools']['js']
        native_settings=status['tools']['native_settings']
        assert 'AGENTS.md' in native_settings['description']
        assert 'selection.launch' in js['description'] and 'isError' in js['description']
        tools=js['inputSchema']['properties']
        op_names=tools['op']['enum']
        edits=tools['edit']['properties']['action']['enum']
        routing=guide.with_name('operations.md').read_text('utf8')
        missing=[s for s in op_names+edits if chr(96)+s+chr(96) not in routing]
        assert not missing,missing
        assert 'catalog' in op_names and len(op_names)==47 and len(edits)==9,(len(op_names),len(edits))
        response=client.rpc('mcpServer/tool/call',dict(threadId=tid,server='native_js',tool='native_settings',arguments={}))
        assert not response.get('isError')
        panel,=list(find(response,'native-execution/settings'))
        assert panel['agentRules']==dict(state='current',revision=2,block=rules)
        assert not panel.get('error')
        assert panel['connection']['active']==panel['connection']['installed']==install.prepare.RELEASE
        report.update(panel='current',active=panel['connection']['active'],op_count=len(op_names),edits=len(edits),missing=missing)
        emit()
        cell=r'''// @exec: {"yield_time_ms": 60000}
const exact="mcp__native_js__js";
if (!ALL_TOOLS.some(x=>x.name===exact) && typeof tools.tool_search==="function") {
    const found=await tools.tool_search({query:"native_js js language code script_path",limit:12});
    if(!found.tools.some(x=>x.name===exact))throw Error('Native недоступен');
}
async function checked(a) {
  let r = await tools.mcp__native_js__js({...a,output_format:'raw'});
  if (r.structuredContent?.state==='running') r=await tools.mcp__native_js__js({title:'Дождаться расчёта',job_id:r.structuredContent.job_id,wait_total_ms:30000,output_format:'raw'});
  const v=r.structuredContent;
  if(r.isError || v?.exit_code || v?.stderr?.text || v?.state==='running') throw Error('Запуск не завершён');
  return v;
}
const checks=await Promise.allSettled([
  checked({title:'Выбрать сверку двух таблиц',op:'help',inputs:{query:'Сравнить две таблицы по ключу и проверить дубли',project:true}}),
  checked({title:'Посчитать упаковки',language:'python',mode:'isolated',code_ref:'countDemo',code:'import sys\nprint(int(sys.argv[1]) * 2)',args:['5']})
]);
if(checks.some(x=>x.status!=='fulfilled')) throw Error('Ошибка одной из веток');
const [kind,first]=checks.map(x=>x.value);
const edit=await checked({title:'Изменить вместимость упаковки',edit:{ref:first.source_revision.ref,changes:[{start:2,end:2,expected:'print(int(sys.argv[1]) * 2)',text:'print(int(sys.argv[1]) * 3)'}]},args:['5']});
const replay=await checked({title:'Посчитать для другой партии',edit:{ref:edit.source_revision.ref,action:'rerun'},args:['7']});
const numbers=[first,edit,replay].map(v=>Number(v.stdout.text.trim()));
const kit=await checked({title:'Сверить версию клиента выбора',op:'kit'});
const flow=eval(kit.script)(tools,{catalog:()=>ALL_TOOLS,scope:'inspect63'});
const [py,ps,archive,view,raster,diagnostic]=await flow.choose([
  'Проверить синтаксис файла forecast.py без запуска',
  'Проверить синтаксис файла estimate.ps1 без запуска',
  'Открой отчёт о прошлом запуске query.sql',
  'Прочитать текст исходника app.ts без выполнения',
  'Прочитай текст с изображения stamp.png',
  'Скрипт не запускай. Только покажи синтаксические ошибки в module.psm1.'
]);
if(kit.version!=='1.0.63'||py.key!=='inspect/syntax/python/python'||py.analysis.execute!==false||
   raster.key!=='op/document.read'||raster.launch?.inputs?.ocr!=='auto'||
   diagnostic.analysis?.target!=='powershell'||diagnostic.analysis.execute!==false||
   ps.analysis?.execute!==false||ps.language!=='powershell'||archive.hint!=='job_id'||view.hint!=='code')
  throw Error('Не совпал маршрут анализа');
let refused=false;
try {await flow.auto(py,{python:{code:'raise RuntimeError()'}})}
catch(e){refused=String(e).includes('Нет разрешённой ветки')}
if(!refused)throw Error('Отсутствует проверка ветки');
const proof=await flow.auto(py,{[py.key]:{title:'Разобрать текст, сохранив файл',mode:'isolated',
  code:'import ast\nfrom pathlib import Path\np = Path("forecast.py")\nassert ast.parse(p.read_text(encoding="utf8"))\nprint("PARSED63")'}});
if(!proof.reply?.structuredContent?.stdout?.text?.includes('PARSED63'))throw Error('Нет подтверждения парсера');
text(JSON.stringify({selection:kind.selection?.op,numbers,inspection:'PARSED63',kit:kit.version,refused}));
'''
        dummy=work/'forecast.py'
        raw=b'raise AssertionError("inspected source must not execute")\n'
        with dummy.open('xb') as out_file:out_file.write(raw)
        answers,events=client.turn(tid,[cell],name='Проверить применение правил в учебном примере')
        safe=pack(answers).replace('\\"','"').replace(' ','')
        report.update(instructions_received=bool(seen and seen[0]),selection_ok='table.diff' in safe,versions_ok='[10,15,21]' in safe)
        emit()
        assert 'table.diff' in safe and '[10,15,21]' in safe,safe[-480:]
        assert 'PARSED63' in safe and version in safe and dummy.read_bytes()==raw
        report.update(parsed=True,inspection=True,wrong_branch_refused=True,unchanged_source=True,source_errors=True,image_ocr=True,previous_report=True)
        assert seen and seen[0],'The packaged rules did not reach the synthetic conversation.'
        calls=[ev for ev in events if ev.get('type')=='mcpToolCall']
        assert len(calls)>=4 and all(ev.get('server')=='native_js' for ev in calls)
        assert not any(ev.get('type')=='commandExecution' for ev in events)
        report.update(instructions_received=True,tool_calls=len(calls),terminal=False,selection='table.diff',
                      corrected=[10,15,21],live_model=False,errors=len(fixture.failures))
        emit()
    assert client.proc.returncode==0
    assert not (profile/'auth.json').exists()

with tempfile.TemporaryDirectory(prefix='r63-',dir=scratch) as name:
    container=Path(name)
    assert container.parent==scratch and container.resolve()==container
    profile=container/'guest'
    work=container/'project'
    work.mkdir()
    profile.mkdir()
    agents=profile/'AGENTS.md'
    cfg=profile/'config.toml'
    cfg.write_text('[features]\ncode_mode=true\ncode_mode_only=true\n','utf8')
    baseline=cfg.read_bytes()
    try:
        assert execute(root,'install')['agent_rules']['state']=='add'
        if opts.previous:
            assert execute(root,'rollback')['restored'] and cfg.read_bytes()==baseline
            old=execute(opts.previous,'install')
            assert old['version']=='1.0.62'
            previous=opts.previous/'plugins/native-code-mode/skills/native-execution/references/agents-fragment.md'
            agents.write_text('# Общие инструкции\n\n'+previous.read_text('utf8'),'utf8',newline='\r\n')
            assert execute(root,'install')['agent_rules']['state']=='current'
        # Simulate the user's opt-in using this synthetic profile only.
        agents.write_text('# Общие инструкции\n\n'+rules+'\n','utf-8-sig',newline='\r\n')
        current=execute(root,'install')
        assert current.get('alreadyInstalled') and current['agent_rules']['state']=='current'
        assert execute(root,'verify')['version']==version
        prior=cfg.read_bytes(),agents.read_bytes()
        exercise()
        assert prior==(cfg.read_bytes(),agents.read_bytes())
        assert execute(root,'rollback')['restored']
        if opts.previous:assert execute(opts.previous,'verify')['version']=='1.0.62'
        report.update(rollback=True,passed=True)
        emit()
    finally:
        assert container.resolve()==container and container.parent==scratch
print('OK',version,report.get('corrected'),flush=True)
