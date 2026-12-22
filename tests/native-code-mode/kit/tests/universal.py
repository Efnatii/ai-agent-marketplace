"""A finite transition table is data. Compare four engines and Code Mode with an indexed, sparse tape."""
from pathlib import Path
import sys,json,time
sys.dont_write_bytecode=True
from local_host import local_host,pack,sha
from roundtrip import cell,result
# tape symbol "_" denotes an unvisited or erased square
programs=[
    [['a','0','0',1,'a'],['a','1','1',1,'a'],['a','_','_',-1,'b'],
     ['b','0','1',1,'h'],['b','1','0',-1,'b'],['b','_','1',1,'h']],
    [['a','_','1',1,'b'],['a','1','1',-1,'b'],['b','_','1',-1,'a'],['b','1','1',1,'h']],
    [['a','_','_',-1,'a']],
    [['a','_','1',1,'b'],['b','_','_',-1,'c'],['c','1','_',-1,'d'],['d','_','_',1,'a']],
    [['a','0','1',-1,'x'],['a','1','0',1,'y'],['x','_','A',1,'a'],['y','1','B',-1,'x'],['x','0','C',1,'h']],
    [['a','_','A',-1,'b'],['b','_','B',-1,'c'],['c','_','C',1,'d'],['d','B','_',1,'e'],['e','A','_',1,'h']],
    []]
cases=[[0,bin(i)[2:],300] for i in [*range(24),31,42,63,64,127,255,256,1023,4095]]
cases+= [[0,'',30],[0,'111',8],[0,'111',7],[0,'1'*31,80],[0,'0001',3],
         [1,'',100],[2,'',256],[3,'',511],[3,'',512],[4,'01',10],[4,'11',10],
         [4,'00',0],[5,'',10],[6,'01',0],[6,'',4]]
def oracle(program,word,limit):
    tape={i:c for i,c in enumerate(word) if c!='_'}
    pos=0
    q='a'
    transitions={(a,b):(c,dir_,to) for a,b,c,dir_,to in programs[program]}
    assert len(transitions)==len(programs[program])
    for step in range(limit+1):
        action=transitions.get((q,tape.get(pos,'_')))
        if action is None or step==limit:
            return ','.join([q,str(pos),str(step),'halt' if action is None else 'limit',
                             *(str(i)+tape[i] for i in sorted(tape))])
        c,delta,q=action
        if c=='_':tape.pop(pos,None)
        else:tape[pos]=c
        pos+=delta
def generate():
    lib=Path(__file__).parent/'tape'
    source={ext:(lib/('stack.'+ext)).read_text('utf-8-sig') for ext in ['js','py','ps1']}
    parse=lambda ref:"$"+ref+" = ConvertFrom-Json -InputObject '"+pack(programs if ref=='programs' else cases)+"'\n"
    js='const programs = '+pack(programs)+';\nconst corpus = '+pack(cases)+';\n'+source['js']
    py='programs='+pack(programs)+'\ncorpus='+pack(cases)+'\n'+source['py']
    ps=parse('programs')+parse('corpus')+source['ps1']
    jobs=[]
    for name,l,script in [('Node.js',None,js+'\nnodeRepl.write(answer);'),('Python','python',py),('PowerShell','powershell',ps),('Bun','bun',js+'\nconsole.log(answer);')]:
        job=dict(title='Сверить машину с двумя стеками в '+name,code=script,output_format='raw')
        if l:job.update(language=l,yield_after_ms=12000)
        if l=='bun':job.update(source_type='typescript')
        jobs.append(job)
    # Execute the machine within the real orchestration cell as well as Native.
    # Return all rows to the local checker. No errors are suppressed by the comparison.
    full=cell(jobs).replace('text(JSON.stringify(out.map',js+'\nout.push({status:"fulfilled",value:{lang:"Code Mode",value:answer}});\ntext(JSON.stringify(out.map')
    return full
def run(cli,profile,dest):
    assert __debug__ and profile.is_dir() and not (profile/'auth.json').exists()
    dest.mkdir(exist_ok=False,parents=True)
    expected=[oracle(*row) for row in cases]
    assert expected[cases.index([1,'',100])]=='h,0,6,halt,-21,-11,01,11'
    for i,case in enumerate(cases[:33]):
        assert int(''.join(j[-1] for j in expected[i].split(',')[4:]),2)==int(case[1],2)+1
    assert len(expected)==48
    source=generate()
    start=time.monotonic_ns()
    report={'programs':programs,'cases':cases,'expected':expected,'matrix':{},'sha':sha(source.encode()),'realModel':False,
            'inventory':sha((Path(__file__).parents[1]/'inventory.json').read_bytes())}
    def save(): (dest/'universal.json').write_text(pack(report),'utf-8')
    save()
    with local_host(cli,profile,profile.parent/'Задания',dest/'stderr.log') as (rpc,fixture):
        tid=rpc.start()['thread']['id']
        answers,ops=rpc.turn(tid,[source],name='Проверить универсальный интерпретатор в четырёх средах и Code Mode')
        report.update(thread=tid,wire=fixture.requests,operations=[{'id':i['id'],'tool':i['tool'],'status':i['status'],'ms':i.get('durationMs')}
                 for i in ops if i['type']=='mcpToolCall'],ms=(time.monotonic_ns()-start)//1000000)
        save()
        try:rows=result(answers)
        except Exception:
            (dest/'initial.txt').write_text(pack(answers)[:15000],'utf8')
            raise
        for row in rows:
            name=row.get('lang','?')
            results=row.get('value','').strip().splitlines()
            differences=[n for n in range(len(expected)) if n>=len(results) or results[n]!=expected[n]]
            valid=not row.get('err') and row.get('exit',0)==0 and len(results)==len(expected) and not differences
            report['matrix'][name]=dict(lines=results,success=valid,disagree=differences,stderr=row.get('stderr'),reason=row.get('reason'))
            print(name,len(results),valid,differences[:3],str(row.get('stderr',''))[:112],'' if valid else str(results)[:145])
        report['passed']=sum(s['success'] for s in report['matrix'].values())*len(expected)
        save()
        assert set(report['matrix'])=={'node','python','powershell','bun','Code Mode'}
        assert report['passed']==240 and len([i for i in report['operations'] if i['tool']=='js'])>=4
if __name__=='__main__':run(*(Path(x).resolve() for x in sys.argv[1:]))
