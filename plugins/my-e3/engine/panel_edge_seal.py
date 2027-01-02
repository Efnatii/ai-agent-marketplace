"""Synthesize the release and holding poles of untimed rising-edge commands.

The two pieces of state are real armatures. R is energised while the raw
operator is released; during a press only an already energised R can keep
itself, and only while admission stays true. A rejected press is consumed.
H has a separate holding pole with a series cut. A permissive appearing
after a rejected press cannot make R or H pick up in the stable model.

Armature transit is deliberately *not* covered by the refinement proof.
Both paths are lowered by the ordinary contact compiler and timed separately.
"""
import z3
from . import formal,formula as F
from .common import digest,ensure
from .panel_control import body,query


def proof(original,ready,output,key,extra=None):
    """Base case + inductive relation, independent of reachable test vectors."""
    names=F.names(body('ref',original))
    env={n:z3.Bool(n) for n in sorted(names)}
    old,previous,armed,retained=z3.Bools('old previous armed retained')
    def invariant(q,last,r,h):
        # last = there was a powered release. R may also remain high during
        # an accepted press but never while the state is idle and unarmed.
        return z3.And(h==q,z3.Implies(last,r),z3.Implies(r,z3.Or(last,q)))
    base=z3.simplify(invariant(*([z3.BoolVal(False)]*4)))
    ensure(z3.is_true(base),'Неверное исходное состояние узла взвода')
    before=invariant(old,previous,armed,retained)
    rail=env[original['supply']]
    high=formal.expr(F.parse(original['expr']),env)
    reset=formal.expr(F.parse(original['reset']),env)
    wanted=z3.And(previous,formal.expr(body('ref',original),env))
    expected=z3.Or(wanted,z3.And(rail,z3.Not(reset),old))
    next_release=z3.And(rail,z3.Not(high))
    predicates=dict(env)
    if extra:
        for label,spec in extra.items():predicates[label]=formal.expr(body(label,spec),env)
    def latch(spec,bit):
        return z3.And(predicates[spec['supply']],z3.Not(formal.expr(F.parse(spec['reset']),predicates)),
                      z3.Or(bit,formal.expr(body('term',spec),predicates)))
    next_arm=latch(ready,armed)
    predicates[key]=next_arm
    actual=latch(output,retained)
    counter=z3.And(before,z3.Not(invariant(expected,next_release,next_arm,actual)))
    status,witness=query(counter,{**env,'old':old,'previous':previous,'armed':armed,'retained':retained})
    return dict(solver=status,counterexample=witness,initial=False,
                signals=sorted(names),inductive=status=='unsat',physical_approval=False)


