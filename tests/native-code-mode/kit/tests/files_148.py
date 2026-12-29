"""Exercise the public help reply, then run the same read-only example via script_path.
The test harness supplies a stock App Server and a fresh private fixture directory.
The language is derived from the reply only for a .m file. Other dispatches omit it.
"""
from pathlib import Path
import hashlib,json,re
DATA=Path(__file__).with_name('examples-142.json')
PLANS=[
    ('julia','feed.jl'),('r','matrix.R'),('rust','analyse.rs'),('lua','net.lua'),
    ('c','logic.c'),('cpp','power.cpp'),('csharp','points.csx'),('wasm','score.wat'),
    ('sql','queries.sql'),('node','sample.js'),('bun','capacity.ts'),('python','new.py'),
    ('powershell','prices.ps1'),('matlab','нагрузка.m'),('octave','потери.m')]
CORE={'node':("console.log(['A', 'B', 'C'].join('-'))","A-B-C"),
      'bun':("const terminals: number[] = [17, 23];\nconsole.log(terminals.reduce((n, v) => n + 3 * v, 0))","120"),
      'python':('print(sum(i*i for i in (3, 4)))','25'),
      'powershell':('[Console]::WriteLine((14 * 17))','238')}
def sha(b):return hashlib.sha256(b).hexdigest()
def examples():
    cases=json.loads(DATA.read_bytes())
    assert set(cases)==set(dict(PLANS))-set(CORE)
    return cases|{key:dict(code=code,expected=answer)for key,(code,answer)in CORE.items()}
def prompts():
    qs=['Запусти готовый расчёт из файла '+file+({'matlab':' в MATLAB','octave':' в Octave'}.get(k,''))+' без изменения исходника' for k,file in PLANS]
    return qs+['Только прочитай файл feed.jl как текст без запуска','Запусти файл curve.m','Проверь файл analyse.rs без выполнения']
def instruction(n,answer):
    f=answer.get('field')or{}
    s=answer.get('selection')or{}
    if n>=15:
        if n==16:assert f['name']=='language' and f['ambiguousScript']
        else:assert f['name']=='code'and f['sourceText']
        assert not s
        return 'ask' if n==16 else 'read'
    lang,file=PLANS[n]
    if lang in CORE:
        assert f['name']=='script_path' and not s
        return 'path'
    assert s['language']==lang and s['kind']=='runtime'and s['file'] and s['check']=='doctor'
    assert 'launch'not in s and s['preflight']=={'op':'doctor','language':lang}
    return lang
def normalize(language,raw):
    if language=='bun':return re.sub(r'\x1b\[[0-9;]*m','',raw).strip()
    if language!='sql':return raw.strip()
    table=json.loads(raw)
    assert table['count']==table['total']==2 and table['next'] is None and table['inputs'][0]['rows']==3
    return ', '.join(x['panel']+' = '+str(x['load_w'])for x in table['rows'])
def check_record(data):
    cases=examples()
    assert data['helper']==sha(Path(__file__).read_bytes())and data['fixtures']==sha(DATA.read_bytes())
    assert data['queries']==prompts() and len(data['hints'])==18
    assert data['doctor'] and all(data['doctor'][k]=='found'for k in cases)
    assert all(instruction(i,r) for i,r in enumerate(data['hints']))
    assert list(data['runs'])==list(dict(PLANS))
    for k,file in PLANS:
        row=data['runs'][k]
        assert row['path']==file and row['out']==cases[k]['expected'] and row['exit']==0 and row['calls']>=1
        assert row['before']==row['after']==sha((cases[k]['code']+'\n').encode())
        assert row['languageArg']==(k if k in ('matlab','octave')else None)
        assert row['noShell'] and row['ms']>0 and row['waits']+1==row['calls']
        assert re.fullmatch('[0-9a-f]{64}',row['rawSha']) and row['rawBytes']>0
        if k=='bun':
            assert normalize(k,row['verbatim'])==row['out'] and sha(row['verbatim'].encode())==row['rawSha']
            assert len(row['verbatim'].encode())==row['rawBytes']
        if k=='matlab':assert row['sourceAlias'] and row['runtime']=='matlab'
