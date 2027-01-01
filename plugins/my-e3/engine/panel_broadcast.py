"""Bound the count of independent sensing channels from the emitted circuit.

We can fan one dry observation out to isolated loads only if losing the
source of this observation cannot change any receiving command. The first
check leaves every other contact arbitrary. A separate, weaker bound assumes
that memoryless upstream commands have finished moving. It is not approval.
"""
from collections import defaultdict, Counter
from itertools import combinations

import z3

from .common import digest
from .panel_equivalence import path
from .panel_control import query
from .panel_wired import Compiled


def cover(rows,level):
    if not rows:return None
    possible={n:{rail for rail,r in by.items() if r['level'] in level} for n,by in rows.items()}
    if not all(possible.values()):return None
    origins=sorted(set.union(*possible.values()))
    if len(origins)>12:return None
    # Minimise independent pickups, then rail changes. A different rail
    # always needs isolation and a real delivery check on that load.
    for n in range(1,len(origins)+1):
        solutions=[]
        for selected in combinations(origins,n):
            taken=set(selected)
            if any(not taken.intersection(src) for src in possible.values()):continue
            taps={load:min(taken & src, key=lambda x:(x!=load,x)) for load,src in possible.items()}
            solutions.append((sum(x!=y for x,y in taps.items()),selected,taps))
        if solutions:
            moves,rails,loads=min(solutions)
            return dict(pickups=n,origins=list(rails),moves=moves,loads=loads)
    return None


class Bound:
    def __init__(self,m,data):
        self.c=Compiled(m,data)
        self.names={}
        self.expressions={}
        self.comb={}
        self.paths=defaultdict(lambda:defaultdict(set))
        for key,edges in self.c.legs.items():
            rail=self.c.conditions[key][2]
            for a,b,n,source,invert,make in edges:
                self.paths[n][rail].add(key)

    def symbol(self,key):
        if key not in self.names:self.names[key]=z3.Bool(key)
        return self.names[key]

    def original(self,key):
        if key not in self.expressions:
            self.expressions[key]=path(self.c.conditions[key],self.c.legs[key],self.symbol)
        return self.expressions[key]

    def settled(self,slots):
        terms=[]
        known=set()
        todo=[n for key in sorted(slots) for n in sorted(self.c.conditions[key][3])]
        while todo:
            name=todo.pop()
            if name in known:continue
            known.add(name)
            row=self.c.rows.get(name)
            key=name,'SET'
            if (not row or key not in self.c.conditions or row.get('behavior','comb')!='comb'
                or row.get('trigger') or row.get('reset') or name in self.c.cells):continue
            terms.append(self.symbol(name)==self.original(key))
            todo.extend(sorted(self.c.conditions[key][3]))
        return terms

    def prove(self,changes,keys):
        # Check all changed observations together. Independent replacement
        # of two masked parallel branches is not a proof of their union.
        wrong=[]
        variables=set()
        for key in sorted(keys):
            term=self.c.conditions[key]
            edges=[]
            variables.update(term[3])
            for i,edge in enumerate(self.c.legs[key]):
                a,b,n,source,rev,normally_open=edge
                via=changes.get((n,term[2]))
                if via is not None:
                    contact=self.c.parts[self.c.contact_ids[key][i]]
                    variables.add(via)
                    edge=(a,b,n,via,False,contact['kind']=='no')
                edges.append(edge)
            wrong.append(self.original(key)!=path(term,edges,self.symbol))
        if not wrong:return dict(level='unmeasured')
        predicate=z3.Or(*wrong)
        names={k:self.symbol(k) for k in sorted(variables)}
        status,witness=query(predicate,names)
        if status=='unsat':return dict(level='independent')
        if status!='sat':return dict(level='unresolved')
        terms=self.settled(keys)
        if terms:
            status,w=query(z3.And(predicate,*terms),names)
            if status=='unsat':return dict(level='settled',transient=witness)
            if status!='sat':return dict(level='unresolved',transient=witness)
            witness=w
        return dict(level='different',counterexample=witness)

    def candidate(self,n):
        paths=self.paths[n]
        supply=sorted(v for v in paths if self.c.lines.get(v,{}).get('found') and
                      self.c.lines[v].get('domain') in ('DC24','AC220IT','AC240'))
        if not supply or len(supply)>12 or set(paths)-set(supply):
            return dict(signal=n,reason='supply_domain',independent=None,settled=None)
        rows={}
        for sink,keys in sorted(paths.items()):
            rows[sink]={src:self.prove({(n,sink):src},keys) for src in supply}
        return dict(signal=n,proofs=rows,
            recipients={s:[list(t) for t in sorted(paths[s])] for s in sorted(paths)},
            independent=cover(rows,{'independent'}),settled=cover(rows,{'independent','settled'}))

    def combine(self,targets,level,kinds,allocation):
        if not targets or not all(p.get(level) for p in targets):return dict(valid=False,reason='missing')
        changes={(p['signal'],old):new for p in targets for old,new in p[level]['loads'].items()}
        keys={key for n,s in changes for key in self.paths[n][s]}
        evidence=self.prove(changes,keys)
        needs=Counter()
        for p in targets:needs[kinds[p['signal']]]+=p[level]['pickups']
        fit=next((k for k in sorted(allocation,key=lambda q:(q['blocks'],q['absent']))
                  if all(k['capacity'].get(kind,0)>=qty for kind,qty in needs.items())),None)
        ok=evidence['level']=='independent' or level=='settled' and evidence['level']=='settled'
        return dict(valid=bool(fit and ok),fits=bool(fit),joint=evidence,
            demand=dict(needs),checked=len(keys),selection=fit['parts'] if fit else None,
            paths=digest([(k,self.c.conditions[k],self.c.legs[k]) for k in sorted(keys)]))


