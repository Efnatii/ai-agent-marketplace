from unittest import TestCase
import test_mcp
from engine.panel_reserve_witness import _observe


def wave(on,actual,at=10):
    return dict(id='P',duration=15,trace=[dict(t=at,delta=dict(RES=on,LOAD=actual))])


class EndEffect(TestCase):
    def test_existing_receiver_rejects_an_early_pulse(self):
        r=_observe(wave(0,0),wave(1,1),'RES',10,10,'~LOAD',False)
        self.assertTrue(r['observed'])
        self.assertEqual(['LOAD'],r['affected'])
        self.assertNotEqual(*r['trace_digests'])

    def test_lost_action_must_change_an_independent_end(self):
        ok=wave(1,1)
        self.assertTrue(_observe(ok,wave(0,0),'RES',10,12,'LOAD',True)['observed'])
        self.assertFalse(_observe(ok,wave(0,1),'RES',10,12,'LOAD',True)['observed'])
        self.assertFalse(_observe(ok,wave(0,1),'RES',10,12,'RES',True)['observed'])
        self.assertFalse(_observe(ok,dict(wave(0,0),uncertain=True),'RES',10,12,'LOAD',True)['observed'])
        self.assertFalse(_observe(ok,wave(1,0),'RES',10,12,'LOAD',True)['observed'])
