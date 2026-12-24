"""Execute the user's examples as written against an isolated installed plugin."""
from pathlib import Path
import sys,json,re,hashlib
sys.dont_write_bytecode=True
from local_host import local_host,sha,pack
from roundtrip import cell,result
base=Path(__file__).resolve().parents[1]
def texts(output):
    return [s['text']for item in output for s in (item if isinstance(item,list)else[{'text':item}]) if 'text'in s]
def main(cli,profile,label):
    assert __debug__ and profile==base/'work/Чистая установка/Профиль' and label.isalnum()
    assert not (profile/'auth.json').exists()
    md=base/'docs/usage.md'
    js=re.findall(r'```javascript\n(.*?)\n```',md.read_text('utf-8'),re.S)
    assert len(js)==4
    work=profile.parent/'Задания'
    sub=work/('guide-'+label)
    sub.mkdir()
    (sub/'sample.mjs').write_text('export function cost(n) { return n * 7 }\n','utf8')
    f=base/'evidence'/('guide-'+label+'.json')
    assert not f.exists()
    tag=json.loads((profile/'code-mode/native-plugin/current.json').read_bytes())['sourceHash']
    rec=dict(markdown=sha(md.read_bytes()),test=sha(Path(__file__).read_bytes()),build=tag,ok=False,cases=[])
    def save():f.write_text(json.dumps(rec,ensure_ascii=False,indent=2),'utf8')
    try:
        with local_host(cli,profile,sub,base/'work'/('guide-'+label+'.log')) as(client,fixture):
            h=client.start()
            tid=h['thread']['id']
            assert h['sandbox']['type']=='readOnly' and h['approvalPolicy']=='never'
            app=[v for v in client.catalog(tid)if v['name']=='native_js']
            tool=app[0]['tools']['js']
            props=tool['inputSchema']['properties']
            assert set(props['mode']['enum'])=={'session','isolated','detached'}
            assert props['cwd']['type']=='string' and 'cwd' in props['mode']['description']
            assert 'session_id' in props and '300' in props['mode']['description']
            # Exercise the default instead of inferring it from a fixed English phrase.
            calls=[]
            for code,expected in [('import os\nfrom pathlib import Path\nprobe=(os.getpid(),Path.cwd())\nprint(41)','41'),
                                  ('print(42 if probe==(os.getpid(),Path.cwd()) else -1)','42')]:
                code="from pathlib import Path\nassert Path.cwd().resolve()==Path("+repr(str(sub))+").resolve()\n"+code
                params={'language':'python','cwd':str(sub),'title':'Сверить рабочую папку и сеанс',
                        'output_format':'raw','yield_after_ms':15000,'code':code}
                results,events=client.turn(tid,[cell([params])],name='Проверить состояние стандартного сеанса')
                [actual]=result(results)
                assert actual.get('value')==expected and actual.get('exit')==0 and not actual.get('err'),actual
                calls.append(sha(actual['value']))
            rec['defaultSession']=calls
            launches=[*js[:3],cell([{'title':'Найти определение функции','code':js[3],'output_format':'raw'}])]
            for i,program in enumerate(launches):
                answer,events=client.turn(tid,[program],name='Выполнить пример из инструкции '+str(i+1))
                log='\n'.join(texts(answer))
                calls=[ev for ev in events if ev.get('type')=='mcpToolCall']
                wants=[['Сложить показания','Вычислить стоимость','Сверить версию PowerShell','Сверить итог в TypeScript','42'],['Стоимость по ведомости — 42'],['Подтверждённая сумма — 42'],['sample.mjs','function cost(n)']][i]
                failed=any(q not in log for q in wants) or 'Script failed' in log or 'Ошибка · 'in log or not calls or any(op.get('status')!='completed' for op in calls)
                item=dict(example=i+1,source=sha(js[i]),result=sha(log),operations=len(calls),checked=wants,ok=not failed)
                if failed:print('Пример',i+1,log[-575:])
                rec['cases'].append(item)
                save()
            rec['ok']=all(r['ok']for r in rec['cases'])
            print([(v['example'],v['ok'])for v in rec['cases']])
            assert rec['ok']
    finally: save()
if __name__=='__main__':main(Path(sys.argv[1]),Path(sys.argv[2]).resolve(),sys.argv[3])
