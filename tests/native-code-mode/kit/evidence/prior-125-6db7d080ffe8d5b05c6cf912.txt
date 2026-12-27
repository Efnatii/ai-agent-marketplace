"""Trace explicit Codex skill selection through a real App Server and a local Responses fixture.
Only aggregate counts and hashes are written. Never point this test at a real user profile."""
from pathlib import Path
import sys
sys.dont_write_bytecode=True
from installed_server import root,install
from local_host import Fixture,Rpc,MODEL,sha,pack
import contextlib,os,json,time,re,tempfile
class InspectFixture(Fixture):
    def __init__(self,bodies):
        self.bodies=bodies
        self.injected=[]
        super().__init__()
    def reply(self,request):
        s=pack(request.get('input',[]))+' '+pack(request.get('instructions',''))
        found=[]
        coverage={}
        # A shared instruction alone cannot identify which of the 22 skills was selected.
        own={k:{s.strip() for s in v.split('---',2)[2].splitlines() if len(s.strip())>=48} for k,v in self.bodies.items()}
        for key,body in self.bodies.items():
            parts=[(idx,line.strip())for idx,line in enumerate(body.split('---',2)[2].splitlines(),1) if len(line.strip())>=48]
            matches=[idx for idx,line in parts if pack(line)[1:-1]in s]
            unique=own[key].difference(*(seq for k,seq in own.items() if k!=key))
            assert unique, key
            if matches and any(pack(line)[1:-1]in s for line in unique):
                found.append(key)
                expected=body.split('---',2)[2].strip()
                complete=pack(expected)[1:-1] in s
                coverage[key]=dict(full=complete and len(matches)==len(parts),lines=len(parts),matched=len(matches),
                    complete_body=complete,body_bytes=len(expected.encode('utf-8')),
                    missing=[idx for idx,line in parts if idx not in matches])
        self.injected.append(dict(received=sorted(found),input_bytes=len(s.encode()),
                                  summary_names=sum(key in s for key in self.bodies),body=coverage))
        return super().reply(request)

class Selected(Rpc):
    selected=None
    def rpc(self,method,params=None,timeout=60):
        if method=='turn/start'and self.selected:
            params={**params,'input':[*params['input'],self.selected]}
        return super().rpc(method,params,timeout)
def exercise(origin,logs,dst):
    assert __debug__ and origin in ('local121','remote121','local122','remote122','local123','remote123','final123','ready123','local124','remote124','local125','remote125')
    folder=root/'work'/('mp-'+origin)
    profile=folder/'codex'
    workspace=folder/'Задания'
    assert profile.resolve()==profile and (profile/'config.toml').is_file()and not(profile/'auth.json').exists()
    assert workspace.is_dir()and workspace.resolve()==workspace
    cfg=install.read(profile/'config.toml')
    cli=install.prepare.resolve_tools()/'codex.exe'
    version=install.load(root/'plugins/native-code-mode/plugin.json')['version']
    prefix=profile/'plugins/cache/efnatii-ai-agent-marketplace/native-code-mode'/version/'skills'
    groups={f.name:f/'SKILL.md' for f in prefix.iterdir() if (f/'SKILL.md').is_file()}
    assert len(groups)==22
    for k,path in groups.items():assert path.read_bytes()==(root/'plugins/native-code-mode/skills'/k/'SKILL.md').read_bytes()
    fixture=InspectFixture({k:p.read_text('utf-8')for k,p in groups.items()})
    proof=dict(inventory=install.digest(root/'inventory.json'),model_requests=0,rows=[],engine='Codex App Server',model='local response fixture')
    try:
        with contextlib.closing(Selected(cli,profile,workspace,fixture,logs/'events.log'))as c:
            proof['app']=c.init()['userAgent'].split(' ')[0][:70]
            result=c.rpc('skills/list',dict(cwds=[str(workspace)],forceReload=True))['data']
            skills={x['name'].split(':')[-1]:x for row in result for x in row['skills'] if x.get('enabled')and x['name'].split(':')[-1]in groups}
            assert skills.keys()==groups.keys()
            for k in ['baseline']+sorted(groups):
                info=c.rpc('thread/start',dict(model=MODEL,modelProvider='fixture',serviceTier='default',
                                               allowProviderModelFallback=False,cwd=str(workspace),ephemeral=True))
                tid=info['thread']['id']
                assert info['modelProvider']=='fixture'and info['model']==MODEL and info.get('serviceTier')in ('standard','default',None)
                c.selected=None
                name='Проверка маршрута'
                if k!='baseline':
                    s=skills[k]
                    assert Path(s['path']).resolve()==groups[k]
                    c.selected=dict(type='skill',name=s['name'],path=s['path'])
                    name='$'+k+' '+name
                commands=[]
                if k=='native-settings':
                    commands=['const a=await tools.mcp__native_js__native_settings({}); text({success:!a.isError,blocks:a.content.length})']
                elif k=='native-find':
                    commands=['const a=await tools.mcp__native_js__js({title:"Проверить два запроса к каталогу",catalog:{queries:["python","заведомо_пустой_запрос_99999"],limit:1},output_format:"raw"});const rows=a.structuredContent?.results;text({success:!a.isError && rows?.length===2 && rows[1].total===0})']
                first=len(fixture.injected)
                ans,events=c.turn(tid,commands,name=name,timeout=80)
                trace=fixture.injected[first]
                ops=[dict(call=x['tool'],status=x['status']) for x in events if x['type']=='mcpToolCall' and x['server']=='native_js']
                row=dict(key=k,**trace,operations=ops,selected=k in trace['received'],reply_count=len(ans))
                if ans:row['response']=pack(ans)[:225]
                proof['rows'].append(row)
                print(k,trace['received'],ops,row.get('response','')[:89],flush=True)
                if trace['received']:print('coverage',trace['body'],flush=True)
    finally:
        fixture.close()
        proof.update(unchanged=install.read(profile/'config.toml')==cfg,calls=len(fixture.requests),failures=fixture.failures)
        with dst.open('x',encoding='utf8')as f:json.dump(proof,f,ensure_ascii=False,indent=2)
    assert not fixture.failures and proof['unchanged'] and len(proof['rows'])==23
    for row in proof['rows']:
        assert row['received']==([] if row['key']=='baseline' else [row['key']])
        if row['key']!='baseline':assert row['body'][row['key']]['full']
        if row['key'] in ('native-settings','native-find'):
            assert len(row['operations'])==1 and row['operations'][0]['status']=='completed' and 'true'in row['response']
if __name__=='__main__':
    assert not Path(sys.argv[2]).exists()
    with tempfile.TemporaryDirectory(prefix='explicit-native-')as temp:exercise(sys.argv[1],Path(temp),Path(sys.argv[2]))
