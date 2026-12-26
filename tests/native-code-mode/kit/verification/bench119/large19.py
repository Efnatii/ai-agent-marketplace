"""Read, archive, reconnect and revalidate stderr and stdout. Only synthetic bytes."""
from control19 import *
def run(tag,mb,loops):
    if not 1<=mb<=54 or not 1<=loops<=4 or mb*loops>114:raise ValueError()
    size=mb*1024*1024
    source='import sys\nfor i in range('+str(mb*16)+'):\n sys.stdout.buffer.write(bytes(range(256))*256)\nsys.stderr.write("ended")'
    expected=hashlib.sha256()
    for i in range(mb):expected.update(bytes(range(256))*4096)
    job_ids=[]
    with b.Client(telemetry=True)as c:
        launch=raw(c,dict(language='python',code='print(4)',yield_after_ms=15000))[0]
        assert launch['exit_code']==0
        times=[]
        for i in range(loops):
            job,r,w=raw(c,dict(language='python',code=source,yield_after_ms=15000))
            assert job['state']=='completed' and job['streams']['stdout']['bytes']==size and job['streams']['stdout']['sha256']==expected.hexdigest(),job.get('state')
            job_ids.append(job['job_id'])
            times.append(w['ms'])
        # The external read-only adapter issues a fresh authority per connection.
        # Force the first jobs out of live slots; prove the archived data without
        # letting any other connection adopt that authority.
        for i in range(34):
            ok=raw(c,dict(language='python',code='print(19)'))[0]
            assert ok['exit_code']==0
        for job in job_ids:
            for at in [0,27,2**15-1,size//2,size-19,size]:
                o,r,_=raw(c,dict(job_id=job,stream='stdout',offset=at,preview=False))
                p=json_link(r,'stdout')
                assert p['sha256']==expected.hexdigest() and p['offset']==at
                want=(bytes(range(256))*130)[at%256:at%256+min(32768,size-at)]
                assert base64.b64decode(p['base64'],validate=True)==want
            assert full(c,job,'stderr')[0]==b'ended'
    profile=b.js(b.HOME/'timings.json')[2:2+loops]
    assert len(profile)==loops and all(abs(m['elapsed']-t)<max(40,t*.25)for m,t in zip(profile,times)),(times,profile)
    with b.Client()as other:
        _,refused,_=raw(other,dict(job_id=job_ids[0],stream='stdout',offset=0,preview=False),must=False)
        assert 'недоступен' in b.content(refused)
    out=dict(engine=b.E.name,workloadMiB=mb,sha256=expected.hexdigest(),job_ms=times,after_eviction=True,other_connection_denied=True,profile=profile)
    with (b.B/(tag+'-large.json')).open('x',encoding='utf8')as f:json.dump(out,f,indent=2)
    print(json.dumps(out)[:1500])
if __name__=='__main__':
    configure(sys.argv[1],sys.argv[2])
    run(sys.argv[2],int(sys.argv[3]),int(sys.argv[4]))
