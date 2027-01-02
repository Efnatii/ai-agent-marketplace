
"""Relay compilation. Typed series/parallel synthesis and allocation are separate from the independent conductive proof."""
from __future__ import annotations
from collections import defaultdict, Counter, deque
from itertools import product
from functools import lru_cache
import z3
import networkx as nx
import numpy as np
from . import formula as F, formal, library
from .common import ensure,digest
from .panel_power import pool,specs
from .panel_rules import VOLTAGES
@lru_cache(1024)
def parse(s):return F.parse(s)
def body(n,condition):
    t=parse(condition['expr'])
    if 'required' in condition:t=('&',t,parse(condition['required']))
    if 'reset'in condition:t=('&',t,('!',parse(condition['reset'])))
    if 'supply'in condition:t=('&',t,condition['supply'])
    return t
def width(t):
    if t[0]in('no','nc'):return (1,1,1)
    w=[width(i)for i in t[1:]]
    return (sum(a for a,b,c in w),sum(b for a,b,c in w)if t[0]=='&'else max(b for a,b,c in w),
            (len(w)-1 if t[0]=='|'else 0)+sum(c for a,b,c in w))
def query(p,env,limit=2500):
    s=z3.Solver()
    s.set(timeout=limit,random_seed=0)
    s.add(p)
    ans=s.check()
    if ans==z3.unknown:return 'unknown',{}
    if ans==z3.unsat:return 'unsat',{}
    # A fixed random seed does not fix a SAT model when several assignments
    # work. Choose the lexicographically first projection, false before true.
    # Restrict output to named symbols used in this query. Hidden inputs stay
    # existential and must not be forced to zero when checking the projection.
    seen=set()
    todo=[p] if z3.is_expr(p) else []
    while todo:
        node=todo.pop()
        if node.get_id() in seen:continue
        seen.add(node.get_id())
        todo.extend(node.children())
    witness={}
    m=s.model()
    for k,v in sorted(env.items()):
        if not z3.is_const(v) or v.get_id() not in seen:continue
        if v.decl().kind()!=z3.Z3_OP_UNINTERPRETED:continue
        low=z3.Not(v)
        high=z3.is_true(m.eval(v,model_completion=True))
        if high:
            # A false entry in the current model is already a witness. Only
            # true entries require a new feasibility query with this prefix.
            possible=s.check(low)
            if possible==z3.unknown:return 'unknown',{}
            if possible==z3.sat:
                m=s.model()
                high=False
        s.add(v if high else low)
        witness[k]=high
    return 'sat',witness
def optimize(n,cond,opt,binding=None):
    raw=body(n,cond)
    direct=F.normalize(raw)
    options=[('direct',direct)]
    if 'factor'in opt['passes']:options.append(('factor',F.simplify(direct)))
    if 'absorb'in opt['passes']:
        try:options.append(('absorb',F.simplify(F.expand(direct))))
        except OverflowError:pass
    keys=F.names(raw)|F.names(parse(cond.get('intent',cond['expr'])))
    if binding:keys=(keys-{binding[0]}) | F.names(binding[1])
    names=sorted(keys)
    env={k:z3.Bool(k)for k in names}
    if binding:env[binding[0]]=formal.expr(binding[1],env)
    expected=body(n,dict(cond,expr=cond.get('intent',cond['expr'])))
    from .panel_search import expression
    seen=set();rows=[];valid=[]
    for passname,t in options[:opt['budget']]:
        key=digest(t)
        if key in seen:continue
        seen.add(key)
        ok,ex=query(formal.expr(t,env)!=formal.expr(expected,env),env)
        score=width(t)
        rec=dict(function=n,step=passname,digest=key,contacts=score[0],max_series=score[1],splits=score[2],
                 eligible=ok=='unsat',counterexample=ex,solver=ok,chosen=False,expression=expression(t))
        if rec['eligible']:
            order=opt['objectives']
            minimize_delay='delay'in order and ('count'not in order or order.index('delay')<order.index('count'))
            rank=(score[1],score[0],score[2])if minimize_delay else score
            valid.append((rank,digest([key,opt['seed']]),t,rec))
        rows.append(rec)
    if not valid:
        return direct,rows,False
    _,_,winner,r=min(valid,key=lambda e:(e[0],e[1]))
    r['chosen']=True
    return winner,rows,True
