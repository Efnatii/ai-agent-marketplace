"""Execution backend. Only compiled mechanical groups and their rail pairs energize actuators.
Carry a separate all-contact conductor check because a per-branch check alone can miss backfeed.
"""
from collections import Counter,defaultdict
from .common import digest,ensure
from .panel_control import traverses
class Compiled:
    def __init__(self,m,compiled):
        pack=compiled
        self.conditions={};self.seen=Counter();self.memo={}
        self.lines=pack['supply_map']
        self.legs={}
        self.cells={v['signal']:v for v in pack.get('cell_plan',[])}
        self.rows={q['signal']:q for q in pack['circuits']}
        self.coils={r['id']:r for r in pack['coils']}
        contacts={q['id']:q for q in pack['wire_contacts']}
        for n,q in self.rows.items():
            for kind,end in [('SET',q['request']),('RESET',q['reset']),('TRIGGER',q.get('trigger')if q.get('trigger')!=q['request']else None)]:
                if not end:continue
                ids=q['points']if q.get('group')else q.get('branches',{}).get(kind,[])
                edges=[];names=set()
                for pin in ids:
                    f=contacts[pin];c=self.coils.get(f['owner'])
                    s=f['drive']
                    if c:
                        ensure(c['driver']==s,'Несовпадение механической принадлежности')
                    power=c['supply']if c else None
                    names.add(s)
                    if power:names.add(power)
                    edges.append((f['left'],f['right'],s,power,bool(c and c['invert']),f.get('mechanical',f['kind'])=='no'))
                rail=q['supply']
                if rail!='DRY':names.add(rail)
                self.legs[n,kind]=tuple(edges)
                self.conditions[n,kind]=(q['source'],end,rail,tuple(sorted(names)))
    def conduct(self,k,which,c):
        if k not in self.rows:return None
        slot=k,which
        if slot not in self.legs:return False
        group=self.legs[slot]
        start,end,source,names=self.conditions[slot]
        vec=bytes(c[i]for i in names);ref=k,which,vec
        self.seen[k]+=1
        if ref not in self.memo:
            if source!='DRY'and not c[source]:answer=False
            elif start==end:answer=True
            else:
                edges=[]
                for x,y,driver,rail,invert,no in group:
                    on=bool(c[driver])!=invert
                    if rail:on=on and c[rail]
                    if on==no:edges.append((x,y))
                answer=traverses(edges,start,end)
            self.memo[ref]=bool(answer)
        return self.memo[ref]

def conductor_check(m,pack,watch,compiled):
    coils=compiled.coils
    pack_edges=pack['wire_contacts']
    contacts=[(p['left'],p['right'],p['owner'],p['drive'],p.get('mechanical',p['kind'])=='no')for p in pack_edges]
    pickup={d['after']:d for d in pack['repeaters']}
    ends={q['signal']:q for q in pack['circuits']}
    anchors={k:d['pair'][0] for k,d in pack['supply_map'].items()}
    power={k:d['pair']for k,d in pack['supply_map'].items()}
    errors=[];paths=0;returns=0;mix=Counter();comparisons=0;gates=Counter();raw=Counter()
    for c in coils.values():
        src=power[c['supply']]
        if c['kind']=='interface':
            p=pickup[c['start']]
            ok=p['supply']==src[0] and p['return_path']==src[1]and p['signal']==c['driver']and (p['gate']=='nc')==c['invert']
        elif c['kind']=='output':
            q=ends[c['driver']]
            ok=q['source']==src[0] and c['start']==('MEM.'+q['signal'] if c['timed']else q['request'])
        else:ok=c['start']==src[0]and c['supply']==c['driver']
        if not ok or c['back']!=src[1]or c['start']==c['back']:errors.append(dict(id=c['id'],error='Цепь питания или возврат'))
        returns+=1
    for ix,key in enumerate(watch.reports,1):
        signal=dict(zip(watch.keys,key))
        on={k:(bool(signal[q['driver']])!=q['invert']and bool(signal[q['supply']]))for k,q in coils.items()}
        parent={}
        def get(a):
            p=a
            while p in parent:p=parent[p]
            if p!=a:parent[a]=p
            return p
        def add(a,b):
            x=get(a);y=get(b)
            if x!=y:parent[x]=y
        for a,b,who,x,no in contacts:
            if bool(on.get(who,signal[x]))==no:
                add(a,b);paths+=1
        for p in pickup.values():
            if bool(signal[p['signal']])==p['active']:add(p['supply'],p['after'])
        driven=defaultdict(set)
        for k,pos in anchors.items():
            if signal[k]:driven[get(pos)].add(pos)
        for q in ends.values():
            if q['supply']=='DRY':driven[get(q['source'])].add(q['source'])
        for root,origins in driven.items():
            if len(origins)>1:mix[' + '.join(sorted(origins))]+=1
        for n,q in ends.items():
            enabled=q['supply']=='DRY'or bool(signal[q['supply']])
            for kind,end in [('SET',q['request']),('RESET',q['reset']),('TRIGGER',q.get('trigger')if q.get('trigger')!=q['request']else None)]:
                if not end:continue
                was=compiled.conduct(n,kind,signal)
                # Independent check on the whole active conductor set, including return paths through shared branches.
                actual=enabled and get(q['source'])==get(end)
                other=driven.get(get(end),set())-{q['source']}
                comparisons+=1
                if was!=actual or other:
                    if len(errors)<50:errors.append(dict(id=n,branch=kind,frame=ix,own=was,common=actual,other=sorted(other)))
                gates[n]+=int(actual)
        for k,c in coils.items():
            if c['kind']=='output'and c['timed']:continue
            val=get(c['start'])==get(anchors[c['supply']])and bool(signal[c['supply']])
            if val!=on[k]and len(errors)<50:errors.append(dict(id=k,frame=ix,own=int(on[k]),common=int(val)))
            raw[k]+=1
    return dict(global_contacts=dict(samples=len(watch.reports),tests=comparisons,joins=paths,coil_returns=returns,actuation=sum(raw.values()),
       mixed=dict(mix),errors=errors,passed=not errors and not mix,distinct_states=len(compiled.memo),
       scope='Взаимные подпитки между силовыми полюсами контактов модели и путь каждой катушки. Коммутационная дуга, паразитные токи и пробой изоляции отдельно.'),
       conduct_counts=[dict(signal=k,reached=v,steps=compiled.seen[k])for k,v in sorted(gates.items())])
