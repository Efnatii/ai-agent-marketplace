"""Isolated end-to-end test: a library introduced after launch can be found and reused.
The fixture supplies only local archives. Never point this test at a user's profile.
"""
from pathlib import Path
import sys, json, hashlib, re
sys.dont_write_bytecode=True
here=Path(globals().get('__file__','<inline>')).resolve()
root=here.parents[1] if here.name=='packs153.py' else Path.cwd()/'Native-Code-Mode'
sys.path.insert(0,str(root/'tests'))
from packages_flow import artifacts
from local_host import local_host,pack,MODEL
from roundtrip import result,cell
import installed_server
sha=lambda f:hashlib.sha256(f.read_bytes()).hexdigest()
def test(label,attempt,profile):
    assert __debug__ and re.fullmatch(r'(ready|accept|clean|stable)\d{3,5}',label)
    assert re.fullmatch('[a-z0-9]{1,8}',attempt)
    assert profile in ('limited','desktop')
    home=root/'work'/('mp-'+label)/'codex'
    assert home.resolve(strict=True)==home and not(home/'auth.json').exists()
    evidence=json.loads((root/'evidence'/('marketplace-'+label+'.json')).read_bytes())
    assert evidence['accepted'] and evidence['unchanged']
    work=home.parent/'Задания'
    base=home/'packages/native'
    folder=work/'offline153'
    name='nativereuse'+label
    assert all(p.resolve()==p for p in (base,folder,work))
    pin=sha(home/'config.toml')
    mgr=base/'packages.mjs'
    assert sha(mgr)==sha(root/'plugins/native-code-mode/packages/native/packages.mjs')
    files=artifacts(folder,name)
    assert all(f.is_file() and f.resolve()==f and f.parent==folder for f in files.values())
    cli=installed_server.install.prepare.resolve_tools()/'codex.exe'
    out=folder/('trace-'+attempt+'.json')
    assert not out.exists()
    data=dict(inventory=evidence['inventory'],manager=sha(mgr),host=sha(cli),inference=False,
              archives={k:sha(f)for k,f in files.items()},steps=[],added=[],ok=False)
    def save():
        scratch=out.with_suffix('.pending')
        with scratch.open('x',encoding='utf8')as fp:fp.write(pack(data)+'\n')
        scratch.replace(out)
    extra=['sandbox_mode="workspace-write"','sandbox_workspace_write.writable_roots='+pack([str(base)]),'sandbox_workspace_write.network_access=false']
    if profile=='desktop':extra=['sandbox_mode="danger-full-access"']
    data.update(profile=profile,denied=[])
    def command(code,title):
        response,stream=c.turn(tid,['// @exec: {"yield_time_ms":60000}\n'+code],name=title,timeout=140)
        calls=[e for e in stream if e['type']=='mcpToolCall']
        assert calls and all(r['server']=='native_js' for r in calls)
        assert not any(e['type'] in ('commandExecution','fileChange') for e in stream)
        args=[a['arguments'] for a in calls]
        data['steps'].append(dict(title=title,calls=len(calls),managers=sum('script_path' in a for a in args)))
        save()
        return result(response),args
    with local_host(cli,home,work,folder/(attempt+'.log'),extra)as(c,fx):
        h=c.start()
        assert h['model']==MODEL and h['approvalPolicy']=='never'
        if profile=='desktop':assert h['sandbox']['type']=='dangerFullAccess'
        else:assert h['sandbox']['type']=='workspaceWrite' and not h['sandbox'].get('networkAccess')
        tid=h['thread']['id']
        assert any(s['name']=='native_js' for s in c.catalog(tid))
        api='if(typeof tools.tool_search==="function")await tools.tool_search({query:"native_js js language python powershell bun code script_path",limit:1});const call=async a=>{let r=await tools.mcp__native_js__js({output_format:"raw",...a});let s=r.structuredContent;if(r.isError||!s)throw Error(r.content?.[0]?.text?.slice(0,144));return s};\n'
        queries=[dict(query=name,language=k)for k in files]
        def search(title):
            source=api+'const x=await call('+pack(dict(title=title,op='help',inputs=dict(queries=queries)))+');'+'''
const rows=(x.stdout?JSON.parse(x.stdout.text):x).results;
text(JSON.stringify(rows.map(r=>{const s=r.selection;return s?{name:s.name,language:s.language,version:s.version,kind:s.kind,launch:s.launch}:null})));'''
            found,args=command(source,title)
            assert len(found)==4 and len(args)==1
            return found
        def good(k,r):return bool(r and r.get('kind')=='library' and r.get('name')==name and r.get('language')==k and r.get('version')=='1.0.0' and r.get('launch')=={'language':k})
        before=search('Проверить наличие нового имени в четырёх средах')
        data['initial']=[good(k,r) for k,r in zip(files,before)]
        for (lang,f),row in zip(files.items(),before):
            if good(lang,row):continue
            assert profile=='limited','The desktop test only consumes existing installations'
            title='Проверить путь менеджера и отсутствие модуля · '+lang
            query=dict(catalog=dict(query=name,language=lang,manager=True),title=title)
            z,args=command(api+'const x=await call('+pack(query)+');text(JSON.stringify({total:x.total,manager:x.manager}));',title)
            assert z['total']==0 and Path(z['manager'])==mgr and len(args)==1
            assert sha(f)==data['archives'][lang] and sha(mgr)==data['manager']
            title='Установить из локального архива · '+lang
            request=dict(title=title,mode='isolated',script_path=z['manager'],args=['add',lang,str(f)],output_format='raw',yield_after_ms=15000)
            got,args=command(cell([request]).split('\n',1)[1],title)
            assert args[0]['script_path']==str(z['manager']) and args[0]['args']==request['args']
            assert len(got)==1 and got[0].get('exit')==0 and not got[0].get('err'),str(got)[-380:]
            data['added'].append(lang);save()
        found=search('Снова найти пакеты без перезапуска чата')
        assert all(good(k,r) for k,r in zip(files,found)),str(found)[:485]
        data['found']=[r['language'] for r in found]
        scripts={
            'node':[f'const {{compute}}=await import("{name}"); const q=6; nodeRepl.write(String(compute(q)))','nodeRepl.write(String(compute(q+1)))'],
            'bun':[f'const {{compute}}=await import("{name}"); const q:number=6; console.log(compute(q))','console.log(compute(q+1))'],
            'python':[f'from {name} import compute\nq=6\nprint(compute(q))','print(compute(q+1))'],
            'powershell':[f'Import-Module -Name {name} -ErrorAction Stop\n$q=6\nWrite-Output (Get-NativeSample -N $q)','Write-Output (Get-NativeSample -N ($q+1))']}
        data['values']=[]
        for i,want in enumerate(['42','49']):
            specs=[dict(**r['launch'],title=('Импортировать ' if not i else 'Повторно использовать ')+k,code=scripts[k][i],output_format='raw',
                   **({'yield_after_ms':15000} if k!='node' else {}),**({'source_type':'typescript'} if k=='bun' and i==0 else {}))for k,r in zip(files,found)]
            if data['denied']:specs=[s for s in specs if s['language'] not in data['denied']]
            body=cell(specs).split('\n',1)[1].replace('err:r.isError===true','diagnostic:z?.diagnostic?.code,err:r.isError===true')
            got,args=command(body,'Сохранить функции и переменные' if not i else 'Использовать функции с новым значением')
            assert len(got)==len(specs)
            verified={}
            for spec,row in zip(specs,got):
                k=spec['language']
                assert row['lang']==k
                if row.get('err') and k=='powershell' and not i and profile=='limited':
                    assert 'AuthorizationManager' in row.get('stderr','') and row.get('diagnostic')=='powershell_authorization_check',str(row)[:420]
                    data['denied'].append(k)
                    continue
                assert row.get('value')==want and not row.get('err'),str(row)[:520]
                verified[k]=row['value']
            data['values'].append(verified);save()
            if not i:assert search('Проверить выбор той же версии перед повтором')==found
        assert not fx.failures
        assert sum(r['managers'] for r in data['steps'])==len(data['added'])==4-sum(data['initial'])
    assert pin==sha(home/'config.toml') and sha(mgr)==data['manager']
    data['ok']=True;save()
    print(pack({k:data[k]for k in ('initial','added','found','values','ok')}))
if __name__=='__main__':test(*sys.argv[1:])
