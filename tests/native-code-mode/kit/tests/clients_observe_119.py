"""Test the Python MCP client against an isolated installed Native profile."""
import asyncio, hashlib, os, json, sys, uuid
from pathlib import Path
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"examples"))
import native_client as native
from native_observe import observe,read_window,search
import importlib.metadata
async def run(profile):
    async with native.connect(profile)as client:
        found=await search(client,'python.exe',language='program',manager=True)
        assert Path(found.structuredContent['manager'])==profile/'packages/native/packages.mjs'
        assert any(it['name'].lower()=='python.exe'for it in found.structuredContent['items'])
        source="import sys\nsys.stdout.buffer.write(bytes(range(256))*190)\nsys.stderr.buffer.write('итог'.encode())"
        good=await native.launch(client,'Проверить байты',source,'python',session_id='one',yield_after_ms=0)
        bad=await native.launch(client,'Проверить ошибку','raise ValueError("учебная ошибка")','python',session_id='two',yield_after_ms=0)
        ids=[v.structuredContent['job_id'] for v in (good,bad)]
        pending=await observe(client,ids)
        ids.append(str(uuid.uuid4()))
        r=await observe(client,ids,15000,'all')
        assert r.isError and [v['state']for v in r.structuredContent['jobs']]==['completed','failed','unavailable']
        terminal=await native.finish(client,good)
        original=bytes(range(256))*190
        assert await native.stream(client,terminal)==original
        windows=0
        for start,size in [(0,1),(32,32768),(217,145),(32760,251),(len(original),16),(None,117)]:
            value,offset,raw=await read_window(client,terminal,offset=start,length=size)
            want=len(original)-size if start is None else start
            assert offset==want and value==original[want:want+size] and not raw.isError
            windows+=1
        assert (await read_window(client,terminal,'stderr',length=512))[0]=='итог'.encode()
        for wrong in ([ids[0]]*2,[],ids*20):
            try:await observe(client,wrong)
            except ValueError:pass
            else:raise AssertionError('accepted invalid job list')
        print(json.dumps(dict(integration='mcp',version=importlib.metadata.version('mcp'),windows=windows+1,states=['completed','failed','unavailable'],
              sha256=hashlib.sha256(original).hexdigest(),catalog=True,bytes=len(original))))
if __name__=='__main__':
    assert __debug__
    asyncio.run(run(Path(sys.argv[1]).resolve(strict=True)))
