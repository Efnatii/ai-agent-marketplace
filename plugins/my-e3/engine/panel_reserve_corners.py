"""Causal timing probes for an implemented alternative on the same hardware.

Run the fastest device against the lower bound and the slowest device
against the upper bound with the primary disabled. A coupled profile, if
present, must additionally check the other path before mechanical separation.
A search point does not replace a project setpoint or an observation.
"""
from .common import digest
from .panel_sequence import simulate
from .panel_contracts import reading
from .panel_wired import Compiled
from .panel_common_source import levels


def settings(d,proposal):
    if not proposal.get('applied'):return []
    actual=proposal.get('actual') or {}
    chip=next((x for x in d.get('timer_choices',()) if x['signal']==actual.get('signal')
               and x['chosen'] and x['device']==actual.get('device')),None)
    if not chip or not chip.get('lower') or not chip.get('upper'):return []
    rows=[dict(kind='compiled',device=chip['device'],signal=chip['signal'],nominal_ms=chip['nominal'],
               earliest_ms=chip['lower'],latest_ms=chip['upper'])]
    for candidate in proposal.get('alternatives',()):
        if candidate['device']!=chip['device'] or candidate['nominal_ms']==chip['nominal']:continue
        if not candidate.get('typed') or candidate.get('article')!=chip.get('article'):continue
        if candidate['earliest_ms']<=proposal['lower_exclusive'] or candidate['latest_ms']>proposal['upper_inclusive']:continue
        rows.append(dict(kind='study',device=chip['device'],signal=chip['signal'],nominal_ms=candidate['nominal_ms'],
                         earliest_ms=candidate['earliest_ms'],latest_ms=candidate['latest_ms']))
        break
    return rows


def _open(m,d,witness,ms):
    k=witness['signal']
    early=witness['early']
    late=witness['absent']
    t0=witness['start_ms']
    probes=sorted({t0,early['at_ms'],late['at_ms'],late['until_ms']})
    ctrl={k:d[k] for k in ('receivers','contacts','actions')}
    ctrl.update(_compiled=Compiled(m,d),_hardware_time={k:ms},
                _lost_cell=(witness['primary'],t0),_probes=probes)
    out=simulate(m,ctrl,m['scenarios'][witness['case']])
    def at(q):
        return reading(out,q['expected'],q['at_ms'],q['until_ms'])[0]
    def level(q):
        return levels(out,[k],q['at_ms'])[k]
    a,b=at(early),at(late)
    x,y=level(early),level(late)
    return dict(case=out['id'],test=witness['test'],delay_ms=ms,low=a,high=b,early_state=x,late_state=y,
                passed=bool(not out.get('uncertain') and a is True and b is True and not x and y),
                trace_digest=digest(out['trace']))


def assess(m,d):
    from .profiles import plant
    rig=plant(m) if d.get('bench') else None
    rows=[]
    for proposal in d.get('timed_proposals',()):
        available=settings(d,proposal)
        if available and proposal.get('coordination'):
            from .panel_clock_pair import optimum,compare
            paired=optimum(m,d,proposal)
            if paired:
                paired['comparison']=compare(m,d,paired)
                available.append(paired)
        for slot in available:
            witnesses=[x for x in d.get('reserve_witness',()) if x['detected'] and x['signal']==slot['signal']
                       and x['primary']==proposal['clock'] and x['receiver']==proposal['receiver']
                       and x['test'] in {q['id'] for q in proposal['windows']}]
            if not witnesses:continue
            probes=[_open(m,d,r,ms) for r in witnesses for ms in sorted({slot['earliest_ms'],slot['latest_ms']})]
            coupled=rig.clock_corner(m,d,proposal,slot) if rig and proposal.get('coordination') else []
            planned=len(proposal['windows'])
            profiles=(proposal.get('coordination') or {}).get('samples',0)
            rows.append(dict(**slot,primary=proposal['clock'],fault_probes=probes,motion=coupled,
                coverage=dict(observed=len({x['test'] for x in witnesses}),expected=planned,profiles=profiles),
                covered=bool(len({x['test'] for x in witnesses})==planned and profiles and len(coupled)==profiles),
                deadline_met=all(x['passed'] for x in probes),
                separation=all(x['separated'] for x in coupled) if coupled else None,
                indication=all(x['indicated'] for x in coupled) if coupled else None,
                bench_passed=all(x['passed'] for x in coupled) if coupled else None,
                exhaustive=False,approval=False))
    return rows
