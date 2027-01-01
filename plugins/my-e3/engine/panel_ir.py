"""Project-neutral functional circuit representation before physical placement.

All references are to named conditions in the project. No hidden state is
introduced here. The compiler can realise a repeated contact expression once
on a consuming rail. Other independent rails keep their original circuits.
"""
from collections import Counter,defaultdict
from functools import lru_cache

from . import formula as F
from .common import digest,ensure
from .panel_control import body,parse
from .panel_synthesis import ROLES,expander,plain


def independent(model,key):
    rule=model['logic'][key]
    return not (rule.get('critical') or rule.get('target') or rule.get('group') or rule.get('strategy')
                or rule.get('role') in ('trip','dry','transfer','command')
                or any(key in g for g in model['settings'].get('separate',[])))


def parts(n,q):
    yield 'SET',plain(n,q)
    if 'reset' in q:
        yield 'RESET',parse(q['reset'])
    if q.get('behavior','comb') in ('edge','hold') and parse(q['expr'])!=plain(n,q):
        yield 'TRIGGER',parse(q['expr'])


def index(model):
    users=defaultdict(list)
    for a,b in model['arcs']:users[a].append(b)
    ports=defaultdict(list)
    for name,p in model['external'].items():
        if p.get('expression'):
            for key in F.names(parse(p['expression'])):ports[key].append(name)
    nodes=[]
    levels={}
    for k in model['order']:
        q=model['logic'][k]
        elements=list(parts(k,q))
        drivers=set().union(*(F.names(t) for _,t in elements))
        if q.get('supply'):drivers.add(q['supply'])
        levels[k]=1+max((levels.get(d,0) for d in drivers),default=0)
        stateful=q.get('behavior','comb') not in ('comb','threshold')
        nodes.append(dict(id=k,module=model['owners']['logic.'+k][0],title=q['title'],role=q['role'],
            level=levels[k],refs=q['refs'],dependencies=sorted(drivers),
            users=sorted(users[k]),ports=sorted(ports[k]),target=q.get('target'),domain=q['domain'],
            rail=q.get('supply'),guarded=not independent(model,k),memory=stateful,
            behavior=q.get('behavior','comb'),operations=[dict(leg=leg,tree=F.normalize(raw)) for leg,raw in elements]))
    return nodes


def reusable(model,base,limit):
    """Bounded set of same-supply factors with at least two eligible users.

    The arithmetic saving estimate is never a certificate. Protected users
    deliberately retain their own paths even when the expressions coincide.
    """
    if not limit:return []
    logic=model['logic']
    rails=base['supply_map']
    free={q['signal'] for q in base.get('embedded',[]) if not logic[q['signal']].get('supply')}
    external={n for x in model['external'].values() if x.get('expression') for n in F.names(parse(x['expression']))}
    expand=expander(logic,free)
    uses=defaultdict(list)
    @lru_cache(None)
    def visit(t):
        if isinstance(t,str):
            if t not in free:return ()
            return (t,)+visit(body(t,logic[t]))
        return tuple(v for child in t[1:] for v in visit(child))
    for obj in base['circuits']:
        k=obj['signal']
        rail=obj['supply']
        if not rails.get(rail,{}).get('found') or obj.get('group') or not independent(model,k):continue
        for leg,tree in parts(k,logic[k]):
            for f in visit(tree):uses[f,rail].append((k,leg))
    possible={}
    for (n,rail),dest in sorted(uses.items()):
        q=logic[n]
        if (len(set(k for k,_ in dest))<2 or not independent(model,n) or n in external
              or q['role'] not in ROLES or any(k in q for k in ('load_ma','pickup_ma','pickup_ms','reset','required','admit'))):
            continue
        tree=expand(n)
        leaves=F.leaves(F.simplify(F.normalize(tree)))
        saved=len(dest)*(len(leaves)-1)-len(leaves)
        if saved<2:continue
        record=dict(signal=n,rail=rail,operating_domain=rails[rail]['domain'],role=q['role'],
            sinks=sorted(set(k for k,_ in dest)),uses=len(dest),inputs=sorted(F.names(tree)),
            groups=len(leaves),estimated_reduction=saved)
        if saved>possible.get(n,{}).get('estimated_reduction',0):possible[n]=record
    return sorted(possible.values(),key=lambda r:(-r['estimated_reduction'],r['signal']))[:limit]


def layouts(model,base,trials,top,opts):
    """Explore alternative allocations of shared and independent conditions.
    Keep the search on a bounded frontier, with different placements per rail.
    """
    from .panel_synthesis import subsets
    rows=reusable(model,base,opts['predicates'])
    if not rows:return [],[]
    choices={q['signal']:q for q in rows}
    previous=next((x for x in top if x.get('inline')),dict(inline=[]))
    cuts=[previous['inline'],[]] if previous['inline'] else [[]]
    variants=[]
    free={q['signal'] for q in base.get('embedded',[])}
    @lru_cache(None)
    def costs(raw,keys):
        expand=expander(model['logic'],free-set(keys))
        return len(F.leaves(F.simplify(F.normalize(expand(raw)))))
    relevant={}
    for n in set(x for v in rows for x in v['sinks']):
        relevant[n]=tuple(parts(n,model['logic'][n]))
    def estimate(names):
        selected=frozenset(names)
        saved=0
        for n in relevant:
            k=frozenset(f for f in names if n in choices[f]['sinks'])
            if k:
                for _,expr in relevant[n]:saved+=costs(expr,frozenset())-costs(expr,k)
        for f in names:
            rail=choices[f]['rail']
            same=frozenset(n for n in selected if choices[n]['rail']==rail)
            saved-=costs(plain(f,model['logic'][f]),same)
        return saved
    for keys in subsets(list(choices),opts['layout_budget'],model['settings']['seed']):
        saved=estimate(keys)
        variants.append(dict(id='R'+str(len(variants)+1),state='estimated',nodes=list(keys),groups_saved=saved))
    if not variants:return rows,variants
    ranked=sorted((v for v in variants if v['groups_saved']>0),key=lambda q:(-q['groups_saved'],len(q['nodes']),q['id']))
    def insert(k,cut):
        selected={n:choices[n]['rail'] for n in k['nodes']}
        if any(t.get('factors')==selected and t['inline']==cut for t in trials):return
        item=dict(id=k['id']+'_'+str(len(cut)),inline=cut,factors=selected,state='screened',
                  estimate=dict(groups=-k['groups_saved'],uncertain=len(selected)))
        k['state']='shortlisted'
        trials.append(item);top.append(item)
    if ranked:
        insert(ranked[0],cuts[0])
        if len(cuts)>1:insert(ranked[0],cuts[-1])
    if len(ranked)>1 and opts['finalists']>1:
        insert(ranked[1],cuts[0])
    return rows,variants


def expander_for(model,free,factors):
    """The secondary circuit belongs to its consuming rail, never to the signal source."""
    logic=model['logic']
    @lru_cache(None)
    def selected(rail,allow):
        held={k for k,r in factors.items() if rail==r and allow}
        return expander(logic,free-held)
    def replace(name,rail):
        return selected(rail,independent(model,name))
    return replace
