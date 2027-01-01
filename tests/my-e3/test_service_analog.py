from unittest import TestCase

import test_mcp
from engine.panel_service_analog import basis


def model():
    paths=[dict(phase=p,matched=True,origins=[['feed',p]],node=i)
           for i,p in enumerate(('L1','L2','L3','N'))]
    tap=dict(duty='tap',entry='feed',before='unit',matched=True,conductors=paths)
    loops=[dict(service='feed',phase=p['phase'],points=2,device=dev,
                primary_source=dict(index=3,tag='Q',phase=i),
                low=dict(index=1,primary_a=i),high=dict(index=0,primary_a=i+1))
           for i,p in enumerate(paths[:3]) for dev in ('ct_a','ct_b')]
    return dict(service_metering=dict(rows=[tap]),ct_circuits=loops,
                rated_power=dict(sources_operating=True,errors=[],line_v=400,voltage_v=230))


class CalculatedInputs(TestCase):

    def test_binding_and_ambiguity(self):
        d=model()
        r=dict(role='measurement',line='tap',quantity='Phase currents',unit='A',basis=dict(id='tap'))
        a=basis(d,{},r)
        self.assertEqual([q['high_a'] for q in a['phases']],[1,2,3])
        self.assertFalse(a['readback'] or a['transmitted'] or a['physical_approval'])
        self.assertEqual(basis(d,{},dict(r,quantity='Earth leakage'))['mode'],'unbound')
        d['ct_circuits'][0]['primary_source']['tag']='other'
        self.assertEqual(basis(d,{},r)['mode'],'unbound')
        u=dict(r,quantity='Voltage',unit='V')
        self.assertEqual(basis(d,{},u)['line_v'],400)
        d['service_metering']['rows'][0]['conductors'][0]['origins'].append(['other','L1'])
        self.assertEqual(basis(d,{},u)['mode'],'unbound')

    def test_no_timebase_or_complete_phase_set(self):
        d=model()
        r=dict(role='measurement',line='feed',quantity='Current',unit='A',
               basis=dict(id='feed',ct=['ct_a'],phases=['L1','L2','L3']))
        self.assertEqual(basis(d,{},r)['mode'],'line_current')
        d['ct_circuits']=d['ct_circuits'][:-2]
        self.assertEqual(basis(d,{},r)['mode'],'unbound')
        self.assertEqual(basis(d,{},dict(r,unit='kWh',quantity='Energy'))['mode'],'energy_no_series')

    def test_setting_requires_a_single_permission_on_the_same_interface(self):
        r=dict(role='setpoint',unit='A',quantity='Current')
        p=dict(interface='port',points=[dict(role='permission',signal='start',mapped=True)])
        cfg=dict(permits=['start','stop'],outlets=dict(start='port',stop='port'))
        data=dict(service_load=dict(config=cfg,summary=dict(matched=True),
                       groups=[dict(unit=3,available=1),dict(unit=2,available=0)]))
        self.assertEqual(basis(data,p,r)['rates_a'],[3])
        p['points'].append(dict(signal='stop',role='permission',mapped=True))
        self.assertEqual(basis(data,p,r)['mode'],'unbound')
