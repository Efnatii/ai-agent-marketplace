from unittest import TestCase
import test_mcp
from engine import panel_insulation as im


class InsulationStudy(TestCase):
    def setUp(self):
        self.cfg=dict(quantity='insulation',monitored='A',health='READY')
        self.spec=dict(kind='analog',unit='Ω',direction='below',threshold=23000,domain='DRY',
                       refs=['IA'],state='pending',instrument=self.cfg)
        self.m=dict(inputs=dict(LOW=self.spec, READY=dict(kind='feedback',domain='DRY',refs=['IA']),
                                A=dict(kind='supply',domain='AC220IT',refs=['IA'],source='L')),
                    logic=dict(LAMP=dict(supply='A',expr='LOW & READY')))
        self.rows=[dict(signal='LOW',mode='measurement',case='SUP',t=t,value=x,valid=True,
                        before=b,uncertain=False,output=o)for t,x,b,o in (
                        (0,50000,False,False),(1,23000,False,False),(2,22999,False,True),
                        (3,23100,True,False),(4,16000,False,True),(5,23100,True,False))]
        self.sw=[dict(id=str(j),owner=str(j),drive=k,supply=r,output=u,kind=c) for j,(k,r,u,c)
                 in enumerate([('LOW','A','LAMP','no'),('READY','A','LAMP','no'),('READY','P','ALM','nc')])]

    def test_compare_raw_output_to_physical_recovery(self):
        im.validate(self.spec,'LOW')
        im.bind(self.m,lambda *a:None)
        rows=im.evaluate(self.m,dict(wire_contacts=self.sw,measurements=self.rows))[0]
        self.assertEqual(3,rows['direct_floor'])
        p=rows['options'][0]
        self.assertEqual(1,p['shortfall'])
        self.assertEqual([19550,26450],p['band']['pickup_ohm'])
        self.assertEqual([True,None,None,None,True,False],[x['settled'] for x in p['trace']])
        self.assertFalse(any(c['split']['possible'] or c['assigned'] for c in rows['options']))
        self.assertEqual(1,p['split']['gap_ohm'])
        self.assertTrue(im.attainable(im.devices()['insulation'][0],self.rows[::4])['possible'])

    def test_auxiliary_power_is_distinct_from_network(self):
        self.m['inputs']['A']['domain']='AC12'
        self.spec['threshold']=10000
        rows=im.evaluate(self.m,{})[0]
        p,q,r=rows['options']
        self.assertTrue(p['voltage_ok'] and q['voltage_ok'])
        self.assertFalse(r['voltage_ok'])
        for c in (p,q,r):
            self.assertFalse(c['line_compatible'])
            self.assertIsNone(c['split']['possible'])
            self.assertIn('protective_separation',c['issues'])
        self.assertEqual(p['response']['kind'],'typ')

    def test_provenance_and_independent_channels_are_mandatory(self):
        with self.assertRaises(ValueError):
            im.declare(dict(modules=[self.m]),'LOW',dict(instrument=self.cfg,refs=['OTHER']))
        with self.assertRaises(ValueError):
            im.validate(dict(self.spec,instrument=dict(self.cfg,article='MANUAL')),'LOW')
        self.m['inputs']['DUP']=dict(self.spec)
        self.m['logic']['ALM']=dict(supply='A',expr='READY & DUP')
        with self.assertRaises(ValueError):
            im.bind(self.m,lambda *a:None)
        self.m['inputs'].pop('DUP')
        self.m['logic']['LAMP']['supply']='P'
        with self.assertRaises(ValueError):
            im.bind(self.m,lambda *a:None)

    def test_binary_or_invalid_input_never_proves_meter(self):
        a,b=self.rows[:2]
        p=im.evaluate(self.m,dict(measurements=[dict(a,mode='discrete'),dict(b,valid=False)]))[0]['options'][0]
        self.assertIsNone(p['split']['possible'])
        self.assertEqual(0,p['settled'])
        self.assertIsNone(p['trace'][0]['settled'])
        self.assertEqual(p['invalid'],1)
