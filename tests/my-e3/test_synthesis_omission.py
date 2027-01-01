"""An early pulse can affect an actuator long after its button is released."""
from copy import deepcopy
import unittest
import test_mcp
from engine.panel_omission import plans
from engine.panel_witness import _compare
from engine.panel_reach import _change


def fixtures():
    step=[dict(t=10,set={'ARM':True}),dict(t=12,set={'ARM':False}),dict(t=650,set={'GATE':True})]
    m=dict(inputs={'ARM':{'kind':'button'},'GATE':{'kind':'telemetry'}},
           logic=dict(TOKEN={'expr':'ARM','behavior':'hold'},START={'expr':'TOKEN & GATE'}),
           scenarios={'OK':dict(steps=step)})
    trace=[dict(t=0,delta={}),dict(t=10,delta=dict(ARM=1,TOKEN=1)),
           dict(t=12,delta=dict(ARM=0)),dict(t=650,delta=dict(GATE=1,START=1))]
    obs=dict(id='OK',trace=trace,passed=True,equivalents=True)
    gate=dict(source='TOKEN',sink='START',context=['GATE'],demonstrated=False,status='candidate')
    return m,dict(scenarios=[obs],joins=[gate])


class Omission(unittest.TestCase):
    def test_detect_only_a_completed_external_gesture(self):
        m,g=fixtures()
        original=deepcopy(m)
        self.assertEqual(plans(m,g),{('OK',10,'ARM'):{0}})
        trial=_change(m['scenarios']['OK'],'ARM',10,False)
        self.assertNotEqual(trial,m['scenarios']['OK'])
        self.assertEqual(original,m)
        m['inputs']['ARM']['kind']='derived'
        self.assertEqual(plans(m,g),{})
        m,g=fixtures()
        g['scenarios'][0]['trace'][2]['delta']={}
        self.assertFalse(plans(m,g))

    def test_whole_prefix_guard(self):
        m,g=fixtures()
        ref=g['scenarios'][0]
        alt=dict(id='miss',trace=[dict(t=0,delta={}),dict(t=650,delta=dict(GATE=1))],
                 checks=[],passed=False)
        def compare():return _compare(ref,alt,[(0,g['joins'][0])],'ARM',10)
        self.assertEqual(compare()[0]['delay_ms'],640)
        alt['trace'][1:1]=[dict(t=11,delta=dict(GATE=1)),dict(t=14,delta=dict(GATE=0))]
        self.assertFalse(compare())
