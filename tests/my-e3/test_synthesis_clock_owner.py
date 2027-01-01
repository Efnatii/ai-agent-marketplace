from copy import deepcopy
from unittest import TestCase
import test_mcp
from engine.common import digest
from engine import panel_clock_acceptance as clocks
from engine import panel_authority as auth


class TimingRule(TestCase):
    def setUp(self):
        self.rule=dict(signals=['PRIMARY','SECOND'],start=10,after=15,by=20,
                       previous=dict(t=19,expr='~PRIMARY'),decision='d')
        self.activity=[dict(t=10,delta={}),dict(t=15,delta={}),dict(t=16,delta=dict(PRIMARY=True)),
                       dict(t=20,delta=dict(SECOND=True))]

    def test_inclusive_upper_and_separate_historical_conflict(self):
        report=clocks.observation(self.rule,self.activity)
        self.assertTrue(report['passed'])
        self.assertFalse(report['previous']['passed'])
        self.assertTrue(report['previous']['comparison_only'])
        self.assertEqual([[6],[10]],[r['elapsed_ms'] for r in report['commands']])

    def test_early_drop_late_and_repeated_pulses_fail(self):
        for t in (15,14,20.01):
            seq=[dict(t=t,delta=dict(PRIMARY=True)),self.activity[-1]]
            self.assertFalse(clocks.observation(self.rule,sorted(seq,key=lambda x:x['t']))['passed'])
        seq=self.activity[:-1]+[dict(t=17,delta=dict(PRIMARY=False)),dict(t=18,delta=dict(PRIMARY=True))]
        self.assertFalse(clocks.observation(self.rule,seq+self.activity[-1:])['passed'])

    def test_agent_cannot_accept_edit_or_remove_reviewed_pair(self):
        mod=dict(id='M',logic=dict(PRIMARY=dict(expr='A',delay_ms=10),SECOND=dict(expr='B',delay_ms=10)))
        before=dict(kind='assembly',profile=auth.PROFILE,registry={},settings={},modules=[mod])
        after=deepcopy(before)
        after['modules'][0]['logic']['PRIMARY']['delay_ms']=6
        entry=dict(signals=self.rule['signals'],parent_digest=digest(before),result_digest=digest(after),
                   approval=False,scope=clocks.scope(after,self.rule['signals']))
        after['clock_log']=[entry]
        with self.assertRaises(ValueError):auth.guard(before,after)
        auth.guard(before,after,authority=auth.OWNER)
        with self.assertRaises(ValueError):auth.guard(after,before)
        more=deepcopy(after)
        more['modules'][0]['logic']['SECOND']['delay_ms']=15
        with self.assertRaises(ValueError):auth.guard(after,more)
        with self.assertRaises(ValueError):clocks.select('',None,None,None,None,None,None,None,None)

    def test_non_target_criteria_are_unchanged(self):
        q=dict(signals=self.rule['signals'],cases={'T':dict(start=10,previous=self.rule['previous'])},
               after_ms=5,by_ms=10,stamp='d')
        c=dict(expect=[dict(t=20,expr='PRIMARY'),self.rule['previous'],dict(t=12,expr='STOP')])
        m=dict(scenarios={'T':c})
        item=dict(modules=[dict(logic=dict(PRIMARY={},SECOND={}))],clock_log=[q])
        q['scope']=clocks.scope(item,q['signals'])
        clocks.bind(m,item)
        observed=m['scenarios']['T']['expect']
        self.assertNotIn(self.rule['previous'],observed)
        self.assertIn(self.rule['previous'],c['expect'])
        self.assertIn(dict(t=12,expr='STOP'),observed)
        self.assertIn(dict(t=20,expr='PRIMARY'),observed)
        self.assertIn(dict(t=15,expr='~SECOND'),observed)
