"""Two interleaved Codex threads on one stock App Server. No live model or global files."""
import json,sys,time,os
from pathlib import Path
sys.dont_write_bytecode=True
from local_host import local_host,pack,short_id,sha
def check(desktop,report,probe=None,idle=False):
    assert __debug__
    desktop=Path(desktop).resolve(strict=True)
    if (desktop/'desktop-profile.json').is_file():
        data=json.loads((desktop/'desktop-profile.json').read_bytes())
        profile=desktop/'codex'
    else:
        base=Path(__file__).resolve().parents[1]
        assert desktop==base/'work/Замер'
        profile=desktop/'Профиль'
        marker=json.loads((profile/'code-mode/native-plugin/current.json').read_bytes())
        assert marker['sourceHash']==sha((base/'inventory.json').read_bytes())
        data={'codexHome':str(profile),'archiveSHA256':marker['sourceHash'],'cliExecutable':sys.argv[5]}
    work=desktop/'Задания'
    assert Path(data['codexHome'])==profile and not (profile/'auth.json').exists()
    report=Path(report)
    assert not report.exists()
    name='probe' if probe else 'native_js'
    options=[]
    if probe:
        node=json.loads((profile/'packages/native/runtimes.json').read_bytes())['node']
        options=['mcp_servers.probe.command='+pack(node),'mcp_servers.probe.args='+pack([str(Path(probe).resolve(strict=True))]),'mcp_servers.probe.supports_parallel_tool_calls=true']
    out=dict(source=name,inventory=None if probe else data['archiveSHA256'],cases=[],ok=False)
    try:
      with local_host(Path(data['cliExecutable']),profile,work,report.with_suffix('.log'),options)as(app,fixture):
        users={}
        def start(tag):
            v=app.start(users.get(tag))
            tid=v['thread']['id']
            assert tid==users.setdefault(tag,tid)
            rows=[r for r in app.catalog(tid) if r['name']==name]
            assert len(rows)==1 and len(rows[0]['tools'])>=12
            assert v['sandbox']['type']=='readOnly' and v['approvalPolicy']=='never'
        def run(tag,label,items,expected,warning=False):
            tid=users[tag]
            inputs=[dict(title='Проверить '+label,output_format='raw',**q)for q in items]
            stmt='const items='+pack(inputs)+''';
const calls=await Promise.allSettled(items.map(q=>tools.mcp__'''+name+'''__js(q)));
text(calls.map(r=>{
 if(r.status!=="fulfilled")return {error:String(r.reason)};
 const x=r.value;if(x.isError)return {error:x.content[0]?.text};
 return x.structuredContent?.stdout?.text||x.content.map(c=>c.text||"").join("")
}));'''
            starttime=time.perf_counter()
            replies,ops=app.turn(tid,[stmt],name=label)
            records=[o for o in ops if o['type']=='mcpToolCall']
            wall=round(1000*(time.perf_counter()-starttime))
            values=json.loads(replies[-1][-1]['text'])
            states=[x['status'] for x in records]
            asserts=[isinstance(got,str)and (want==got.strip() or warning and got.strip().endswith(want))for got,want in zip(values,expected)]
            out['cases'].append(dict(tag=tag,label=label,thread=tid,states=states,passed=asserts,ms=wall))
            print(tag,label,str(values)[:480],wall,flush=True)
            assert len(records)==len(expected)==len(values) and states==['completed']*len(expected) and all(asserts),(states,str(values)[:442])
            if warning:assert any(s in pack(records)for s in ['native_recovery','бездейств','простоя','перезапущен'])
        def init(tag):
            start(tag)
            run(tag,'именованные ветви',[dict(session_id=x,code='globalThis.reuseMark="'+tag+x+'";nodeRepl.write(reuseMark)') for x in ['left','right','main']],[tag+x for x in ['left','right','main']])
            run(tag,'передачу снимка',[dict(language='python',code='tag="'+tag+'";native_send(tag);print(tag)',save_as='cross')],[tag])
        def recall(tag):
            run(tag,'переменные другого хода',[dict(session_id=x,code='nodeRepl.write(reuseMark)')for x in ['right','left']]+[dict(code='nodeRepl.write(reuseMark)')],[tag+x for x in ['right','left','main']])
            run(tag,'общий ключ в своём чате',[dict(session_id='left',load_values=['cross'],code='nodeRepl.write(nativeValues.cross)'),dict(language='python',code='print(tag)')],[tag,tag])
        init('A');init('B');assert users['A']!=users['B']
        recall('A');recall('B')
        start('A');recall('A');recall('B')
        guide=Path(__file__).resolve().parents[1]/'plugins/native-code-mode/skills/native-execution/references/runtimes.md'
        group=guide.read_text('utf8').split('## Обмен данными')[1].split(chr(96)*3+'javascript')[1].split(chr(96)*3)[0].strip()
        replies,operations=app.turn(users['B'],[group],name='Проверить пример из навыка')
        assert replies[-1][-1]['text'].strip()=='48',str(replies)[:450]
        out.update(guide=sha(guide.read_bytes()),guideValue=48,guideCalls=sum(o['type']=='mcpToolCall' for o in operations))
        if idle:
            time.sleep(305)
            for tag in ['B','A']:
                run(tag,'данные после простоя',[dict(session_id=x,code='nodeRepl.write(typeof globalThis.reuseMark+":"+nativeValues.cross)',load_values=['cross']) for x in ['main','right','left']],['undefined:'+tag]*3,True)
        out['ok']=True
    finally:report.write_text(json.dumps(out,indent=2,ensure_ascii=False),encoding='utf-8')
if __name__=='__main__':check(sys.argv[1],sys.argv[2],None if len(sys.argv)<4 or sys.argv[3]=='-' else sys.argv[3],len(sys.argv)>4)
