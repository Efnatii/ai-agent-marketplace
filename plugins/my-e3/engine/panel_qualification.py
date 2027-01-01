"""Independent owner test records. Receipts neither certify a design nor edit it."""
from copy import deepcopy
from collections import Counter
from .common import digest,ensure,string,now

FILES=('.pdf','.csv','.json','.txt','.md','.xlsx')


def design(intent):
    # A test receipt is not a change to the tested design.
    return digest({k:v for k,v in intent.items() if k not in ('witness_log','card_log')})


def measurement(name,parent,impact,signal,build_id,result,owner,evidence,checksum,note):
    """Only invoked after interactive confirmation by the local console owner."""
    from .panel_project import base,write
    from .panel import compiled,engine_hash
    from .panel_source import _file,LIMIT
    for v in (owner,signal,note):string(v,1000)
    ensure(result in ('observed','disproved','inconclusive'),'Задайте исход испытания')
    ensure(type(build_id) is int and build_id>0,'Нужен номер проверенной сборки')
    original,_,_=base(name,parent,note,impact)
    ensure(original.get('embedded') and original['kind']=='assembly' and not original.get('study'),
           'Сначала выберите автономную основную сборку')
    build=compiled(name,build_id=build_id)
    key=design(original)
    ensure(build['engine']==engine_hash() and design(build['editor']['intent'])==key,
           'Состав или версия расчёта изменились. Приложите опыт к исходной редакции')
    ensure(any(x['signal']==signal for x in build['results']['functions']),'Неизвестный выход')
    _file(evidence,checksum,FILES,LIMIT)
    item=deepcopy(original)
    log=item.setdefault('witness_log',[])
    ensure(not any((x['signal'],x['build'],x['sha256'])==(signal,build_id,checksum) for x in log),
           'Протокол этого испытания уже приложен')
    receipt=dict(build=build_id,identity=build['identity'],revision=build['revision'],engine=build['engine'],
                 diagram=key,signal=signal,outcome=result,reviewer=owner,sha256=checksum,
                 evidence=evidence,note=note,time=now())
    receipt['id']=digest(receipt)
    log.append(receipt)
    from .panel_authority import OWNER
    return write(name,parent,item,note,authority=OWNER,witness=receipt['id'],approved=False)


def proof_status(b, *, reread=False):
    """List human observations beside model results. Re-read files only on explicit request."""
    from .panel_source import _file,LIMIT
    intent=b['editor']['intent']
    log=intent.get('witness_log',[])
    if not log:return []
    stamp=design(intent)
    checked={}
    rows=[]
    for q in log:
        valid=digest({k:v for k,v in q.items() if k!='id'})==q['id']
        same=valid and q['diagram']==stamp and q['engine']==b.get('engine') and not b.get('variant')
        key=(q['evidence'],q['sha256'])
        if reread and key not in checked:
            try:
                _file(*key,FILES,LIMIT)
                checked[key]=True
            except (OSError,ValueError):
                checked[key]=False
        rows.append(dict(q,record_intact=valid,design_matches=same,source_available=checked.get(key),
                         applies_to_build=b.get('identity')==q['identity'],approved=False))
    return rows


def qualify(b, *, signal=None,offset=0,limit=40,verify_sources=False):
    from .panel_reader import header
    data=b['results']
    items=data.get('functions',[])
    log=proof_status(b,reread=verify_sources)
    rows=[]
    for x in items:
        n=x['signal']
        c=x.get('chain',{})
        if signal and n!=signal:continue
        witnessed=[r for r in log if r['signal']==n]
        rows.append(dict(signal=n,module=x['module'],critical=bool(x.get('critical')),
                         local_logic=x.get('local'),calculated=x.get('calculated'),
                         basis=x.get('basis_current'),open_basis=x.get('stale_refs',[]),
                         retained_basis=x.get('current_refs',[]),reference_only=x.get('context_refs',[]),
                         direct_conflicts=x.get('conflicts',[]),own_issues=x.get('reasons',[]),
                         segments=c.get('count'),segments_calculated=c.get('calculated'),
                         upstream_open=c.get('calculation_gaps',[]),embedded_matched=c.get('mapped',[]),
                         chain_open_basis=c.get('basis',[]),open_execution=x.get('execution_open',[]),
                         chain_execution=c.get('execution',[]),diagnostic=c.get('diagnostic',[]),
                         reviewable=c.get('ready_for_review'),test_records=witnessed,approved=False))
    ensure(not signal or rows,'Нет функции '+str(signal))
    end=offset+min(200,limit)
    return dict(**header(b),approval=False,total=len(rows),offset=offset,items=rows[offset:end],
                next_offset=end if len(rows)>end else None,
                scope='Звенья проверяются по отдельности. Полный путь требует сквозного испытания.',
                receipt_counts=dict(Counter(r['outcome'] for r in log)),summary=b['summary']['function_progress'])
