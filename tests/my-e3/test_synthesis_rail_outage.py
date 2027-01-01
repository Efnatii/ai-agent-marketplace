from unittest import TestCase
from copy import deepcopy
import test_mcp

from engine.panel_rail_outage import effect,gaps,plan


class ActiveRailOutage(TestCase):
    link=dict(source='P',sink='C',context=['X'],roles=['supply'],requires_history=True,demonstrated=False)
    base=dict(id='run',duration=20,passed=True,uncertain=[],equivalents=True,
              trace=[dict(t=0,delta=dict(P=1,C=1,X=1))])

    def test_recoveries_are_measured_after_an_actual_falling_edge(self):
        a=dict(steps=[dict(t=0,set=dict(P=False)),dict(t=2,set=dict(P=True)),
                      dict(t=5,set=dict(P=False)),dict(t=6,set=dict(P=False)),dict(t=8,set=dict(P=True))])
        m=dict(inputs=dict(P=dict(default=False)),scenarios={'x':a,'plant':dict(a,field={})})
        self.assertEqual(gaps(m,{'P'}),{'P':{3:dict(case='x',at=5,back=8)}})

    def test_a_lost_latch_is_not_an_isolated_witness_if_its_permissive_falls(self):
        trace=dict(trace=self.base['trace']+[dict(t=2,delta=dict(P=0,C=0,X=0)),
                                              dict(t=5,delta=dict(P=1,X=1))])
        v=effect(self.base,trace,self.link,2,5)
        self.assertEqual((v['recovery'],v['also_changed'],v['isolated']),('lost',['X'],False))
        self.assertEqual(effect(self.base,trace,self.link,2,5,5)['recovery'],'excluded')

    def test_no_synthetic_recovery_or_stretched_history(self):
        m=dict(inputs=dict(P=dict(kind='supply')),scenarios={
            'run':dict(steps=[dict(t=0,set=dict(P=True))]),
            'other':dict(steps=[dict(t=0,set=dict(P=True)),dict(t=3,set=dict(P=False)),dict(t=60,set=dict(P=True))])},
            logic={},settings={},contracts=[],resources={})
        frozen=deepcopy(m)
        goals,needs,pool,_,_=plan(m,dict(joins=[self.link],scenarios=[self.base]))
        self.assertEqual(goals,{0:('P','C')})
        self.assertEqual(needs,{(0,57)})
        self.assertEqual(pool,{})
        self.assertEqual(m,frozen)
