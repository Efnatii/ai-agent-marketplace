from pathlib import Path
import base64, json, os, sys,time,traceback
sys.dont_write_bytecode=True
from local_host import local_host,pack,sha,short_id
from visual_cases import scenes, png
def seed(desktop,names,*,cases=None):
    root=Path(__file__).resolve().parents[1]
    assert __debug__ and desktop.resolve()==root/'work/desktop-plugin'
    profile=desktop/'codex'
    work=desktop/'Задания'
    meta=json.loads((desktop/'desktop-profile.json').read_text('utf-8-sig'))
    assert Path(meta['codexHome'])==profile and not (profile/'auth.json').exists()
    for name,color in [('контроль-а.png',(132,97,240)),('контроль-б.png',(255,167,38))]:
        f=work/name
        data=base64.b64decode(png(color,(38,60,95)))
        if not f.exists():f.write_bytes(data)
        assert f.read_bytes()==data
    dataset=desktop/'audit'
    dataset.mkdir(exist_ok=True)
    path=desktop/'targets.json'
    targets=json.loads(path.read_text('utf-8-sig')) if path.exists() else {}
    if cases is None:cases=scenes()
    with local_host(Path(meta['cliExecutable']),profile,work,desktop/f'seed-{short_id()}.log') as (app,fixture):
        for name in names:
            title,items=cases[name]
            fingerprint=sha([meta['archiveSHA256'],title,items])
            if name in targets and targets[name].get('fingerprint')==fingerprint:
                print(name,'recorded')
                continue
            # Identifiable sidebar rows, even when two releases share the same scenario.
            if name in targets:title+=' · '+fingerprint[:6]
            thread=app.start()
            tid=thread['thread']['id']
            row=dict(name=name,title=title,thread=tid,source=thread['thread']['source'],fingerprint=fingerprint,archive=meta['archiveSHA256'])
            def record():
                (dataset/(name+'-'+tid+'.json')).write_text(pack(row),encoding='utf-8')
            record()
            try:
                assert thread['sandbox']['type']=='readOnly' and thread['approvalPolicy']=='never'
                native=[r for r in app.catalog(tid) if r['name']=='native_js']
                assert len(native)==1 and native[0]['tools']['js']['title']=='Native'
                start=len(fixture.requests)
                replies,ops=app.turn(tid,items,name=title)
                row.update(ops=ops,wire=fixture.requests[start:],replies=replies)
                record()
                app.rpc('thread/name/set',dict(threadId=tid,name=title))
                records=[op for op in ops if op['type']=='mcpToolCall']
                if not records: raise AssertionError(str(replies)[:490])
                assert all(op['server']=='native_js' for op in records)
                assert not any('Script failed' in pack(r) for r in replies), str(replies)[:380]
                statuses=[op['status'] for op in records]
                widgets=[op['id'] for op in records if ((op.get('result') or {}).get('_meta') or {}).get('ui')]
                saved=app.rpc('thread/read',dict(threadId=tid,includeTurns=False))['thread']
                file=Path(saved['path']).resolve()
                assert file.is_relative_to(profile/'sessions')
                targets[name]=dict(name=name,thread=tid,title=title,rollout=str(file),completed=len(statuses),states=statuses,widgets=len(widgets),fingerprint=fingerprint,proof='audit/'+name+'-'+tid+'.json')
                tmp=path.with_suffix('.tmp')
                tmp.write_text(json.dumps(targets,ensure_ascii=False,indent=2),encoding='utf-8')
                os.replace(tmp,path)
                print(name,tid[-6:],len(statuses),'calls',statuses.count('failed'),'errors',len(widgets),'resources',flush=True)
            except Exception:
                row['failure']=traceback.format_exc()[-800:]
                record()
                raise
            if len(names)>4:
                # Close just this test thread's live MCPs after its result is durable.
                try:app.rpc('thread/unsubscribe',dict(threadId=tid))
                except ValueError:pass
if __name__=='__main__':seed(Path(sys.argv[1]),sys.argv[2:])
