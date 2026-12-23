"""Compare repeated calls and new processes. Every pair checks the child, output and arguments."""
from session_client import *
import statistics as stats,random,math
def score(pairs):
    assert len(pairs)==20
    values=[(p['ms']['isolated'],p['ms']['session']) for p in pairs]
    median=stats.median
    p90=lambda seq:sorted(seq)[math.ceil(len(seq)*.9)-1]
    a,b=zip(*values)
    rand=random.Random(300)
    def gain(vals):
        aa,bb=zip(*vals)
        return 100*(1-median(bb)/median(aa))
    gains=sorted(gain(rand.choices(values,k=len(values)))for _ in range(10000))
    return dict(ms={'isolated':median(a),'session':median(b)},p90={'isolated':p90(a),'session':p90(b)},medianGain=gain(values),
        bootstrap95=[gains[249],gains[9749]],threshold=(gain(values)>=15 and gains[249]>0 and p90(b)<=p90(a)*1.10))
def main(home,workspace,report,n='20',use='all'):
    assert __debug__
    work=Path(workspace).resolve(strict=True)
    entry=work/'files';entry.mkdir(exist_ok=True)
    output=Path(report);assert not output.exists()
    cases={
        'node':('mjs','globalThis.repeatCount=(globalThis.repeatCount??0)+1;console.log(process.pid,globalThis.repeatCount,process.argv[2]);'),
        'python':('py','import os,sys\nrepeat_count=globals().get("repeat_count",0)+1\nprint(os.getpid(),repeat_count,sys.argv[1])\n'),
        'bun':('ts','const key:string="repeatCount";globalThis[key]=(globalThis[key]??0)+1;console.log(process.pid,globalThis[key],process.argv[2]);'),
        'powershell':('ps1','$global:repeatCount=[int]$global:repeatCount+1\n[Console]::WriteLine("$PID $global:repeatCount $($args[0])")')}
    results={'router':'MCP stdio','policy':'workspace-read-v1','inference':False,'series':{},'seed':300,'pairs':int(n),'failures':[]}
    def save():
        tmp=output.with_suffix('.pending')
        tmp.write_text(json.dumps(results,ensure_ascii=False,indent=2),'utf8')
        tmp.replace(output)
    with Client(home,work)as c:
        results.update(server=c.server,entry=digest(c.entry))
        def check(k,target):
            ext,source=cases[k]
            script=entry/('Повторное чтение.'+ext)
            if not script.exists():
                with script.open('x',encoding='utf-8') as f:f.write(source)
            assert script.read_text('utf8')==source
            def execute(mode,tag):
                kwargs={'mode':mode,'timeout_ms':20000,'yield_after_ms':15000}
                if target=='file':
                    kwargs.update(script_path=str(script),args=[tag])
                elif k=='powershell':
                    kwargs.update(code=source.replace('$($args[0])',tag),lang='powershell')
                t=time.perf_counter_ns()
                r=compact(c.until(c.run(**kwargs)))
                ms=round((time.perf_counter_ns()-t)/1e6,3)
                if r['error']:return dict(error=r['text'][:230],ms=ms,exit=r['exit'])
                pid,cnt,seen=r['stdout'].strip().split(' ',2)
                assert seen==tag and r['exit']==0,(k,target,r)
                return dict(pid=int(pid),counter=int(cnt),ms=ms,exit=r['exit'],timing=r['timing'])
            name=k+'-'+target
            pairs=[]
            out=results['series'][name]=dict(input=digest(script),pairs=pairs)
            first=execute('session','warmup')
            out['first']=first
            if 'error'in first:
                control=execute('isolated','warmup')
                out['isolatedControl']=control
                if k=='powershell'and target=='file'and 'error'in control:
                    out['restricted']=True;print(name,first['error'][:110],flush=True)
                    save();return False
                raise AssertionError([name,first,control])
            assert first['counter']==1,first
            for i in range(int(n)):
                order=['isolated','session'][::1 if i%2==0 else -1]
                row={'i':i,'order':order,'ms':{},'calls':{}}
                pairs.append(row)
                for mode in order:
                    tag='pair '+str(i)+' -A'
                    r=execute(mode,tag);row['calls'][mode]=r;row['ms'][mode]=r['ms']
                    if 'error'in r:
                        results['failures'].append([name,mode,i]);continue
                    assert r['counter']==(1 if mode=='isolated' else i+2),(i,name,r)
                    assert (r['pid']==first['pid'])==(mode=='session'),(name,i,r)
                save()
            if int(n)==20 and not any(q[0]==name for q in results['failures']):
                out['stat']=score(pairs)
            print(name,len(pairs),'pairs',str(out.get('stat',{}))[:215],flush=True)
            save();return True
        for k in cases:
            if use!='all' and k!=use:continue
            if not check(k,'file') and k=='powershell':check(k,'inline')
    assert not results['failures'],results['failures']
    results['complete']=True;save()
if __name__=='__main__':main(*sys.argv[1:])
