import unittest,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'plugins/my-e3'))
from engine.panel_requests import compile_table,acknowledge,protocol_test


def row(a,b,c):
    return dict(permit=[True,True],request=[a,b],cap=c,allowed=True)


class Requests(unittest.TestCase):
    def test_lower_first_is_not_concurrent(self):
        w=compile_table([row(0,4,4),row(4,0,4),row(2,2,4),row(6,6,12)],.1)
        self.assertTrue(w['summary']['complete'])
        self.assertEqual(w['summary']['ambiguous'],1)
        self.assertEqual(w['summary']['transitions'],16)
        self.assertEqual(w['summary']['additional'],0)
        r=next(x for x in w['transitions'] if x['start']==[0.,4.] and x['target']==[4.,0.])
        self.assertEqual(r['order'],[2,1])
        self.assertEqual(r['peak_without_wait'],4)
        self.assertTrue(r['settle_before_rise'])
        self.assertTrue(protocol_test(w['transitions'])['model'])
        q=next(x for x in w['transitions'] if x['start']==[6.,6.] and x['target']==[2.,2.])
        self.assertEqual(q['initial_excess'],8)
        self.assertEqual(q['after_first'],4)
        self.assertFalse(q['approval'])

    def test_bad_data_or_missing_information(self):
        a=compile_table([row(0,.15,4),row(2,3,3),dict(row(1,0,1),permit=[False,True]),
                         dict(row(1,1,4),allowed=False),row(0,0,0)],.1)
        self.assertEqual(a['summary']['invalid'],4)
        self.assertFalse(a['summary']['complete'])
        self.assertFalse(compile_table([],0)['summary']['complete'])
        self.assertEqual(compile_table([row(0,.3,1),row(0,.4,1)],.1,1)['summary']['reason'],'pair_budget')

    def test_ack_bit_alone_has_no_credit(self):
        c=dict(id='next',value=[1,3])
        r=dict(enabled=True,link=True,valid=True,readback=[1,3],id='prior',upper=[1,3])
        self.assertEqual(acknowledge(c,r),'stale')
        self.assertEqual(acknowledge(c,dict(r,id='next',upper=[4,3])),'unsettled')
        self.assertEqual(acknowledge(c,dict(r,id='next',upper=[float('nan'),0])),'unknown')
        self.assertEqual(acknowledge(c,dict(r,id='next',link=False)),'inhibited')
        self.assertEqual(acknowledge(c,dict(r,id='next')),'observed')
