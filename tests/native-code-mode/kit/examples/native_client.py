"""Reference local stdio client. Only use a profile you just prepared and trust.
pip install mcp==1.30.0. No Codex model, profile credentials or network are needed.
"""
from __future__ import annotations
import asyncio,base64,contextlib,hashlib,hmac,json,sys,uuid
from pathlib import Path
from mcp import ClientSession,StdioServerParameters
from mcp.client.stdio import stdio_client

class CallFailed(RuntimeError):
    def __init__(self,result):
        self.result=result # preserve media, original content and error status
        super().__init__(text_of(result)[:320] or 'MCP call failed')

def text_of(result):
    return '\n'.join(c.text for c in result.content if c.type=='text')

def checked(result):
    if result.isError:raise CallFailed(result)
    return result

def link(result,name):
    matches=[str(c.uri) for c in result.content if c.type=='resource_link' and c.name==name]
    if len(matches)!=1:raise ValueError('Expected exactly one resource '+name)
    scheme,sep,body=matches[0].partition(',')
    if not sep or scheme!='data:application/json;base64':raise ValueError('Unexpected resource encoding')
    return json.loads(base64.b64decode(body,validate=True).decode('utf-8'))

@contextlib.asynccontextmanager
async def connect(profile):
    home=Path(profile).resolve(strict=True)
    spec=json.loads((home/'native-mcp.json').read_text('utf-8-sig'))['mcpServers']['native_js']
    # Launch only a trusted, installed local profile. No remote command input.
    if Path(spec['env']['NATIVE_AGENT_HOME']).resolve()!=home:raise ValueError('Different profile')
    entry=Path(spec['args'][0]).resolve(strict=True)
    if entry.name!='agent.mjs' or len(spec['args'])!=1 or not entry.is_relative_to(home/'code-mode/native-plugin/sources'):
        raise ValueError('Unexpected MCP entry point')
    # This client consumes MCP blocks and never mounts a widget.
    # Configure this one process only. Do not modify the saved profile.
    spec={**spec, 'env':{**spec['env'], 'NATIVE_HEADLESS':'1'}}
    async with stdio_client(StdioServerParameters(**spec))as(rx,tx):
        async with ClientSession(rx,tx)as client:
            await client.initialize()
            yield client

async def launch(client,title,code,language='node',**options):
    payload=dict(title=title,code=code,output_format='raw',**options)
    if language!='node':payload.update(language=language)
    return checked(await client.call_tool('js',payload))

async def finish(client,result,limit_seconds=90):
    # A transport timeout does not cancel a running process. Keep the original UUID.
    deadline=asyncio.get_running_loop().time()+limit_seconds
    job=None
    revision=None
    while True:
        data=result.structuredContent or {}
        if job is not None:
            if data.get('job_id')!=job:
                checked(result)
                raise ValueError('Changed job')
            if revision and 'source_revision' not in data:
                # MCP SDK returns a pydantic CallToolResult. Preserve blocks, meta and error status.
                data={**data,'source_revision':dict(revision)}
                result=result.model_copy(update={'structuredContent':data})
            elif revision and any((data.get('source_revision') or {}).get(k)!=revision.get(k)
                                  for k in ('ref','version','lines')):
                raise ValueError('Changed source revision')
        checked(result)
        if data.get('state') not in ('running','stopping'):return result
        if revision is None and data.get('source_revision'):
            revision=dict(data['source_revision'])
        job=str(uuid.UUID(data['job_id']))
        remaining=int((deadline-asyncio.get_running_loop().time())*1000)
        if remaining<=0:raise TimeoutError(job)
        result=await client.call_tool('js',dict(title='Дождаться результата',job_id=job,
          wait_ms=min(remaining,15000),output_format='raw'))

async def stream(client,result,name='stdout',limit=64*1024*1024):
    if name not in ('stdout','stderr'):raise ValueError('Unknown stream')
    data=result.structuredContent or {}
    if data.get('state') in ('running','stopping','unknown') or data.get('output_available')is False:
        raise ValueError('A terminal result with accessible output is required')
    if 'job_id' not in data:raise ValueError('Use the original Node blocks for REPL results')
    job=str(uuid.UUID(data['job_id']))
    receipt=(data.get('streams') or {}).get(name) or {}
    total,digest=receipt.get('bytes'),receipt.get('sha256')
    if total==0:
        if digest and digest!=hashlib.sha256(b'').hexdigest():raise ValueError('Wrong empty checksum')
        return b''
    raw=bytearray()
    while True:
        offset=len(raw)
        part=checked(await client.call_tool('js',dict(title='Дочитать '+name+' с байта '+str(offset+1),
            job_id=job,stream=name,offset=offset,preview=False,output_format='raw')))
        source=link(part,name)
        if source.get('job_id',job)!=job or source.get('stream',name)!=name:raise ValueError('Wrong stream')
        if total is None:total=source.get('bytes')
        if digest is None:digest=source.get('sha256')
        if type(total)is not int or not 0<=total<=limit or not isinstance(digest,str):raise ValueError('Invalid receipt')
        if source['offset']!=offset or source['bytes']!=total or source['sha256']!=digest:
            raise ValueError('Page identity changed')
        buf=base64.b64decode(source['base64'],validate=True)
        if len(buf)>total-offset or (not buf and total):raise ValueError('Missing or excessive bytes')
        raw.extend(buf)
        if source['next_offset'] is None:break
        if not buf or source['next_offset']!=len(raw) or len(raw)>=total:raise ValueError('Stalled or overlapping cursor')
    if len(raw)!=total or not hmac.compare_digest(hashlib.sha256(raw).hexdigest(),digest):
        raise ValueError('Incomplete output')
    return bytes(raw)

async def main(profile):
    async with connect(profile)as client:
        operations=[('Сверить строки','print(19)','python',{}),
                    ('Сверить столбцы','Write-Output 21','powershell',{}),
                    ('Сверить добавленные позиции','const extra: number=2;console.log(extra)','bun',{'source_type':'typescript'})]
        async def run(t,code,lang,opts):
            r=await launch(client,t,code,lang,**opts)
            return await finish(client,r)
        results=await asyncio.gather(*(run(*args) for args in operations),return_exceptions=True)
        errors=[x for x in results if isinstance(x,Exception)]
        if errors:raise ExceptionGroup('Не все ветки дали ответ',errors)
        counts=[int(x.structuredContent['stdout']['text']) for x in results]
        source='nodeRepl.write('+json.dumps(counts)+'.reduce((a,b)=>a+b,0));'
        final=await launch(client,'Сложить результаты трёх проверок',source)
        if text_of(final).strip()!='42':raise ValueError('Unexpected final value')
        print('Сумма трёх результатов равна 42.')
if __name__=='__main__':asyncio.run(main(sys.argv[1]))
