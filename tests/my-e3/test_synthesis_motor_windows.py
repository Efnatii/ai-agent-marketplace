from unittest import TestCase
import test_mcp
from engine.panel_motor_windows import constrain,verify,targets


def pulse(t,width,close=None,horizon=2200,cut=None,label='A'):
    return dict(case=label,begin=t,end=t+width,cut=bool(cut is not None and cut==t+width),
                state='closed',power_end=cut,horizon=horizon,next_close=close,cause='short_open')


class Dwell(TestCase):
    def test_limit_with_next_close(self):
        cases=[pulse(20,13,label='J'),pulse(50,550,649)]
        bounds=constrain(cases,150)
        self.assertFalse(bounds['off_delay']['feasible'])
        self.assertEqual(bounds['off_delay']['lower']['lower'],138)
        self.assertEqual(bounds['off_delay']['upper']['upper'],49)
        self.assertTrue(bounds['floor']['feasible'])
        self.assertEqual(bounds['floor']['lower']['lower'],151)
        self.assertEqual(verify(cases,'floor',151,150)['min_gap'],49)
        self.assertEqual(verify(cases,'off_delay',138,150)['min_gap'],-89)
        self.assertEqual(verify(cases,'floor',150,150)['results']['short'],1)

    def test_source_loss_and_partial_events_are_not_recovered(self):
        cases=[pulse(0,40,cut=50),pulse(15,35,horizon=85,label='B')]
        probe=verify(cases,'floor',170,150)
        self.assertEqual(probe['results']['unobserved'],1)
        self.assertEqual(probe['results']['supply_lost'],1)
        self.assertNotIn('closed_longer',probe['results'])

    def test_overlapping_starts_do_not_count_twice(self):
        cases=[pulse(0,120),pulse(150,45)]
        self.assertEqual(verify(cases,'floor',151,150)['results']['overlap'],1)
        self.assertEqual(verify(cases,'floor',151,150)['results']['closed_longer'],1)
        cases[1]['next_close']=301
        self.assertEqual(verify(cases,'floor',151,150)['results']['coincident'],1)

    def test_no_new_pulse_for_unobserved_pickup(self):
        self.assertEqual(list(targets(dict(events=[dict(case='A',observations=[])]),{},'U')),[])
