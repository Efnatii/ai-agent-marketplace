"""Build the offline report directly from verifiable local result sets."""
from pathlib import Path
import base64, json, statistics, sys, hashlib
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[1]
def read(root,name):
    return json.loads((root/'evidence'/(name+'.json')).read_bytes())
def model(root=ROOT,local_frames=None):
    raw=read(root,'compare-121')
    rep=read(root,'repeated-121')
    ui=read(root,'market-ui-121')
    visits=read(root,'regression-121')
    prev=read(root,'inventory-120')
    cmds=read(root,'commands-121')['commands']
    def cmd(row):
        return [row['command'],row['title'],'plugins/native-code-mode/skills/'+row['command'][1:]+'/SKILL.md' not in prev]
    func={};headers={}
    groups=['release_route','identical_route','pilot_route','before_explicit']
    for group in groups:
        d=raw[group];headers[group]=d['protocol'].get('strategy',group)
        for k,sub in d['stats'].items():
            for stage,summary in sub.items():
                observations=[]
                for row in d['observations']:
                    if row['case']!=k or stage not in ('all',row['stage']):continue
                    a,b=row['before'],row['after']
                    observations.append([row['i']+1,row['stage'],a['end_to_end'],b['end_to_end'],a['tokens_in'],b['tokens_in'],a['tool_calls'],b['tool_calls']])
                func[f'{group}.{k}.{stage}']=[summary,observations]
    for k in ('connection','calculation'):
        m=raw[k]
        func[k]=[m['stats'],[[i+1,'pair',v['before'],v['after']]for i,v in enumerate(m['pairs'])]]
    for arm in ('full','manual'):
        for phase in ('first','changed'):
            def keep(who):
                return sorted([i for i in rep['rows'] if i['stage']==phase and i['arm']==who],key=lambda v:v['i'])
            func[f'{arm}.{phase}']=[rep['stats'][arm][phase],[[a['i']+1,phase,a['total_ms'],b['total_ms'],a['tokens'],b['tokens'],a['calls'],b['calls']] for a,b in zip(keep(arm),keep('index'))]]
    shots=[]
    if local_frames:
        # Only the owner's copy carries desktop captures. Never discover files by enumeration here.
        for key,meta in ui['frames'].items():
            file=local_frames/('seen-'+key+'.png')
            buf=file.read_bytes()
            if hashlib.sha256(buf).hexdigest()!=meta['png']:raise ValueError(key)
            shots.append([key,meta['frames'][-1],base64.b64encode(buf).decode('ascii')])
    return dict(results=func,commands=sorted(map(cmd,cmds),key=lambda q:(not q[-1],q[0])),
                setup=raw['release_route']['protocol']['build'],version='1.0.21',sha=ui['inventory'],
                newCommands=sum(cmd(c)[-1]for c in cmds),changed=rep['stats']['full']['estimated_repeats_to_break_even'],
                node=sum(i['tests']for i in visits['node'].values()),python=sum(i['tests']for i in visits['python'].values()),
                desktop=dict(calls=ui['calls'],cases=len(ui['cases']),sets=ui['threads'],frames=ui['captures']),
                base=raw['calculation']['cold'],connection=raw['connection']['stats'],labels=headers,shots=shots)
def report(root=ROOT,local_frames=None):
    template=(root/'tools/report121.html.in').read_text('utf8')
    data=json.dumps(model(root,local_frames),ensure_ascii=False,separators=(',',':'),allow_nan=False).replace('<','\\u003c')
    if template.count('%REPORT_DATA%')!=1: raise ValueError('Шаблон отчёта')
    return template.replace('%REPORT_DATA%',data).encode('utf-8')
if __name__=='__main__':
    target=ROOT/'docs/native-1.0.21.html'
    target.write_bytes(report())
    print(target.name,len(target.read_bytes()),hashlib.sha256(target.read_bytes()).hexdigest())
