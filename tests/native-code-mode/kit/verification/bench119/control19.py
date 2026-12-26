"""Real stdio MCP baseline and candidate. No provider or interactive desktop."""
import sys,os
sys.dont_write_bytecode=True
import json,hashlib,time,base64
from pathlib import Path
import bench as b, mapped
def configure(plugin,case):
    b.P=Path(plugin).resolve(strict=True)
    b.E=next((b.P/'native-releases').glob('native-*'))
    b.HOME=b.B/(case+'-home')
    b.WORK=b.B/(case+'-work')
    os.environ['NATIVE_AUDIT_HEADLESS']='1'
def json_link(r,name):
    link=next(x['uri']for x in r['content']if x.get('name')==name)
    assert link.startswith('data:application/json;base64,')
    return json.loads(base64.b64decode(link.split(',',1)[1],validate=True))
def raw(c,fields,*,form='raw',must=True):
    r,w=c.call(fields,form,check=False)
    if must is not None:assert bool(r.get('isError'))==(not must),(fields.keys(),b.content(r)[:256])
    return r.get('structuredContent')or{},r,w
def bg(c,language,code,s,**fields):
    o,r,w=raw(c,dict(language=language,code=code,session_id=s,yield_after_ms=0,**fields))
    return o['job_id']
def full(c,job,stream='stdout'):
    offset=0;body=bytearray();wire=0;calls=0
    while True:
        o,r,w=raw(c,dict(job_id=job,stream=stream,offset=offset,preview=False))
        page=json_link(r,stream)
        assert offset==page['offset']
        body.extend(base64.b64decode(page['base64'],validate=True))
        wire+=w['response'];calls+=1
        offset=page['next_offset']
        if offset is None:break
        assert offset==len(body) and calls<1024
    assert page['bytes']==len(body) and page['sha256']==b.sha(body)
    return bytes(body),calls,wire
def observe(c,ids):
    out={}
    for req in [dict(job_ids=ids,wait_ms=0),dict(job_id=ids[0],stream='stdout',tail_bytes=45),dict(job_id=ids[0],stream='stdout',offset=0,limit_bytes=40)]:
        o,r,w=raw(c,req,must=None)
        out[next(k for k in req if k in ('job_ids','tail_bytes','limit_bytes'))]=dict(error=r.get('isError',False),text=b.content(r)[:200],wire=w)
    return out
def smoke(c):
    jobs=[bg(c,'python','import time,sys\ntime.sleep(.08)\nsys.stdout.buffer.write(("АБВ\\n🐈"*5000+"конец "+str('+str(i)+')).encode("utf8"))','control'+str(i))for i in range(3)]
    out={'test':'control','engine':b.E.name}
    for j in jobs:
        o,r,w=raw(c,dict(job_id=j,wait_ms=15000))
        assert o['state']=='completed'
    body,count,wire=full(c,jobs[0])
    assert body.endswith('конец 0'.encode())
    out.update(input=len(body),sha=b.sha(body),all_bytes=wire,all_calls=count)
    out['operations']=observe(c,jobs)
    for name,form,code in [('cim','report','Get-CimInstance Win32_OperatingSystem | Select-Object -ExpandProperty Caption')]+[('progress',fmt,'Write-Progress -Activity "Проба" -PercentComplete 40; Write-Output "готово"')for fmt in ('report','raw','raw_view')]:
        o,r,w=raw(c,dict(language='powershell',mode='isolated',code=code,yield_after_ms=15000),form=form,must=True if name=='progress' else None)
        fields={k:x for k,x in r.get('_meta',{}).items()if k.startswith('native-execution/')}
        err=o.get('stderr',{}).get('text','')
        out[name+'_'+form]=dict(plain=b.content(r)[:228],err=err[:110],error=bool(r.get('isError')),ui_clixml='CLIXML'in json.dumps(fields),view_clixml='CLIXML'in b.content(r),wire=w)
    return out
if __name__=='__main__':
    configure(sys.argv[1],sys.argv[2])
    with mapped.runtime(), b.Client()as c:
        result=smoke(c)
    path=b.B/(sys.argv[2]+'-control.json')
    with path.open('x',encoding='utf-8')as f:json.dump(result,f,indent=2,ensure_ascii=False)
    print(json.dumps(result,ensure_ascii=False))
