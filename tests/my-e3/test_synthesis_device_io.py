from unittest import TestCase
from copy import deepcopy

import test_mcp
from test_synthesis_distribution import check_load
from engine.panel_device_io import bind_roles,allocate,declare


def fixture():
    item={'modules':[dict(inputs={'S':dict(refs=['OP'],domain='DRY',sensing='LOAD',state='pending',kind='feedback')})]}
    m=dict(inputs=item['modules'][0]['inputs'],duties={'LOAD':dict(drive_resource='D')},
           resources={'D':dict(category='motor_drive',article='357177',refs=['OP'])})
    cfg=dict(refs=['OP'],device_function='automatic_mode')
    declare(item,'S',cfg)
    return m,item,cfg


opts={'synthesis':{'technology':['distribution']}}


class FactoryGroups(TestCase):
    def test_device_port_is_allocated_once_and_not_certified(self):
        m,item,cfg=fixture()
        slots=bind_roles(m,opts)
        bank,rows=allocate(check_load(['A']),slots,{})
        self.assertEqual(list(bank['S']['groups']),['A'])
        self.assertEqual(bank['S']['groups']['A']['pins'],['F91','F94'])
        self.assertEqual(bank['S']['routing'],dict(A='A',B='A'))
        self.assertEqual(rows[0]['joint'],2)
        self.assertIsNone(rows[0]['rating'])
        self.assertFalse(rows[0]['verified'])
        for mask in ([],['KNOWN']):
            with self.assertRaisesRegex(ValueError,'одна'):allocate(check_load(mask),slots,{})

    def test_factory_contact_does_not_consume_an_optional_block(self):
        from engine.panel_device_io import describe_routes
        m,_,_=fixture()
        distribution,rows=allocate(check_load(['A']),bind_roles(m,opts),{})
        pack=dict(distribution=distribution,factory_outputs=rows)
        self.assertEqual(describe_routes(pack),pack)
        self.assertNotIn('accessory_options',pack)
        pack['accessory_options']=[{'parts':['side']}]
        self.assertEqual(describe_routes(pack),pack)

    def test_only_the_semantic_role_is_exposed(self):
        m,item,cfg=fixture()
        for change in (dict(pins=['XX','YY']),dict(sensing='OTHER'),dict(refs=['OTHER']),
                       dict(device_function='closed'),dict(approval=True)):
            with self.assertRaises(ValueError):declare(item,'S',{**cfg,**change})
        for fixed in (dict(state='verified'),dict(contact_capacity=1),dict(observe='closed')):
            copy=deepcopy(m)
            copy['inputs']['S'].update(fixed)
            with self.assertRaises(ValueError):bind_roles(copy,opts)

    def test_separate_instances_can_share_an_article_but_not_a_pin(self):
        m,item,cfg=fixture()
        m['inputs']['T']=dict(m['inputs']['S'])
        with self.assertRaisesRegex(ValueError,'дважды'):bind_roles(m,opts)
        m['duties']['FAN']=dict(m['duties']['LOAD'])
        m['inputs']['T']['sensing']='FAN'
        self.assertEqual(len(bind_roles(m,opts)),2)
        m['resources']['D']['article']='UNKNOWN'
        with self.assertRaises(ValueError):bind_roles(m,opts)
