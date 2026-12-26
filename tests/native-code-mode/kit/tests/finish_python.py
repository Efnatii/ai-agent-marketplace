"""Run with the Python MCP SDK. Profile is optional and must be a trusted isolated installation."""
import asyncio,json,sys,uuid
from pathlib import Path
from mcp.types import CallToolResult,TextContent,ImageContent
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'examples'))
from native_client import finish,connect,CallFailed

async def main():
    assert __debug__ and len(sys.argv) in (1,2)
    key=str(uuid.uuid4())
    revision=dict(ref='fact',version=3,lines=11)
    tests=[];live=[]
    init=CallToolResult(content=[],structuredContent=dict(state='running',job_id=key,source_revision=revision))
    response=CallToolResult(content=[TextContent(type='text',text='42'),
        ImageContent(type='image',mimeType='image/png',data='AA==')],_meta={'vendor':'ok'},
        structuredContent=dict(state='completed',job_id=key,exit_code=0,transfer=dict(saved=dict(version=2))))
    class Replay:
        def __init__(self,*frames):self.frames=list(frames)
        async def call_tool(self,name,args):
            assert name=='js'and args['job_id']==key and args['output_format']=='raw'and 0<args['wait_ms']<=15000
            return self.frames.pop(0)
    done=await finish(Replay(CallToolResult(content=[],structuredContent=dict(state='stopping',job_id=key)),response),init)
    assert done.structuredContent['source_revision']==revision
    assert done.content==response.content and done.model_dump(by_alias=True)['_meta']=={'vendor':'ok'}
    assert done.structuredContent['transfer']==response.structuredContent['transfer'] and 'source_revision' not in response.structuredContent
    tests.append('retain')
    assert await finish(Replay(),response)is response
    tests.append('immediate')
    assert await finish(Replay(response),CallToolResult(content=[],structuredContent=dict(state='running',job_id=key))) is response
    tests.append('no-source')
    for name,change in (
            ('wrong-job',dict(job_id=str(uuid.uuid4()))),
            ('wrong-version',dict(source_revision=dict(revision,version=4))),
            ('wrong-ref',dict(source_revision=dict(revision,ref='foreign'))),
            ('wrong-lines',dict(source_revision=dict(revision,lines=7))),
            ('no-job',dict(job_id=None))):
        item=response.model_copy(update=dict(structuredContent=response.structuredContent|change))
        try:await finish(Replay(item),init)
        except ValueError as exc:assert 'Changed' in str(exc)
        else:raise AssertionError(name)
        tests.append(name)
    failed=response.model_copy(update=dict(isError=True,structuredContent=dict(response.structuredContent,state='failed',exit_code=7)))
    try:await finish(Replay(failed),init)
    except CallFailed as exc:
        assert exc.result.structuredContent['source_revision']==revision and exc.result.structuredContent['exit_code']==7
    else:raise AssertionError('failed result accepted')
    tests.append('failure')
    try:await finish(Replay(),init,0)
    except TimeoutError as exc:assert str(exc)==key
    else:raise AssertionError('lost timeout')
    tests.append('timeout')
    if len(sys.argv)>1:
        async with connect(Path(sys.argv[1]))as c:
            ref='py-'+uuid.uuid4().hex[:12]
            for amount in (21,43):
                program=dict(language='python',code_ref=ref,code='import time\ntime.sleep(0.22)\nprint(native_values["amount"]*2)') if amount==21 else dict(edit=dict(action='rerun',ref=ref))
                raw=await c.call_tool('js',dict(program,inputs=dict(amount=amount),title='Сверить версию расчёта Python',output_format='raw',yield_after_ms=0))
                start=raw.structuredContent
                assert start['state']=='running' and start['source_revision']['ref']==ref
                class Wait:
                    waits=0
                    async def call_tool(self,name,args):
                        assert args['job_id']==start['job_id'] and 'code' not in args
                        self.waits+=1
                        return await c.call_tool(name,args)
                watcher=Wait()
                out=(await finish(watcher,raw)).structuredContent
                assert out['state']=='completed' and out['exit_code']==0
                assert out['source_revision']['ref']==ref and out['source_revision']['version']==1
                assert out['stdout']['text'].strip()==str(amount*2) and watcher.waits>0
                live.append(dict(waits=watcher.waits,value=amount*2,version=out['source_revision']['version']))
    print(json.dumps(dict(tests=tests,live=live)))
if __name__=='__main__':asyncio.run(main())
