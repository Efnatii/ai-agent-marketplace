from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'plugins/my-e3'))
from engine.panel_latch_trial import assessment,series


class LocalHolding(unittest.TestCase):
    def setUp(self):
        self.q=dict(signal='Y',kind='hold',ms=None,edge=True)

    def test_short_make_and_break_and_racing_edges(self):
        q=assessment(self.q,[],10,5)
        by={p['test']:p for p in q['tests']}
        self.assertEqual(by['short_start']['reason'],'missing_pickup')
        self.assertEqual(by['short_reset']['reason'],'retention')
        self.assertEqual(by['short_outage']['reason'],'retention')
        self.assertNotEqual(by['coincident']['physical'],by['coincident']['contact_last'])
        self.assertIsNone(by['long_outage']['reason'])
        self.assertFalse(q['assigned'] or q['physical_approval'])

    def test_do_not_extend_motion_past_record_and_do_not_discard_record_tail(self):
        row=dict(case='test',group='normal',changes=[[0,0,1,0,0,0],[1,1,1,1,0,1]])
        first=assessment(self.q,[row],8,5)
        self.assertEqual(first['counts']['unfinished'],1)
        row['end_ms']=11
        last=assessment(self.q,[row],8,5)
        self.assertEqual(last['counts'].get('unfinished',0),0)
        self.assertEqual(last['examples'],{})

    def test_hold_until_a_proper_cancel_and_fresh_trigger(self):
        history=[[0,0,1,0,0,0],[1,1,1,1,0,1],[20,2,1,1,1,1],
                 [26,3,1,1,0,1],[50,4,1,0,0,0],[51,5,1,1,0,1]]
        actual=series(self.q,history,10,5,80,contact_first=True)
        self.assertEqual(actual['position'],[[11,1],[25,0],[61,1]])
        self.assertFalse(actual['pending'])
