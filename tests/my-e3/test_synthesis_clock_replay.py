from unittest import TestCase

import test_mcp
from engine.panel_clock_replay import ClockReplay, evaluate


def lifetime():
    m=dict(inputs={'S':{}},logic={'Y':dict(behavior='ton',expr='S',delay_ms=10)},order=['Y'])
    return ClockReplay(m,{'Y':8.5}),m


class ClockEvidence(TestCase):
    def test_strict_limit(self):
        def sample(w):
            q=dict(accepted=False,responded=True,alignment=[dict(start=5,request=True,stop=w)],
                   replay=dict(matched=True))
            return evaluate(q,20,150)
        self.assertFalse(sample(155)['valid'])
        self.assertTrue(sample(155.1)['valid'])
        self.assertFalse(sample(155.1)['nominal'])
        self.assertFalse(sample(None)['valid'])

    def test_independent_wakeup_observes_missing_edge(self):
        c,m=lifetime()
        c.observe(0,{'S':1},{'Y':0})
        c.observe(9,{},dict(Y=1))
        self.assertEqual(c.first['t'],8.5)
        self.assertFalse(c.result()['matched'])
        self.assertEqual(m['logic']['Y']['delay_ms'],10)

    def test_cancel_at_deadline(self):
        c,m=lifetime()
        c.observe(0,dict(S=1),dict(Y=0))
        c.observe(8.5,dict(S=0),dict(Y=0))
        self.assertTrue(c.result()['matched'])
        self.assertEqual(c.samples,2)
