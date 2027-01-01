"""Evidence applies to one field of a configured part and is never an approval."""
from collections import Counter, defaultdict
from copy import deepcopy

from .common import digest,ensure,string,now

OUTCOMES=('observed','disproved','inconclusive')


def supplied(module):
    """New MCP inputs may declare data, not a result of an independent review."""
    for q in module.get('resources',()):
        ensure(not q.get('verified'),'Карточка '+q['id']+' требует независимой сверки отдельных полей.')


def basis(q):
    """Bind the article AND relevant configuration. No implicit sibling approvals."""
    return digest({k:v for k,v in q.items() if k not in ('verified','declared_verified')})


def properties(q):
    for group in ('limits','require'):
        for name,value in sorted(q.get(group,{}).items()):
            yield group+'.'+name,value,q.get('source'),q.get('url')
    for key in ('parallel','motion_basis','timing_interface','behaviors','contact_sets','contact_ratings'):
        if not q.get(key):continue
        for n,sub in enumerate(q[key] if isinstance(q[key],list) else [q[key]]):
            prefix=key+'.'+str(n+1) if isinstance(q[key],list) else key
            if isinstance(sub,dict):
                for name,value in sorted(sub.items()):
                    if name in ('url','source','article'):continue
                    yield prefix+'.'+name,value,sub.get('source',q.get('source')),sub.get('url',q.get('url'))
            else:yield prefix,sub,q.get('source'),q.get('url')


def fields_for(q,receipts):
    stamp=basis(q)
    result=[]
    for field,value,source,url in properties(q):
        history=receipts.get((q['id'],field),[])
        current=[e for e in history if e.get('basis')==stamp and e.get('value')==value
                 and e.get('article')==q.get('article') and
                 digest({k:v for k,v in e.items() if k!='id'})==e.get('id')]
        answers={e['outcome'] for e in current}
        state=('conflict' if {'observed','disproved'}<=answers else
               'disproved' if 'disproved' in answers else
               'inconclusive' if 'inconclusive' in answers else
               'observed' if 'observed' in answers else 'outdated' if history else 'unreviewed')
        result.append(dict(field=field,value=value,source=source,url=url,review=state,history=len(history),
            evidence=[{k:t.get(k) for k in ('id','locator','sha256','evidence','outcome','time','revision')}
                      for t in current]))
    return result


def attach(item,m,data):
    by=defaultdict(list)
    for t in item.get('card_log',()):
        by[t['card'],t['field']].append(t)
    observed=Counter()
    for r in data.get('source_ledger',()):
        q=m['resources'][r['id']]
        r['declared_verified']=bool(q.get('declared_verified'))
        r['configuration']=basis(q)
        r['properties']=details=fields_for(q,by)
        r['field_counts']=dict(Counter(t['review'] for t in details))
        r['physical_approval']=False
        observed.update(r['field_counts'])
    data['apparatus_counts']['fields']=dict(observed)
    data['apparatus_counts']['field_reviews']=len(item.get('card_log',()))
    return dict(observed)


def record(q,field,revision,outcome,owner,locator,evidence,checksum,note):
    from .panel_qualification import FILES
    from .panel_source import _file,LIMIT
    for v in (owner,field,note,locator):string(v,1000)
    ensure(outcome in OUTCOMES,'Укажите результат сверки')
    choices=[v for k,v,_,_ in properties(q) if k==field]
    ensure(len(choices)==1,'В карточке нет такого поля')
    ensure(q.get('article') or field.startswith('require.'),'Укажите исполнение до сверки характеристики')
    _file(evidence,checksum,FILES,LIMIT)
    receipt=dict(card=q['id'],basis=basis(q),article=q.get('article'),field=field,value=choices[0],
       outcome=outcome,owner=owner,sha256=checksum,evidence=evidence,locator=locator,time=now(),
       note=note,revision=revision)
    receipt['id']=digest(receipt)
    return receipt


def review(name,parent,impact,card,field,outcome,owner,locator,evidence,checksum,note):
    """Only available from the local review console after a deliberate confirmation."""
    from .panel_project import base,write
    old,_,_=base(name,parent,note,impact)
    ensure(old.get('embedded') and old['kind']=='assembly' and not old.get('study'),
           'Сначала выберите автономную основную сборку')
    cards=[q for m in old['modules'] for q in m.get('resources',()) if q['id']==card]
    ensure(len(cards)==1,'Неизвестная карточка')
    rec=record(cards[0],field,parent,outcome,owner,locator,evidence,checksum,note)
    item=deepcopy(old)
    log=item.setdefault('card_log',[])
    ensure(not any(all(e.get(k)==rec[k] for k in ('card','basis','field','sha256','locator','outcome')) for e in log),
           'Такая запись уже есть')
    log.append(rec)
    from .panel_authority import OWNER
    return write(name,parent,item,note,authority=OWNER,rating_review=rec['id'],approved=False)
