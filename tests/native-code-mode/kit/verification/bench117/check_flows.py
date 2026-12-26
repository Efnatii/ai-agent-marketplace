"""Replay the 1.0.16 semantic checks, preserving their explicit yield case.
A background acknowledgement is not a final result. Collect the SAME job.
The timing bench never imports this test adapter.
"""
import json,os,sys,hashlib,time,runpy
from pathlib import Path
sys.dont_write_bytecode=True
THIS=Path(__file__).resolve()
BASE=THIS.parent.parent/'bench116'
sys.path.insert(0,str(BASE))
import bench as b
from mapped import runtime
from pilot import get
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
class FinishedClient(b.Client):
    def finish(self,pair,form,check):
        response,wire=pair
        body=response.get('structuredContent',{})
        if body.get('state')!='running':return pair
        job=body['job_id']
        source=body.get('source_revision')
        pending=body.get('transfer',{}).get('pending',{}).get('name')
        rec={'type':'value' if pending else 'reply','waits':0,'matched':False,'succeeded':False}
        receipts.append(rec)
        until=time.monotonic()+65
        while body.get('state')=='running':
            if time.monotonic()>=until:raise TimeoutError('Pending task. Inspect the existing job, do not launch it again.')
            reply,stamp=super().call(dict(job_id=job,wait_ms=12000),form,check)
            rec['waits']+=1
            new=reply.get('structuredContent',{})
            assert new.get('job_id')==job,'Unexpected job in wait result'
            if source and 'source_revision' in new:
                assert new['source_revision']==source
            elif 'source_revision' in new:source=new['source_revision']
            body=new
            response=reply
        if source and 'source_revision' not in body:
            # The launch carries the revision, the subsequent reply carries the streams.
            # Merge only after all job IDs matched. Keep the wire responses unchanged.
            response={**response,'structuredContent':{**body,'source_revision':source}}
        if pending:assert body['transfer']['saved']['name']==pending
        rec['matched']=True
        rec['succeeded']=body.get('state')=='completed' and body.get('exit_code')==0
        return response,wire
    def call(self,fields,form='raw',check=True):
        first=super().call(fields,form,check)
        if 'job_id' in fields or fields.get('yield_after_ms')==0:return first
        return self.finish(first,form,check)
    def many(self,ids):
        rows=super().many(ids)
        if len(ids)<2:return rows
        return [self.finish(row,'raw',True)for row in rows]
def exercise():
    # Force the slow path in a new PowerShell session even on a fast machine.
    with runtime(),FinishedClient()as c:
        code="""Start-Sleep -Milliseconds 250
$script:executions += 1
$NativeExport = [int]$NativeValues['value']+1
[Console]::WriteLine($script:executions)"""
        import uuid
        source='once-'+uuid.uuid4().hex[:12]
        orig=dict(language='powershell',code=code,code_ref=source,session_id='check-once',save_as='shared-ps',
                  inputs={'value':41},yield_after_ms=1)
        result,_=c.call(orig)
        assert len(receipts)==1 and receipts[0]['matched'] and receipts[0]['succeeded']
        assert get(result)=='1' and result['structuredContent']['source_revision']['ref']==source
        version=result['structuredContent']['transfer']['saved']['version']
        args=b.py('print(native_values["shared-ps"])',load_versions={'shared-ps':version})
        assert get(c.call(args)[0])=='42'
        assert get(c.call(dict(language='powershell',code='[Console]::WriteLine($script:executions)',session_id='check-once'))[0])=='1'
        return dict(saved=42,executions=1,checkedVersion=version)
if __name__=='__main__':
    assert __debug__ and len(sys.argv)==2 and sys.argv[1].isalnum()
    label=sys.argv[1]
    dest=BASE/('waits-'+label+'.json')
    assert not dest.exists() and all(not (BASE/(s+'-'+label+'.json')).exists()for s in ['e2e','kernel'])
    assert json.loads((b.P/'plugin.json').read_bytes())['version']=='1.0.17'
    receipts=[]
    report=dict(engine=b.E.name,source=digest(THIS),acknowledgements=receipts,ok=False)
    try:
        report['roundTrip']=exercise()
        b.Client=FinishedClient
        for s in ['e2e','kernel_reuse']:
            path=BASE/(s+'.py')
            sys.argv=[str(path),label]
            runpy.run_path(str(path),run_name='__main__')
        report['ok']=True
    finally:
        dest.write_bytes(b.encode(report))
        print('Collected',len(receipts),'background results',report.get('roundTrip'))
