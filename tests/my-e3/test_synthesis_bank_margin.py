from unittest import TestCase
import test_mcp
from engine.panel_bank_margin import search,window,indication


def case(**params):
    return dict(dict(id='T',lost_units=1,initial=1,bus_intact=True,duration_s=10,
                recovery_s=5,ref='B'),**params)


class Backup(TestCase):
    def test_source_and_policy_are_independent(self):
        choices,gates=search(40,2,1,24,6,dict(ampacity=13,watts=240),5,
                            [case(),case(initial=0),case(bus_intact=False),case(initial=.5)],3,8)
        self.assertTrue(choices[2]['within_policy'])
        self.assertFalse(choices[3]['within_policy'])
        self.assertTrue(choices[3]['within_source'])
        self.assertFalse(choices[4]['within_source'])
        self.assertEqual([r['required']for r in gates],[4,None,None,6])
        self.assertEqual([r['limitation']for r in gates],['charge_limit','empty','topology','source'])

    def test_exact_energy_and_recovery(self):
        self.assertTrue(window(case(),4,40,3)['energy_without_recovery'])
        self.assertEqual(window(case(),5,40,3)['required_recovery_w'],4)
        self.assertIsNone(window(case(recovery_s=0),5,40,3)['required_recovery_w'])
        self.assertEqual(window(case(initial=.1),5,40,7)['obstacle'],'first_interval')

    def test_open_wire_can_look_full(self):
        v=indication(3,42,80,dict(open_wire_indistinguishable=True,states=[],warning=42,
                                 ambient_c=44),dict(charging='A',common='B'))
        self.assertEqual(v['smallest_single_fault'],3)
        self.assertFalse(any(t['observation_sufficient']for t in v['votes']))
        self.assertFalse(v['votes'][-1]['possible'])
