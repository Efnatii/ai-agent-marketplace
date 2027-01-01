from unittest import TestCase
import test_mcp
from engine.panel_alias import words
from engine.panel_supervised import common_faults,devices,predict


class InputVisibility(TestCase):
    def test_one_weld_does_not_hide_other_observations_or_history(self):
        trial=dict(trace=[dict(t=0,delta={'A':1}),dict(t=9,delta={'A':0,'B':1}),dict(t=10,delta={'B':0})])
        ok=dict(trace=[dict(t=0,delta={'A':1})])
        keys=['A','B']
        self.assertEqual(words(trial,keys,8),words(ok,keys,8))
        self.assertNotEqual(words(trial,keys,10,('A',9)),words(ok,keys,10))
        self.assertEqual(words(trial,['A'],10,('A',9)),words(ok,['A'],10))
        self.assertNotEqual(words(trial,['A'],10),words(ok,['A'],10))

    def test_dc_margins_and_limit(self):
        card=devices()[0]
        v=predict(card,1500,10000)
        self.assertEqual([z['ma'] for z in v['states'][:4]],[3.2,.64,0.,8.])
        self.assertTrue(v['separated_nominally'])
        self.assertIn('stuck_closed',v['collision'])
        self.assertFalse(v['weld_visible'])
        self.assertFalse(predict(card,1500,10000,400)['separated_nominally'])
        with self.assertRaises(ValueError):predict(card,50,10000)

    def test_no_downstream_doubling_repairs_a_missing_input_bit(self):
        data={(r['channels'],r['method'],r['issue']):r['released'] for r in common_faults()}
        self.assertFalse(data[1,'end_of_line','first_contact_stuck'])
        self.assertTrue(data[2,'end_of_line','first_contact_stuck'])
        self.assertTrue(data[1,'end_of_line','pair_shorted'])
        self.assertFalse(data[2,'plain','pair_shorted'])
        self.assertFalse(data[2,'end_of_line','shared_origin_stuck'])
        self.assertFalse(data[2,'end_of_line','output_weld'])
