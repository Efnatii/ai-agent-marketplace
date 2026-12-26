"""Проверка двух ячеек Code Mode на отдельной установке с локальным имитатором модели."""
from pathlib import Path
import hashlib,json,sys,time
sys.dont_write_bytecode=True
from local_host import sha,MODEL,local_host
from roundtrip import result

def main(cli,profile,work,out):
    assert __debug__ and not out.exists() and not (profile/'auth.json').exists() and not (profile/'sessions').is_symlink()
    assert not profile.is_relative_to(Path.home()/'.codex') and work.is_dir()
    version=json.loads((profile/'code-mode/native-plugin/current.json').read_bytes())
    top=Path(__file__).resolve().parents[1]
    cases=top/'examples'
    first=(cases/'lots-in-code-mode.js').read_text('utf8')
    again=(cases/'lots-again.js').read_text('utf8')
    sample='[[5, 1, 100], [6, 6, 100], [4, 2, 75]]'
    assert again.count(sample)==1 and 'eval(' not in first+again
    assert version['sourceHash']==sha((top/'inventory.json').read_bytes())
    record={'ok':False,'version':version['version'],'inventory':version['sourceHash'],'engine':version['engine'],
            'runner':sha(Path(__file__).read_bytes()),'cells':{s:sha((cases/s).read_bytes()) for s in ['lots-in-code-mode.js','lots-again.js']},
            'inference':False,'endpoint':'loopback','cli':sha(cli.read_bytes()),'calls':[]}
    try:
        with local_host(cli,profile,work,out.with_suffix('.log')) as (rpc,stub):
            h=rpc.start()
            assert h['sandbox']['type']=='readOnly' and h['approvalPolicy']=='never'
            tid=h['thread']['id']
            assert any(x['name']=='native_js' for x in rpc.catalog(tid))
            def send(name,js,expected=None):
                t=time.perf_counter()
                responses,events=rpc.turn(tid,[js],name=name)
                ops=[x for x in events if x['type']=='mcpToolCall']
                assert not any(x['type']=='commandExecution'for x in events)
                payload=result(responses)
                if len(ops)!=1:raise RuntimeError((len(ops),str(payload)[:400]))
                tool=ops[0]
                assert (tool['server'],tool['tool'])==('native_js','js')
                args=tool['arguments']
                if isinstance(args,str):args=json.loads(args)
                assert args['output_format']=='raw'
                if not record['calls']:
                    assert args['language']=='python' and 'code' in args and payload['ref']==args['code_ref']
                    record['ref']=payload['ref']
                    payload={k:v for k,v in payload.items() if k!='ref'}
                else:
                    assert args['edit']=={'action':'rerun','ref':record['ref']} and 'code' not in args
                n=len(args['inputs']['lots'])
                record['calls'].append({'name':name,'hasCode':'code'in args,'count':n,'elapsed':round((time.perf_counter()-t)*1000,3),
                      'result':payload if expected is not None else {'error':str(payload.get('reason','')).strip()[-230:]},
                      'source':sha(js.encode()),'id':tool['id'],'argsBytes':len(json.dumps(args,ensure_ascii=False,separators=(',',':')).encode())})
                if expected is not None:
                    assert payload==dict(rows=n,units=expected[0],kopecks=str(expected[1])),payload
                else:
                    assert 'Позиция 2' in payload['reason'] and 'kopecks' not in payload
                print(name,n,len(ops),str(payload)[:154],flush=True)
            send('Проверить первую закупку',first,(8,853))
            send('Применить прежнюю формулу',again,(6,550))
            send('Проверить тысячу позиций',again.replace(sample,'Array.from({length:1000}, (_,i) => [i+100, i, 123])'),(100000,12300000))
            send('Сохранить точность большой суммы',again.replace(sample,'[[1000000000,0,1000000000],[1,0,1]]'),(1000000001,1000000000000000001))
            send('Сообщить номер неверной позиции',again.replace(sample,'[[1,0,1],[2,-1,40]]'))
            send('Пересчитать после исправления',again,(6,550))
            assert MODEL=='openrouter/openrouter-free' and all(r['model']==MODEL for r in stub.requests)
            record['modelField']=MODEL
        record['ok']=True
    finally:
        out.write_text(json.dumps(record,ensure_ascii=False,indent=2),'utf8')
if __name__=='__main__':main(*(Path(a).resolve()for a in sys.argv[1:]))