def stage(net,signal,start,end,t,paths,leg):
    if t[0]in('no','nc'):
        paths.append(dict(id=signal+'.'+leg+str(len(paths)+1),output=signal,branch=leg,drive=t[1],kind=t[0],left=start,right=end))
        return
    here=start
    for j,k in enumerate(t[1:]):
        if t[0]=='&':
            count=net[signal];net[signal]+=1
            right='P.'+signal+'.'+str(count)if j!=len(t)-2 else end
            stage(net,signal,here,right,k,paths,leg);here=right
        else:stage(net,signal,start,end,k,paths,leg)
def traverses(closed,origin,end):
    seen={origin}
    while True:
        tmp=seen|{b for a,b in closed if a in seen}|{a for a,b in closed if b in seen}
        if end in tmp:return True
        if tmp==seen:return False
        seen=tmp
def closed(q,x):
    return [(e['left'],e['right'])for e in q if bool(x[e['drive']])==(e['kind']=='no')]
def parallel_truth(n,branch,names,items,start,end,expected):
    """All local assignments in lexicographic order. No series/parallel assumption on the wires."""
    size=1<<len(names)
    order=np.arange(size,dtype=np.uint32)
    inputs={key:(order & (1<<(len(names)-i-1)))!=0 for i,key in enumerate(names)}
    def evaluate(tree):
        if isinstance(tree,str):return inputs[tree]
        if tree[0]=='!':return ~evaluate(tree[1])
        result=evaluate(tree[1])
        for child in tree[2:]:
            term=evaluate(child)
            result=(result & term) if tree[0]=='&' else (result | term)
        return result
    want=evaluate(expected)
    neighbours=defaultdict(list)
    enables={}
    for edge in items:
        a,b,key,kind=(edge[f] for f in ('left','right','drive','kind'))
        if (key,kind) not in enables:
            enables[key,kind]=inputs[key] if kind=='no' else ~inputs[key]
        mask=enables[key,kind]
        neighbours[a].append((b,mask))
        neighbours[b].append((a,mask))
    # Propagate the source in both directions, including converging paths and feedback.
    live=defaultdict(lambda:np.zeros(size,dtype=bool))
    live[start][:]=True
    queue=deque([start])
    waiting={start}
    while queue:
        a=queue.popleft()
        waiting.discard(a)
        for b,mask in neighbours[a]:
            extra=live[a] & mask & ~live[b]
            if extra.any():
                live[b]|=extra
                if b not in waiting:
                    waiting.add(b)
                    queue.append(b)
    got=live[end]
    errors=want!=got
    bad=int(np.count_nonzero(errors))
    sample=None
    if bad:
        i=int(np.argmax(errors))
        sample=dict(inputs={k:bool(v[i]) for k,v in inputs.items()},expected=bool(want[i]),actual=bool(got[i]))
    return dict(name=n,branch=branch,inputs=names,rows=size,active=int(np.count_nonzero(got)),failed=bad,
                counterexample=sample,bitmap=np.where(got,np.uint8(1),np.uint8(0)).tobytes().hex(),passed=not bad)

def exhaustive(n,branch,items,start,end,expected,binding=None):
    keys=F.names(expected)|{e['drive']for e in items}
    if binding:
        keys=(keys-{binding[0]}) | F.names(binding[1])
        ensure(len(keys)<=9,'Слишком много входов одного шлейфа')
    names=sorted(keys)
    if len(names)>18:
        from .panel_symbolic import prove
        return prove(n,branch,names,items,start,end,expected)
    if len(names)>8 and not binding:
        return parallel_truth(n,branch,names,items,start,end,expected)
    count=0;on=0;bad=0;sample=None;bitmap=bytearray()
    for vals in product((False,True),repeat=len(names)):
        ctx=dict(zip(names,vals))
        if binding:ctx[binding[0]]=F.ref(binding[1],ctx)
        want=F.ref(expected,ctx)
        got=traverses(closed(items,ctx),start,end);on+=int(got);count+=1
        bitmap.append(int(got))
        if want!=got:
            bad+=1
            if sample==None:sample=dict(inputs=ctx,expected=want,actual=got)
    return dict(name=n,branch=branch,inputs=names,rows=count,active=on,failed=bad,counterexample=sample,
                bitmap=bytes(bitmap).hex(),passed=not bad)
