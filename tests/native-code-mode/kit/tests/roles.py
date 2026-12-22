"""The isolated signed App Server exercises its real child-thread facility.
The Responses endpoint is deterministic, bound to loopback, without keys.
"""
from pathlib import Path
import functools,hashlib,json,re,sys,time,traceback
sys.dont_write_bytecode=True
from local_host import local_host,pack,sha,short_id,MODEL
from roundtrip import cell,define,reference,result

def check(cli,profile,label,catalog):
    root=Path(__file__).resolve().parents[1]
    assert __debug__ and profile.is_relative_to(root/'work') and label.replace('-','').isalnum()
    assert not (profile/'auth.json').exists()
    work=profile.parent/'Задания'
    out=root/'evidence'/('roles-'+label+'.json')
    assert not out.exists()
    plugin=json.loads((profile/'code-mode/native-plugin/current.json').read_bytes())
    proof=dict(accepted=False,engine=plugin['engine'],version=plugin['version'],connector='loopback',inference=False,cli=sha(cli.read_bytes()),test=sha(Path(__file__).read_bytes()),roles=[],wire=[],checks=[])
    def save():out.write_text(json.dumps(proof,indent=2,ensure_ascii=False),'utf8')
    marker='NATIVE-CHILD-'+short_id()
    def inline(inputs):
        return cell([item for item in inputs if item.get('language') in proof['requested'] or
                     ('language' not in item and 'node' in proof['requested'])])
    tasks=[]
    delivered=[]
    waiting=[]
    save()
    def supplied(request):
        assert request['model']==MODEL and request.get('service_tier')in(None,'default','standard')
        inputs=request.get('input',[])
        from_user=[m for m in inputs if m.get('role')=='user']
        is_child=any(marker in pack(m) for m in from_user)
        role='child'if is_child else 'parent'
        developer=pack([m for m in inputs if m.get('role')=='developer'])
        skillref='native-code-mode/'+plugin['version']+'/skills/native-execution/SKILL.md'
        step=dict(role=role,model=request['model'],speed='standard',serial=len(proof['wire'])+1,
           skill=skillref in developer and 'native-code-mode:native-execution' in developer)
        proof['wire'].append(step)
        assert len(proof['wire'])<24
        if not is_child:return parent(request)
        for cid in list(waiting):
            output=[v['output']for v in inputs if v.get('call_id')==cid and v['type']in('custom_tool_call_output','function_call_output')]
            if len(output)!=1:raise RuntimeError('No previous child answer')
            delivered.extend(output);waiting.remove(cid)
        if tasks:
            code=tasks.pop(0)
            cid='call_'+short_id()
            waiting.append(cid)
            return dict(type='custom_tool_call',input=code,name='exec',namespace='functions',id='item_'+short_id(),call_id=cid,status='completed')
        return dict(id='msg_'+short_id(),type='message',role='assistant',status='completed',content=[dict(type='output_text',text='Дочерний сеанс проверен.',annotations=[])])
    def audit(outputs,tag,role):
        rows=result(outputs)
        assert [r.get('lang') for r in rows]==proof['requested'],rows
        proof['checks'].append(dict(role=role,expected=tag,values=[r.get('value','')[:130] for r in rows],languages=[r.get('lang')for r in rows],
            ok=all(not r.get('err') and r.get('exit',0)==0 and r.get('value')==tag for r in rows)))
        save()
    try:
        record=[v for v in json.loads(catalog.read_text('utf-8-sig'))['models'] if v['slug']==MODEL]
        assert len(record)==1 and 'medium' in [i['effort'] for i in record[0]['supported_reasoning_levels']]
        pinned=root/'work'/('roles-'+label+'-catalog.json')
        pinned.write_text(pack(dict(models=record)),'utf8')
        proof['catalogModel']=sha(pinned.read_bytes())
        proof['requested']=['python','powershell','bun']
        if record[0].get('node_repl_auto_review_required'):
            proof['node']='Requires a separate real guardian decision. This fixture cannot sign approvals.'
        else:
            proof['requested'].insert(0,'node')
        with local_host(cli,profile,work,root/'work'/('roles-'+label+'.log'),('features.multi_agent=true','model_reasoning_effort="medium"','model_catalog_json='+pack(str(pinned))))as(client,fixture):
            parent=fixture.reply
            fixture.reply=supplied
            skills=client.rpc('skills/list',dict(cwds=[str(work)],forceReload=True))['data']
            skill=[z for d in skills for z in d['skills'] if z['name'].split(':')[-1]=='native-execution' and z.get('enabled')]
            assert len(skill)==1
            registered=Path(skill[0]['path']).resolve(strict=True)
            assert registered.is_relative_to(profile/'plugins/cache/native-local/native-code-mode')
            digest=sha(registered.read_bytes())
            assert digest==sha((root/'plugins/native-code-mode/skills/native-execution/SKILL.md').read_bytes())
            proof['installedSkill']=digest
            def thread(previous=None):
                h=client.start(previous)
                assert h['sandbox']['type']=='readOnly' and h['approvalPolicy']=='never'
                tid=h['thread']['id']
                if previous:assert tid==previous
                names=client.catalog(tid)
                native=[v for v in names if v['name']=='native_js']
                assert len(native)==1 and native[0]['tools']['js']['title']=='Native'
                proof['roles'].append(dict(role='continued'if previous else 'new',id=sha(tid),nativeTools=sorted(native[0]['tools'])))
                return tid
            parent_id=thread()
            one,ops=client.turn(parent_id,[inline(define('ROOT'))],name='Сохранить родительские значения')
            audit(one,'ROOT1','new')
            tasks.extend([inline(define('CHILD')),inline(reference())])
            message=marker+' Проверить значения только в своём дочернем чате. Использовать '+', '.join(proof['requested'])+'.'
            spawn='''// @exec: {"yield_time_ms": 60000}
const child=await tools.multi_agent_v1__spawn_agent('''+pack(dict(message=message,model=MODEL,reasoning_effort='medium'))+''');
if(!child.agent_id)throw Error('Missing child: '+JSON.stringify(child).slice(0,320));
const done=await tools.multi_agent_v1__wait_agent({targets:[child.agent_id],timeout_ms:54000});
text({id:child.agent_id,done:done});'''
            answer,ops=client.turn(parent_id,[spawn],name='Проверить отдельный дочерний поток',timeout=115)
            summary=result(answer)
            child_id=summary['id']
            assert not summary['done']['timed_out'] and 'completed' in summary['done']['status'][child_id]
            assert child_id!=parent_id and not tasks and not waiting and len(delivered)==2
            audit(delivered[:1],'CHILD1','child')
            audit(delivered[1:],'CHILD2','child')
            saved=client.rpc('thread/read',dict(threadId=child_id,includeTurns=True))['thread']
            source=saved['source']
            assert isinstance(source,dict)and parent_id in pack(source),'Unlinked child'
            calls=[op for t in saved['turns']for op in t['items']if op['type']=='mcpToolCall']
            assert len(calls)>=2*len(proof['requested']) and all(op['server']=='native_js' and op['status']=='completed'for op in calls)
            ids=client.catalog(child_id)
            native=[v for v in ids if v['name']=='native_js']
            proof['roles'].append(dict(role='child',id=sha(child_id),parent=sha(parent_id),operations=len(calls),
              callIds=[sha(op['id']) for op in calls],nativeTools=sorted(native[0]['tools']) if native else []))
            continued=thread(parent_id)
            responses,ops=client.turn(continued,[inline(reference())],name='Сверить значения родителя после проверки ребёнка')
            audit(responses,'ROOT2','continued')
            proof['accepted']=all(v['ok']for v in proof['checks']) and len(proof['checks'])==4 and all(z['nativeTools']==proof['roles'][0]['nativeTools'] for z in proof['roles']) and any(m['role']=='child' for m in proof['wire']) and all(m['skill'] for m in proof['wire'])
            save()
            assert proof['accepted']
    except Exception as e:
        proof['failure']=str(e)[:320]
        raise
    finally:
        save()
        print(label,proof['accepted'],'child outputs',len(delivered),'requests',len(proof['wire']),'roles',[(r['role'],len(r['nativeTools']))for r in proof['roles']],'checks',[(r['role'],r['ok'])for r in proof['checks']])
if __name__=='__main__':check(Path(sys.argv[1]),Path(sys.argv[2]).resolve(),sys.argv[3],Path(sys.argv[4]) if len(sys.argv)>4 else Path.home()/'.codex/opencodex-catalog.json')
