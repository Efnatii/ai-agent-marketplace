from unittest import TestCase

import test_mcp
from engine.panel_examples import read
from engine.panel_faults import Failure
from engine.panel_rules import policy
from engine.panel_solve import solve


def fixture(limit=10):
    doc=read('staircase')
    m=doc['compose']['modules'][1]
    for name,position in [('LOW','closed'),('HIGH','open')]:
        m['inputs'][name].update(sensing='CONTROL_FEED',observe=position,kind='feedback',
                                 contact_capacity=dict(co=3),source='TASK')
    m['logic']['UNLIKE']['expr']='LOW & ~HIGH'
    m['scenarios']=[dict(id='STATE',title='S',refs=['TASK'],
        steps=[dict(t=0,set={'AUX_DC':True}),dict(t=9,set={'LOW':True})],
        expect=[dict(t=8,expr='~LIGHT'),dict(t=9,expr='LIGHT')])]
    return dict(profile='mixed-panel/1',kind='assembly',registry=doc['register'],parents=[],
                embedded=True,modules=doc['compose']['modules'],settings=policy(dict(synthesis={'reach_budget':limit})))


class Indication(TestCase):
    def test_only_a_fault_can_isolate_this_signal(self):
        totals,_,data=solve(fixture())
        summary=totals['interfaces_tested']['fault_comparison']
        self.assertEqual((summary['mismatch'],summary['verified']),(0,1))
        case,=data['feedback_faults']
        self.assertEqual((case['input'],case['opposite']),('HIGH',['LOW']))
        self.assertEqual(case['changed'],{'UNLIKE':[1,0],'LIGHT':[1,0]})
        self.assertTrue(data['scenarios'][0]['passed'])
        self.assertFalse(case['approved'])
        self.assertFalse(data['joins'][case['confirmed'][0]]['demonstrated'])

    def test_stuck_sensor_and_jammed_mechanism_have_different_scopes(self):
        class Receiver:
            def observe_failure(self,positions,drivers,levels=None):
                self.value=positions,levels
        pack={'wire_contacts':[dict(id=str(n),owner='M'+str(n),group_no=1,drive='SW',released_input=n==1)
                               for n in range(2)],'coils':[],'input_demand':[dict(signal='SW')]}
        backend=Receiver()
        Failure(pack,1,'SW','input','active')(1,{},backend)
        self.assertEqual(backend.value,({'0':True,'1':False},{'SW':True}))
        Failure(pack,1,'1','group','active')(1,{},backend)
        self.assertEqual(backend.value,({'1':True},None))

    def test_disabled_budget_keeps_unproved_state(self):
        totals,_,data=solve(fixture(0))
        self.assertNotIn('feedback_faults',data)
        self.assertFalse(next(r for r in data['joins']if r['source']=='HIGH')['demonstrated'])
