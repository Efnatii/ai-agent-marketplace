from unittest import TestCase
from unittest.mock import patch
import test_mcp
from engine.panel_reserve_corners import settings,assess


class TimingStudy(TestCase):
    def setUp(self):
        chosen=dict(signal='AUX',device='T',article='A',nominal=50,lower=42,upper=58,chosen=True)
        self.plan=dict(applied=True,actual=dict(signal='AUX',device='T'),clock='MAIN',receiver='CUT',
                       windows=[dict(id='L'),dict(id='R')],lower_exclusive=30,upper_inclusive=50,
                       alternatives=[dict(device='U',article='B',typed=True,nominal_ms=41,earliest_ms=40,latest_ms=42),
                                     dict(device='T',article='A',typed=True,nominal_ms=40,earliest_ms=32,latest_ms=48)])
        self.data=dict(timer_choices=[chosen],timed_proposals=[self.plan])

    def test_only_same_technology_and_no_setting_write(self):
        rows=settings(self.data,self.plan)
        self.assertEqual([50,40],[r['nominal_ms'] for r in rows])
        self.assertEqual(50,self.data['timer_choices'][0]['nominal'])
        self.plan['alternatives'][1]['earliest_ms']=30
        self.assertEqual(1,len(settings(self.data,self.plan)))

    def test_neither_a_hypothesis_nor_an_unassigned_device_proves_a_physical_route(self):
        self.plan['applied']=False
        self.assertFalse(settings(self.data,self.plan))
        self.plan['applied']=True
        self.data['timer_choices'][0]['chosen']=False
        self.assertFalse(settings(self.data,self.plan))

    @patch('engine.panel_reserve_corners._open',return_value=dict(passed=True))
    def test_one_side_never_certifies_an_unseen_second_direction(self,fake):
        self.data['reserve_witness']=[dict(signal='AUX',primary='MAIN',receiver='CUT',test='L',detected=True)]
        for row in assess({},self.data):
            self.assertFalse(row['covered'])
            self.assertIsNone(row['separation'])
            self.assertFalse(row['approval'])
