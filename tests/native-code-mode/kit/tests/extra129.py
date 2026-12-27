"""Explicit caller supplies the authorized App Server connection. Doctor is only discovery."""
import sys,json,time
from pathlib import Path
from roundtrip import cell,result
from harness129 import check,digest,load
src=Path(__file__).with_name('extra129.json')
def run(c,tid,dest,languages):
    rows=[]
    tests=load(src)
    cases=set(x['language']for x in tests)
    check(languages and set(languages)<=cases and len(cases)==11,'Explicit list of permitted languages')
    for spec in tests:
        key=spec['key']
        if spec['language'] not in languages:continue
        row=dict(key=key,want=spec['expected'],language=spec['language'],ok=False)
        start=time.monotonic()
        try:
            request={k:v for k,v in spec.items() if k not in ('key','expected')}
            request.update(output_format='raw',yield_after_ms=13500)
            blocks,ops=c.turn(tid,[cell([request])],name=request['title'],timeout=160)
            r,=result(blocks)
            calls=[o for o in ops if o['type']=='mcpToolCall']
            check(not any(o['type']=='commandExecution' for o in ops)and calls and
                  all(q['server']=='native_js'and q['tool']=='js'and q['arguments'].get('title') for q in calls),'Unexpected route')
            check(calls[0]['arguments']['title']==request['title']and calls[0]['arguments']['language']==request['language'],'Wrong arguments')
            row.update(native=len(calls),exit=r.get('exit'),error=bool(r.get('err')),waits=r.get('waits'))
            check(not row['error']and row['exit']==0 and all(q['status']=='completed' for q in calls),'Execution failed '+str(r.get('stderr') or r.get('value') or r.get('reason'))[:168])
            value=r['value'].strip()
            if key=='sql':
                found=json.loads(value)
                check(found['count']==1 and found['inputs'][0]['rows']==3,'SQL shape')
                value=str(found['rows'][0]['total'])
            row.update(value=value[:72],ok=value==spec['expected'])
        except Exception as exc:
            row.update(issue=type(exc).__name__)
            print(key,'failed',str(exc)[:270],flush=True)
        row.update(ms=round(1000*(time.monotonic()-start)))
        rows.append(row)
        dest.write_text(json.dumps(dict(test=digest(__file__),source=digest(src),rows=rows),ensure_ascii=False,indent=2),encoding='utf8')
        print(key,row['ok'],row.get('value'),flush=True)
    check(all(r['ok']for r in rows),'Unexpected result(s) in '+','.join(r['key']for r in rows if not r['ok']))
    return rows