def prepare(data,modules,owners,settings):
    logic=data['logic']
    changes=[]
    protected={n for names in settings.get('separate',()) for n in names}
    split='admission_contact' in settings.get('synthesis',{}).get('technology',())
    for name,source in sorted(list(logic.items())):
        if (source.get('behavior')!='hold' or source.get('release_ms') or not source.get('reset')
                or not source.get('supply') or name in protected or source.get('group')
                or any(k in source for k in ('intent','strategy','pulse_ref','target'))):continue
        nonce=digest([name,source])[:12].upper()
        raw=source['expr']
        cutoff=source['reset']
        g=source.get('required')
        aux='REL_'+nonce
        spec=dict(refs=list(source['refs']),critical=bool(source.get('critical')))
        terms={}
        # Factor only a pickup predicate that does not depend on its button.
        # Keep the original independent cut in the sealed output path.
        required=g
        if split and g and len(F.names(F.parse(g)))>=4 and not (F.names(F.parse(g))&protected):
            from .panel_prearmed import depends
            if not any(depends(data,F.parse(g),button) for button in F.names(F.parse(raw))):
                code='ADM_'+nonce
                terms[code]=dict(spec,title='Готовность пуска · '+source['title'][:60],role='permit',
                         domain=source['domain'],supply=source['supply'],expr=g,behavior='comb')
                g=required=code
        if g:
            # Keep the command's original separate guard. A large guard may
            # use a local passive name in the request to stay within the DSL.
            test='('+raw+') & (('+cutoff+') | ~('+g+'))'
            try:F.parse(test)
            except ValueError:
                code='USE_'+nonce
                terms[code]=dict(spec,title='Допуск · '+source['title'][:68],
                                 expr=g,role='monitor',domain='DRY',behavior='comb')
                test='('+raw+') & (('+cutoff+') | ~'+code+')'
        else:test='('+raw+') & ('+cutoff+')'
        prepared=dict(spec,role='state',domain=source['domain'],supply=source['supply'],behavior='latch',
                      title='Отпускание · '+source['title'][:68],expr='~('+raw+')',reset=test)
        output=dict(source,behavior='latch',expr='('+raw+') & '+aux)
        if required:output['required']=required
        try:
            for q in (prepared,output):body(name,q)
        except ValueError:
            continue  # leave unsupported commands unchanged and visibly abstract
        ensure(not (({aux}|terms.keys()) & (logic.keys()|data['inputs'].keys())),
               'Совпадение имени синтезированного взвода')
        check=proof(source,prepared,output,aux,terms)
        ensure(check['inductive'],'Взвод меняет условия выдачи '+name)
        owner=owners['logic.'+name][0]
        for k,t in {**terms,aux:prepared}.items():
            logic[k]=t
            owners['logic.'+k]=[owner]
            modules[owner]['functions']=sorted(modules[owner]['functions']+[k])
        logic[name]=output
        changes.append(dict(signal=name,ready=aux,derived=[*terms,aux],before=source,after=output,
            release=prepared,guard=terms,supply=source['supply'],refs=source['refs'],proof=check,
            scope='stable_transitions',approval=False))
    return changes


def obligations(data):
    """The terminal hardware of a hold is a separate objective from timing."""
    circuits={q['signal']:q for q in data.get('circuits',())}
    coils={q['id']:q for q in data.get('coils',())}
    parts={q['id']:q for q in data.get('wire_contacts',())}
    plants={q['id']:q for q in data.get('bodies',())}
    seals={q['signal']:q for q in data.get('edge_seals',())}
    cells={q['signal']:q for q in data.get('cell_plan',())}
    transfer={q['signal']:q for q in data.get('transfer_proof',{}).get('rows',())}
    targets=set(seals)|{k for k,p in cells.items() if p['kind']=='hold' and p.get('ms') is None}
    for n in sorted(targets):
        receipt=seals.get(n,{})
        source=receipt.get('before') or data.get('logic',{}).get(n,{})
        evidence=[]
        for signal in (n,receipt.get('ready')):
            x=circuits.get(signal,{})
            c=cells.get(signal,{})
            pin=c.get('holding_contact')
            leg=parts.get(pin,{})
            coil=coils.get(leg.get('owner'),{})
            article=plants.get(leg.get('owner'),{}).get('article')
            path=transfer.get(signal,{})
            valid=bool(signal and x.get('self_hold') and pin in x.get('points',())
                       and leg.get('drive')==signal==leg.get('output')==coil.get('driver')
                       and leg.get('mechanical')=='no' and coil.get('matched') and article
                       and len(leg.get('pins',[]))==2 and c.get('kind')=='latch'
                       and c.get('start')==c.get('output')==coil.get('start')==x.get('request')
                       and x.get('supply')==source.get('supply')==coil.get('supply')
                       and x.get('back') and x['back']==coil.get('back')
                       and path.get('closed') and path.get('passed'))
            evidence.append(dict(signal=signal,contact=pin,owner=leg.get('owner'),pair=leg.get('pins'),
                                 article=article,assigned=valid))
        verified=bool(receipt.get('proof',{}).get('inductive') and
                      all(q['assigned'] for q in evidence) and evidence[0]['owner']!=evidence[1]['owner'])
        witness=dict(signal=n,parts=evidence,has_refinement=bool(receipt),scope='hold_poles',
                     timing_assessed=False,physical_approval=False)
        yield 'nominal.holding.'+n,verified,dict(first=witness,category='hardware',
            signals=[n],refs=source.get('refs',[]),witness=digest(witness),
            definition=digest(['release_and_hold',n,source]),
            objective=[int(not verified),sum(not q['assigned'] for q in evidence)])
