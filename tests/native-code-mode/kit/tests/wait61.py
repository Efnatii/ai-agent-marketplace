"""Same real programs, fixed deadline. Measure observation, cancellation and refusal separately."""
import sys,time
sys.dont_write_bytecode=True
from live61 import Host,accepted,receipt,raw_text,unique

def exercise(home):
    with Host(home) as c:
        w=c.chat()
        def job(seconds,label):
            r=c.call(w,language='python',title=label,mode='isolated',yield_after_ms=0,
                     code='import time,sys\ntime.sleep(float(sys.argv[1]))\nprint(42)',args=[str(seconds)])
            s=accepted(r)
            assert s['state']=='running'
            return s['job_id']
        def request(**kw):
            return c.request(w,{'title':'Дождаться контрольных результатов','output_format':'raw',**kw})
        t=time.monotonic()
        legacy=job(16.0,'Контроль коротких ожиданий')
        direct=job(16.0,'Контроль единого ожидания')
        slow=job(13,'Убедиться в возможности отмены')
        quick=job(0.2,'Выдать ранний результат')
        mixed=c.wait(request(job_id=slow,action='cancel',code='print(42)'))
        assert mixed.get('isError'), 'mixed request was accepted'
        pending=request(job_id=legacy,wait_ms=15000)
        total=request(job_id=direct,wait_total_ms=45000)
        group=request(job_ids=[slow,quick],wait_total_ms=30000,wait_for='any')
        replies=accepted(c.wait(group))['jobs']
        first=round(1000*(time.monotonic()-t))
        assert [r['job_id'] for r in replies]==[slow,quick] and [r['state'] for r in replies]==['running','completed'],replies
        assert first<10000
        stopped=c.wait(request(job_id=slow,action='cancel'))
        s=stopped.get('structuredContent') or {}
        if s.get('state')=='running':
            stopped=c.wait(request(job_id=slow,wait_total_ms=6000))
            s=stopped.get('structuredContent') or {}
        assert s.get('job_id')==slow and s.get('state')=='cancelled',str(stopped)[:460]
        cancel=round(1000*(time.monotonic()-t))-first
        denied=c.wait(request(job_id=unique(),action='cancel'))
        assert denied.get('isError')
        baseline=c.wait(pending)
        assert accepted(baseline)['state']=='running'
        extra=request(job_id=legacy,wait_ms=15000)
        for id,key in [(total,direct),(extra,legacy)]:
            r=c.wait(id)
            info=accepted(r)
            assert info['job_id']==key and info['state']=='completed' and raw_text(r).strip()=='42'
        receipt('wait-61',dict(real_waits=[2,1],duration_s=16,first_group_result_ms=first,short_job_s=.2,
                cancel_ms=cancel,refused_unknown=True,refused_mixed=True,other_jobs_finished=True,active_window_ms=round(1000*(time.monotonic()-t))))
if __name__=='__main__':exercise(sys.argv[1])
