from unittest import TestCase
import test_mcp
from engine.panel_pickup_search import envelope,loads,candidate


def label(n):
    return dict(id=str(n),ir=n,trip_a=1.3*n,no_trip_a=1.05*n,conventional_s=7200,series='A')


class PickupSearch(TestCase):
    def test_absent_interval_never_claims_type_coordination(self):
        s=envelope(label(60),label(50),49.)
        self.assertAlmostEqual(s['ceiling_a'],63/1.3,5)
        self.assertTrue(s['no_interval'])
        self.assertFalse(s['approval'])
        self.assertIsNone(envelope(label(60),dict(label(50),series='B'),49)['margin_a'])

    def test_retain_stress_rows_and_scale_the_other_stages(self):
        q=dict(id='X',label='F',candidate='356362',settings=dict(rated_amps=100,tol_pct=10,
               trip_a=80,neutral_a=80,tr_s=15,isd_a=320,tsd_s=.1,ii_a=640),
               amps=100,poles=4,curve='ETE',domain='AC415')
        p,s=candidate(q,75)
        self.assertFalse(p['errors'])
        self.assertEqual((s['isd_a'],s['ii_a'],s['neutral_a']),(300,600,75))
        self.assertEqual(q['settings']['trip_a'],80)
        frames=[dict(family='X',allowed=True,spare=False,phases=[[a,0,0,0]],peak=[a])for a in (60,70,76,91)]
        r=loads(frames,0,{'X'},q['settings'],s)[0]
        self.assertEqual((r['added'],r['exceeded'],r['first_added']),(1,2,2))
