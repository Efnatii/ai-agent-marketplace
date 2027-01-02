from unittest import TestCase
import test_mcp
from engine.panel_service_response import analyse, delay, check_orders


class PhysicalTime(TestCase):
    def setUp(self):
        self.index=({
            ('A','P',24):dict(begin=15,at=24,source='CTRL',signal='STOP',excited=True,owner='P',
                coherent=True,article='T1',nominal=9,evidence='datasheet',path=dict(feed=[],back=[])),
            ('A','Q',29):dict(begin=24,at=29,source='CTRL',signal='ENABLE',excited=False,owner='Q',
                coherent=True,article='T2',nominal=5,evidence='catalogue',
                path=dict(feed=[dict(via='pole',owner='P',kind='nc',contact='P1')],back=[]))
            },{('A',15):{'STOP'}})
        self.span=dict(period='A',start=15,until=29,duration=14,properties=['STOP_FIRST'],
            levels={'ENABLE':1},end='met',switches=[dict(signal='ENABLE',owner='Q',
                pins=['11','14'],contact='Q1',path=['Q1'],agrees=True)])

    def test_wrong_delay_and_missing_upstream_group_are_distinct(self):
        q=delay(self.index,self.span)
        self.assertTrue(q['matched'])
        self.assertEqual(q['edges'][0]['expected_ms'],14)
        self.assertFalse(q['receiver_verified'] or q['tolerance_proven'])
        self.index[0]['A','P',24]['nominal']=8
        self.assertFalse(delay(self.index,self.span)['matched'])
        self.index[0]['A','Q',29]['path']['feed'][0]['kind']='no'
        self.assertIsNone(delay(self.index,self.span)['matched'])

    def test_no_record_is_not_a_success(self):
        d=analyse({},['Q'])
        self.assertFalse(d['summary']['order_matched'])
        self.assertEqual(d['summary']['unobserved'],['Q'])

    def test_order_requires_voltage_contact_and_position(self):
        g=dict(duty='D',trip='OPEN',permit='HOLD',open_body='K',inhibit_body='B',inhibit='S',return_ms=2)
        c=dict(permit='HOLD',port_owner='K',related_contacts=[dict(id='S',owner='B')],
               measured=True,feed=True,return_ms=222,off_ms=220,gap_ms=2)
        r=dict(duty='D',signal='OPEN',status='arrived',matched=True,clear=True,
               width=210,arrival_ms=9,issue_ms=4,pulse_ms=211,release_comparison=c)
        move=dict(duty='D',action='OPEN',time=105,command=9,motion_ms=96,level=False,
                  observed={'OFF':1},expected={'OFF':1})
        data=dict(joint_plan={'opening_order':[g]},service_motion=dict(paths=[dict(orders=[r],results=[move])]))
        self.assertTrue(check_orders(data)[0]['matched'])
        c['return_ms']=220
        self.assertFalse(check_orders(data)[0]['matched'])
        c['return_ms']=222
        move['observed']={}
        self.assertFalse(check_orders(data)[0]['matched'])
