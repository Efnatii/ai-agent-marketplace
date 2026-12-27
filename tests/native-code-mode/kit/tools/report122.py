"""Render the portable HTML from the accepted observations.
Optional local frames must match the verified test snapshots by content, not only by name."""
from pathlib import Path
import base64, json, statistics, sys, hashlib, re
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[1]
def read(root,name):
    return json.loads((root/'evidence'/(name+'.json')).read_bytes())
def clean(t):
    return re.sub(r'\[([^\]]+)\]\([^)]+\)',r'\1',t).strip().replace(chr(96),'')
def model(root=ROOT,local_frames=None):
    raw=read(root,'compare-122')
    replica=read(root,'replication-122')
    rep=read(root,'repeated-122')
    ui=read(root,'market-ui-122')
    visits=read(root,'regression-122')
    parts=read(root,'parts-122')
    cmds=read(root,'commands-122')['commands']
    def cmd(row):
        return [row['command'],row['title']]
    sets={}
    def row(r,i):
        a,b=r['before'],r['after']
        return [i+1,r['stage'],a['end_to_end'],b['end_to_end'],a['tokens_in'],b['tokens_in'],a['tool_calls'],b['tool_calls'],
                a['cold_ms'],b['cold_ms'],a.get('gap_ms'),b.get('gap_ms')]
    for group in ('release_route','identical_route'):
        one=raw[group];two=replica[group]
        for k in ('kns','pages','book','small'):
            a=[r for r in one['observations']if r['case']==k]
            b=[r for r in two['observations']if r['case']==k]
            for i,src in enumerate((a,b)):
                label='all' if i==0 else 'duplicate'
                sets[f'{group}.{k}.{label}']=[(one,two)[i]['stats'][k]['all'],[row(v,v['i'])for v in src]]
            for stage in ('cold','warm'):
                selected=[r for r in a+b if r['stage']==stage]
                key=f'{group}.{k}.{stage}'
                sets[key]=[replica['by_start'][key],[row(r,i)for i,r in enumerate(selected)]]
    for arm in ('full','manual'):
        for phase in ('first','changed'):
            def keep(who):
                return sorted([i for i in rep['rows'] if i['stage']==phase and i['arm']==who],key=lambda v:v['i'])
            sets[f'{arm}.{phase}']=[rep['stats'][arm][phase],[[a['i']+1,phase,a['total_ms'],b['total_ms'],a['tokens'],b['tokens'],a['calls'],b['calls'],
                a['cold_ms'],b['cold_ms'],a['scans'],b['scans']]for a,b in zip(keep(arm),keep('index'))]]
    shots={}
    if local_frames:
        e=read(root,'desktop-extra-122')
        frames={**{'live-'+k:h for k,h in ui['targeted']['snapshots'].items()},**e['shots']}
        for key,digest in sorted(frames.items()):
            if not re.fullmatch(r'(?:seen|live|old)-[a-z0-9-]+',key):raise ValueError(key)
            file=local_frames/(key+'.png')
            buf=file.read_bytes()
            if hashlib.sha256(buf).hexdigest()!=digest:raise ValueError(key)
            shots[key]=base64.b64encode(buf).decode('ascii')
    intro=(root/'docs/release-1.0.21.md').read_text('utf8')
    features=[[int(i),clean(label),clean(test)]for i,label,test in re.findall(r'^\|\s*(\d+)\s*\|([^|\n]+)\|([^|\n]+)\|',intro,re.M)]
    if [v[0]for v in features]!=list(range(1,47)):raise ValueError('Карта функций')
    current={
        33:'В Codex App открыты PDF со сменой страницы 2 → 1 → 2 и Э7!D2 с формулой =B2*C2. Ссылки на просматриваемые данные проверяются перед чтением.',
        42:'В Codex App показан миллион строк с окном по 12 записей. Проверены начало, середина, конец и обе сортировки. План SQL и источник доступны после смены окна.',
        43:'Сохранённые представления и новые обращения проверены раздельно. Для 3D взят фрагмент модели. Для одиночного отказа MCP хост оставил строку активности.',
        46:'В 17 проверках виджета размер стабилен. В истории из 36 вызовов виден один виджет. Скрытые WebView других чатов остаются в ведении Codex App.'
    }
    for item in features:
        if item[0] in current:item[2]=current[item[0]]
    return dict(results=sets,commands=sorted(map(cmd,cmds)),features=features,parts=parts,
        setup=raw['release_route']['protocol']['build'],version='1.0.22',sha=ui['inventory'],engine=ui['engine'],
        changed=rep['stats']['full']['estimated_repeats_to_break_even'],
        node=sum(i['tests']for i in visits['node'].values()),python=sum(i['tests']for i in visits['python'].values()),
        desktop=dict(calls=ui['calls'],cards=ui['cards'],sets=ui['threads'],frames=ui['captures'],live=ui['live'],
                     hidden=ui['inactive_views_during_switch']),shots=shots)
def report(root=ROOT,local_frames=None):
    template=(root/'tools/report122.html.in').read_text('utf8')
    data=json.dumps(model(root,local_frames),ensure_ascii=False,separators=(',',':'),allow_nan=False).replace('<','\\u003c')
    if template.count('%REPORT_DATA%')!=1:raise ValueError('Шаблон отчёта')
    return template.replace('%REPORT_DATA%',data).encode('utf-8')
if __name__=='__main__':
    target=ROOT/'docs/native-1.0.22.html'
    target.write_bytes(report())
    print(target.name,len(target.read_bytes()),hashlib.sha256(target.read_bytes()).hexdigest())
