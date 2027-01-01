"""Independent inlet counting and simultaneous coil starts, no customer data."""
from pathlib import Path
import sys
import unittest
from copy import deepcopy

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'plugins/my-e3'))
from engine.panel_demand import profile,evaluate
from engine.panel_consumers import assign
from engine.panel_technology import devices
from engine.panel_contact_ledger import consumers


def load(name):
    return dict(id='LOAD.'+name,kind='load',signal=name,ma=None,pickup_ma=None,
                pickup_ms=None,supply='LINE',invert=False)


class Consumers(unittest.TestCase):
    def setUp(self):
        c=next(v for v in devices()['actuator_loads'] if v['use']=='isolated_shared_common')
        self.d=dict(duty='PUMP',article=c['article'],mapped=True,routed=True,proof='route',
                    common='BRIDGE.1',close='BRIDGE.2',open='BRIDGE.4',
                    pins=dict(c['pins'],power=c['power_pins']),power=dict(zip(c['power_pins'],['L','N'])),
                    commands=dict(close='START',open='STOP'),feed='LINE',manual=c['sha256'],
                    switches=dict(current_ma=None))
        self.m=dict(resources={},logic={k:dict(target='PUMP',strategy=r)
                                           for r,k in self.d['commands'].items()})
        self.a=[load(k)for k in self.m['logic']]
        self.data=dict(motor_interfaces=[self.d],
               supply_map=dict(LINE=dict(found=True,pair=['L','N'],domain='AC240',source='S')))

    def test_common_is_not_an_extra_feed(self):
        items,ports,errors=assign(self.m,self.data,self.a)
        self.assertEqual((1,2,[]),(len(items),len(ports),errors))
        self.assertEqual(items[0]['allowance_ma'],500)
        self.assertIsNone(items[0]['ma'])
        self.assertFalse(items[0]['verified'])
        receipts=consumers(self.m,dict(power_components=items,actuator_ports=ports))
        self.assertEqual({q['signal']:q['status'] for q in receipts},
                        {'LINE':'drive','START':'contact','STOP':'contact'})
        self.assertEqual({q['pair'][1] for q in ports},{'BRIDGE.2','BRIDGE.4'})

    def test_connection_error_does_not_hide_load(self):
        for key,value in [('proof',''),('routed',False),('power',{'P1':'L','P2':'U'}),
                          ('commands',{'open':'STOP','close':'STOP'}),('manual','unrelated')]:
            data=deepcopy(self.data)
            data['motor_interfaces'][0][key]=value
            items,ports,errors=assign(self.m,data,self.a)
            self.assertEqual((items,ports),(self.a,[]))
            self.assertEqual(1,len(errors))
        self.a[0]['ma']=35
        items,ports,errors=assign(self.m,self.data,self.a)
        self.assertEqual(items,self.a)
        self.assertFalse(ports)
        self.assertEqual(errors[0]['reason'],'explicit_or_missing_load')

    def test_reference_voltage_is_not_operating_voltage(self):
        self.m.update(logic={},resources=dict(T=dict(category='time_unit',article='H5CC-A',limits={})))
        self.data.pop('motor_interfaces')
        self.data.update(network={},scenarios=[dict(id='ON',duration=100,
            trace=[dict(t=0,delta={'LINE':1})])],
            cell_plan=[dict(id='WINDOW',ms=50,volts=240,supply='LINE',device=dict(device='T'))])
        result=evaluate(self.m,self.data)
        c=result['power_components'][0]
        self.assertAlmostEqual(c['allowance_ma']*240,6500)
        self.assertEqual(c['plate']['reference']['voltage'],264)
        self.assertIsNone(c['pickup_ma'])
        self.assertIsNone(result['load_envelope'][0]['passed'])

    def test_direct_indicator_follows_the_compiled_rail(self):
        from engine.panel_demand import components
        self.m.update(logic={'PILOT':dict(role='indicator',domain='AC240',expr='LINE',refs=['R'])})
        self.data['circuits']=[dict(signal='PILOT',supply='LINE')]
        c,=list(components(self.m,self.data))
        self.assertTrue(c['direct_supply'])
        self.assertEqual(c['supply'],'LINE')
        self.assertIsNone(c['ma'])
        self.m['logic']['PILOT']['expr']='~LINE'
        self.assertEqual(list(components(self.m,self.data)),[])

    def test_pickup_overlap_requires_duration(self):
        q=[dict(load(k),allowance_ma=20,start_reference_ma=80) for k in ('LEFT','RIGHT')]
        rows,used=profile('LINE',q,dict(id='TEST',duration=100,trace=[
            dict(t=0,delta={'LINE':1}),dict(t=6,delta={'LEFT':1}),dict(t=15,delta={'RIGHT':1})]))
        point=rows[-1]
        self.assertEqual((40,100,160),(point['design_ma'],point['edge_ma'],point['stress_ma']))
        self.assertEqual({'LOAD.LEFT':9},point['overlap_if_longer_ms'])
        self.assertEqual((2,2,0),(point['missing'],point['missing_pickup'],point['unresolved']))
        self.assertEqual(['LOAD.RIGHT'],point['coincident'])
        self.assertEqual(0,point['envelope_ma'])
        self.assertEqual(2,len(used))
