"""One unchanged test, two different boundary stimuli, no forced internal values."""
from copy import deepcopy
import unittest
import test_mcp
from engine.panel_examples import read
from engine.panel_rules import policy
from engine.panel_solve import solve
from engine.panel_histories import _first_fault
from engine.panel_association import exclusions
from engine.panel_reach import _change


class ReachTests(unittest.TestCase):
    def test_synthesized_input_does_not_replace_baseline(self):
        doc=read('staircase')
        case=dict(id='STAIRS',title='S',refs=['TASK'],
                  steps=[dict(t=0,set={'AUX_DC':True}),dict(t=5,set={'LOW':True,'HIGH':True})],
                  expect=[dict(t=0,expr='~LIGHT',until=10)])
        frozen=deepcopy(case)
        doc['compose']['modules'][1]['scenarios']=[case]
        intent=dict(profile='mixed-panel/1',kind='assembly',registry=doc['register'],
                    parents=[],embedded=True,modules=doc['compose']['modules'],
                    settings=policy(dict(synthesis={'reach_budget':10})))
        totals,_,data=solve(intent)
        self.assertEqual(frozen,case)
        self.assertTrue(data['scenarios'][0]['passed'])
        self.assertEqual(totals['interfaces_tested']['activation']['mismatches'],0)
        observed={e['source']for e in data['joins']if 'stimulus'in e}
        self.assertEqual(observed,{'LOW','HIGH','UNLIKE'})
        self.assertTrue(all(x['input']in {'LOW','HIGH'}for x in data['stimulus_tests']))
        self.assertTrue(any(not x['retained'] for x in data['stimulus_tests']))
        self.assertLessEqual(len(data['stimulus_tests']),10)

    def test_conflicting_indications_have_exact_boundary(self):
        m=dict(inputs={n:dict(sensing='SW',observe='position_'+n)for n in ('I','Z','II')})
        trace=[dict(t=0,delta={'I':1}),dict(t=2,delta={'I':0,'Z':1}),dict(t=5,delta={'II':1})]
        self.assertEqual(_first_fault(dict(trace=trace),list(exclusions(m))),5)
        self.assertIsNone(_first_fault(dict(trace=trace[:2]),list(exclusions(m))))

    def test_one_input_only(self):
        a=dict(steps=[dict(t=0,set={'A':True,'B':False})],expect=[dict(t=3,expr='A')])
        b=_change(a,'B',0,True)
        self.assertEqual(a['expect'],b['expect'])
        self.assertEqual(b['steps'][0]['set'],{'A':True,'B':True})
        self.assertFalse(a['steps'][0]['set']['B'])
