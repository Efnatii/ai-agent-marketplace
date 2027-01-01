from unittest import TestCase
from itertools import product

import test_mcp
from engine.panel_examples import read
from engine.panel_rules import policy,join
from engine.panel_solve import solve
from engine.panel_wired import Compiled
from engine.panel_sequence import Runtime


class SealCircuits(TestCase):
    @classmethod
    def setUpClass(cls):
        v=read('pumps')
        settings=dict(synthesis=dict(goal='width',budget=64,technology=['self_hold']))
        case=dict(profile='mixed-panel/1',kind='assembly',registry=v['register'],register=None,
                  parents=[],embedded=True,modules=v['compose']['modules'],settings=policy(settings))
        cls.model=join(case)
        cls.summary,_,cls.data=solve(case)
        cls.row=next(c for c in cls.data['circuits'] if c.get('self_hold'))
        cls.pin=cls.row['holding_contact']
        cls.net=Compiled(cls.model,cls.data)

    def test_used_contact_has_its_own_real_coil(self):
        pin=self.net.parts[self.pin]
        coil=self.net.coils[pin['owner']]
        self.assertEqual(coil['start'],pin['right'])
        self.assertEqual(coil['start'],self.row['request'])
        self.assertEqual(coil['driver'],pin['drive'])
        self.assertEqual((pin['mechanical'],pin['drive']),('no','NEXT_2'))
        self.assertEqual(len(pin['pins']),2)
        self.assertFalse(any(c['start']=='MEM.NEXT_2' for c in self.data['coils']))
        self.assertTrue(self.summary['passed'] and self.data['global_contacts']['passed'])
        self.assertEqual(self.data['global_contacts']['wired_holds'],1)
        self.assertEqual(self.summary['conduction']['violations'],0)
        self.assertTrue(any(x.get('latch_trial',{}).get('assigned') for x in self.data['coil_motion']))

    def test_open_closed_power_and_reset_priority(self):
        self.net.observe_failure({})
        for rail,prior,call,first,second in product((False,True),repeat=5):
            state={n:False for n in self.model['order']}
            state.update(dict.fromkeys(self.model['inputs'],False))
            state.update(AUX_DC=rail,NEXT_2=prior,CALL=call,FB_1=first,FB_2=second)
            expected=rail and (call or not second) and (prior or (first and not call))
            self.assertEqual(self.net.conduct('NEXT_2','SET',state),expected,state)

    def test_real_fault_opens_holding_path_without_changing_request(self):
        graph=Compiled(self.model,self.data)
        ctl=dict(self.data,_compiled=graph)
        run=Runtime(self.model,ctl)
        run.sample(0,dict(AUX_DC=True,FB_1=True,FB_2=False,CALL=False))
        self.assertTrue(run.context['NEXT_2'])
        run.sample(1,dict(CALL=True,FB_1=False))
        self.assertTrue(run.context['NEXT_2'])
        graph.observe_failure({self.pin:False})
        run.sample(2,{})
        self.assertFalse(run.context['NEXT_2'])
        graph.observe_failure({})
        run.sample(3,{})
        self.assertFalse(run.context['NEXT_2'])

    def test_welded_holding_path_does_not_bypass_common_release(self):
        graph=Compiled(self.model,self.data)
        graph.observe_failure({self.pin:True})
        run=Runtime(self.model,dict(self.data,_compiled=graph))
        run.sample(0,dict(AUX_DC=True,CALL=False,FB_1=True,FB_2=True))
        self.assertFalse(run.context['NEXT_2'])
        run.sample(2,dict(FB_2=False,FB_1=False))
        # Detect a real counterexample: releasing the veto with a welded
        # holding contact can restart without a new request.
        self.assertTrue(run.context['NEXT_2'])
        run.sample(3,dict(AUX_DC=False))
        self.assertFalse(run.context['NEXT_2'])
