"""Dispatch of the reproducible panel pipeline. The emitted graph is never taken from an argument."""
from .panel_rules import join
from .panel_power import power,check_buses
def solve(it):
    m=join(it)
    b=power(m)
    poles=check_buses(m,b)
    from .panel_flow import audit
    flow=audit(m,b)
    complete=bool(poles)and all(t['passed']for t in poles)and all(a['ok']==a['total'] for a in flow['summary'].values())
    totals=dict(modules=len(m['modules']),services=len(m['duties']),automatic=len(m['logic']),poles=len(poles),passed=complete,
                scope='Заданные функции распределения · дискретная проводимость',manufacturing=False,flow=flow['summary'])
    results=dict(network=b,sections=poles,tree=b['choices'],modules=m['modules'],**{k:v for k,v in flow.items()if k!='summary'})
    proof={s:dict(method='section_poles',scope='Только связь 4P',tested=all(t['passed']for t in poles))
           for a in m['duties'].values()if a['class']=='tie' for s in a['refs']}
    if m['logic']:
        from .panel_control import control,constraints
        ctrl=control(m)
        properties=constraints(m,ctrl)
        complete=complete and all(x['passed'] for x in ctrl['local']+properties)and all(x['matched']for x in ctrl['receivers'])
        totals.update(passed=bool(complete),scope='Проводимость и логические условия · модель',relays=len(ctrl['relays']),
                      contacts=len(ctrl['contacts']),local=sum(x['rows']for x in ctrl['local']),properties=len(properties),
                      invalid=sum(not x['passed']for x in properties),interfaces=len(m['external']))
        results.update(**ctrl,properties=properties,logic=m['logic'],signals=m['inputs'],external=list(m['external'].values()),dependencies=m['arcs'])
        if 'share'in m['settings']['passes'] and any(t['class']=='ups_out'for t in m['duties'].values()):
            from .panel_physical import lower
            pack=lower(m,b,ctrl)
            from .panel_hardware import assign
            pack.update(assign(m,b,pack,ctrl))
            from .panel_cells import catalog
            pack.update(catalog(m,pack))
            totals['cells']=pack['cell_summary']
            totals['passed']=bool(totals['passed'] and totals['cells']['passed'])
            from .panel_replay import observed,Watch
            ctrl['_watch']=Watch(m)
            from .panel_wired import Compiled,conductor_check
            ctrl['_compiled']=Compiled(m,pack)
            totals['allocation']=pack['allocation']
            totals['relays']=pack['allocation']['repeaters']
            totals['contacts']=pack['allocation']['groups']
            results.update(pack)
            totals['physical']={'paths':len(pack['circuits']),'contacts':len(pack['wire_contacts']),'checks':len(pack['wire_proof']),
                'bad':sum(not t['passed']for t in pack['wire_proof']),'shared':len(pack['shared_lamps'])}
            totals['passed']=bool(totals['passed']and not totals['physical']['bad']and all(q['passed']for q in pack['shared_lamps']))
        from .panel_sequence import run_all
        results.update(run_all(m,ctrl))
        totals.update(scenarios=len(results['scenarios']),checks=len(results['states']),invalid_scenarios=sum(not d['passed']for d in results['scenarios']))
        totals['passed']=bool(totals['passed'] and not totals['invalid_scenarios'])
        from .panel_plant import experiments
        coupled=experiments(m,b,ctrl)
        if coupled:
            results.update(coupled);totals['rig']=coupled['bench_stats']
            totals['passed']=bool(totals['passed'] and all(q['passed'] for q in coupled['bench']))
    from .panel_electric import electric
    energy=electric(m,b)
    if energy:
        results.update(energy)
        totals['profiles']=energy['loading']
        totals['overload']=sum(x['over']for x in energy['loading']if x['base'])
        from .panel_dispatch import evaluate
        if m['logic']and '_watch'in ctrl:ctrl['_watch'].label='Лимит ЗУ'
        results.update(evaluate(m,b,ctrl if m['logic'] else {},energy))
        if 'dispatch_check'in results:
            totals['dispatch']=results['dispatch_check']
            totals['passed']=bool(totals['passed'] and not totals['dispatch']['failed']and all(t['passed']for t in results['dispatch_permit']))
    if m['logic'] and '_watch'in ctrl:
        results.update(observed(m,pack,ctrl['_watch']))
        totals['conduction']=results['conduction']
        totals['passed']=bool(totals['passed'] and not results['conduction']['violations'])
    from .panel_engineering import evaluate_constraints
    results.update(evaluate_constraints(m,b,results))
    if 'induction'in results:
        totals['sequence_invariants']=len(results['induction'])
        totals['passed']=bool(totals['passed'] and all(i['passed']for i in results['induction']+results['pulse_boundary']+results['earth']+results['insulated']))
    if 'induction'in results and 'conduction'in results:
        from .panel_reserve import reserve
        tuned=reserve(m,b,results,ctrl)
        results.update(tuned)
        if 'battery_selection'in tuned:
            totals['reserve']=tuned['battery_selection']
            totals['passed']=bool(totals['passed'] and totals['reserve']['passed'])
            if 'sized_summary'in tuned:
                totals['revised_profiles']=tuned['sized_summary']
                totals['passed']=bool(totals['passed'] and tuned['sized_dispatch_check']['failed']==0)
    if m['logic'] and '_compiled'in ctrl:
        results.update(conductor_check(m,pack,ctrl['_watch'],ctrl['_compiled']))
        totals['wiring']=results['global_contacts']
        totals['passed']=bool(totals['passed'] and totals['wiring']['passed'])
    if 'sized_dispatch'in results and m['obligations']and results.get('bench'):
        from .panel_audit import perform
        proof=perform(m,results);cov=results['coverage'];totals['coverage']=cov
        totals['passed']=bool(totals['passed']and not any(cov[k]for k in ('raised','unmatched','unused_inputs'))and cov['total']==cov['formal']and cov['inputs']==cov['input_exercised'])
        totals['scope']='Модель щита. Успех тестов означает совпадение с критерием, включая известные отказы.'
    from .panel_metrics import metrics
    results.update(metrics(m,results))
    if 'measured_windows'in results:
        w=results['measured_windows']
        totals['timing']=w
        totals['passed']=bool(totals['passed'] and not w['deviations']and not w['open_intervals']and w['diagnosed'])
    totals['release']={'model_tests_passed':totals['passed'],'physical_approval':False,
        'scope':'Проверки модели. Для выдачи нужны подтверждения по реальным аппаратам и внешним условиям.'}
    return totals,proof,results
def test(b,scenario):
    from .panel_sequence import simulate
    from .panel_rules import join
    from . import panel
    raw=panel.read(b['project'],b['revision'])[0]['intent']
    model=join(raw)
    if type(scenario)==str:scenario=model['scenarios'][scenario]
    assignments=dict(b['results'])
    if 'wire_contacts'in assignments:
        from .panel_wired import Compiled
        assignments['_compiled']=Compiled(model,assignments)
    return simulate(model,assignments,scenario)
