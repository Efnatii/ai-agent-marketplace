"""Cold MCP startup and lookup of a forgotten reference. No model, no Desktop input."""
import sys
sys.dont_write_bytecode=True
from contextlib import ExitStack
from pathlib import Path
from uuid import uuid4
import bench as b
from pilot import get
from mapped import runtime,digest
from profile16 import stats

def begin(side,plugins):
    b.P=plugins[side]
    b.E,=(b.P/'native-releases').iterdir()
    return b.Client()

def pages(c,side,i):
    found=[]
    seen=set()
    hits=0
    edit=dict(action='history')
    if side=='new':edit.update(query='архивный сбор',limit=1)
    t=b.tick()
    while True:
        r,w=c.call(dict(edit=edit))
        found.append((r,w))
        data=r['structuredContent']
        hits+=len(data['items'])
        results=[x['ref'] for x in data['items'] if 'архивный' in x['ref'] and 'сбор' in x['ref']]
        if results:break
        before=data.get('before')
        assert before and before not in seen
        seen.add(before)
        edit['before']=before
    elapsed=b.ms(t)
    assert len(results)==1 and len(found)==(3 if side=='old' else 1)
    assert results[0]==c.wanted
    return dict(label='history',side=side,i=i,value='found',entries=hits,calls=len(found),ms=elapsed,
        request=sum(w['request'] for r,w in found),response=sum(w['response'] for r,w in found),
        visible=sum(len(b.encode([r.get('content'),r.get('structuredContent')]))for r,w in found))

def cold(plugins,side,i):
    with begin(side,plugins) as c:
        ready=b.ms(c.start)
        r,w=c.call(b.py('print(sum([8,13,21]))'))
        total=b.ms(c.start)
        assert get(r)=='42'
        return dict(label='cold',side=side,i=i,ms=total,value='42',calls=1,
          request=w['request'],response=w['response'],ready=ready,first=w['ms'],
          visible=len(b.encode([r.get('content'),r.get('structuredContent')])))

def main(label,old,count):
    assert __debug__ and label.isalnum() and count>=2 and count%2==0
    key='cold-history-'+label
    assert not(b.B/(key+'.json')).exists()
    plugins={'old':old,'new':b.P}
    data=dict(complete=False,inference=False,engines={k:next((p/'native-releases').iterdir()).name for k,p in plugins.items()},
              scripts={f:digest(b.B/f)for f in ['bench.py','cold_history.py','mapped.py','profile16.py','pilot.py']},
              rows=[],policy='workspace-read-v1',entries=56,position=52)
    def save():b.save(key,data)
    def order(i):return ('old','new') if i%2 else ('new','old')
    try:
        with runtime() as run:
            data['bun']=run
            with ExitStack() as stack:
                clients={}
                for side in plugins:
                    c=clients[side]=stack.enter_context(begin(side,plugins))
                    prefix='r'+uuid4().hex[:8]
                    for j in range(data['entries']):
                        ref=prefix+'-'+str(j)
                        if j==data['entries']-data['position']:
                            ref=c.wanted=prefix+'-архивный-сбор'
                        r,_=c.call(b.py('print('+str(j)+')',code_ref=ref))
                        assert get(r)==str(j)
                for i in range(1,count+1):
                    for side in order(i):data['rows'].append(pages(clients[side],side,i))
            save()
            for i in range(1,count+1):
                for side in order(i):data['rows'].append(cold(plugins,side,i))
                save()
            data['stats']=stats(data['rows'])
            data['complete']=True
            print(data['stats'])
    finally:save()
if __name__=='__main__':main(sys.argv[1],Path(sys.argv[2]).resolve(),int(sys.argv[3]))
