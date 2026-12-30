"""Inspect only the isolated, scripted acceptance profile. Export no session paths, jobs or credentials."""
from pathlib import Path
import hashlib,json,sys
sys.dont_write_bytecode=True
root=Path(__file__).resolve().parents[1]
def read(p):return json.loads(p.read_bytes())
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def evidence(folder,visual):
    proof=read(folder/'proof.json')
    render=read(visual/'proof.json')
    assert proof['engine']==render['engine'] and proof['driver']==digest(root/'tests/arguments_158.py')
    assert render['driver']==digest(root/'tests/arg-view-158.mjs')
    assert render['transport']==digest(folder/'proof.json') and render['standalone']==digest(visual/'arguments.html')
    assert not render['errors'] and not render['requests']
    assert not any(s in (visual/'arguments.html').read_bytes() for s in (b'fictional-canary',b'WindowsApps'))
    for frame in render['screens']:
        assert frame['sha256']==digest(visual/(frame['name']+'-'+str(frame['width'])+'.png'))
    calls=proof['calls']
    assert calls[1]['ref']==calls[2]['ref']==calls[3]['ref']!=calls[0]['ref']
    for call in calls:
        event=read(folder/(call['name']+'.json'))
        projected=event['result']['_meta'].get('native-execution/arguments',{})
        assert len(projected.get('rows',[]))==call['arguments']
        assert 'fictional-canary' not in json.dumps(event)
    return dict(driver=digest(Path(__file__)),transport=proof['driver'],sameRevision=proof['sameRevision'],
                cases=[{k:r[k]for k in ('name','arguments','version','stdout','error','sha')}for r in calls],
                render=render)
def host(tag):
    assert __debug__ and tag in ('accept158','remote158','field158')
    vault=root/'work'/('mp-'+tag)/'codex'
    assert vault.resolve()==vault and not (vault/'auth.json').exists()
    proof=read(root/'evidence'/('marketplace-'+tag+'.json'))
    assert proof['accepted'] and not proof['inference'] and proof['inventory']==digest(root/'inventory.json')
    orders=[]
    orderref=None
    runtimes=set()
    queued={}
    matches=set()
    for file in (vault/'sessions').rglob('rollout*.jsonl'):
        assert file.resolve()==file and file.is_relative_to(vault) and file.stat().st_size<16*2**20
        with file.open('rb') as stream:
            for line in stream:
                if b'native-execution/arguments' not in line:continue
                x=json.loads(line)
                if x['type']!='event_msg' or x['payload']['type']!='item_completed':continue
                item=x['payload']['item']
                if item.get('type')!='McpToolCall' or item.get('server')!='native_js':continue
                a=item.get('arguments',{})
                r=item.get('result')or{}
                m=r.get('_meta')or{}
                receipt=m.get('native-execution/arguments')
                if not receipt:continue
                s=r.get('structuredContent')or{}
                lines=(s.get('stdout') or {}).get('text','').strip()
                if 'price' in a.get('inputs',{}):
                    value=a['inputs']['price']
                    assert receipt==dict(count=1,rows=[['price',str(value)]])
                    v=s.get('source_revision') or {}
                    ver=v.get('version')
                    if ver==2:
                        orderref=orderref or v['ref']
                        assert orderref==v['ref'] and orderref
                    orders.append([value,ver,lines,item['status']])
                if a.get('args')==['first.csv','second.csv']:
                    assert receipt['rows']==[[1,'first.csv'],[2,'second.csv']]
                    assert json.loads(lines)==a['args']
                    runtimes.add(a['language'])
                if 'project' in a and a.get('language')=='node' and s.get('state')=='running':
                    assert [v for _,v in receipt['rows']]==a['args']
                    queued[s['job_id']]=receipt
                if a.get('job_id') in queued:
                    assert s['job_id']==a['job_id'] and s['state']=='completed'
                    assert receipt==queued[s['job_id']]
                    matches.add(a['job_id'])
    assert orderref and runtimes=={'node','bun'} and set(queued)==matches and len(matches)==2
    return dict(fixture=True,inference=False,cli=proof['cli'],orders=orders,sameRevision=True,runtimes=sorted(runtimes),paired=len(matches))
if __name__=='__main__':
    assert __debug__ and len(sys.argv)==5
    info=evidence(Path(sys.argv[1]),Path(sys.argv[2]))
    info.update(host=host(sys.argv[3]),inventory=digest(root/'inventory.json'))
    path=Path(sys.argv[4]).absolute()
    assert path.resolve()==path and path.name=='arguments-158.json'
    with path.open('x',encoding='utf8')as f:json.dump(info,f,indent=2,ensure_ascii=False)
    print('MCP',len(info['cases']),'UI',len(info['render']['cases']),'App Server',info['host'])