def alloc_stock():
    stock=[]
    for p in library.DEFAULTS:
        if p['code'] not in ('P1','P2','P4','G6'):continue
        stock.append(dict(code=p['code'],article=p['article'],voltage=24,groups=p['groups'],coil=p['coil'],
            mm=p['mm'],ma=p['ma_typ'],make=p['operate_typ_ms'],release=p['release_typ_ms'],basis='каталог MY E3 · проверка модели'))
    for c in pool():
        if c.get('kind')!='RELAY' or not c.get('groups'):continue
        vals=specs(c)
        if vals.get('nominal')==240 and vals.get('coil_i') and 'umin'in vals and 'umax'in vals:
            stock.append(dict(code=c['id'],article=c['article'],voltage=240,groups=c['groups'],coil=None,
                   mm=vals.get('width'),ma=vals.get('coil_i'),make=None,release=None,minimum=vals['umin'],
                   maximum=vals['umax'],basis='карточка кандидата · паспортное подтверждение и динамика открыты'))
    return stock
def allocate(model,points,owners):
    from .panel_hardware import inventory
    from .panel_choices import reasons,rank,measure
    from .panel_search import for_functions
    stock=inventory(model['settings'],model)
    catalog=list(stock.values())
    uses=defaultdict(list);setup=[];decision=[]
    for r in points:uses[r['drive']].append(r)
    for name,all_rows in sorted(uses.items()):
        source=owners[name]
        dest=defaultdict(list)
        for t in all_rows:
            q=model['logic'][t['output']]
            family=q.get('supply',q['domain'])
            key=(family,q.get('group','normal'))if q.get('critical')else(family,'general')
            dest[key].append(t)
        for (domain,safe),rows in sorted(dest.items()):
            v=source.get('domain','DRY')
            volts=VOLTAGES[v];isolator=False
            if v=='DRY':
                v=model['logic'][rows[0]['output']]['domain']
                volts=VOLTAGES[v];isolator=True
            # Contact state and manufacturer logical pin labels are assigned once per physical group.
            choices=[]
            opt,_=for_functions(model,name,*(r['output'] for r in rows))
            roles={model['logic'][r['output']]['role']for r in rows}
            for cand in catalog:
                if reasons(cand,volts,roles,opt,None):continue
                if volts not in (24,220,240):continue
                if not all(g[1]and g[2] for g in cand['groups']):continue
                size=len(cand['groups'])
                qty=-(-len(rows)//size)
                score=rank(measure([cand['code']]*qty,stock,opt),opt['objectives'])
                choices.append((score,cand['code'],cand,qty))
            choice=min(choices,key=lambda a:(a[0],digest([opt['seed'],a[1]]))) if choices else None
            if choice:
                _,_,c,n=choice;cap=len(c['groups'])
            else:
                c=dict(code=None,article=None,groups=[],coil=None,ma=None,mm=None,make=None,release=None,basis='Функциональный контакт, исполнение не подтверждено')
                cap=1;n=len(rows)
            decision.append(dict(signal=name,area=domain,family=safe,choices=[dict(code=y[1],qty=y[3],chosen=y[1]==c['code'],score=list(y[0]))for y in choices],needed=len(rows),supply=v))
            for j in range(n):
                uid='K.'+name+'.'+str(len(setup)+1)
                batch=rows[cap*j:cap*(j+1)]
                for k,r in enumerate(batch):
                    pair=[]
                    if c['groups']:
                        q=c['groups'][k]
                        pair=[q[0],q[1]if r['kind']=='nc'else q[2]]
                        ensure(None not in pair,'Группа не обеспечивает требуемую полярность')
                    r.update(owner=uid,slot=k+1,pins=pair,article=c['article'])
                setup.append(dict(id=uid,driver=name,source=source['title'],supply=v,target_domain=domain,
                     category='interface'if isolator else 'relay',group=safe,article=c['article'],candidate=c['code'],coil=c['coil'],
                     pins=[x['id']for x in batch],assigned=len(batch),capacity=cap if choice else None,ma=c['ma'],
                     mm=c['mm'],make=c['make'],release=c['release'],basis=c['basis'],refs=source['refs']))
    ensure(len(points)==len(set((e['owner'],e['slot'])for e in points)),'Контактная группа использована повторно')
    return setup,decision
def control(model,run=None):
    from .panel_jobs import stage as step
    items=[];loads=[];choices=[];proof=[];count=Counter();trans=[];origins=[]
    # A factored continuity loop is tested against the original, independent
    # stop equation at every setting of the actual switches and power rail.
    bindings={z['signal']:(z['permission'],body(z['permission'],model['logic'][z['permission']]))
              for z in model.get('series_release',())}
    for n in model['order']:
        q=model['logic'][n]
        from .panel_search import for_functions
        opt,_=for_functions(model,n)
        arg={k:opt[k] for k in ('seed','budget','passes','objectives')}
        binding=bindings.get(n)
        extra=[binding] if binding else []
        t,options,match=step(run,'synthesis',[n,q,arg,*extra],lambda:optimize(n,q,opt,binding),n)
        choices.extend(options)
        domain=q['domain']
        positive=rail(q);end='A.'+n
        origin=positive+'.L'
        paths=[];stage(count,n,origin,end,t,paths,'SET')
        expected=body(n,dict(q,expr=q.get('intent',q['expr'])))
        proof.append(step(run,'truth',[n,paths,origin,end,expected,*extra],
                          lambda:exhaustive(n,'set',paths,origin,end,expected,binding),n))
        items.extend(paths)
        role=q.get('behavior','comb')
        if role not in ('comb','threshold'):
            trans.append(dict(signal=n,kind=role,timeout=q.get('delay_ms',q.get('release_ms',1 if role=='edge' else None)),reset=q.get('reset'),continuous=True,priority='сброс'))
        if 'reset' in q:
            r=parse(q['reset']);path=[];stage(count,n,origin,'RESET.'+n,F.normalize(r),path,'RESET')
            items.extend(path)
            proof.append(step(run,'truth',[n,path,origin,'RESET.'+n,r],lambda:exhaustive(n,'reset',path,origin,'RESET.'+n,r),n+'.reset'))
        loads.append(dict(signal=n,title=q['title'],role=q['role'],behavior=role,domain=domain,supply=positive,
                    first=origin,left=end,right=positive+'.N',load_ma=q.get('load_ma'),matched=match,
                    target=q.get('target'),strategy=q.get('strategy'),refs=q['refs']))
        if q.get('target'):
            target=q['target']
            ensure(target in model['duties'] or target in model['external'],'Не определён получатель '+target)
            origins.append(dict(sender=n,receiver=target,role=q.get('strategy',q['role']),kind='functional',title=q['title']))
    owners={**model['inputs'],**model['logic']}
    setup,selection=allocate(model,items,owners)
    return dict(choices=choices,contacts=items,receivers=loads,relays=setup,assignments=selection,local=proof,dynamics=trans,actions=origins)
def rail(q):return 'CONTROL.'+q.get('supply',q['domain'])
def constraints(model,ctrl):
    # Timed/latching outputs are unconstrained state variables with immediate reset unless a stable-state property is requested.
    results=[]
    for mode in ('instant','steady'):
        inputs={k:z3.Bool(k)for k in sorted(model['inputs'])}
        values=dict(inputs)
        for n in model['order']:
            q=model['logic'][n]
            y=formal.expr(body(n,q),values)
            behavior=q.get('behavior','comb')
            if behavior in ('latch','hold','edge') or (mode=='instant' and behavior not in ('comb','threshold')):
                state=z3.Bool('HISTORY_'+n);inputs['@'+n]=state
                # A high request cannot prove that a rising front was accepted.
                # The edge may predate power restoration, or have been consumed.
                if behavior in ('hold','edge'):
                    steady_off=mode=='steady' and (behavior=='edge' or q.get('release_ms'))
                    y=z3.BoolVal(False) if steady_off else state
                elif behavior in ('ton','qualify','watchdog'):y=z3.And(y,state)
                elif behavior=='tof':y=z3.Or(y,state)
                else:y=z3.Or(y,state)
                if q.get('reset'):y=z3.And(y,z3.Not(formal.expr(parse(q['reset']),values)))
                if q.get('supply'):y=z3.And(y,values[q['supply']])
            values[n]=y
        for pid,t in sorted(model['properties'].items()):
            if t.get('mode','instant')!=mode:continue
            a=formal.expr(parse(t['given']),values)
            b=formal.expr(parse(t['must']),values)
            ok,ex=query(z3.And(a,z3.Not(b)),inputs)
            valid,_=query(a,inputs)
            results.append(dict(id=pid,title=t['title'],refs=t['refs'],mode=mode,feasible=valid,broken=ok,
                      counterexample=ex if ok!='unsat'else {},passed=ok=='unsat'and valid=='sat',scope=t.get('open')))
    return results
