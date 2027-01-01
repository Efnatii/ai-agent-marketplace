"""Cold reference-time screening is not a selectivity certificate."""
from pathlib import Path
import unittest,sys
from types import SimpleNamespace as NS
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'plugins/my-e3'))
from engine.panel_loaded_grading import reference,study
from engine.profiles.transfer.companions import flow,pairs


def device(key,a,t):
    return dict(id=key,article='X',reference_a=a*1.5,trip_a=a*1.3,short_a=[a*3,a*5],
                long_ms=[.9*t*1000,1.1*t*1000])


class Thermal(unittest.TestCase):
    def test_companion_can_reverse_the_order_without_changing_the_two_pickups(self):
        a=device('P',60,30)
        b=device('F',60,15)
        self.assertEqual(reference(a,b,0)['delta_ms'],10500)
        self.assertLess(reference(a,b,35)['delta_ms'],0)
        self.assertIsNone(reference(a,b,90)['delta_ms'])
        self.assertIsNone(reference(a,b,0)['accepted'])

    def test_supply_changes_and_radial_requirement(self):
        both=NS(A=True,B=True,TRANSFER=False,id=1)
        left=NS(A=True,B=False,TRANSFER=True,id=2)
        self.assertEqual(flow(both),((1,3),))
        self.assertIn((2,3),flow(left))
        branch=dict(source='C',receiver='H',first='C.B',last='H.B',settings_screen=True,
                    paths=[dict(radial=True,root=i,profile='from_L')for i in range(3)])
        p=NS(legs=['L','R','C','H'],grids=[both,left])
        self.assertEqual(list(pairs(p,[branch])),[(2,(2,3))])
        branch['paths'][0]['radial']=False
        self.assertFalse(pairs(p,[branch]))

    @patch('engine.panel_loaded_grading.profiles',return_value={
         'X':(dict(long_s=[15,30,60],long_tolerance_pct=10),{})})
    def test_pick_joint_delays_but_do_not_change_the_model(self,_):
        grade=dict(plates=[device('P',60,30),device('F',60,15)])
        x=study(grade,[dict(up='P',down='F',background_a=35,parallel_a=0,
                   base=True,scope='within')])
        self.assertEqual(x['nonpositive'],1)
        self.assertGreater(x['rows'][0]['directional']['delta_ms'],0)
        self.assertEqual(x['schedule']['considered'],9)
        self.assertEqual(x['schedule']['candidate']['seconds'],dict(P=60,F=15))
        self.assertEqual(grade['plates'][0]['long_ms'][0],27000)
        self.assertFalse(x['schedule']['applied'] or x['approval'])


if __name__=='__main__':unittest.main()
