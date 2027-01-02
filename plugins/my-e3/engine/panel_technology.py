"""Choice of a physical principle belongs to synthesis.

Functions are not aliases for relay coils. A source may be its own gate. An
instrument may realise a typed condition without synthesising every internal
threshold from contacts. A conditional catalogue mapping never certifies
thresholds, common-mode behaviour, settings or installation.
"""
from functools import lru_cache
import json
import z3

from .common import ROOT,digest,ensure
from . import formula as F,formal
from .panel_control import parse,query

PASSES=('rail_gate','instrument','annunciator','feedback_rail','integral','distribution','side_indication','partition','dual_reset','self_hold','timer_poles','motor_contacts','ready_gate','share_ready','changeover_reset','changeover_feedback','common_monitor','rail_budget','edge_seal','admission_contact','cascade_feedback','timer_input_load','interval_arm')
PASSES+=('interval_permit','guard_trunk','series_release','open_reserve','timer_assignment')


@lru_cache(None)
def devices():
    spec=json.loads((ROOT/'resources'/'catalogues'/'functional-devices.json').read_text('utf-8'))
    ensure(spec['version']==1,'Неизвестный формат функциональных приборов')
    return spec


def validate(passes):
    ensure(type(passes)is list and 0<len(passes)<=len(PASSES)
           and all(isinstance(z,str)and z in PASSES for z in passes)
           and len(passes)==len(set(passes)),
           'Неизвестный или повторный способ реализации')
    ensure('share_ready' not in passes or 'ready_gate' in passes,'Общему разрешению нужна проверка фронта')
    ensure('cascade_feedback' not in passes or 'feedback_rail' in passes,'Общему контролю нужно подтверждённое питание обратной связи')
    ensure('edge_seal' not in passes or 'self_hold' in passes,'Для взвода нужны собственные контакты подхвата')
    ensure('interval_arm' not in passes or 'self_hold' in passes,'Таймеру нужен физический контакт взвода')
    ensure('interval_permit' not in passes or 'interval_arm' in passes,'Общий допуск требует независимого взвода таймера')
    ensure('admission_contact' not in passes or 'edge_seal' in passes,'Общий допуск нужен для двух групп взвода')
    ensure('changeover_feedback' not in passes or 'changeover_reset' in passes,
           'Вторичная группа требует проверки установки и сброса')
    ensure('distribution' not in passes or 'integral' in passes,'Для распределения нужен профиль аппарата')


def simplify_rail(signal,rule,line,tree,feed,proofs):
    """Condition a branch on its own supply. No direct source is inferred.

    Do not remove any protective switch, independent feedback, timed
    condition or second supply. Check the original and the returned gate
    under arbitrary values of *all* rails including the lost source.
    """
    if (not line or not feed.get(line,{}).get('found') or line==tree
            or line not in F.names(tree) or rule.get('behavior','comb')!='comb'
            or any(rule.get(k) for k in ('target','required','reset','critical','strategy','group'))
            or rule.get('role') in ('trip','transfer','command','interlock','dry')):
        return tree
    def assume(raw):
        if isinstance(raw,str):return True if raw==line else raw
        op,*xs=raw
        if op=='!':
            t=assume(xs[0])
            return (not t) if isinstance(t,bool) else ('!',t)
        ensure(op in ('&','|'),'Неподдерживаемое условие питания')
        gate=op=='&'
        rest=[]
        for item in xs:
            child=assume(item)
            if isinstance(child,bool):
                if child!=gate:return not gate
            else:rest.append(child)
        if not rest:return gate
        return rest[0] if len(rest)==1 else (op,*rest)
    reduced=assume(tree)
    if reduced is False:return tree
    if reduced is True:reduced=line
    env={n:z3.Bool(n) for n in sorted(F.names(tree))}
    st,example=query(formal.expr(('&',line,tree),env)!=formal.expr(('&',line,reduced),env),env)
    ensure(st=='unsat','Не доказана замена контроля питания '+signal)
    proofs.append(dict(signal=signal,rail=line,original=tree,selected=reduced,status=st,
                       passed=True,counterexample=example,scope='rail_energised_and_lost'))
    return reduced


