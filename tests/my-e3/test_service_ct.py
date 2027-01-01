from unittest import TestCase

import test_mcp
from engine.panel_service_ct import rated


def sample():
    duty=dict(tag='F',phase='3L',**{'class':'entry'})
    secondary=dict(SERVICE='s',PRIMARY_A=100,SECONDARY_A=5,CHANNEL=1,PHASE='L2',
                   RATED_VA=5,METER_VA=0.5,LOOP_OHM=0.1)
    basis=dict(id='loop',category='ct_loop',refs=['r'],values=secondary,source='local',
               limits=dict(ESTIMATE=True,MIN_VA=1,OBS_LOW_VA=1.3,STRESS_VA=17))
    m=dict(duties={'s':duty},measures={'loop':basis})
    breaker=dict(id='first',label='F',kind='breaker',service='s')
    ct=dict(id='sensor',kind='current_sensor',service='s',ratio='100/5 A',role='CT1',refs=[])
    arcs=[dict(id='e1',device='first',kind='breaker',service='s',pole=2,left='line',right='sense'),
          dict(id='e2',device='sensor',kind='current_sensor',service='s',pole=2,left='sense',right='bar')]
    net=dict(devices=[breaker,ct],arcs=arcs)
    case=dict(allowed=True,phases=[[24,40,80,12]])
    data=dict(electric_meta=dict(refs=['F']),electrical=[case,dict(allowed=False,phases=[[56,50,99,13]])])
    return m,net,data


class InstrumentChannel(TestCase):
    def test_primary_matches_the_phase_and_rating_stays_at_nameplate(self):
        model,network,load=sample()
        row=rated(model,network,load)['rows'][0]
        self.assertEqual(row['high']['secondary_a'],2)
        self.assertEqual(row['line_va'],2.5)
        self.assertEqual(row['reserve_va'],2)
        self.assertEqual(row['points'],1)
        self.assertNotIn('stress_va',row)
        self.assertFalse(row['physical_approval'])
        self.assertFalse(row['readback'])

    def test_tap_or_mismatched_ratio_must_not_inherit_current(self):
        model,network,load=sample()
        network['arcs'].append(dict(id='tap',service='s',device='x',pole=2,left='sense',right='lamp'))
        trial=rated(model,network,load)
        self.assertTrue(trial['rows'][0]['passed'])
        self.assertIsNone(trial['rows'][0]['high'])
        network['arcs'].pop()
        network['devices'][1]['ratio']='100/1 A'
        revised=rated(model,network,load)
        self.assertFalse(revised['rows'][0]['passed'])
        self.assertIsNone(revised['rows'][0]['high'])
        self.assertEqual(revised['summary']['outside'],1)
