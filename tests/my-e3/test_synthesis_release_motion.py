from unittest import TestCase
import test_mcp
from engine.panel_release_motion import Opener,catalogue,phases


def setup(profile=None):
    feed=dict(commands={'undervoltage_hold':'H'},timings={'open_ms':120},
              open_min_ms=40,kind='pulse')
    return Opener({'D':feed},profile)


class IndependentMotion(TestCase):
    def test_release_and_motor_keep_separate_clocks(self):
        y=setup()
        self.assertTrue(y.sample('D',10,False,True,True)['reference_only'])
        self.assertEqual(y.sample('D',30,True,True,True)['due'],130)
        self.assertEqual(y.sample('D',90,False,True,False)['due'],150)
        self.assertIsNone(y.sample('D',91,False,False,False))
        self.assertEqual(y.sample('D',101,True,True,False)['due'],221)
        self.assertEqual(y.sample('D',110,False,True,True)['due'],230)

    def test_loss_of_auxiliary_ac_does_not_disable_release(self):
        y=setup({'D':25})
        self.assertIsNone(y.sample('D',5,True,False,False))
        self.assertEqual(y.sample('D',8,False,False,True)['due'],33)
        self.assertEqual(y.sample('D',12,True,True,True)['mechanism'],'voltage')
        self.assertEqual(y.sample('D',19,True,True,False)['due'],132)

    def test_no_perpetual_command_for_an_underlength_pulse(self):
        for stop in (47,48):
            y=setup({'D':None})
            self.assertIsNone(y.sample('D',2,False,False,True))
            self.assertEqual(y.sample('D',7,True,True,True)['mechanism'],'motor')
            self.assertEqual(y.sample('D',stop,False,True,True) is None,stop==47)
            y.clear('D')
            self.assertIsNone(y.sample('D',53,False,True,False))

    def test_first_separation_is_seen_in_conductive_graph(self):
        def event(t,op,side='S',**kw):return dict(t=t,event=op,duty=side,**kw)
        begin=event(40,'parallel','',active=True)
        main=event(41,'motion',close=False,welded=False,mechanism='voltage')
        fast=event(115,'switch',role='fast',position=False)
        end=event(41,'parallel','',active=False)
        def observe(*events,at=40):return phases(dict(plant_events=list(events)),'S',at)
        obs=observe(begin,main,end,fast)
        self.assertEqual((obs['first_mechanism'],obs['duration_ms'],obs['dual_open']),('voltage',1,True))
        self.assertIsNone(observe(begin,main,fast)['break_at'])
        self.assertFalse(observe(begin,dict(main,welded=True),end,fast)['attributed'])
        self.assertFalse(observe(begin,dict(main,duty='X'),end,fast)['attributed'])
        self.assertFalse(observe(begin,main,end,fast,dict(fast,t=140,position=True))['dual_open'])
        self.assertIsNone(observe(begin,main,end,fast,at=25)['parallel'])
        self.assertIsNone(observe(begin,main,end,fast,at=65)['break_at'])
        self.assertTrue(observe(begin,main,end,fast,dict(begin,t=123))['parallel_reappeared'])
        self.assertEqual(observe(begin,main,dict(fast,t=41),end)['first_mechanism'],'concurrent')

    def test_part_by_carrier_voltage_and_role(self):
        a=dict(id='LEFT',breaker_resource='FRAME')
        m=dict(resources=dict(FRAME=dict(article='356362')),inputs={})
        for v in ['AC220IT','AC240','AC415','DC24']:
            p=catalogue(m,a,dict(domain=v,strategy='undervoltage_hold'))
            if v in ('AC220IT','AC240'):
                self.assertEqual(p[0]['pins'],['D1','D2'])
                self.assertIsNone(p[0]['opening_ms'])
                self.assertFalse(p[0]['approval'])
            else:self.assertEqual(p,[])
        m['resources']['FRAME']['article']='UNKNOWN'
        self.assertEqual(catalogue(m,a,dict(domain='AC240',strategy='undervoltage_hold')),[])
