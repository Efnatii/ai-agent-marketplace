from copy import deepcopy
import unittest

import test_mcp
from engine.panel_rescue import propose, observation, setpoints
from engine.formula import parse


def fixture():
    m=dict(inputs={'SHUT':dict(observe='closed',sensing='S',contact_resource='LEFT'),
                   'CLEAR':dict(observe='open',sensing='S',contact_resource='RIGHT'),
                   'U':{},'READY':{}},
        logic={'REQUEST':dict(expr='SHUT & READY'),
               'DELAY':dict(expr='REQUEST',behavior='ton',supply='U',refs=['R']),
               'OFF':dict(expr='AUX | DELAY',domain='DRY',role='trip',refs=['R'])},
        owners={'logic.DELAY':['X'],'logic.OFF':['X']},
        resources={'W':dict(limits=dict(ms=10,tolerance=.01,min_ms=0))})
    d=dict(timer_choices=[dict(signal='DELAY',article='W',device='W',
                       tests={'voltage':True,'mode':True},additional=2)],
           scenarios=[dict(id='CASE',passed=True,trace=[dict(t=0,delta={'U':1,'READY':1,'SHUT':1}),
                        dict(t=40,delta={'OFF':1})],
                        checks=[dict(t=18,passed=True,state={'OFF':False},expr='~OFF')])])
    r=dict(case='CASE',check_ms=45,baseline=True,common=['S'],source='SHUT',experiments=[
        dict(shared=True,kind='part',lost=True),dict(shared=False,kind='timer',lost=True,id='DELAY')])
    return m,d,[dict(id='FAIL',kind='common_source',passed=False,result=r)]


class CutOptions(unittest.TestCase):
    def test_inferred_from_observation_only(self):
        m,d,q=fixture()
        copy=deepcopy([m,d,q])
        alt,=propose(m,d,q)
        self.assertEqual((alt['condition'],alt['lower_exclusive'],alt['upper_inclusive']),('READY & ~CLEAR',18,45))
        self.assertEqual(alt['alternatives'][0]['nominal_ms'],30)
        self.assertFalse(alt['applied'] or alt['approved'])
        self.assertEqual([m,d,q],copy)
        self.assertEqual(alt['experiment']['logic']['OFF']['refs'],['R'])
        m['inputs']['CLEAR']['contact_resource']='LEFT'
        self.assertEqual(propose(m,d,q),[])

    def test_drop_restarts_the_clock(self):
        m,d,q=fixture()
        case=d['scenarios'][0]
        case['trace'][1:1]=[dict(t=20,delta={'READY':False}),dict(t=35,delta={'READY':True})]
        sample=observation(case,parse('READY & ~CLEAR'),'U','OFF',45)
        self.assertEqual(sample['inclusive_ms'],10)
        self.assertEqual(setpoints(m,d['timer_choices'],0,10),[])
