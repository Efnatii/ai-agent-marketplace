"""Use the installed Python MCP SDK, not simulated replies."""
from pathlib import Path
import sys,json,hashlib,asyncio
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'examples'))
from native_client import connect,checked,finish,launch,CallFailed
from native_data import Data,Pin

async def run(profile):
    assert __debug__
    async with connect(profile)as client:
        d=Data(client)
        p=await d.put({'sheet':{'values':[9,11,24,8]},'fee':7})
        chosen=p['sheet'].part('values',start=1,count=2)
        selected=await d.read(rows=chosen,fee=p['fee'])
        assert selected=={'rows':[11,24],'fee':7}
        code='print(sum(native_values["rows"])+native_values["fee"],end="")'
        first=await finish(client,await launch(client,'Посчитать строки с надбавкой',code,'python',code_ref='clientCalc',
            load_parts={'rows':chosen,'fee':p['fee'].part()}))
        raw,proof=await d.capture(first,'saved')
        assert proof['bytes']==2 and proof['sha256']==hashlib.sha256(b'42').hexdigest()
        answer=await finish(client,await launch(client,'Прочитать два байта', 'print(int(native_values["v"])*2)', 'python',
            load_parts={'v':raw.part(start=0,count=2)}))
        assert int(answer.structuredContent['stdout']['text'])==84
        q=(await d.put({'fee':9},replace=p['fee']))['fee']
        stale=0
        for f in [lambda:d.read(f=p['fee']),lambda:d.put({'fee':5},replace=p['fee']),lambda:d.drop(p['fee'])]:
            try:await f()
            except CallFailed as e:assert e.result.isError;stale+=1
        assert stale==3 and await d.read(f=q)=={'f':9}
        again=await finish(client,checked(await client.call_tool('js',{'title':'Повторить расчёт с новой надбавкой','output_format':'raw',
            'edit':{'action':'rerun','ref':'clientCalc'},'load_parts':{'rows':chosen,'fee':q.part()}})))
        assert int(again.structuredContent['stdout']['text'])==44
        assert again.structuredContent['source_revision']['version']==1
        invalid=0
        for fn in [lambda:Pin('x',True),lambda:q.part(start=0),lambda:q.part(-1),lambda:q.part(start=1,count=2**53)]:
            try:fn()
            except ValueError:invalid+=1
        assert invalid==4
        for v in (q,p['sheet'],raw):await d.drop(v)
        status=checked(await client.call_tool('js',{'title':'Проверить освобождение данных','values':'list','output_format':'raw'}))
        assert status.structuredContent['values']==[]
        return dict(stale=stale,invalid=invalid,selected=selected,bytes=proof['bytes'],sha256=proof['sha256'],doubled=84,repeat=44,remaining=0)
if __name__=='__main__':print(json.dumps(asyncio.run(run(Path(sys.argv[1]).resolve(strict=True)))))
