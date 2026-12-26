"""Execute every JSON snippet from the installed skill. No model or transcript required."""
import sys,re,json,base64
sys.dont_write_bytecode=True
import bench as b
from streams import signal,receive
from mapped import digest
def examples():
    text=(b.P/'skills/native-execution/references/parameters.md').read_text('utf-8')
    code=re.findall(r'\x60{3}json\n(.*?)\n\x60{3}',text,re.S)
    assert len(code)==5
    return [json.loads(s)for s in code]
def run(label):
    x=examples()
    out={'engine':b.E.name,'skill':digest(b.P/'skills/native-execution/SKILL.md'),'examples':b.sha(b.encode(x)),'cases':[]}
    with b.Client()as c:
        for i,args in enumerate(x):
            if i==4:args['load_versions']['склад']=v
            r,w=c.one('tools/call',dict(name='js',arguments=args))
            assert not r.get('isError'),b.content(r)[:100]
            if i in (0,1,4):
                expect={0:'450',1:'400',4:'40'}[i]
                visible=b.content(r).splitlines()
                assert any(q.strip()==expect for q in visible),visible[:12]
                xout=signal(r)
                if xout.get('streams'):
                    body,_=receive(c,xout)
                    assert body.decode().strip()==expect
            elif i==2:
                it=r['structuredContent']['items']
                assert len(it)==1 and it[0]['ref']=='сумма-заказа' and it[0]['input_keys']==['цены','скидка']
                expect=it[0]['ref']
            else:
                v=r['structuredContent']['transfer']['saved']['version']
                assert v>0
                expect=v
            out['cases'].append(dict(item=i+1,value=expect,ms=w['ms']))
    b.save('guide-'+label,out)
    print([k['value']for k in out['cases']])
if __name__=='__main__':run(sys.argv[1])
