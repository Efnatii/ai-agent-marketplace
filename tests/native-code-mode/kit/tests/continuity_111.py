"""Observe a live interpreter and a retained revision while 39 other threads reuse the same ref."""
from pathlib import Path
import json,sys
sys.dont_write_bytecode=True
from local_host import local_host,pack,sha
ROOT=Path(__file__).resolve().parents[1]
def check(cli,profile,result):
    assert __debug__ and profile.resolve(strict=True)==profile
    assert profile.parts[-3:]==('work','Замер','Профиль') and not (profile/'auth.json').exists()
    assert not result.exists() and not result.with_suffix('.log').exists()
    marker=profile/'code-mode/native-plugin/current.json'
    inventory=sha((ROOT/'inventory.json').read_bytes())
    assert json.loads(marker.read_bytes())['sourceHash']==inventory
    data=dict(archive=inventory,script=sha(Path(__file__).read_bytes()),cli=sha(cli.read_bytes()),other=[],inference=False)
    with local_host(cli,profile,profile.parent/'Задания',result.with_suffix('.log'))as(app,fixture):
        def start():
            t=app.start()
            assert t['sandbox']['type']=='readOnly' and t['approvalPolicy']=='never'
            return t['thread']['id']
        def cell(thread,obj):
            op='const a=await tools.mcp__native_js__js('+pack(dict(title='Сверить отдельный чат и сохранённую версию',output_format='raw',**obj))+');if(a.isError)throw Error(a.content[0].text);text(a.structuredContent.stdout.text.trim())'
            replies,events=app.turn(thread,[op])
            items=[e for e in events if e['type']=='mcpToolCall']
            assert len(items)==1 and items[0]['status']=='completed'
            return [int(x)for x in replies[-1][-1]['text'].strip().split()]
        def define(t,n):
            pid,mark=cell(t,dict(language='python',code_ref='common',yield_after_ms=15000,code=f'import os\noriginalMarker={n}\nprint(os.getpid(),originalMarker)'))
            assert mark==n and pid>0
            return pid
        origin=start()
        data['initial']=define(origin,531)
        data['thread']=sha(origin)
        for n in range(39):
            tid=start()
            pid=define(tid,n)
            assert pid!=data['initial']
            data['other'].append(dict(i=n,thread=sha(tid)))
            app.rpc('thread/unsubscribe',dict(threadId=tid))
        data['threads']=len(set(r['thread']for r in data['other']))
        assert data['threads']==39 and not any(r['thread']==data['thread']for r in data['other'])
        pid,mark=cell(origin,dict(language='python',code='print(os.getpid(),originalMarker)',yield_after_ms=15000))
        data.update(current=pid,marker=mark)
        assert mark==531 and pid==data['initial']
        revised=cell(origin,dict(edit=dict(ref='common',changes=[dict(start=3,text='print(os.getpid(),originalMarker+1)')]),yield_after_ms=15000))
        assert revised==[pid,532]
        data['edit']=revised
    with result.open('x',encoding='utf-8')as out:json.dump(data,out,indent=2)
    print('Same interpreter and original source after 39 isolated threads.')
if __name__=='__main__':check(*map(Path,sys.argv[1:]))
