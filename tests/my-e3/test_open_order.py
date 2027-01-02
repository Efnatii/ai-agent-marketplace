from unittest import TestCase
import test_mcp
from engine.panel_open_order import evaluate, conflicts, links, margins


class OpeningOrder(TestCase):
    def setUp(self):
        self.orders = list(links(dict(duties={'Q':dict(drive_resource='M', **{'class':'entry'})},
            resources={'M':dict(category='motor_drive')},logic={
            'T':dict(target='Q', strategy='open',role='trip',refs=['R'],supply='M'),
            'P':dict(target='Q', strategy='undervoltage_hold',role='permit',refs=['R'],supply='Y')
        }),['Q']))
        self.pack = dict(motor_interfaces=[dict(duty='Q',commands={'open':'T'},contacts={
            'open':dict(owner='B',kind='no',arm='M.O')})],
            wire_contacts=[dict(id='G.NC',drive='T',output='P',kind='nc',mechanical='nc',owner='A')],
            coils=[dict(id=k,start='DRIVE',back='N',driver='T',supply='M') for k in 'AB'],
            bodies=[dict(id=k,allocation_key=k,article=k,make=a,release=b)
                    for k,a,b in [('A',5,6),('B',9,5)]])
    def test_guard_before_make_and_after_break(self):
        q = evaluate(self.pack,self.orders)[0]
        self.assertEqual((4,1),(q['lead_ms'],q['return_ms']))
        self.assertFalse(q['tolerance_proven'] or q['accepted'] or q['receiver_proven'])
        stock = {k['id']:k for k in self.pack['bodies']}
        columns = [dict(bank=k,code=c) for k in 'AB' for c in 'AB']
        self.assertEqual(conflicts(self.pack,self.orders,columns,stock),[(0,2),(1,2),(1,3)])
        self.assertIsNone(margins(dict(make=0,release=3),stock['B']))
        self.pack['bodies'][0]['release']=5
        with self.assertRaises(ValueError):evaluate(self.pack,self.orders)
    def test_unrelated_actuator_or_feed_not_comparable(self):
        self.pack['coils'][0]['start']='OTHER'
        with self.assertRaises(ValueError):evaluate(self.pack,self.orders)
        self.pack['coils'][0]['start']='DRIVE'
        self.pack['wire_contacts'][0]['output']='UNRELATED'
        with self.assertRaises(ValueError):evaluate(self.pack,self.orders)
