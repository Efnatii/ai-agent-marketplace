"""Counterexamples to simplistic history merging at the input of an interlock."""
import unittest
import test_mcp
from engine.panel_exclusion import analyse
from engine.panel_reach import _axes


def make():
    model=dict(inputs={'X':{},'Y':{},'STOP':{}},
        order=['CW','CCW','MOVE'],logic=dict(
        CW=dict(behavior='hold',expr='X',reset='Y | STOP'),
        CCW=dict(behavior='hold',expr='Y',reset='X | STOP',release_ms=100),
        MOVE=dict(expr='CW & ~CCW')))
    edge=dict(source='CCW',sink='MOVE',status='candidate',context=['CW'],requires_history=False,
              demonstrated=False,local_influence=True)
    return model,dict(joins=[edge])


class Exclusion(unittest.TestCase):
    def test_reciprocal_reset(self):
        m,g=make()
        proof=analyse(m,g)
        self.assertEqual(len(proof['certificates']),1)
        self.assertTrue(proof['certificates'][0]['inductive'])
        self.assertEqual(proof['blocked'][0]['paired'],['unsat'])
        self.assertEqual(len(_axes(m,g['joins'])[0]),1)
        g['joins'][0]['induction_barrier']=proof['blocked'][0]
        self.assertFalse(_axes(m,g['joins'])[0])
        self.assertFalse(g['joins'][0]['demonstrated'])

    def test_suppression_is_reversible(self):
        m,g=make()
        m['logic']['CW']['reset']='STOP'
        self.assertFalse(analyse(m,g)['blocked'])
        m,g=make()
        m['logic']['CW']['intent']='X | STOP'
        m['logic']['CCW']['expr']='Z'
        m['inputs']['Z']={}
        self.assertFalse(analyse(m,g)['blocked'])

    def test_conflicting_observation_must_stop_pruning(self):
        m,g=make()
        g['scenarios']=[dict(id='s',equivalents=True,trace=[dict(t=1,delta={'CW':1}),
            dict(t=2,delta={'CCW':1})])]
        r=analyse(m,g)
        self.assertEqual(r['failed'][0]['at'],2)
        self.assertFalse(r['blocked'])
        self.assertFalse(r['certificates'][0]['valid'])

    def test_reference_can_disprove_compiled_invariant(self):
        m,g=make()
        m['logic']['CW']['intent']='X | Z'
        m['inputs']['Z']={}
        r=analyse(m,g)
        self.assertFalse(r['certificates'])
        self.assertFalse(r['blocked'])
