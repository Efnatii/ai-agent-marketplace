"""Prepare the qualification path before a transient request arrives.

In F(edge X, guard Y) where Y = X & ready, a contact driven by Y
cannot *already* be closed at the front of X. Keep the edge detector on
X. Generate a series guard using the independent prerequisites of Y.
Only the compiler may choose the electrical realization of this rewrite.
"""
import z3
from . import formula as F,formal
from .common import digest,ensure
from .panel_control import parse,body,query


def depends(model,expression,target):
    active=set(F.names(expression))
    seen=set()
    while active:
        n=active.pop()
        if n==target:return True
        if n in seen or n not in model['logic']:continue
        seen.add(n)
        active.update(F.names(body(n,model['logic'][n])))
    return False


def conjunction(tree):
    if not isinstance(tree,str) and tree[0]=='&':
        for part in tree[1:]:yield from conjunction(part)
    else:yield tree


def prepare(m,name,feed,transforms):
    spec=m['logic'][name]
    raw=body(name,{k:v for k,v in spec.items()if k!='supply'})
    if spec.get('behavior')not in ('edge','hold') or not spec.get('required'):return raw
    x=parse(spec['expr'])
    if not isinstance(x,str) or m['inputs'].get(x,{}).get('kind')!='button':return raw
    req=parse(spec['required'])
    gates=[k for k in conjunction(req)if isinstance(k,str) and k in m['logic']]
    isolated={s for z in m['settings'].get('separate',())for s in z}
    if {x,name}&isolated:return raw
    selected={}
    for gate in gates:
        cond=m['logic'][gate]
        rail=cond.get('supply')
        if (gate in isolated or not feed.get(rail,{}).get('found') or
            cond.get('behavior','comb')!='comb' or cond.get('critical') or
            any(cond.get(k) for k in ('intent','target','strategy','group','required','reset'))):continue
        items=list(conjunction(parse(cond['expr'])))
        if items.count(x)!=1:continue
        residual=('&',rail,*(q for q in items if q!=x))
        if depends(m,residual,x) or F.names(residual)&isolated:continue
        selected[gate]=residual if len(residual)>2 else rail
    if not selected:return raw
    # Rewrite positive, conjunctive guard terms only. Neither the reset nor
    # the unqualified input to the edge detector may change.
    def terms(original):
        parts=[]
        for k in conjunction(req):
            if isinstance(k,str)and k in selected:
                parts.append(body(k,m['logic'][k]) if original else selected[k])
            else:parts.append(k)
        return ('&',x,*parts,*([('!',parse(spec['reset']))]if 'reset'in spec else []))
    old,new=terms(True),terms(False)
    names=F.names(old)|F.names(new)
    env={n:z3.Bool(n) for n in sorted(names)}
    verdict,ce=query(formal.expr(old,env)!=formal.expr(new,env),env)
    ensure(verdict=='unsat','Не подтверждена подготовка условий до фронта '+name)
    transforms.append(dict(signal=name,button=x,expanded=sorted(selected),inputs=sorted(F.names(new)),
        original=digest(raw),candidate=digest(new),source_rails=sorted({m['logic'][n]['supply']for n in selected}),
        proof=verdict,passed=True,counterexample=ce,approval=False))
    return new


def _text(tree):
    if isinstance(tree,str):return tree
    if tree[0]=='!':return '~'+_text(tree[1])
    return '('+(' '+tree[0]+' ').join(_text(x)for x in tree[1:])+')'


def grouped(data,modules,owners,settings):
    """Pool the precondition of several identical button guards on its own rail.

    Operate on the transient IR. The named edge, its raw input, its reset
    and every consumer (including ordinary level consumers) survive.
    The new relay is a *real* load. Common loss and propagation must be
    assessed independently of the Boolean identity.
    """
    logic=data['logic']
    protected={k for pair in settings.get('separate',())for k in pair}
    by_gate={}
    for name,spec in logic.items():
        if spec.get('behavior')not in ('hold','edge') or not spec.get('required'):continue
        x=parse(spec['expr'])
        if not isinstance(x,str) or data['inputs'].get(x,{}).get('kind')!='button':continue
        for gate in conjunction(parse(spec['required'])):
            if isinstance(gate,str) and gate in logic:
                by_gate.setdefault(gate,{}).setdefault(x,set()).add(name)
    changes=[]
    for gate,buttons in sorted(by_gate.items()):
        if len(buttons)!=1:continue
        key,customers=next(iter(buttons.items()))
        if len(customers)<2 or protected & ({key,gate}|customers):continue
        spec=logic[gate]
        rail=spec.get('supply')
        if (not rail or spec.get('critical') or spec.get('behavior','comb')!='comb' or
            data['inputs'].get(rail,{}).get('kind')!='supply' or
            any(k in spec for k in ('intent','target','strategy','group','required','reset','admit'))):continue
        items=list(conjunction(parse(spec['expr'])))
        if items.count(key)!=1 or len(items)<3:continue
        rest=('&',*(z for z in items if z!=key))
        if depends(data,rest,key) or F.names(rest)&protected:continue
        module=owners['logic.'+gate][0]
        name='ARM_'+digest([gate,key,rest,rail])[:12].upper()
        ensure(name not in logic and name not in data['inputs'],'Совпадение имени промежуточного условия')
        expr=_text(rest)
        if len(expr)>400:continue
        term=dict(title='Готовность · '+spec['title'][:72],role='permit',domain=spec['domain'],supply=rail,
                  refs=list(spec['refs']),expr=expr,behavior='comb',critical=False)
        target=dict(spec,expr=key+' & '+name)
        baseline=body(gate,spec)
        replacement=body(gate,target)
        env={n:z3.Bool(n) for n in sorted(F.names(baseline))}
        combined={**env,name:formal.expr(body(name,term),env)}
        check,witness=query(formal.expr(baseline,env)!=formal.expr(replacement,combined),env)
        ensure(check=='unsat','Нет доказательства равенства общего разрешения')
        logic[name]=term
        logic[gate]=target
        owners['logic.'+name]=[module]
        modules[module]['functions']=sorted(modules[module]['functions']+[name])
        changes.append(dict(parent=gate,derived=name,button=key,rail=rail,users=sorted(customers),
                before=spec['expr'],after=target['expr'],condition=expr,proof=check,
                witness=witness,refs=term['refs'],shared_failure=True,approval=False))
    return changes
