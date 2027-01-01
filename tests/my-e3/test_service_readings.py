from unittest import TestCase

import test_mcp
from engine.panel_service_readings import prepare,attach,summarise


class InstrumentSample(TestCase):
    def setUp(self):
        self.point=dict(R=dict(value=75,unit='ohm'),OK=True,V=True,KEY=True)
        self.m=dict(inputs=dict(
            R=dict(kind='analog',refs=['caption'],direction='below',unit='ohm',threshold=50,
                   instrument=dict(quantity='insulation',health='OK',monitored='V')),
            OK=dict(kind='feedback',domain='DRY',refs=['caption']),V=dict(kind='supply')),
            logic=dict(LED=dict(role='alarm',supply='V')),
            scenarios=dict(CAL=dict(refs=['caption'],steps=[dict(t=5,set=self.point)]),
                           OP=dict(id='OP',steps=[],field=[dict(t=0)])))
        self.cfg=dict(run='OP',observe_ms=20,samples=[dict(signal='R',source='CAL',at=5)])
        self.d=dict(scenarios=[dict(id='OP',trace=[dict(t=0,delta={'V':1})])])

    def test_bind_only_sensor_and_quality_not_key_or_supply(self):
        self.m['service_readings']=prepare(self.m,self.m,self.cfg)
        command={}
        run=self.m['scenarios']['OP']
        attach(self.m,self.d,run,command,20)
        self.assertEqual(command,{'R':self.point['R'],'OK':True})
        with self.assertRaises(ValueError):
            attach(self.m,self.d,run,dict(OK=False),20)
        timeline=[dict(t=0,delta=dict(LED=1,V=1)),dict(t=10,delta=dict(OK=1)),dict(t=16,delta=dict(LED=0))]
        taps,lights=summarise(self.m,timeline,10,30,['OK','R','V','LED'])
        self.assertTrue(taps['R']['consistent'])
        self.assertTrue(lights['LED']['before'])
        self.assertFalse(lights['LED']['after'])
        self.assertEqual(lights['LED']['last_ms'],6)
        self.assertEqual(lights['LED']['from_ms'],0)
        self.assertEqual(lights['LED']['until_ms'],16)
        with self.assertRaises(ValueError):
            summarise(self.m,timeline,10,30,['OK','V','LED'])

    def test_reject_assigned_output_or_threshold_edge(self):
        self.point['R']['value']=50
        with self.assertRaises(ValueError):
            prepare(self.m,self.m,self.cfg)
        self.point['R']['value']=75
        self.cfg['samples'][0]['signal']='LED'
        with self.assertRaises(ValueError):
            prepare(self.m,self.m,self.cfg)
