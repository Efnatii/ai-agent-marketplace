"""Execution backend. Only compiled mechanical groups and their rail pairs energize actuators.
Carry a separate all-contact conductor check because a per-branch check alone can miss backfeed.
"""
from collections import Counter,defaultdict
from .common import digest,ensure
from .panel_control import traverses


def path_level(term,group,c,ids=None,positions=None,drivers=None):
    """Evaluate one emitted path. Only an explicit fault run overrides contacts."""
    start,end,source,_=term
    if source!='DRY' and not c[source]:return False
    if start==end:return True
    edges=[]
    for i,(x,y,driver,rail,invert,no) in enumerate(group):
        on=(drivers.get(ids[i],bool(c[driver])) if drivers else bool(c[driver]))!=invert
        if rail:on=on and c[rail]
        if positions:on=positions.get(ids[i],on)
        if on==no:edges.append((x,y))
    return traverses(edges,start,end)


class Compiled:
    def __init__(self,m,compiled):
        pack=compiled
        self.conditions={};self.seen=Counter();self.memo={}
        self.lines=pack['supply_map']
        self.instruments=pack.get('instruments',{})
        self.protocols=pack.get('protocol_outputs',{})
        self.legs={}
        self.contact_ids={}
        self.positions={}
        self.drivers={}
        self.reported_inputs={}
        # Only level-driven physical circuits can reuse a prior result. A
        # source is a dependency even when there is no matching logical input
        # in the consumer (e.g. a coil powered by an intermediate converter).
        self.depends=defaultdict(set)
        for u,v in m.get('arcs',[]):self.depends[v].add(u)
        self.cells={v['signal']:v for v in pack.get('cell_plan',[])}
        self.rows={q['signal']:q for q in pack['circuits']}
        self.predicates={n for n,c in self.rows.items() if c.get('predicate')}
        self.coils={r['id']:r for r in pack['coils']}
        self.parts=contacts={q['id']:q for q in pack['wire_contacts']}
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
                    inverse=c['invert'] if c else f.get('released_input',False)
                    edges.append((f['left'],f['right'],s,power,inverse,f.get('mechanical',f['kind'])=='no'))
                rail=q['supply']
                if rail!='DRY':names.add(rail)
                self.legs[n,kind]=tuple(edges)
                self.contact_ids[n,kind]=tuple(ids)
                self.conditions[n,kind]=(q['source'],end,rail,tuple(sorted(names)))
                self.depends[n].update(names)
        # A re-used common condition must wake every branch on the sources
        # of its driver, including a loss of power in an upstream feedback.
        if self.predicates:
            for n in m.get('order',[]):
                for i in sorted(self.depends[n]&self.predicates):
                    self.depends[n].update(self.depends[i])
    def closure(self,slot):
        keys=set()
        todo=[slot]
        while todo:
            current=todo.pop()
            if current in keys:continue
            keys.add(current)
            todo.extend((n,'SET') for n in self.conditions[current][3] if n in self.predicates)
        return sorted(keys)
    def projection(self,slot,c):
        if not self.predicates:return c
        changed={n:self.conduct(n,'SET',c) for n in self.conditions[slot][3] if n in self.predicates}
        if not changed:return c
        # A trace stores only deltas. Preserve its default for signals that
        # have not yet changed while replacing only compiled intermediates.
        observed=c.copy()
        observed.update(changed)
        return observed
    def observe_failure(self, positions, drivers=None,reported=None):
        """A contact jam is local. A failed sensor also affects virtual readouts."""
        self.positions=positions
        self.drivers=drivers or {}
        self.reported_inputs=reported or {}
        self.memo.clear()
    def conduct(self,k,which,c):
        if k not in self.rows:return None
        slot=k,which
        if slot not in self.legs:return False
        names=self.conditions[slot][3]
        c=self.projection(slot,c)
        vec=bytes(c[i]for i in names);ref=k,which,vec
        self.seen[k]+=1
        if ref not in self.memo:
            self.memo[ref]=bool(path_level(self.conditions[slot],self.legs[slot],c,
                                           self.contact_ids[slot],self.positions,self.drivers))
        return self.memo[ref]

