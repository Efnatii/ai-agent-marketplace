"""Inspect the direct MCP and code-mode tool names in one isolated test connection."""
from pathlib import Path
import sys,json,time
sys.dont_write_bytecode=True
from local_host import local_host,sha,short_id,pack
def probe(cli,profile):
    base=Path(__file__).resolve().parents[1]
    assert __debug__ and profile.is_relative_to(base/'work')
    project=profile.parent/'Задания'
    with local_host(cli,profile,project,base/'work'/('path-'+short_id()+'.log'),
          ('features.code_mode_only=false','features.code_mode_only_strict_3p_tools=false'))as(client,fixture):
        thread=client.start()['thread']['id']
        live=client.catalog(thread)
        print('Native',[(u['name'],len(u.get('tools') or {}))for u in live if u['name']=='native_js'])
        tools=[]
        original=fixture.reply
        def event(body):
            if not tools:tools.extend(body.get('tools')or[])
            return original(body)
        fixture.reply=event
        direct={'title':'Проверить прямой вызов','code':'nodeRepl.write("АРБАТ-42");','output_format':'raw'}
        operation=dict(type='function_call',namespace='mcp__native_js',name='js',arguments=pack(direct))
        output,items=client.turn(thread,[operation,'text((await tools.mcp__native_js__js('+pack(direct)+')).content[0].text)'])
        print([(t.get('name'),len(t.get('tools')or[]))for t in tools if any(s in str(t.get('name')) for s in('native','functions','search','exec'))][:20])
        print([(t.get('type'),t.get('server'),t.get('tool'),t.get('status'))for t in items][:7],str(output)[:280])
        print([(t.get('type'),str(t.get('namespace',''))[:26])for t in tools[:5]])
        assert any(t.get('name')=='exec'for t in tools)
        assert len([r for r in items if r['type']=='mcpToolCall' and r['status']=='completed'])==2
        assert all('АРБАТ-42' in pack(r)for r in output)
if __name__=='__main__':probe(Path(sys.argv[1]),Path(sys.argv[2]).resolve())