def run(turn,root,cache,store,version,inv):
    from additional_142 import helper
    from guest_live143 import script
    from local_host import pack
    from roundtrip import result
    q=prompts()
    cases=examples()
    answers=[]
    for i in [0,9]:
        title=f'Проверить выбор среды на текущем подключении · {i+1}–{i+9}'
        spec=dict(title=title,op='help',inputs={'queries':q[i:i+9]})
        reply,calls,dt=turn(title,helper+'text(await exec('+pack(spec)+'));')
        value=result(reply)
        assert len(calls)==1 and value['version']==version and len(value['results'])==9
        answers.extend(value['results'])
    intents=[instruction(i,r) for i,r in enumerate(answers)]
    title='Подтвердить доступность выбранных языков'
    cmd=dict(title=title,op='doctor',inputs={'languages':list(cases)})
    response,ops,dt=turn(title,'// @exec: {"yield_time_ms":60000}\nconst specs='+pack([cmd])+';\n'+script.split('\n',1)[1])
    doctor,=result(response)
    assert not doctor['failed']
    found=json.loads(doctor['out'])
    assert all(found[k]=='found'for k in cases)
    data=dict(inventory=inv,version=version,helper=sha(Path(__file__).read_bytes()),fixtures=sha(DATA.read_bytes()),queries=q,hints=answers,doctor=found,runs={})
    issues=[]
    for i,(key,path)in enumerate(PLANS):
        try:
            sample=cases[key]
            code=(sample['code']+'\n').encode()
            src=root/path
            assert src.resolve()==src and src.parent==root
            if not src.exists():
                with src.open('xb')as f:f.write(code)
            assert src.read_bytes()==code
            if key in cache:
                old=cache[key]
                assert old['version']==version and old['inventory']==inv and old['helper']==data['helper'] and old['row']['before']==sha(code)
                data['runs'][key]=old['row']
                continue
            title='Выполнить расчёт из '+path+' с проверкой исходника'
            action=dict(title=title,script_path=str(src),cwd=str(root),yield_after_ms=4900,timeout_ms=198000 if key=='matlab'else 94000)
            if path.endswith('.m'):action['language']=intents[i]
            if sample.get('inputs'):action['inputs']=sample['inputs']
            reply,calls,dt=turn(title,helper+'const v=await exec('+pack(action)+');text(JSON.stringify({out:v.stdout.text,exit:v.exit_code,runtime:v.runtime?.language,sourceAlias:v.runtime?.sourceAlias}));')
            v=result(reply)
            assert all(z['status']=='completed'for z in calls)
            assert calls[0]['arguments']['script_path']==str(src) and 'code' not in calls[0]['arguments']
            assert all('job_id'in w['arguments']for w in calls[1:])
            out=normalize(key,v['out'])
            assert out==sample['expected'] and v['exit']==0 and src.read_bytes()==code,(out[:100],sample['expected'])
            row=dict(path=path,languageArg=action.get('language'),calls=len(calls),before=sha(code),after=sha(src.read_bytes()),
                noShell=True,ms=round(dt,3),out=out,exit=v['exit'],waits=len(calls)-1)
            raw=v['out'].encode()
            row.update(rawSha=sha(raw),rawBytes=len(raw))
            if key=='bun':row.update(verbatim=v['out'])
            if key=='matlab':
                assert v.get('sourceAlias') and v.get('runtime')=='matlab',list(v)
                row.update(runtime=v['runtime'],sourceAlias=v['sourceAlias'])
            store(key,dict(row=row,version=version,inventory=inv,helper=data['helper']))
            data['runs'][key]=row
            print(key,row['ms'],out,flush=True)
        except Exception as exc:
            issues.append([key,repr(exc)[-450:]])
    if issues:raise RuntimeError(issues)
    check_record(data)
    return data
