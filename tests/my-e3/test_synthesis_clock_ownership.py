from unittest import TestCase

import test_mcp
from engine.panel_arbitration import monitor
from engine.panel_order_windows import evaluate_case,conclude,report


def fixture():
    spec=dict(id='PRIOR',cases=['C'],stop='HALT',observe=['claim','competitor','started','denied','stop'],
              channels=[dict(request='A',eligible='READY',done='POS',command='UP'),
                        dict(request='B',eligible='READY',done='END',command='DOWN')])
    sample=dict(id='C',duration=14,trace=[dict(t=0,delta=dict(READY=True)),dict(t=1,delta=dict(A=True,UP=True)),
                      dict(t=2,delta=dict(B=True)),dict(t=6.125,delta=dict(UP=False)),
                      dict(t=12,delta=dict(HALT=True))],equivalents=False,clock_replay=dict(matched=True))
    return spec,sample


class OrderClockTests(TestCase):
    def test_nominal_and_timed_sequence_remain_independent(self):
        spec,sample=fixture()
        self.assertIsNone(monitor(spec,sample)['passed'])
        row=evaluate_case(spec,sample)
        self.assertFalse(row['nominal'])
        self.assertTrue(row['result']['passed'])
        self.assertEqual('occupied',row['result']['blocked'][0]['reason'])
        result=conclude([spec],[row],{},{},{},{'UP':5.125})
        self.assertEqual(result['extra_cases'],[])
        summary=report([dict(source='UP',sink='POS',trials=[dict(basis='trial',ownership=result)])])
        self.assertEqual(summary['summary']['passed'],1)
        self.assertFalse(summary['summary']['approval'])

    def test_late_competitor_and_wrong_model_are_rejected(self):
        spec,sample=fixture()
        sample['trace'].insert(4,dict(t=9,delta=dict(DOWN=True)))
        self.assertFalse(evaluate_case(spec,sample)['result']['passed'])
        sample['trace'].pop(4)
        sample['clock_replay']['matched']=False
        self.assertFalse(evaluate_case(spec,sample)['result']['passed'])
        del sample['clock_replay']
        self.assertIsNone(evaluate_case(spec,sample)['result']['passed'])
