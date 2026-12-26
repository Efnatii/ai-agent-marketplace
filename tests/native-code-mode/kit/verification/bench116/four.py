from pathlib import Path
import os, sys, uuid
sys.dont_write_bytecode=True
import bench as b
from pilot import get
LANG=[
 ('node',{},'nodeRepl.write(JSON.stringify(Number(nativeValues.n)+1))'),
 ('python',{'language':'python'},"print(native_values['n']+1)"),
 ('powershell',{'language':'powershell'},"[Console]::WriteLine([int]$NativeValues['n']+1)"),
 ('typescript',{'language':'bun','source_type':'typescript'},'console.log((Number(nativeValues.n) as number)+1)'),
 ('bun',{'language':'bun'},'console.log(Number(nativeValues.n)+1)')]
if __name__=='__main__':
 from mapped import runtime
 with runtime(), b.Client()as c:
    for name,opts,src in LANG:
        ref=name+'-'+uuid.uuid4().hex[:9]
        for call in [dict(code=src,session_id='slot',code_ref=ref,inputs={'n':41},**opts),dict(edit={'action':'rerun','ref':ref},inputs={'n':42})]:
            r,w=c.call(call,check=False)
            s=r.get('structuredContent',{})
            print(name, w['ms'],s.get('state'),s.get('transfer'),s.get('source_revision'),repr(b.content(r)[:90]),repr(s.get('stdout',{}).get('text')))
            if r.get('isError'):break
