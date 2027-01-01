"""Passive accessories of an actual actuator. No second virtual mechanism.

Terminal legends come from the selected manufacturer's product, not from an
agent-supplied graph. Where the legend repeats, the prefix is the allocator's
block number. The label on the mounted product still needs confirmation.
"""
from collections import Counter, defaultdict
from itertools import product

from .common import ensure
from .panel_contact_facts import validate
from .panel_technology import devices


def enabled(m):
    return 'integral' in m.get('settings',{}).get('synthesis',{}).get('technology',())


def legends(m,q):
    form=q.get('contact_form') or {}
    if (not enabled(m) or not form or form.get('blocks') or q.get('contact_resource')
            or q.get('state')=='verified' or form.get('url')):return form,None
    rows=[r for r in devices().get('terminals',()) if r['article']==form.get('article')
          and r['counts']==form.get('counts') and r['kind']==q.get('kind')]
    if len(rows)!=1:return form,None
    row=rows[0]
    proposed=dict(form,blocks=row['blocks'],url=row['source'])
    validate(proposed,q)
    return proposed,dict(article=row['article'],edition=row['label'],url=row['source'],
        digest=row['sha256'],housing=row.get('housing'),scope='block_index',notes=row['notes'],
        approval=False,site_checked=False)


def combinations(profile):
    """Count every side block once. There is no assumption of mounting space."""
    add=profile['addons']
    for counts in product(*(range(1+x['max']) for x in add)):
        supply=Counter(x['kind'] for x in profile['groups'])
        pieces=[]
        slots=[dict(kind=x['kind'],pins=[x['common'],x['pin']],side='L',article=profile['article']) for x in profile['groups']]
        present={item['article'] for item,n in zip(add,counts) if n}
        if any(s.get('requires') and s['requires'] not in present
               for n,x in zip(counts,add) for s in x['slots'][:n]):continue
        for n,x in zip(counts,add):
            if not n:continue
            for kind in ('no','nc'):supply[kind]+=n*x[kind]
            pieces.append(dict(article=x['article'],series=x['series'],quantity=n))
            for group in x['slots'][:n]:
                for kind in ('no','nc'):
                    if group.get(kind):
                        slots.append(dict(kind=kind,article=x['article'],pins=group[kind],side=group['side']))
        numbers=[pin for q in slots for pin in q['pins']]
        ensure(len(numbers)==len(set(numbers)),'Повторный адрес контакта в собранном механизме')
        ensure(Counter(z['kind'] for z in slots)==supply,'Расхождение состава и числа выводов')
        yield dict(capacity=dict(supply),slots=slots,parts=pieces,blocks=sum(counts))


def uses(data,signals):
    """A primary branch/recorder consumes one group, not one per driven coil."""
    links={}
    for g in data.get('contact_ledger',()):
        if not g['primary'] or g['signal'] not in signals:continue
        incoming=(g['owner'],g['group'])
        ensure(incoming not in links,'Нарушена уникальность группы аппарата')
        links[incoming]={k:g[k] for k in ('signal','owner','group','source','logic','mode','targets')}
    return list(links.values())


def screen(profile,ports,primary):
    """Check all independent current paths. An open main pole, a gap proof and
    the logical negation of closure are distinct observations in a transition.
    """
    cap={r['role']:r for r in profile['groups']}
    demand=Counter()
    mirror=profile.get('mirror',{})
    provisional=[]
    mapped=[]
    unsupported=[]
    for p in primary:
        sig=p['signal']
        role=ports[sig]
        part=cap.get(role)
        if role and role==mirror.get('supports') and p['logic']=='no':
            # This is a one-way permission. Never use an open mirror contact
            # as proof of closure or of any particular transition timing.
            provisional.append(dict(p,role=role,factory=mirror['kind'],relation=mirror['relation']))
            continue
        issue='unproved_observation' if not part else 'inverse_unproved' if p['logic']!='no' else None
        if issue:
            unsupported.append(dict(p,role=role,issue=issue))
            continue
        kind=part['kind']
        demand[kind]+=1
        # The order in the ledger is the stable tie break, not a binding.
        mapped.append(dict(p,role=role,factory=kind,
            integral=[part['common'],part['pin']] if demand[kind]==1 else None))
    variants=[]
    demand.update(t['factory'] for t in provisional)
    for kit in combinations(profile):
        gap={k:v-kit['capacity'].get(k,0) for k,v in demand.items() if v>kit['capacity'].get(k,0)}
        variants.append(dict(**kit,shortage=gap,absent=sum(gap.values()),
                             compatible=not gap and not unsupported and not provisional))
    variants.sort(key=lambda t:(t['absent'],t['blocks'],[q['article'] for q in t['parts']]))
    return dict(demand=dict(demand),reserved=mapped,unproved=unsupported,mirror=provisional,options=variants,
        possible=bool(primary and variants[0]['compatible']),selected=None,approval=False,
        shortage=variants[0]['shortage'],checks=['clearance','interlock','loading','isolation','indication_at_travel'])


def assess(m,data):
    if not enabled(m):return []
    by_service=defaultdict(dict)
    for key,q in m.get('inputs',{}).items():
        if q.get('kind')=='feedback' and q.get('observe') in ('fast_open','fast_closed','fast_gap'):
            by_service[q.get('sensing')][key]=q['observe']
    options=[]
    for name,ports in sorted(by_service.items(),key=lambda x:str(x[0])):
        duty=m.get('duties',{}).get(name,{})
        if not duty.get('fast') or not name:continue
        requests=[q for q in m.get('logic',{}).values()
                  if q.get('target')==name and q.get('strategy')=='fast']
        if not requests:continue
        refs=set(duty.get('refs',())) & set(x for q in requests for x in q.get('refs',()))
        primary=uses(data,ports)
        if not primary:continue
        for code,r in sorted(m.get('resources',{}).items()):
            if not refs.intersection(r.get('refs',())):continue
            for spec in devices().get('auxiliaries',()):
                if r.get('category')!=spec['scope'] or r.get('article')!=spec['article']:continue
                if r.get('require',{}).get('poles')!=duty.get('poles'):continue
                options.append(dict(service=name,resource=code,article=r['article'],series=spec['series'],
                    profile=spec,ports=ports,refs=sorted(refs.intersection(r['refs'])),**screen(spec,ports,primary)))
    return options
