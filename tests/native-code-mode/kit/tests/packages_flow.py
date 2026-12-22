"""Install four tiny, self-contained, locally generated libraries. Never use a user's real profile."""
from pathlib import Path
import base64,hashlib,io,json,os,re,sys,subprocess,tarfile,zipfile,traceback
sys.dont_write_bytecode=True
from local_host import local_host,pack,sha
from roundtrip import cell,result
from cli_registration import env_for
root=Path(__file__).resolve().parents[1]
def artifacts(folder,name):
    folder.mkdir(exist_ok=True,parents=True)
    js=folder/(name+'-1.0.0.tgz')
    if not js.exists():
        with tarfile.open(js,'x:gz') as f:
            for path,text in [('package.json',pack(dict(name=name,version='1.0.0',type='module',main='index.js'))),
                     ('index.js','export const compute = n => 7 * n;\n')]:
                item=tarfile.TarInfo('package/'+path)
                buf=text.encode()
                item.size=len(buf);item.mode=0o644
                f.addfile(item,io.BytesIO(buf))
    py=folder/(name+'-1.0.0-py3-none-any.whl')
    info=name+'-1.0.0.dist-info/'
    files={name+'.py':'def compute(n): return 7 * n\n',info+'WHEEL':'Wheel-Version: 1.0\nGenerator: Native\nRoot-Is-Purelib: true\nTag: py3-none-any\n\n',
       info+'METADATA':f'Metadata-Version: 2.1\nName: {name}\nVersion: 1.0.0\n\n'}
    hashcode=lambda b:'sha256='+base64.urlsafe_b64encode(hashlib.sha256(b).digest()).decode().rstrip('=')
    files[info+'RECORD']=''.join(f'{key},{hashcode(txt.encode())},{len(txt.encode())}\n' for key,txt in files.items())+info+'RECORD,,\n'
    if not py.exists():
        with zipfile.ZipFile(py,'x') as z:
            for key,txt in files.items():z.writestr(key,txt)
    ps=folder/(name+'.1.0.0.nupkg')
    if not ps.exists():
        with zipfile.ZipFile(ps,'x') as z:
            z.writestr(name+'.nuspec',f'<package><metadata><id>{name}</id><version>1.0.0</version></metadata></package>')
            z.writestr(name+'.psm1','function Get-NativeSample { param([int]$N) return (7 * $N) }\nExport-ModuleMember -Function Get-NativeSample\n')
            z.writestr(name+'.psd1',"@{RootModule='"+name+".psm1';ModuleVersion='1.0.0';FunctionsToExport=@('Get-NativeSample')}")
    return {'node':js,'bun':js,'python':py,'powershell':ps}
def audit(cli,profile,label,series):
    assert __debug__ and profile==root/'work/Чистая установка/Профиль' and not (profile/'auth.json').exists()
    assert re.fullmatch('[a-z0-9]+',series) and re.fullmatch('[a-z0-9]+',label)
    work=profile.parent/'Задания'
    name='nativelab'+series
    folder=root/'work/packages'/series
    out=root/'evidence'/('packages-'+label+'.json')
    assert not out.exists()
    installed=profile/'packages/native'
    mgr=installed/'packages.mjs'
    manifest=json.loads((installed/'runtimes.json').read_bytes())
    node=Path(manifest['node'])
    index=profile/'code-mode/native-plugin/current.json'
    data=dict(accepted=False,test=sha(Path(__file__).read_bytes()),cli=sha(cli.read_bytes()),manager=sha(mgr.read_bytes()),build=json.loads(index.read_bytes())['sourceHash'],dependencies={},steps=[])
    def save():out.write_text(json.dumps(data,ensure_ascii=False,indent=2),'utf8')
    try:
        assert data['manager']==sha((root/'plugins/native-code-mode/packages/native/packages.mjs').read_bytes())
        for lang,f in artifacts(folder,name).items():
            stamp=folder/(lang+'.installed.json')
            digest=sha(f.read_bytes())
            if not stamp.exists():
                env={**env_for(profile),'NPM_CONFIG_OFFLINE':'true','PIP_NO_INDEX':'1','PIP_DISABLE_PIP_VERSION_CHECK':'1'}
                completed=subprocess.run([node,mgr,'add',lang,f],shell=False,cwd=folder,env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=45,creationflags=subprocess.CREATE_NO_WINDOW)
                if completed.returncode:
                    raise RuntimeError(lang+' '+(completed.stderr+completed.stdout).decode('utf8','replace')[-480:])
                stamp.write_text(pack(dict(packageHash=digest,tool=data['manager'],exit=0,transcript=sha(completed.stdout+completed.stderr))),'utf8')
            entry=json.loads(stamp.read_bytes())
            assert entry['exit']==0 and entry['packageHash']==digest and entry['tool']==data['manager']
            data['dependencies'][lang]=entry
        code={
           'node':[f'const {{compute}} = await import("{name}"); const quantity = 6;nodeRepl.write(String(compute(quantity)))','nodeRepl.write(String(compute(quantity + 1)))'],
           'python':[f'from {name} import compute\nquantity=6\nprint(compute(quantity))','print(compute(quantity+1))'],
           'powershell':[f'Import-Module -Name {name} -ErrorAction Stop\n$quantity=6\nWrite-Output (Get-NativeSample -N $quantity)','Write-Output (Get-NativeSample -N ($quantity+1))'],
           'bun':[f'const {{compute}} = await import("{name}");const quantity: number=6;console.log(compute(quantity));','console.log(compute(quantity+1));']}
        def params(i):
            return [dict(title=('Импортировать библиотеку 'if i==0 else 'Повторить вычисление ')+lang,code=pair[i],output_format='raw',
                **({'language':lang,'yield_after_ms':15000} if lang!='node'else{}),**({'source_type':'typescript'} if lang=='bun' and not i else {}))for lang,pair in code.items()]
        with local_host(cli,profile,work,folder/(label+'.log'))as(client,fixture):
            h=client.start()
            tid=h['thread']['id']
            assert h['sandbox']['type']=='readOnly' and h['approvalPolicy']=='never'
            assert len([r for r in client.catalog(tid) if r['name']=='native_js'])==1
            for i,expected in enumerate(['42','49']):
                # Save only data and the next request specification in the scoped Code Mode store.
                prefix=('store("factors",'+pack(dict(next=params(1),value=42))+');\n' if not i else 'const saved=load("factors"); if(saved.value!==42)throw Error("missing factors");\n')
                js=cell(params(i)).replace('const specs='+pack(params(i))+';','const specs=saved.next;' if i else 'const specs='+pack(params(i))+';')
                source=js.replace('const specs=',prefix+'const specs=')
                answers,_=client.turn(tid,[source],name=('Загрузить четыре пакета' if not i else 'Повторно использовать функции и данные'))
                rows=result(answers)
                step=dict(index=i,expected=expected,source=sha(source),values={v['lang']:v['value'][:148] for v in rows})
                step['ok']=len(rows)==len(code) and set(step['values'])==set(code) and all(not row['err'] and row['value']==expected for row in rows)
                print('Шаг',i+1,step['values'])
                data['steps'].append(step)
                save()
                assert step['ok']
        data['accepted']=True
    except Exception as e:
        data['failure']=str(e)[:370]
        raise
    finally: save()
if __name__=='__main__':audit(Path(sys.argv[1]),Path(sys.argv[2]).resolve(),sys.argv[3],sys.argv[4])
