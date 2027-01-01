"""Black-box event tests. A pulse can cross the pickup bound AFTER STOP."""
from pathlib import Path
import unittest,sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'plugins/my-e3'))
from engine.panel_terminal_events import evaluate,study


def experiment(steps,end=60,mandatory=False):
    pole=dict(make=3,release=5)
    unit=dict(feed='drv',release_feed='drv',commands={'close':'run','open':'trip'},
              contacts={'close':pole,'open':pole},minimum_ms=12,duty='line')
    rule=dict(unit=unit,name='run',request='own',watch='stop',ms=12,contract='contract',
              decisions=[],reference='req',mapped=True,required=['A']if mandatory else [],cancellation=[])
    trace=[dict(t=t,delta=v)for t,v in steps]
    return rule,dict(id='A',trace=trace,duration=end,passed=True)


class TestEvents(unittest.TestCase):
    def test_threshold_and_tail(self):
        for cut,review,ms in ((10,False,12),(11,True,13),(16,False,18)):
            p,q=experiment([(0,dict(drv=1,run=1,own=1)),(cut,dict(run=0,trip=1,stop=1)),
                            (cut+1,dict(trip=0,stop=0))])
            row=evaluate(p,q)
            self.assertIn('open_unobserved',row['pending'])
            self.assertEqual(review,'threshold_after_stop'in row['pending'])
            self.assertEqual(row['events'][0]['visible_ms'],ms)
            self.assertFalse(row['approved'])
            self.assertEqual(row['stops'][0]['before_ms'],cut-3)

    def test_feedback_cannot_replace_continuity(self):
        p,q=experiment([(0,dict(run=1,drv=1,own=1,pos=1)),(10,dict(run=0))],mandatory=True)
        p['unit']['feedback']={'closed':'pos'}
        row=evaluate(p,q)
        self.assertIn('required_short',row['issues'])
        self.assertIn('feedback_before_motion',row['pending'])

    def test_retrigger_on_same_ticket(self):
        p,q=experiment([(0,dict(run=1,drv=1,own=1)),(20,dict(run=0)),(30,dict(run=1))])
        self.assertIn('retrigger',evaluate(p,q)['issues'])
        q['trace'][1]['delta']['own']=0
        q['trace'][2]['delta']['own']=1
        self.assertNotIn('retrigger',evaluate(p,q)['issues'])

    def test_horizon_not_zero(self):
        p,q=experiment([(0,dict(run=1,drv=1,own=1))],10,True)
        row=evaluate(p,q)
        self.assertIn('censored',row['pending'])
        self.assertNotIn('required_short',row['issues'])
        p['mapped']=False
        self.assertEqual(study([p],dict(scenarios=[q]))[0]['missing'],['A'])

    def test_no_added_breaks(self):
        p,q=experiment([(0,dict(run=1,drv=1,own=1)),(9,dict(drv=0)),(20,dict(drv=1))])
        self.assertIn('retrigger',evaluate(p,q)['issues'])

    def test_immediate_inhibit(self):
        p,q=experiment([(0,dict(run=1,drv=1,own=1,stop=1))])
        row=evaluate(p,q)
        self.assertIn('start_under_stop',row['issues'])
        self.assertIn('pickup_under_stop',row['issues'])
        self.assertIn('stop_ignored',row['issues'])
