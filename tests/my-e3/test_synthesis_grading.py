from unittest import TestCase
from copy import deepcopy

import test_mcp
from engine.panel_grading import study,plate,intervals,schedule


def branch(name,tsd,isd=6,ii=9):
    return dict(id=name,label='F'+name,amps=100,trip=70,domain='AC415',poles=4,curve='ETE',
                candidate='356362',settings=dict(trip_a=70,rated_amps=100,tr_s=30,tsd_s=tsd,
                isd_a=70*isd,ii_a=70*ii,tol_pct=10))


class GradingTests(TestCase):
    def test_nominal_delay_is_not_a_guaranteed_gap(self):
        a,b=branch('A',.4),branch('B',.3)
        seq={x['id']:plate(x)for x in (a,b)}
        old=deepcopy(seq)
        plan=schedule(seq,[dict(up='A',down='B')])
        self.assertEqual(-5,plan['current_ms'])
        self.assertEqual('ordered',plan['state'])
        self.assertGreater(plan['proposed_ms'],0)
        self.assertFalse(plan['applied'])
        self.assertEqual(seq,old)
        rows=list(intervals(seq['A'],seq['B']))
        self.assertEqual(rows[-1]['status'],'overlap')
        self.assertIsNone(rows[-1]['max_a'])

    def test_one_reference_point_is_not_a_fault_study(self):
        a,b=branch('A',.2,6,12),branch('B',.1,3,7)
        b['settings']['tr_s']=15
        model={'measures':{'N':dict(values=dict(FAULT_KA=9,FAULT_S=1,VL=415),refs=['SRC']),
                           'OTHER':dict(values=dict(FAULT_KA=3,FAULT_S=1,VL=240),refs=['SRC2'])}}
        case=study(model,{'devices':[a,b]},[dict(first='A',last='B',paths=[{'radial':True}])])
        item=case['pairs'][0]
        self.assertEqual(item['short_delta_ms'],40)
        self.assertEqual(item['common_point']['delta_ms'],10500)
        self.assertEqual(len(item['reference_tests']),1)
        self.assertTrue(item['reference_tests'][0]['all_instant'])
        self.assertFalse(item['reference_tests'][0]['location_verified'])
        self.assertFalse(item['approval'])
        self.assertTrue(item['disputed'])
        self.assertEqual(case['schedule']['changes'],{})

    def test_incompatible_article_is_not_profiled(self):
        a,b=branch('A',.3),branch('B',.1)
        a['settings']['trip_a']=64
        b['candidate']='UNKNOWN'
        case=study({},dict(devices=[a,b]),[dict(first='A',last='B')])
        self.assertEqual(case['unsupported'],['A'])
        self.assertFalse(case['pairs'])
        self.assertIsNone(case['schedule'])
        self.assertEqual(case['unmodelled'],1)
