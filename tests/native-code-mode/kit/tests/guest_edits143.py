"""Repair one line of every installed example on the same branch after a conflicting request."""
from guest_live143 import cases,script,pack,result,hashlib,Path,json
import uuid
changes={
 'c':(4,'0x10,0x01','0x10,0x02','4098,63,2200,400'),
 'cpp':(4,'10, 16','20, 16','16 20 32 63'),
 'csharp':(1,'3m, 2','2m, 2','2469'),
 'rust':(2,'194','204','19'),
 'r':(2,'7, 10, 13, 16, 19','8, 11, 14, 17, 20','5 3'),
 'julia':(2,'[3.0 -1.0; -1.0 3.0]','[4.0 -1.0; -1.0 4.0]','3 5'),
 'octave':(2,'10; 18','7; 17','1 4 1'),
 'lua':(3,'> 30','> 32','4,5'),
 'wasm':(4,'i32.popcnt','i32.clz','24'),
 'matlab':(2,'pi*7*n','pi*9*n','9 3'),
 'sql':(1,'sum(watts)','sum(watts)*2','A = 4100, B = 910'),
}
def run(turn,version,inventory,cli,existing,save):
    tag={'version':version,'inventory':inventory,'source':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'cli':cli}
    rows={};errors={}
    fn=script[script.index('const call='):script.index('const jobs=')]
    for key,case in cases.items():
        try:
            if key in existing:
                assert all(existing[key][k]==v for k,v in tag.items())
                rows[key]=existing[key]['row'];continue
            n,before,after,expected=changes[key]
            base=case['code'].splitlines()[n-1]
            assert base.count(before)==1
            replacement=base.replace(before,after)
            codeRef='case143_'+uuid.uuid4().hex[:16]
            title='Проверить правку '+key
            a=dict(language=key,title=title,code_ref=codeRef,code=case['code'],mode='isolated',timeout_ms=180000,yield_after_ms=3900)
            change=dict(start=n,end=n,text=replacement)
            b=dict(language=key,title=title,edit={'ref':codeRef,'changes':[change]},timeout_ms=180000,yield_after_ms=3900)
            if case.get('inputs'):a['inputs']=b['inputs']=case['inputs']
            wrong=dict(b,language='python')
            src='// @exec: {"yield_time_ms":60000}\n'+fn+'let out=[];for(const spec of '+pack([a,wrong,b])+'){out.push(await call(spec))}text(JSON.stringify(out));'
            data,calls,ms=turn(title,src)
            first,blocked,last=result(data)
            assert first.get('exit')==0 and not first['failed']and not first['privateKey'],str(first)[-175:]
            assert blocked['failed'] and blocked.get('exit') is None and 'язык' in blocked['out'],str(blocked)[-175:]
            assert last.get('exit')==0 and not last['failed']and not last['privateKey'],str(last)[-245:]
            def answer(v):
                if key!='sql':return v['out']
                return ', '.join(r['panel']+' = '+str(r['load_w'])for r in json.loads(v['out'])['rows'])
            assert answer(first)==case['expected'] and answer(last)==expected,(answer(first),answer(last))
            sent=[i['arguments']for i in calls if 'job_id'not in i['arguments']]
            assert len(sent)==3 and sent[0]['code']==case['code'] and sent[2]['edit']==b['edit'] and not any('code'in x for x in sent[1:])
            assert first.get('session') is last.get('session') is None
            row=dict(line=n,old=answer(first),new=answer(last),conflict=True,full=len(case['code'].encode()),patch=len(replacement.encode()),calls=len(calls),ms=round(ms,2))
            save(key,dict(**tag,row=row));rows[key]=row
            print(key,row['old'],'->',row['new'],flush=True)
        except Exception as e:
            errors[key]=repr(e)[:320]
            print('FAIL',key,errors[key],flush=True)
    assert not errors,errors
    return dict(**tag,checks=rows)
