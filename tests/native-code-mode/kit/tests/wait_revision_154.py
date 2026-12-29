"""Reproduce lost edit identity using the public raw MCP, never the private UI fields."""
import sys,json,tempfile
from pathlib import Path
sys.dont_write_bytecode=True
from session_client import Client,pack,read,digest,content
def main():
    base,home,output=[Path(a).resolve(strict=i<2) for i,a in enumerate(sys.argv[1:4])]
    assert __debug__ and not output.exists() and not (home/'auth.json').exists()
    engine,=(base/'native-releases').iterdir()
    result=dict(engine=engine.name,driver=digest(__file__),module=digest(engine/'native-execution.mjs'),
                router=digest(engine/'native-repl-bridge.mjs'),cases=[])
    codes=dict(python='import time\ntime.sleep(0.27)\nprint(17 * 83)',
               powershell='Start-Sleep -Milliseconds 270\n[Console]::WriteLine(17 * 83)',
               bun='await Bun.sleep(270);\nconsole.log(17 * 83);')
    def data(x):
        assert x.get('structuredContent'),content(x)[:220]
        return x['structuredContent']
    with tempfile.TemporaryDirectory(dir=output.parent,prefix='revision-')as tmp,Client(home,Path(tmp),base/'agent.mjs')as c:
        # Dispatch all three from different languages. Read states in reverse order.
        started={}
        for lang,code in codes.items():
            key='receipttest'+lang
            first=c.run(lang,code,title='Проверить исходную сумму',code_ref=key,yield_after_ms=5000)
            v=data(c.until(first))
            assert v['source_revision']['ref']==key and v['source_revision']['version']==1
            assert v['stdout']['text'].strip()=='1411'
            revised={'ref':key,'changes':[{'start':len(code.splitlines()),'text':code.splitlines()[-1].replace('83','89')}]}
            started[lang]=c.invoke(dict(title='Изменить последнюю строку расчёта',edit=revised,output_format='raw',yield_after_ms=5))
        waiting={k:c.wait(v)for k,v in started.items()}
        assert len({data(a)['job_id'] for a in waiting.values()})==len(codes)
        for lang,launch in reversed(list(waiting.items())):
            start=data(launch)
            assert start['state']=='running',pack(launch)[:460]
            ref=start['source_revision']
            assert ref['version']==2 and ref['lines']==len(codes[lang].splitlines())
            end=c.until(launch)
            last=data(end)
            again=data(c.run(title='Прочитать тот же результат без запуска',job_id=start['job_id'],wait_ms=0))
            same=start['job_id']==last['job_id']==again['job_id']
            assert same and last['state']=='completed' and last['stdout']['text'].strip()=='1513'
            ok=last.get('source_revision')==again.get('source_revision')==ref
            restored=None
            if ok:
                inspected=c.run(title='Прочитать новую версию',edit={'action':'show','ref':last['source_revision']['ref']})
                restored=not inspected.get('isError') and '17 * 89'in pack(data(inspected))
            result['cases'].append(dict(name=lang,version=2,lines=ref['lines'],sameJob=same,
                running=True,stdout='1513',match=ok,reopen=restored,ok=bool(ok and restored)))
        for error in (False,True):
            end=c.run('python','import time\ntime.sleep(0.24)\n'+('raise ValueError("RECEIPT")'if error else 'print(17)'),
                      title='Проверить безымянный исходник',yield_after_ms=5)
            pending=data(end)
            assert pending['state']=='running' and 'source_revision' not in pending
            settled=c.until(end)
            row=data(settled)
            assert row['job_id']==pending['job_id'] and bool(settled.get('isError'))==error
            ref=row.get('source_revision')
            ok=bool(ref and ref['version']==1 and ref['lines']==3) if error else ref is None
            result['cases'].append(dict(name='failed'if error else 'unnamed',exposed=bool(ref),ok=ok))
    with output.open('x',encoding='utf8')as f:json.dump(result,f,indent=2)
    print([(z['name'],z['ok'])for z in result['cases']])
    if sys.argv[4:]!=['before']:assert all(z['ok']for z in result['cases'])
if __name__=='__main__':main()
