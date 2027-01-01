from unittest import TestCase

import test_mcp
from engine.panel_communication_load import components,nominal_load
from engine.panel_technology import devices
from engine.panel_demand import profile


class InterfaceLoad(TestCase):
    def setUp(self):
        self.m=dict(inputs={'POS':dict(sensing='SW',observe='closed')},logic={},duties={'SW':dict(tag='CB')})
        self.data=dict(supply_map={'SUP':dict(found=True,source='B',pair=['P','N'],domain='DC24')},
            network=dict(devices=[dict(service='SW',kind='breaker',label='CB',id='SW.CB',candidate='356362')]),
            protocol_outputs={key:dict(supply='SUP',source='B',program=('no','POS'),
                    ports=[dict(bus='modbus_rtu')],formula_verified=True) for key in ('DATA','OK')})

    def test_integral_load_is_independent_of_values(self):
        a,=components(self.m,self.data)
        self.assertEqual(a['plate']['signals'],['DATA','OK'])
        self.assertEqual(a['ma'],125)
        self.assertEqual(a['plate']['rating']['watts'],3)
        self.assertEqual(a['plate']['rating']['volts'],24)
        self.assertFalse(a['plate']['rating']['measured'])
        self.assertIsNone(a['pickup_ma'])
        self.assertFalse(a['verified'])
        run=dict(id='RUN',trace=[dict(t=0,delta={'SUP':1,'POS':0}),dict(t=2,delta={'POS':1})],duration=5)
        frames,used=profile('SUP',[a],run,nominal=True)
        self.assertEqual(used,{a['id']})
        self.assertEqual([f['unresolved'] for f in frames],[0,0])
        self.assertEqual([f['steady_ma'] for f in frames],[125,125])
        self.assertTrue(all(f['missing_pickup']==1 for f in frames))

    def test_incomplete_voltage_card_is_not_zero_and_ac_cannot_use_dc_rule(self):
        card=next(c for c in devices()['communication_power'] if '356362' in c['articles'])
        self.assertEqual(nominal_load(dict(domain='DC24',operating_ma=None)),(None,None))
        for changed in [dict(domain='AC240'),dict(power_w=0),dict(power_basis={}),dict(operating_ma=1)]:
            with self.subTest(changed=changed),self.assertRaises(ValueError):
                nominal_load(dict(card,**changed))

    def test_ambiguous_switch_and_other_protocol_do_not_create_extra_loads(self):
        unit=self.data['network']['devices'][0]
        self.data['network']['devices'].append(dict(unit,id='SW.ALT'))
        self.assertFalse(list(components(self.m,self.data)))
        self.data['network']['devices'].pop()
        for v in self.data['protocol_outputs'].values():v['ports'][0]['bus']='other'
        self.assertFalse(list(components(self.m,self.data)))

    def test_incompatible_supply_cannot_appear_as_rated(self):
        self.data['supply_map']['SUP']['domain']='AC230'
        with self.assertRaises(ValueError):list(components(self.m,self.data))
