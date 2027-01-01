"""Detect an early or a missing output of a newly synthesised reserve.

Only the original end-effect assertions and their actual observation times
are used. A mutation proves sensitivity to the observation. It is not a
new requirement and never changes direct coverage or a decision of the owner.
"""
from .common import digest
from .formula import parse,names
from .panel_contracts import reading
from .panel_common_source import levels
from .panel_wired import Compiled
from .panel_sequence import simulate


def _case(model,d,case,probes,primary=None,mutation=None):
    ctrl={k:d[k] for k in ('receivers','contacts','actions')}
    ctrl.update(_compiled=Compiled(model,d),_probes=probes)
    if primary is not None:ctrl['_lost_cell']=primary
    if mutation is not None:ctrl['_timer_output_fault']=mutation
    return simulate(model,ctrl,case)


def _observe(out,other,k,at,until,expected,want):
    before,a=reading(out,expected,at,until)
    after,b=reading(other,expected,at,until)
    bit=levels(out,[k],at)[k]
    stuck=levels(other,[k],at)[k]
    signals=names(parse(expected))
    ordinary=levels(out,signals,at)
    mutant=levels(other,signals,at)
    valid=not (out.get('uncertain') or other.get('uncertain'))
    caught=bool(valid and before is True and after is False and bit==want and
                stuck!=want and k not in signals)
    return dict(observed=caught,at_ms=at,until_ms=until,expected=expected,output=bit,stuck=stuck,
                before=before,after=after,original=a,mutant=b,valid=valid,
                affected=sorted(k for k in signals if ordinary[k]!=mutant[k]),
                trace_digests=[digest(w['trace']) for w in (out,other)])


def reserve(it,m,d):
    original={r['id']:r for r in it.get('contracts',())}
    checked={r['id']:r for r in d.get('contract_results',())}
    rows=[]
    for proposal in d.get('timed_proposals',()):
        if not proposal.get('applied'):continue
        timer=(proposal.get('actual') or {}).get('signal')
        backup=proposal['clock']
        gate=proposal['receiver']
        if not timer or timer==backup:continue
        if not all(m['logic'].get(n,{}).get('behavior')=='ton' for n in (timer,backup)):continue
        if not all(any(c['signal']==n and c.get('ms') for c in d.get('cell_plan',())) for n in (timer,backup)):continue
        for w in proposal['windows']:
            cond=original.get(w['id'])
            test=checked.get(w['id'])
            if not (test and cond and not test.get('retired') and test.get('passed') is True and
                    cond.get('kind')=='common_source' and cond['case']==w['case'] and
                    cond['at_ms']==w['start'] and cond['at_check_ms']==w['end'] and
                    backup in cond['outputs'] and timer not in cond['outputs']):continue
            sources=test.get('result',{}).get('experiments',())
            if not any(z['kind']=='timer' and z['id']==backup and z['passed'] is True for z in sources):continue
            case=m['scenarios'][w['case']]
            beg,early,at=w['start'],w['early'],w['end']
            if early is None or not beg<=early<at:continue
            until=cond.get('until_ms',at)
            parts=[q['expr'] for q in case['expect'] if q['t']<=early<=q.get('until',q['t'])
                   and gate in names(parse(q['expr'])) and timer not in names(parse(q['expr']))]
            if not parts:continue
            normal=' & '.join('('+p+')' for p in parts)
            probes=sorted({beg,early,at,until})
            good=_case(m,d,case,probes)
            if not good['passed'] or not good['equivalents']:continue
            too_soon=_case(m,d,case,probes,mutation=(timer,early,True))
            primary=(backup,beg)
            loss=_case(m,d,case,probes,primary)
            absent=_case(m,d,case,probes,primary,(timer,beg,False))
            low=_observe(good,too_soon,timer,early,early,normal,False)
            high=_observe(loss,absent,timer,at,until,cond['must'],True)
            rows.append(dict(signal=timer,case=case['id'],test=cond['id'],source_digest=test.get('source_digest'),
                             stimulus=digest(case['steps']),primary=backup,start_ms=beg,receiver=gate,
                             early=low,absent=high,detected=low['observed'] and high['observed'],
                             kind='counterfactual',direct_expectation=False,approval=False))
    return rows
