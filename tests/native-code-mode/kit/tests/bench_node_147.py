"""App Server control. No model generation. The rescue call in A is explicit and measured."""
from __future__ import annotations
import hashlib,time,json,contextlib
from local_host import pack
from guest_live143 import script
from roundtrip import result
from measures_147 import CASES,summarize
def compare(host,inputs,cwd,offset=0):
    assert 0<=offset<=120
    # One fixture has a 150 request guard. One warm-up and 36 paired cases stay below it.
    for start in range(offset,120,36):
        yield from block(host,inputs,cwd,start,min(start+36,120))
def block(host,inputs,cwd,start,stop):
    cli_sessions={}
    prior=host.native
    with contextlib.ExitStack()as stack:
        try:
            for side,directory in zip('AB',inputs,strict=True):
                host.native=directory
                cli_sessions[side]=stack.enter_context(host.instance('native','bench147'+side+str(start),cwd))
        finally:host.native=prior
        def fetch(side,name,i):
            c,fx,tid=cli_sessions[side]
            expected=(17+i)*13
            tail="console.log(String(Number(path.parse('dir/"+str(17+i)+".txt').name)*13))"
            ready="const path=await import('node:path'); "+tail
            if name=='warm':
                request=dict(language='node',code="{ const path=await import('node:path'); "+tail.replace('console.log','nodeRepl.write')+" }")
            else:
                code=ready if name=='esm' else "const path=require('node:path'); "+tail
                request=dict(language='node',mode='isolated',code=code)
            total=0;errors=0;sources=[]
            def get(request):
                nonlocal total
                sources.append(hashlib.sha256(request['code'].encode()).hexdigest())
                q={'title':'Сверить число позиций по имени файла',**request}
                src='// @exec: {"yield_time_ms":60000}\nconst specs='+pack([q])+';\n'+script.split('\n',1)[1]
                response,calls,dt=host.run_cell(c,tid,q['title'],src)
                total+=dt
                item,=result(response)
                assert len(calls)==1 and not item.get('waits')and 'reason'not in item,(side,name,i,item)
                return item
            reply=get(request)
            if name=='compatibility'and side=='A':
                # Controlled cost of an explicit rewrite on a verified failing read-only input.
                assert reply['failed'] and reply['exit']==1
                errors+=1
                reply=get(dict(language='node',mode='isolated',code=ready))
            assert not reply['failed'] and reply['out'].strip()==str(expected),(name,side,i,str(reply)[:190])
            return dict(ms=round(total,3),answer=int(reply['out']),count=len(sources),error=errors,sources=sources,ok=True)
        for name in CASES:
            for side in 'AB':fetch(side,name,0)
        rows=[]
        for i in range(40):
            for s in range(3):
                if not start<=3*i+s<stop:continue
                ix=(i+s)%3
                name=CASES[ix]
                order='AB'if(i+ix)%2==0 else 'BA'
                row=dict(index=i,case=name,order=order)
                for side in order:row[side]=fetch(side,name,i)
                rows.append(row)
                yield row
