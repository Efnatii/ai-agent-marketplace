"""Один производитель PowerShell, один расчёт Python и повтор без пересылки списка."""
import json,sys
from pathlib import Path
sys.dont_write_bytecode=True
from local_host import local_host,sha,MODEL
from roundtrip import result

def main(cli,profile,folder,dest):
    root=Path(__file__).resolve().parents[1]
    assert __debug__ and not dest.exists() and folder.is_dir()
    assert not profile.is_relative_to(Path.home()/'.codex') and not (profile/'auth.json').exists()
    manifest=json.loads((profile/'code-mode/native-plugin/current.json').read_bytes())
    assert manifest['sourceHash']==sha((root/'inventory.json').read_bytes())
    path=root/'examples/price-in-code-mode.js'
    src=path.read_text('utf8')
    assert src.count('rate = 10;')==1 and 'eval(' not in src
    info=dict(runner=sha(Path(__file__).read_bytes()),program=sha(path.read_bytes()),inventory=manifest['sourceHash'],
              inference=False,endpoint='loopback',cases=[],ok=False)
    try:
        with local_host(cli,profile,folder,dest.with_suffix('.log')) as (rpc,fx):
            chat=rpc.start()
            assert chat['sandbox']['type']=='readOnly' and chat['approvalPolicy']=='never'
            tid=chat['thread']['id']
            assert any(t['name']=='native_js'for t in rpc.catalog(tid))
            def run(label,code):
                answers,events=rpc.turn(tid,[code],name=label)
                assert not any(e['type']=='commandExecution'for e in events)
                calls=[v for v in events if v['type']=='mcpToolCall']
                assert all((x['server'],x['tool'])==('native_js','js') for x in calls)
                args=[json.loads(x['arguments']) if isinstance(x['arguments'],str)else x['arguments']for x in calls]
                got=result(answers)
                return got,args
            # Two writes on a single fresh connection. The revision counter belongs to the store.
            for version,forced in enumerate((False,True),1):
                order='slow01' if forced else 'order01'
                script=src.replace('"order01"','"'+order+'"')
                if forced:
                    # A zero timeout can race an already warm, completed worker.
                    script=script.replace('yield_after_ms:2500','yield_after_ms:0').replace('yield_after_ms:5000','yield_after_ms:0')
                    script=script.replace('code:"$NativeExport', 'code:"Start-Sleep -Milliseconds 240; $NativeExport')
                    script=script.replace('code:"print(native_values','code:"import time; time.sleep(0.24); print(native_values')
                    assert 'time.sleep(0.24)' in script and 'Start-Sleep' in script
                for rate in (10,20,0,100):
                    actual,ops=run('Сверить скидку на заказ',script.replace('rate = 10;',f'rate = {rate};'))
                    start=[op for op in ops if 'job_id' not in op]
                    waiting=[op for op in ops if 'job_id' in op]
                    assert len(start)==(2 if rate==10 else 1),(rate,actual,len(ops))
                    assert all(op['wait_ms']==12000 for op in waiting)
                    assert actual==dict(id=order,rate=rate,amount=str(5*(100-rate)),version=version,ref='price-'+order),actual
                    if forced:
                        assert len({q['job_id']for q in waiting})==len(start),(rate,[(q['title'],q.get('yield_after_ms'))for q in ops])
                    key='gross-'+order
                    if rate==10:
                        assert start[0]['language']=='powershell' and start[0]['save_as']==key
                        assert start[1]['language']=='python' and start[1]['code_ref']=='price-'+order
                    else:
                        assert 'code' not in start[0] and start[0]['edit']=={'ref':'price-'+order,'action':'rerun'}
                    assert start[-1]['load_versions']=={key:version} and start[-1]['inputs']==dict(rate=rate,field=key)
                    info['cases'].append(dict(force=forced,version=version,rate=rate,received=actual['amount'],executions=len(start),
                      waits=len(waiting),transmitted=sum('code'in v for v in start),
                      bytes=sum(len(json.dumps(op,ensure_ascii=False,separators=(',',':')).encode())for op in ops)))
                    print('checked',forced,rate,actual['amount'],len(start),len(waiting))
            assert MODEL=='openrouter/openrouter-free' and all(r['model']==MODEL for r in fx.requests)
            info['modelField']=MODEL
        info['ok']=True
    finally:
        dest.write_text(json.dumps(info,ensure_ascii=False,indent=2),'utf8')
if __name__=='__main__':main(*(Path(p).resolve()for p in sys.argv[1:]))
