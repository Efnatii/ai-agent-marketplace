"""Test Native storage and real kernels over the public MCP js tool, without a model."""
from pathlib import Path
import sys, os, json, hashlib, uuid, time, traceback, math
sys.dont_write_bytecode=True
import bench as b
from pilot import get
from mapped import runtime,digest
from four import LANG

def part(name,version,path=None,**kw):
    return dict(name=name,version=version,**({'path':path}if path is not None else{}),**kw)

def main(label):
    assert __debug__ and label.isalnum()
    b.WORK=b.B/'warehouse'
    b.HOME=b.B/'value-home'
    ref='prices-'+uuid.uuid4().hex[:12]
    trials=[]
    target=b.B/('values-'+label+'.json')
    assert not target.exists()
    report=dict(plugin=b.E.name,platform=sys.platform,program=digest(Path(__file__)),cases=trials,checks=[],completed=False)
    def record():
        dest=target.with_suffix('.new')
        dest.write_bytes(b.encode(report))
        dest.replace(target)
    def ok(label,**values):
        report['checks'].append(dict(name=label,**values))
    def call(payload,f='raw',error=None):
        r,m=client.call(payload,f,check=False)
        trials.append(dict(request=m['request'],response=m['response'],ms=m['ms'],form=f,
             action=payload.get('values')or('stream' if 'stream'in payload else 'wait' if 'job_id'in payload else payload.get('edit',{}).get('action')or payload.get('language','node')),
             error=bool(r.get('isError')),response_digest=b.sha(b.encode(r))))
        if bool(r.get('isError'))!=bool(error) or (error and error not in b.content(r)):
            raise AssertionError((trials[-1],error,b.content(r)[:400],r.get('structuredContent',{}).get('stderr',{}).get('text','')[:250]))
        return r
    def data(*args,**kwargs):return call(*args,**kwargs)['structuredContent']
    def publish(inputs,**kw):return data(dict(values='put',inputs=inputs,**kw))['versions']
    def picked(**parts):return data(dict(values='read',load_parts=parts))['values']
    def check_all(client):
        props=next(t['inputSchema']['properties']for t in client.spec if t['name']=='js')
        assert set(props['values']['enum'])=={'list','drop','put','read','capture'}
        assert props['load_parts']['additionalProperties']['required']==['name','version']
        ok('tools/list · one public entry',tools=len(client.spec),size=len(b.encode(client.spec)))
        values=[(-1)**k*(k**2+13) for k in range(2070)]
        values[21],values[1000]=-(2**53-1),2**53-1
        hidden='non-echo:'+uuid.uuid4().hex
        details={'m':{'units':values,'price':42,'note':hidden,'zero':0,'flags':[False,None,'✅']}}
        snap=publish({'goods':details,'scale':2})
        assert list(snap)==['goods','scale']
        v=snap['goods']
        array=part('goods',v,['m','units'])
        price=part('goods',v,['m','price'])
        assert picked(unit=price,flags=part('goods',v,['m','flags']))=={'unit':42,'flags':[False,None,'✅']}
        assert hidden not in str(call(dict(values='list')))
        assert b.content(call(dict(values='read',load_parts={'n':price}),'report')).endswith('{"n":42}')
        assert b.content(call(dict(values='read',load_parts={'n':price}),'raw_view')).endswith('{"n":42}')
        call(dict(values='put',inputs={'fresh':1,'goods':0}),error='изменилась')
        call(dict(values='list',inputs={'unsupported':1}),error='код')
        call(dict(values='put',inputs={'extra':1},code='throw 0'),error='код')
        call(dict(values='drop',save_as='goods',if_version=v+1),error='изменилась')
        call(dict(values='read',load_parts={'n':dict(array,count=3,start=99999)}),error='границы')
        call(dict(values='read',load_parts={'n':price},inputs={'secret':'y'}),error='код')
        call(dict(values='read',load_versions={'goods':v},load_parts={'extra':array}),error='16 КиБ')
        assert set(o['name']for o in data(dict(values='list'))['values'])==set(snap)
        ok('atomic publication, read, list, conflict and validation errors are ordinary tool outcomes')
        logic={
            'python':'import json\nprint(json.dumps([native_values["n"][21],native_values["n"][1000],len(native_values["n"]),native_values["k"]]))\nnative_values["n"][21]=0',
            'powershell':"$items=$NativeValues['n']\nif ($items.GetType().FullName -cne 'System.Object[]' -or $items[21].GetType().FullName -cne 'System.Int64') {throw $items.GetType().FullName}\n[Console]::WriteLine(('['+$items[21]+','+$items[1000]+','+$items.Length+','+$NativeValues['k']+']'))\n$items[21]=0",
            'typescript':'console.log(JSON.stringify([nativeValues.n[21],nativeValues.n[1000],(nativeValues.n as number[]).length,nativeValues.k]));nativeValues.n[21]=0;',
            'bun':'console.log(JSON.stringify([nativeValues.n[21],nativeValues.n[1000],nativeValues.n.length,nativeValues.k]));nativeValues.n[21]=0;',
            'node':'nodeRepl.write(JSON.stringify([nativeValues.n[21],nativeValues.n[1000],nativeValues.n.length,nativeValues.k]));nativeValues.n[21]=0;'
        }
        for name,opts,src in LANG:
            unique=ref+'-'+name
            for i in range(3):
                idx=[0,1,0][i]
                h={'n':dict(array,start=idx,count=1700),'k':price}
                req=dict(code_ref=unique,code=logic[name],session_id='pipeline',**opts)if not i else dict(edit=dict(action='rerun',ref=unique))
                ans=call(dict(**req,load_parts=h))
                assert json.loads(get(ans))==[values[idx+21],values[idx+1000],1700,42],(name,i,get(ans)[:80])
                st=ans['structuredContent']
                assert st['source_revision']['version']==1
                loaded=st['transfer']['loaded']
                assert loaded[0]['total']==len(values) and loaded[0]['count']==1700 and loaded[0]['start']==idx
                assert loaded[1]['from']=='goods' and loaded[0]['version']==v
                assert hidden not in str(ans)
            rev=data(dict(edit=dict(action='history',ref=unique)))['items']
            assert len(rev)==1 and rev[0]['part_keys']==['n','k']
            assert all(x not in str(rev)for x in ['units','note','goods',hidden,str(v)])
            call(dict(edit=dict(action='rerun',ref=unique),load_parts={'n':array}),error='load_parts')
            call(dict(edit=dict(action='rerun',ref=unique),load_parts={'n':array,'k':dict(price,version=v+1)}),error='текущая')
            ok(name+' · complete safe integer range, independent arrays and source pins')
        q=[dict(opts,code=src,session_id='parallel'+name,load_parts=dict(n=price)) for name,opts,src in LANG]
        ids=[client.send('tools/call',b.submit_args(z)) for z in q]
        res=client.many(ids)
        assert all(get(r)=='43' for r,m in res)
        ok('parallel pinned reads · 5 cells in 4 runtimes',wires=[m for r,m in res])
        proofs=dict(name='goods',version=v)
        st=data(b.py('native_send(sum(native_values["unit"])*native_values["scale"]+native_values["base"])',
           code_ref=ref,load_parts={'unit':dict(array,start=27,count=88)},load_versions={'scale':snap['scale']},inputs={'base':200},save_as='score'))
        score=st['transfer']['saved']
        assert picked(result=part('score',score['version']))=={'result':sum(values[27:115])*2+200}
        call(dict(edit=dict(ref=ref,changes=[{'start':1,'text':'print(1)'}]),code_ref=ref+'2',load_parts={'unit':dict(array,start=2060,count=88)},load_versions={'scale':snap['scale']},inputs={'base':200}),error='границы')
        assert len(data(dict(edit=dict(action='history',ref=ref)))['items'])==1
        ok('mixed inputs + source rollback on bad bounds + direct readback')
        delayed=data(b.py('import time\ntime.sleep(1.5)\nnative_send(93)',save_as='late',yield_after_ms=1))
        assert delayed['state']=='running'
        identifier=delayed['job_id']
        call(dict(values='capture',job_id=identifier,stream='stdout',save_as='premature'),error='завершён')
        call(dict(values='put',inputs={'late':4}),error='готовится')
        ready=data(dict(job_id=identifier,wait_ms=15000))
        assert ready['state']=='completed' and ready['transfer']['saved']['name']=='late'
        ok('pending snapshot and running stream have no partially readable data')
        return dict(catalog=snap,reference=ref,old=proofs)
    def stream_cases(client):
        saved=[]
        for size,stream,rc in [(0,'stdout',0),(1,'stderr',0),(83201,'stdout',0),(196596,'stderr',0),(196597,'stdout',0),(42432,'stderr',3)]:
            name='stream'+str(size)
            row=bytes(range(256))
            expected=(row*(size//256+1))[:size]
            src=f'import sys\nsys.{stream}.buffer.write((bytes(range(256))*{1+size//256})[:{size}])\nsys.{stream}.buffer.flush()'
            if rc:src+='\nraise SystemExit('+str(rc)+')'
            r=call(b.py(src,yield_after_ms=15000),error='3'if rc else None)
            job=r['structuredContent']
            assert job['state']==('failed' if rc else 'completed'),(size,job['state'])
            info=job['streams'][stream]
            assert info['bytes']==size and info['sha256']==b.sha(expected),(size,info)
            capture=dict(values='capture',job_id=job['job_id'],stream=stream,save_as=name)
            if size>196596:
                call(capture,error='196596')
                assert all(o['name']!=name for o in data(dict(values='list'))['values'])
                ok('bounded capture, no clipping or partial assignment')
                continue
            r=call(capture)
            d=r['structuredContent']
            assert len(b.encode(r))<3000
            assert d['source']==dict(job_id=job['job_id'],stream=stream,state=job['state'],exit_code=rc,bytes=size,sha256=b.sha(expected))
            assert d['saved'][0]['type']=='y'
            v=d['versions'][name]
            call(capture,error='изменилась')
            probe=call(b.py('import hashlib\nprint(hashlib.sha256(native_values["binary"]).hexdigest())',load_parts=dict(binary=part(name,v))))
            assert get(probe)==b.sha(expected)
            start=max(0,size-5)
            probe=call(dict(code='nodeRepl.write(Buffer.from(nativeValues.bytes).toString("hex")||"empty")',
              load_parts=dict(bytes=part(name,v,start=start,count=size-start))))
            assert get(probe)==(expected[start:].hex()or'empty')
            ok('capture · '+stream+' · '+str(size)+' · exit '+str(rc),size=size,stream=stream,digest=b.sha(expected))
            saved.append([capture,b.sha(expected),v])
        for invalid in [{'stream':'STDOUT'},{'stream':False},{'job_id':'bad'},{'job_id':str(uuid.uuid4())},
                        {'job_id':None},{'wait_ms':0},{'offset':0},{'inputs':{'x':1}},{'save_as':''}]:
            q=dict(saved[0][0]);q['save_as']='bad';q.update(invalid)
            call(q,error='.')
        assert all(o['name']!='bad'for o in data(dict(values='list'))['values'])
        ok('wrong stream, owner handle, launch and wait options rejected')
        return saved
    try:
        with runtime()as rt:
            report['bun']=rt
            with b.Client()as client:
                report['node']=digest(Path(client.node))
                report['reference']=check_all(client)
                recovered=stream_cases(client)
                time.sleep(0.1)
            with b.Client()as client:
                assert data(dict(values='list'))['values']==[]
                # agent.mjs grants a fresh private scope on every connection.
                # The stock Codex host test covers same-thread recovery instead.
                for payload,want,old in recovered:
                    call(payload,error='недоступен')
                    name=payload['save_as']
                    new=publish({name:15})
                    assert new[name]!=old
                    call(dict(values='read',load_versions={name:old}),error='текущая')
                    assert data(dict(values='read',load_versions=new))['values']=={name:15}
                ok('new agent · policy isolation of 5 jobs and stale revisions')
        report['completed']=True
    except Exception as e:
        report['error']=str(e)[:500]
        raise
    finally:
        record()
        print('completed',report['completed'],'checks',len(report['checks']),'calls',len(trials),'last',trials[-1]if trials else None)
if __name__=='__main__':
    if len(sys.argv)>2:
        b.P=Path(sys.argv[2]).resolve()
        b.E=next((b.P/'native-releases').iterdir())
    main(sys.argv[1])
