from unittest import TestCase
import test_mcp
from engine.panel_service_consequences import inspect_open,terminal


def interval(a,b,name='on'):
    return dict(period=name,start=a,until=b,alien=False,conducting=True,reference=True)


def panel():
    pair=dict(period='on',start=0,until=150,held=None,terminal=True)
    report=dict(period='on',start=0,properties=['R1'],terminal=5,local=True,receiver=None,
                at={'EMPTY':5,'K':1},open_recipients=['EMPTY'])
    return dict(service_travel=dict(rows=[report]),service_delivery=dict(
        subjects=[dict(signal='K',kind='armature',status=True,destinations=['C'])],
        rows=[dict(id='R1',requested={'K':False,'EMPTY':True},episodes=[pair])]),
        wire_contacts=[dict(drive='K',output='C',kind='no',pins=['11','14'])],
        service_endpoints=dict(cases=[dict(period='on',duration=150,steps=10)],rows=[
           dict(signal='C',type='supply',loads=['LOAD.C'],supply_node='P',end='Y',back='N',
                issues=[],consistent=True,continuity=True,periods=[interval(0,5)]),
           dict(signal='EMPTY',type='contact',loads=[],issues=['recipient'],supply_node='A',end='B',
                consistent=None,continuity=True,periods=[interval(5,150)])]))


class Handover(TestCase):
    def test_local_activation_not_receipt(self):
        data=panel()
        result=inspect_open(data)
        self.assertEqual(result['summary']['matched'],1)
        self.assertEqual(result['summary']['endpoints'],1)
        self.assertIsNone(result['rows'][0]['receiver'])
        self.assertFalse(result['summary']['receiver_approval'])
        data['service_endpoints']['rows'][0]['periods'].append(interval(120,121))
        self.assertEqual(inspect_open(data)['summary']['failed'],1)

    def test_unproven_polarity_and_missing_return_remain_open(self):
        data=panel()
        data['wire_contacts'][0]['kind']='nc'
        data['service_endpoints']['rows'][0]['back']=None
        result=inspect_open(data)
        self.assertIsNone(result['rows'][0]['matched'])
        self.assertEqual(result['rows'][0]['issues'],['no_powered_load','unknown_polarity'])

    def test_no_credit_for_a_transient_pulse_or_internal_hole(self):
        point=dict(continuity=True,periods=[interval(0,2),interval(3,5),interval(0,5,'other')])
        self.assertFalse(terminal(point,'on',0,5,True))
        self.assertTrue(terminal(point,'on',2,3,False))
        self.assertFalse(terminal(point,'on',2,4,False))
