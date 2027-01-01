from unittest import TestCase

import test_mcp
from engine.panel_clock_windows import observations,witness,coordination
from engine.panel_rescue import propose
from test_synthesis_rescue import fixture


class TimeCohesion(TestCase):
    def test_interrupted_drive_and_masked_terms(self):
        points=[dict(t=20,expr='~T'),dict(t=21,expr='T'),dict(t=19,expr='T | B'),
                dict(t=17,until=18,expr='~T')]
        run=dict(id='START',passed=True,trace=[dict(t=0,delta={'V':1,'B':1,'X':1}),
                dict(t=8,delta={'V':0}),dict(t=11,delta={'V':1}),dict(t=21,delta={'T':1})],
                checks=[dict(p,passed=True,state=dict(T=p['t']==21,B=True))for p in points])
        m=dict(logic={'T':dict(expr='X',supply='V',delay_ms=10,behavior='ton')},
               scenarios={'START':dict(expect=points)})
        z,=observations(m,dict(scenarios=[run],timer_choices=[
                    dict(signal='T',chosen=True,lower=9,upper=11,article='a')]))
        self.assertEqual((9,10,2),(z['exclusive_min_ms'],z['inclusive_max_ms'],z['checks']))
        self.assertTrue(z['spread_too_wide'])
        self.assertFalse(z['fits'])
        run['checks']=[dict(t=19,expr='T | B',state={'T':False,'B':True},passed=True)]
        self.assertFalse(observations(m,dict(scenarios=[run])))

    def test_break_before_named_timer_is_visible(self):
        cells=[dict(t=10,observed=False,both_coils_released=False),
               dict(t=38,observed=False,both_coils_released=True),
               dict(t=42,observed=True,both_coils_released=True)]
        events=[dict(begin=10,end=42)]
        r=witness(cells,events,'DELAY')
        self.assertFalse(r['named_before_open'])
        self.assertIsNone(witness(cells,events*2,'DELAY'))
        m,d,q=fixture()
        d['timer_choices'][0].update(chosen=True,upper=46)
        d['bench']=[dict(id='TEST',clock_witness=r)]
        s,=propose(m,d,q)
        self.assertEqual((42,45),(s['coordination']['required_after_ms'],s['coordination']['required_by_ms']))
        self.assertTrue(s['alternatives'])
        self.assertFalse(s['coordinated'])
        self.assertIsNone(s['experiment'])
        note=coordination(d,'DELAY',dict(earliest_ms=41,latest_ms=44),18,45)
        self.assertFalse(note['fits'] or note['guaranteed'])
        self.assertEqual(note['missed_peer'],['TEST'])
        self.assertEqual(note['margin_to_peer_ms'],-1)