def explore(m,data,cases):
    if not cases:return
    probe=Bound(m,data)
    for case in cases:
        kinds={q['signal']:q['factory'] for q in case['reserved']+case['mirror']}
        if set(kinds)!=set(case['ports']):continue
        targets=[probe.candidate(n)for n in sorted(kinds)]
        case['broadcast']=dict(ports=targets,approval=False,
            independent=probe.combine(targets,'independent',kinds,case['options']),
            settled=probe.combine(targets,'settled',kinds,case['options']),
            pending=['family','drive_load','isolation','delay','failure','mirror'])


def prepare(m,data):
    from .panel_integral import assess
    from .panel_contact_ledger import load_rows
    from .common import ensure
    rows=assess(m,dict(data,contact_ledger=load_rows(m,data)))
    explore(m,data,rows)
    plan={}
    for row in rows:
        stage=row.get('broadcast',{})
        approved=stage.get('independent')
        if not approved or not approved['valid']:continue
        if sum(q['service']==row['service'] for q in rows)!=1:continue
        # A multi-channel substitution cannot overwrite an accepted resource,
        # explicit capacity, position legend, or previously wired contact kit.
        if any(m['inputs'][n].get('state')=='verified' or any(k in m['inputs'][n] for k in
                ('contact_resource','contact_form','contact_capacity','feedback_supply'))
               for n in row['ports']):continue
        kits=[q for q in row['options'] if q['parts']==approved['selection']]
        ensure(len(kits)==1,'Состав сборки неоднозначен')
        remaining=list(kits[0]['slots'])
        staged={}
        groups={}
        for port in stage['ports']:
            sig=port['signal']
            role=row['ports'][sig]
            type_for={t['role']:t['kind'] for t in row['profile']['groups']}
            type_for[row['profile']['mirror']['supports']]=row['profile']['mirror']['kind']
            factory=type_for[role]
            bank={}
            allocation=port['independent']
            for rail in sorted(allocation['origins']):
                probe=next((it for it in remaining if it['kind']==factory),None)
                ensure(probe,'Свободной вспомогательной группы нет')
                remaining.remove(probe)
                bank[rail]=probe
                for pin in probe['pins']:
                    ensure(pin not in groups,'Двойное назначение вспомогательного вывода')
                    groups[pin]=[sig,rail]
            staged[sig]=dict(groups=bank,routing=allocation['loads'],role=role,
                family=row['article'],source=row['profile']['legend']['source'],parent=row['service'],
                refs=row['refs'],resource=row['resource'],confirmed=False)
        ensure(not plan.keys() & staged.keys(),'Одна обратная связь назначена двум аппаратам')
        plan.update(staged)
        stage['chosen']=dict(parts=kits[0]['parts'],available=remaining,groups=groups,
              independent=True,verified=False)
    return plan,rows


def distributor(bank,n,origin,rail):
    tag='IN.'+n+'.'+origin
    aux=bank['groups'][origin]
    return dict(id=tag,signal=n,origin=origin,supply=rail['pair'][0],return_path=rail['pair'][1],
        gate='no',active=True,after='PICK.'+tag,assigned=0,groups=1,confirmed=False,
        group_no=1,mechanical=aux['kind'],released_input=aux['kind']=='nc',pins=aux['pins'],
        parent=bank['parent'],accessory=aux['article'],side=aux['side'],observer=bank['role'],
        mode='Отдельная группа аппарата. Номера выводов по положению блока. Монтаж и нагрузка не подтверждены.')
