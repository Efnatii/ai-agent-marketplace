from unittest import TestCase
import test_mcp
from engine.panel_clock_pair import optimum


class PairedSetting(TestCase):
    def setUp(self):
        self.plan=dict(lower_exclusive=90,upper_inclusive=130,clock='A',actual=dict(signal='B'),
                       coordination=dict(measured_min_ms=6))
        self.model=dict(resources=dict(T=dict(limits=dict(ms=10,tolerance=0)),U=dict(limits=dict(ms=1,tolerance=0))))
        self.d=dict(timer_choices=[dict(signal=k,device=s,additional=width,nominal=120,chosen=True,eligible=True,mode='ton')
                for k,s,width in [('A','T',3),('B','U',7)]],
                clock_windows=[dict(signal='A',exclusive_min_ms=119,inclusive_max_ms=120,
                                    marks=[dict(elapsed_ms=119,expected=False)])])

    def test_exact_on_two_grids_with_a_frozen_conflict(self):
        r=optimum(self.model,self.d,self.plan)
        target=max(min(x-3-90,130-x-3,y-7-90,130-y-7,y-7+6-x-3)
                  for x in range(90,131,10) for y in range(x+1,131))
        self.assertEqual(target,r['margin_ms'])
        self.assertEqual(0,r['primary_setting']['nominal_ms']%10)
        self.assertTrue(r['primary_setting']['conflicts'])
        self.assertFalse(r['primary_setting']['observed_fit'])
        self.assertFalse(r['eligible_for_adoption'])
        self.assertEqual(120,self.d['timer_choices'][0]['nominal'])

    def test_fractional_tolerance_objective_is_maximal_with_an_open_lower_bound(self):
        from engine.panel_cells import timing_bounds
        self.model['resources']['U']['limits'].update(tolerance=0.00005)
        self.model['resources']['T']['limits'].update(tolerance=0.0005,**{'range':0.0005})
        def bounds(k,v,delay):
            return timing_bounds(self.model['resources'][k]['limits'],v,delay)[1:]
        values=[]
        for a in range(90,131,10):
            x,y=bounds('T',a,3)
            for b in range(a+1,131):
                l,h=bounds('U',b,7)
                values.append(min(x-90,130-y,l-90,130-h,l+6-y))
        r=optimum(self.model,self.d,self.plan)
        self.assertAlmostEqual(max(values),r['margin_ms'],6)

    def test_scan_detects_only_continuous_demand_including_terminal_silence(self):
        from engine.panel_clock_pair import exposures
        m=dict(inputs={'S':{}},logic={'T':dict(expr='S')})
        cases=[dict(id='LONG',duration=30,trace=[dict(t=20,delta={'S':1})]),
               dict(id='PULSE',duration=31,trace=[dict(t=i,delta={'S':v})
                    for i,v in ((10,True),(19,False),(24,True))]),
               dict(id='EXACT',duration=40,trace=[dict(t=15,delta={'S':1}),dict(t=25,delta={'S':0})])]
        self.assertEqual(list(exposures(m,dict(scenarios=cases),{'T':10})),[('LONG',['T']),('EXACT',['T'])])

    def test_impossible_window_and_unknown_motion(self):
        self.plan['upper_inclusive']=103
        self.assertIsNone(optimum(self.model,self.d,self.plan))
        self.plan['upper_inclusive']=130
        self.plan['coordination']={}
        self.assertIsNone(optimum(self.model,self.d,self.plan))
