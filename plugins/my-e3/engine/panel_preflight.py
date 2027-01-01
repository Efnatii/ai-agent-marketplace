"""A necessary feasibility check of the original problem, before synthesis.

Expected outputs stay free. If even ideal equipment cannot pass at the selected
time, no contact packing or seed can help. This is not a reachability proof.
"""
from .common import ensure
from .panel_expectations import derive


def feasibility(model,run=None):
    from .panel_banks import plans
    from .panel_cells import pulse_spec
    from .panel_jobs import stage
    kinds={name:x.get('behavior','comb') for name,x in model['logic'].items()}
    analysis=stage(run,'expectations',[model['inputs'],kinds,model['scenarios']],lambda:derive(model))
    analysis['banks']=plans(model)
    for item in analysis['banks']:
        if not item['ready']:
            analysis['blocked']=True
            analysis['conflicts'].append(dict(kind='dc_bank',case=item['id'],t=0,missing=item['missing'],
                reasons=sorted({why for q in item['variants'] for why in q['denied']})))
    records=[]
    for k,q in sorted(model['logic'].items()):
        spec=pulse_spec(model,q)
        if not spec:continue
        limit=spec['values'].get('LIMIT')
        if limit is None:continue
        commanded=q['release_ms']
        item=dict(signal=k,measure=spec['id'],nominal=commanded,strict_min=limit,
                  binding='declared' if 'pulse_ref' in q else 'legacy_role',
                  reserve=commanded-limit,passed=commanded>limit,refs=spec['refs'])
        records.append(item)
        if not item['passed']:
            analysis['blocked']=True
            analysis['conflicts'].append(dict(kind='pulse',case=k,t=0,**item))
    analysis['pulses']=records
    return analysis


def overview(data):
    limited={k:v for k,v in data.items()if k not in ('forced','memory','implicit_initial','conflicts','banks','sampled_edges','history_points')}
    edges=data.get('sampled_edges',[])
    limited.update(sampled_edges=len(edges),single_tick=sum(q['through']-q['after']==1 for q in edges))
    limited['banks']=[dict(id=q['id'],missing=q['missing'],variants=len(q['variants']),selected=q['selected'],
                          first_rejections=[x for x in q['variants']if not x['eligible']][:3])for q in data.get('banks',[])]
    limited.update(conflicts=data.get('conflicts',[])[:12],conflict_count=len(data.get('conflicts',[])),
        explicit_expectations=len(data.get('forced',{})),
        both_levels=sum(len(x)==2 for x in data.get('forced',{}).values()),
        requires_history=[r['signal']for r in data.get('memory',[])],
        unspecified_start=data.get('implicit_initial',[]))
    return limited


def inspect(name,revision=None,scope='expectations'):
    ensure(scope in ('expectations','hardware','initial','all'),'Область предварительной проверки')
    from .panel import state
    from .panel_rules import join
    _,tag,it,dif,_=state(name,revision)
    if revision is not None:
        from .panel_regime import check_scope
        check_scope(name,it,'panel_preflight')
    ensure(it['kind'] in ('draft','assembly'),'Нужны формальные модули')
    from .panel_regime import project
    m=project(it,join(it,draft=True))
    if m['unresolved']:
        return dict(**tag,blocked=True,unresolved=m['unresolved'],drift=dif)
    from .panel import engine_hash
    from . import PLUGIN_VERSION
    from .panel_jobs import Run
    ver=engine_hash()
    run=Run(name,ver,tag['revision'],None) if scope!='expectations' else None
    out=dict(**tag,drift=dif,**overview(feasibility(m,run)),engine=ver,plugin_version=PLUGIN_VERSION)
    out.update(scope=scope,complete=False,reviewed=['expectations','pulse_limits','dc_bank'],
               missing=['hardware','initial','dynamics','balance','external_evidence','faults','replay'],
               manufacturing=False)
    if m.get('operating_scope'):
        out.update(operating_scope=m['operating_scope'],excluded=['faults','special'])
        out['missing'].remove('faults')
    if scope!='expectations' and not out['blocked']:
        from .panel_solve import solve_single
        out['branch']='base'
        try:
            checks=solve_single(it,run=run,screen=scope)
        except (ValueError, KeyError) as exc:
            out.update(blocked=True,stopped=['compiler'],failure_type=type(exc).__name__,
                       first_conflict=getattr(exc,'detail',None),reason=str(exc)[:900])
            return out
        finally:
            run.close()
            run.progress('finished')
            out['timings_s']=run.stats()['timings_s']
        checks['reviewed']=out['reviewed']+checks['reviewed']
        if checks['initial'] and checks['initial']['observed']:checks['reviewed'].append('initial')
        else:checks['missing'].insert(0,'initial')
        if not checks['hardware']:checks['missing'].insert(0,'hardware')
        out.update(**checks,blocked=not checks['eligible'])
        if m.get('operating_scope'):
            out['missing']=[k for k in out['missing'] if k not in ('faults','special')]
    return out