def instruments(m,feed,bank=None):
    """Find a typed, same-source conjunction known by a catalogue transducer.

    A dry contact with an arbitrary name is never an acceptable substitute.
    A sensing input also requested independently must keep its own identity.
    """
    from .panel_ir import independent
    bank=devices() if bank is None else bank
    users={}
    for x,k in m['arcs']:users.setdefault(x,set()).add(k)
    inputs=m['inputs']
    proposed={}
    for key in m['order']:
        q=m['logic'][key]
        if (q['role']!='monitor' or q.get('behavior','comb')!='comb' or not users.get(key)
            or not independent(m,key) or any(q.get(k) for k in ('supply','reset','required','group'))):
            continue
        tree=parse(q['expr'])
        normal=F.normalize(tree)
        if normal[0]!='&' or any(a[0]!='no' for a in normal[1:]):continue
        names=sorted(F.names(tree))
        if not set(names)<=inputs.keys():continue
        lines=[s for s in names if inputs[s]['kind']=='supply']
        if len(lines)!=1:continue
        supply=lines[0]
        tap=m['duties'].get(inputs[supply].get('source'),{})
        if not (feed.get(supply,{}).get('found') and tap.get('service')
                and tap.get('class')=='premeasure' and tap.get('voltage_ref')):continue
        parts={}
        for s in names:
            if s==supply:continue
            u=inputs[s]
            if (u.get('kind')!='monitor' or u.get('observe')!='supply_quality' or
                    u.get('sensing')!=tap['service'] or users.get(s)!={key}):break
            base=m['resources'].get(u.get('contact_resource'),{})
            capability=bank['sensed_property'].get(base.get('article'))
            if not capability or capability in parts:break
            parts[capability]=dict(signal=s,model=base['article'],original=u.get('source'),resource=base.get('id'))
        if len(parts)!=len(names)-1:continue
        for card in bank['platforms']:
            if not (card['function']=='three_phase_quality' and set(parts)==set(card['requires'])
                    and card['mechanism']=='all' and tap.get('phase')==card['grid']
                    and card['power']=='measurement_only'):continue
            # Port order comes from the chosen component. The independent
            # objective is parsed again from intent, not the component model.
            pins=[supply]+[parts[x]['signal'] for x in card['requires']]
            intent=parse(q.get('intent',q['expr']))
            env={s:z3.Bool(s) for s in sorted(F.names(intent)|set(pins))}
            trace=z3.And(*(env[s] for s in pins))
            st,cx=query(trace!=formal.expr(intent,env),env)
            if st!='unsat':continue
            refs=sorted(set(q.get('refs',[])).union(*(inputs[s].get('refs',[]) for s in names)))
            proposed[key]=dict(signal=key,inputs=pins,method='all',measurements=parts,
                    feed=supply,origin=tap['id'],monitored=tap['service'],model=card['part'],
                    contact_sets=card['outputs'],terminals=card['ports'],refs=refs,
                    source=card['source'],pages=card['pages'],settings=card['config'],
                    checked=digest([q,parts,card]),solver=st,counterexample=cx,assignment='trial',
                    obligations=card['review'],condition_proven=True,physical_confirmed=False)
            break
    return proposed


def feedback_origins(m,feed,factors,*,cascade=False):
    """Retry a predicate on the declared measurement supply of *all* its inputs.

    This does not reassign an input, invent a source, or bridge rails.
    Its relay may serve an isolated contact group on the consuming branch.
    All source combinations, including simultaneous loss, are still proved.
    """
    from .panel_ir import independent
    from .panel_synthesis import plain,expander
    reusable=frozenset(k for k,q in m['logic'].items() if cascade and q.get('role')=='monitor'
        and not q.get('supply') and q.get('behavior','comb')=='comb' and independent(m,k)
        and not {'required','reset','load_ma','admit'}&set(q))
    unfold=expander(m['logic'],reusable)
    result={}
    for name,use in sorted(factors.items()):
        q=m['logic'][name]
        if not independent(m,name) or q.get('supply') or q.get('behavior','comb')!='comb':continue
        original=plain(name,q)
        tree=unfold(original)
        keys=sorted(F.names(tree))
        if not keys or any(m['inputs'].get(k,{}).get('kind')!='feedback' for k in keys):continue
        rails={m['inputs'][k].get('feedback_supply') for k in keys}
        passive=[k for k in keys if not m['inputs'][k].get('feedback_supply')]
        if cascade and passive and tree!=original:
            # A mechanically linked aux contact can qualify the powered
            # indication, but may never be its only assertion. Require every
            # such input to be dry. Its physical route is checked by compare().
            if any(m['inputs'][k].get('domain')!='DRY' or not m['inputs'][k].get('sensing')
                   for k in passive):continue
            off={k:z3.Bool(k) if k in passive else z3.BoolVal(False) for k in keys}
            status,_=query(formal.expr(tree,off),off)
            if status!='unsat':continue
            rails.discard(None)
        if len(rails)!=1:continue
        source=next(iter(rails))
        if not source or source==use or not all(feed.get(t,{}).get('found') for t in (source,use)):continue
        if feed[source]['domain']!=feed[use]['domain']:continue
        if set(feed[source]['pair']) & set(feed[use]['pair']):continue
        result[name]=dict(power=source,consumer=use,inputs=keys,
            requires=['isolation','response_time','common_loss'],confirmed=False)
        if tree!=original:
            result[name].update(cascade=True,passive=passive,
                                nested=sorted(F.names(original)&reusable))
    return result


def assignment_context(model,pack):
    """Ephemeral compiler context. No raw port is added to the user's IR."""
    if not pack.get('instruments'):return model
    m=dict(model,resources=dict(model['resources']),inputs=dict(model['inputs']))
    for name,obj in pack['instruments'].items():
        key='@instrument.'+name
        ensure(name not in m['inputs'] and key not in m['resources'],'Повтор источника измерения')
        r=m['logic'][name]
        m['resources'][key]=dict(id=key,category='monitor',contact_sets=obj['contact_sets'],
            article=obj['model'],source=obj['source'],refs=obj['refs'],verified=False,
            require=dict(groups=len(obj['contact_sets'])))
        m['inputs'][name]=dict(id=name,title=r['title'],kind='monitor',observe='supply_quality',
            contact_resource=key,source=obj['source'],sensing=obj['monitored'],state='model',
            refs=obj['refs'],domain=r['domain'])
    return m


def proposals(m,base,opts):
    flags=opts.get('technology') or ()
    if not flags:return {}
    include='instrument' in flags
    return instruments(m,base['supply_map']) if include else {}
