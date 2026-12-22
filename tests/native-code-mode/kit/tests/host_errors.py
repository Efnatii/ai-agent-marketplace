"""Check if an unmodified host can mount an honest MCP failure with a UI resource."""
from pathlib import Path
import sys,json,time
sys.dont_write_bytecode=True
from local_host import local_host,pack,sha,short_id
from visual_cases import cell,js
from roundtrip import result
root=Path(__file__).resolve().parents[1]
desktop=root/'work/desktop-plugin'
profile=desktop/'codex'
fixture=Path(__file__).with_name('failed-card-probe.mjs').resolve()
meta=json.loads((desktop/'desktop-profile.json').read_text('utf-8-sig'))
node=json.loads((profile/'packages/native/runtimes.json').read_text('utf-8-sig'))['node']
path=desktop/'targets.json'
targets=json.loads(path.read_text('utf-8-sig'))
cfg=profile/'config.toml'
assert not (profile/'auth.json').exists()
initial=sha(cfg.read_bytes())
args=['mcp_servers.native_js.command='+pack(node),'mcp_servers.native_js.args='+pack([str(fixture)]),
      'mcp_servers.native_js.env.CODEX_HOME='+pack(str(profile))]
with local_host(Path(meta['cliExecutable']),profile,desktop/'Задания',desktop/f'compare-errors-{short_id()}.log',extra=args) as (app,http):
    for name,title,source,failure in [
        ('negative-control','Отобразить ошибку с ресурсом','throw new Error("Проверка аварийного выхода")',True),
        ('positive-control','Отобразить один результат с ресурсом','nodeRepl.write("Контроль 13")',False)]:
        fingerprint=sha([meta['archiveSHA256'],sha(fixture.read_bytes()),source])
        if targets.get(name,{}).get('fingerprint')==fingerprint:continue
        thread=app.start()
        tid=thread['thread']['id']
        assert thread['sandbox']['type']=='readOnly' and thread['approvalPolicy']=='never'
        assert any(z['name']=='native_js' and z.get('tools',{}).get('js') for z in app.catalog(tid))
        item=cell(js(title,source))
        replies,ops=app.turn(tid,[item],name=title)
        proof='audit/'+name+'-'+tid+'.json'
        row=dict(name=name,title=title,thread=tid,fingerprint=fingerprint,archive=meta['archiveSHA256'],ops=ops,replies=replies,probe=True)
        (desktop/proof).write_text(pack(row),'utf-8')
        calls=[z for z in ops if z['type']=='mcpToolCall']
        assert len(calls)==1,pack(replies)[:235]
        op=calls[0]
        print(name,op['status'],str((op.get('result')or{}).get('_meta',{}).get('ui')))
        assert (op['status']=='failed')==failure
        assert op['result']['_meta']['ui']['resourceUri']=='ui://native-execution/v5/latest.html'
        assert result(replies)[0]['error']==failure
        app.rpc('thread/name/set',dict(threadId=tid,name=title))
        file=Path(app.rpc('thread/read',dict(threadId=tid,includeTurns=False))['thread']['path']).resolve()
        assert file.is_relative_to(profile/'sessions')
        targets[name]=dict(name=name,thread=tid,title=title,rollout=str(file),completed=1,states=[op['status']],widgets=1,
                           fingerprint=fingerprint,proof=proof,probe=True)
        dest=path.with_suffix('.next')
        dest.write_text(pack(targets),'utf-8')
        dest.replace(path)
assert sha(cfg.read_bytes())==initial