def conductor_check(m,pack,watch,compiled):
    coils=compiled.coils
    pack_edges=pack['wire_contacts']
    contacts=[(p['left'],p['right'],p['owner'],p['drive'],p.get('released_input',False),
              p.get('mechanical',p['kind'])=='no')for p in pack_edges]
    pickup={d['after']:d for d in pack['repeaters']}
    ends={q['signal']:q for q in pack['circuits']}
    # An open load may still be tested as a contact predicate. It is never
    # an injection point, even when its local dry-run predicate is true.
    unpowered={k for k,q in ends.items() if q.get('supply_unassigned')}
    conditional=Counter()
    anchors={k:d['pair'][0] for k,d in pack['supply_map'].items()}
    power={k:d['pair']for k,d in pack['supply_map'].items()}
    errors=[];paths=0;returns=0;mix=Counter();comparisons=0;gates=Counter();raw=Counter()
    faults=Counter()
    def mismatch(kind,**detail):
        faults[kind]+=1
        if len(errors)<50:errors.append(dict(kind=kind,**detail))
    sealed={k:q['holding_contact'] for k,q in ends.items() if q.get('self_hold')}
    time_outputs={k:v for k,v in compiled.cells.items()
                  if v.get('output')==(ends[k]['request'] if k in sealed else 'MEM.'+k)
                  and v['pair']==power.get(v['supply']) and v['start']==ends[k]['request']}
    for signal,pin in sealed.items():
        cell=time_outputs.get(signal,{})
        pole=compiled.parts.get(pin,{})
        driver=coils.get(pole.get('owner'),{})
        if not (cell.get('kind')=='latch' and cell.get('holding_contact')==pin and
                pole.get('mechanical')=='no' and pole.get('drive')==signal and
                driver.get('driver')==signal and driver.get('supply')==ends[signal]['supply']
                and pin in ends[signal]['points'] and driver.get('start')==ends[signal]['request']):
            mismatch('self_hold',id=signal,pin=pin)
    relay_cells={k:c for k,c in coils.items() if c['kind']=='output'and c['timed']}
    unresolved=sorted(k for k,c in relay_cells.items() if c['driver'] not in time_outputs)
    timed=Counter()
    terminal_frames={}
    evaluated=set()
    from .panel_timer_isolation import power_checked
    for key,cell in time_outputs.items():
        if ends[key].get('input_mode') and not power_checked(ends[key],cell,power[cell['supply']]):
            mismatch('timer_pins',id=key,error='Назначение питания или клемм управления')
    for c in coils.values():
        src=power[c['supply']]
        if c['kind']=='timer_buffer':
            stage=time_outputs.get(c['driver'],{}).get('buffer') or {}
            ok=(stage.get('pair')==src and stage.get('id')==c['id']
                and c['start']==src[0] and stage.get('drain')==c['back'] and c['back']!=src[1])
            if not ok:mismatch('timer_buffer',id=c['id'],error='Выходная ступень таймера')
            returns+=1
            continue
        if c['kind']=='interface':
            p=pickup[c['start']]
            ok=p['supply']==src[0] and p['return_path']==src[1]and p['signal']==c['driver']and (p['gate']=='nc')==c['invert']
        elif c['kind']=='output':
            q=ends[c['driver']]
            ok=power_checked(q,time_outputs.get(q['signal'],{}),src) and c['start']==('MEM.'+q['signal'] if c['timed'] and q['signal'] not in sealed else q['request'])
        else:ok=c['start']==src[0]and c['supply']==c['driver']
        if not ok or c['back']!=src[1]or c['start']==c['back']:
            mismatch('return',id=c['id'],error='Цепь питания или возврат')
        returns+=1
    for ix,key in enumerate(watch.reports,1):
        signal=dict(zip(watch.keys,key))
        sensed=signal
        if compiled.predicates:
            sensed={**signal,**{n:compiled.conduct(n,'SET',signal) for n in compiled.predicates}}
        on={k:(bool(sensed[q['driver']])!=q['invert']and bool(signal[q['supply']]))for k,q in coils.items()}
        parent={}
        def get(a):
            p=a
            while p in parent:p=parent[p]
            if p!=a:parent[a]=p
            return p
        def add(a,b):
            x=get(a);y=get(b)
            if x!=y:parent[x]=y
        for a,b,who,x,reverse,no in contacts:
            if on.get(who,bool(signal[x])!=reverse)==no:
                add(a,b);paths+=1
        for p in pickup.values():
            if p.get('tap'):continue  # already present as a real pole in contacts
            lever=bool(signal[p['signal']])!=p.get('released_input',False)
            if lever==(p.get('mechanical',p['gate'])=='no'):add(p['supply'],p['after'])
        # Connect the observed memory output through its own declared contacts.
        # This checks all routes and backfeeds *given* its observed state. Time
        # correctness is measured separately using independent event histories.
        for n,cell in time_outputs.items():
            if n in sealed:continue
            if signal[n] and signal[cell['supply']]:
                if cell.get('buffer'):
                    bridge=cell['buffer']
                    add(bridge['drain'],bridge['pair'][1])
                    if not signal[bridge['rail']]:
                        mismatch('buffer_supply',id=n,frame=ix)
                        continue
                add(cell['pair'][0],cell['output'])
        driven=defaultdict(set)
        for k,pos in anchors.items():
            if signal[k]:driven[get(pos)].add(pos)
        for q in ends.values():
            if ((q['supply']=='DRY' and not q.get('supply_unassigned')) or
                    (q.get('input_mode') and signal[q['supply']])):
                driven[get(q['source'])].add(q['source'])
        for root,origins in driven.items():
            if len(origins)>1:mix[' + '.join(sorted(origins))]+=1
        terminals=defaultdict(dict)
        energized=defaultdict(list)
        for n,q in ends.items():
            enabled=q['supply']=='DRY'or bool(signal[q['supply']])
            for kind,end in [('SET',q['request']),('RESET',q['reset']),('TRIGGER',q.get('trigger')if q.get('trigger')!=q['request']else None)]:
                if not end:continue
                was=compiled.conduct(n,kind,signal)
                evaluated.add((n,kind,bytes(signal[k]for k in compiled.conditions[n,kind][3])))
                # Independent check on the whole active conductor set, including return paths through shared branches.
                actual=enabled and get(q['source'])==get(end)
                if n in time_outputs:terminals[n][kind]=bool(actual)
                other=driven.get(get(end),set())-{q['source']}
                comparisons+=1
                if was!=actual or other:
                    mismatch('contact',id=n,branch=kind,frame=ix,own=was,common=actual,other=sorted(other))
                if n in unpowered:conditional[n]+=int(actual)
                else:gates[n]+=int(actual)
        for k,c in coils.items():
            if k in relay_cells:
                if c['driver'] not in time_outputs:continue
                timed[k]+=1
            val=get(c['start'])==get(anchors[c['supply']])and bool(signal[c['supply']])
            if c['kind']=='timer_buffer':
                val=val and get(c['back'])==get(power[c['supply']][1])
            if val and k in relay_cells:energized[c['driver']].append(k)
            if val!=on[k]:mismatch('coil',id=k,frame=ix,own=int(on[k]),common=int(val))
            raw[k]+=1
        ports={}
        for n,cell in time_outputs.items():
            levels=terminals[n]
            if n in sealed:
                # Trace the actual path with the holding pole open and
                # closed. Neither observation reads the formal reset rule.
                # This keeps the independent chronology check meaningful.
                open_state=signal.copy()
                open_state[n]=False
                start=compiled.conduct(n,'SET',open_state)
                open_state[n]=True
                hold=compiled.conduct(n,'SET',open_state)
                if start and not hold:mismatch('inverted_hold',id=n,frame=ix)
                levels={'SET':start,'RESET':not hold and bool(signal[cell['supply']])}
            edge=levels.get('TRIGGER',levels['SET']) if cell.get('edge') else False
            ports[n]=(bool(signal[cell['supply']]),levels['SET'],levels.get('RESET',False),edge,
                      bool(signal[n]),energized[n])
        terminal_frames[key]=(ix,ports)
    from .panel_memory import check
    detail=check(m,time_outputs,relay_cells,watch,terminal_frames) if time_outputs or relay_cells else {}
    return dict(**detail,global_contacts=dict(samples=len(watch.reports),tests=comparisons,joins=paths,coil_returns=returns,actuation=sum(raw.values()),
       mixed=dict(mix),errors=errors,error_counts=dict(faults),passed=bool(comparisons and not errors and not mix and not unpowered and not unresolved),distinct_states=len(evaluated),
       paths_consistent=not errors and not mix,unpowered=sorted(unpowered),
       memory_coils=len(relay_cells),wired_holds=len(sealed),conditional_coils=len(timed),conditional_tests=sum(timed.values()),
       unresolved=unresolved,observed_coils=len(raw),total_coils=len(coils),
       scope='Цепи катушек и встречные подпитки. У выходов памяти наблюдаемое состояние задано. Время их действия оценивается отдельно. Дуга, утечки и пробой изоляции не моделируются.'),
       conduct_counts=[dict(signal=k,reached=None if k in unpowered else gates[k],steps=compiled.seen[k],
                           conditional_closures=conditional[k] if k in unpowered else None)
                       for k in sorted(gates.keys()|unpowered)])
